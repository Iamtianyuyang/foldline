"""用合成稀疏文件和可选的密集体验证按需读取。耗时包括启动，不能推算整卷吞吐量。"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import io
import json
import math
import os
import shutil
import stat
import struct
import subprocess
import tempfile
import time
from pathlib import Path

import numpy as np

from scripts.lib.studio_runtime import add_python_argument

# 32 GiB of IEEE float32 samples. Use an asymmetric plane to expose swapped axes.
LINES, TRACES, SAMPLES = SHAPE = (32768, 256, 1024)
SAMPLE_BYTES = math.prod(SHAPE) * 4
MIB = 1024**2


class CheckFailed(RuntimeError):
    pass


def check(condition, message):
    if not condition:
        raise CheckFailed(message)


def allocated(path):
    if os.name != "nt":
        return path.stat().st_blocks * 512

    import ctypes
    from ctypes import wintypes as w

    get_size = ctypes.WinDLL("kernel32", use_last_error=True).GetCompressedFileSizeW
    get_size.argtypes = (w.LPCWSTR, ctypes.POINTER(w.DWORD))
    get_size.restype = w.DWORD
    high = w.DWORD()
    low = get_size(str(path), ctypes.byref(high))
    check(low != 0xFFFFFFFF or not ctypes.get_last_error(), "无法核实稀疏文件的物理占用")
    return (high.value << 32) | low


def enable_sparse(stream, path):
    """Fail closed before seeking beyond a small filesystem capability test."""
    if os.name == "nt":
        import ctypes
        import msvcrt
        from ctypes import wintypes as w

        control = ctypes.WinDLL("kernel32", use_last_error=True).DeviceIoControl
        control.argtypes = (
            w.HANDLE,
            w.DWORD,
            w.LPVOID,
            w.DWORD,
            w.LPVOID,
            w.DWORD,
            ctypes.POINTER(w.DWORD),
            w.LPVOID,
        )
        control.restype = w.BOOL
        handle = msvcrt.get_osfhandle(stream.fileno())
        returned = w.DWORD()
        # FSCTL_SET_SPARSE with a null input buffer enables sparse storage.
        ok = control(handle, 0x000900C4, None, 0, None, 0, ctypes.byref(returned), None)
        check(ok, "文件系统拒绝 FSCTL_SET_SPARSE，已停止")
        check(path.stat().st_file_attributes & stat.FILE_ATTRIBUTE_SPARSE_FILE, "稀疏标记未生效")
    stream.seek(MIB)
    stream.write(b"\x01")
    stream.flush()
    check(0 < allocated(path) < MIB // 2, "临时文件系统不支持稀疏存储，已停止")
    stream.seek(0)
    stream.truncate(0)
    if os.name == "nt":
        check(path.stat().st_file_attributes & stat.FILE_ATTRIBUTE_SPARSE_FILE, "稀疏标记丢失")


def write_segy(stream, plane, crossline):
    # SEG-Y rev 1, fixed-length big-endian IEEE traces in [line, trace, sample] order.
    # Only trace 1 and the requested plane contain data.
    header = bytearray(3600)
    header[:3200] = b"C01 FOLDLINE SPARSE SYNTHETIC - FIRST TRACE AND ONE PLANE ONLY".ljust(3200)
    struct.pack_into(">5H", header, 3216, 2000, 2000, SAMPLES, SAMPLES, 5)
    struct.pack_into(">3H", header, 3500, 0x0100, 1, 0)
    stream.write(header)
    stride = 240 + SAMPLES * 4

    def trace(line, number, values):
        index = line * (LINES if crossline else TRACES) + number
        record = bytearray(240)
        struct.pack_into(">4i", record, 0, number + 1, index + 1, line + 1, number + 1)
        struct.pack_into(">HH", record, 114, SAMPLES, 2000)
        struct.pack_into(">ii", record, 188, line + 1, number + 1)
        stream.seek(3600 + index * stride)
        stream.write(record)
        stream.write(values.astype(">f4").tobytes())

    trace(0, 0, -plane[0])
    for i, values in enumerate(plane):
        if crossline:
            trace(i, LINES - 1, values)
        else:
            trace(LINES - 1, i, values)
    return 3600 + LINES * TRACES * stride


def write_netcdf(stream, plane):
    # Obtain a real CDF-2 header for a single record. Expand only its record
    # count (bytes 4..7), retaining the per-record size and variable offset.
    from scipy.io import netcdf_file

    buf = io.BytesIO()
    with netcdf_file(buf, mode="w", version=2) as nc:
        nc.createDimension("line", None)
        nc.createDimension("trace", TRACES)
        nc.createDimension("sample", SAMPLES)
        var = nc.createVariable("amplitude", "f", ("line", "trace", "sample"))
        var[0] = -plane
        nc.flush()
        record = buf.getvalue()
    check(record[:8] == b"CDF\x02\0\0\0\x01", "CDF-2 头校验失败")
    stream.write(record[:4] + struct.pack(">I", LINES) + record[8:])
    size = len(record) + (LINES - 1) * plane.nbytes
    stream.seek(size - plane.nbytes)
    stream.write(plane.astype(">f4").tobytes())
    return size


def fixture(path, crossline=False):
    extension = path.suffix
    plane = np.arange(TRACES * SAMPLES, dtype="<f4").reshape(TRACES, SAMPLES)
    plane -= 120000
    plane /= 8
    shape = (TRACES, LINES, SAMPLES) if crossline else SHAPE
    axis = 1 if crossline else 0
    options = {}
    axes = [1 - axis, 2]
    with path.open("xb+") as stream:
        enable_sparse(stream, path)
        if extension == ".sgy":
            options.update(shape=shape, endian="big")
            size = write_segy(stream, plane, crossline)
            axes.reverse()
            plane = plane.T
        elif extension == ".nc":
            check(not crossline, "此 NetCDF 合成样本仅支持连续面")
            options["key"] = "amplitude"
            size = write_netcdf(stream, plane)
        else:
            order, dtype = "C", "<f4"
            if extension == ".npy":
                np.lib.format.write_array_header_1_0(
                    stream, {"descr": dtype, "fortran_order": False, "shape": shape}
                )
            else:
                if extension == ".dat":
                    order = "F"
                    if crossline:
                        shape = (SAMPLES, LINES, TRACES)
                    else:
                        shape, axis, axes = (TRACES, SAMPLES, LINES), 2, [0, 1]
                else:
                    dtype = ">f4"
                stream.write(b"FOLDLINE SYNTHETIC".ljust(64))
                options.update(
                    shape=shape,
                    dtype="float32",
                    order=order,
                    offset=64,
                    endianness="little" if dtype[0] == "<" else "big",
                )
            size = stream.tell() + SAMPLE_BYTES
            if crossline:
                # 256 separate 4 KiB runs, one at the end of each 128 MiB interval.
                base = stream.tell()
                for i, row in enumerate(plane):
                    stream.seek(base + ((i + 1) * LINES - 1) * row.nbytes)
                    stream.write(row.astype(dtype).tobytes())
                if order == "F":
                    plane = plane.T
            else:
                stream.seek(size - plane.nbytes)
                stream.write(plane.astype(dtype).tobytes(order=order))
        check(stream.tell() == size, "合成文件尾偏移错误")
    check(path.stat().st_size == size and size >= 32 * 1024**3, "稀疏文件逻辑大小异常")
    check(0 < allocated(path) <= (48 if crossline else 8) * MIB, "稀疏文件占用异常")
    options["slice"] = {"axis": axis, "index": LINES - 1}
    return options, list(shape), axes, plane


def time_fixture(path, *, pilot=False):
    """A fixed-time sample across 524,288 traces. Markers straddle header batches."""
    lines, traces, samples = shape = [8 if pilot else 512, 1024, 16384]
    index = 600
    count = lines * traces
    plane = np.zeros((lines, traces), dtype="<f4")
    opts = {"slice": {"axis": 2, "index": index}}
    seismic = path.suffix == ".sgy"
    with path.open("xb+") as stream:
        enable_sparse(stream, path)
        if seismic:
            header = bytearray(3600)
            header[:3200] = b"C01 FOLDLINE SYNTHETIC TIME SLICE MARKERS ONLY".ljust(3200)
            struct.pack_into(">5H", header, 3216, 2000, 2000, samples, samples, 5)
            struct.pack_into(">3H", header, 3500, 0x0100, 1, 0)
            stream.write(header)
            opts.update(endian="big", shape=shape)
        else:
            np.lib.format.write_array_header_1_0(
                stream, {"descr": "<f4", "fortran_order": False, "shape": tuple(shape)}
            )
        start, header_len = stream.tell(), 240 if seismic else 0
        stride = header_len + samples * 4
        marks = set(range(0, count, 4093)) | {count - 1}
        if not pilot:
            marks.update((65535, 65536, 65537))
        for n in sorted(marks):
            offset = start + n * stride
            if seismic:
                stream.seek(offset + 114)
                stream.write(struct.pack(">HH", samples, 2000))
            value = (n - 125000) / 16
            plane.flat[n] = value
            stream.seek(offset + header_len + (index - 1) * 4)
            stream.write(struct.pack(">3f" if seismic else "<3f", 91, value, -17))
        stream.seek(start + count * stride - 1)
        stream.write(b"\0")
    check(path.stat().st_size == start + count * stride, "时间切片体长度异常")
    check(0 < allocated(path) <= 48 * MIB, "稀疏文件占用异常")
    return opts, shape, [0, 1], plane


def dense_fixture(path, *, lines=272):
    """Write sequential 4 MiB planes. The acceptance case holds 1,088 MiB."""
    check(2 <= lines <= 272, "测线数超出合成样本范围")
    lines, traces, samples = shape = [lines, 512, 2048]
    index = 600
    opts = {"slice": {"axis": 2, "index": index}}
    axes = [0, 1]
    seismic = path.suffix == ".sgy"
    size = lines * traces * samples * 4
    # Reserve the entire remaining payload and 1 GiB headroom before writing.
    required = size + (3600 + 240 * lines * traces if seismic else 1024)
    headroom = 1024 * MIB
    check(shutil.disk_usage(path.parent).free >= required + headroom, "密集体需文件大小另加 1 GiB")
    with path.open("xb") as stream:
        if seismic:
            header = bytearray(3600)
            header[:3200] = b"C01 FOLDLINE SYNTHETIC DENSE TIME SLICE".ljust(3200)
            struct.pack_into(">5H", header, 3216, 2000, 2000, samples, samples, 5)
            struct.pack_into(">3H", header, 3500, 0x0100, 1, 0)
            stream.write(header)
            opts.update(endian="big", shape=shape)
            records = np.zeros(traces, dtype=[("header", "u1", 240), ("data", ">f4", samples)])
        elif path.suffix == ".npy":
            np.lib.format.write_array_header_1_0(
                stream, {"descr": "<f4", "fortran_order": False, "shape": tuple(shape)}
            )
        else:
            fortran = path.suffix == ".dat"
            if fortran:
                shape, axes = shape[::-1], [2, 1]
                opts["slice"].update(axis=0, transpose=True)
            stream.write(b"FOLDLINE SYNTHETIC DENSE".ljust(64))
            opts.update(
                shape=shape,
                dtype="float32",
                offset=64,
                order="F" if fortran else "C",
                endianness="little" if fortran else "big",
            )
        overhead = stream.tell() + (240 * lines * traces if seismic else 0)
        row = np.arange(samples, dtype="<f4")[None, :] - 1000
        base = row + np.arange(traces, dtype="<f4")[:, None] * 32
        for line in range(lines):
            if line % 16 == 0:
                remaining = required - stream.tell()
                check(shutil.disk_usage(path.parent).free >= remaining + headroom, "临时空间不足")
            plane = (base + (line - lines // 2) * 20000) / 32
            if seismic:
                for trace in range(traces):
                    buf = records["header"][trace]
                    struct.pack_into(">2i", buf, 0, trace + 1, line * traces + trace + 1)
                    struct.pack_into(">HH", buf, 114, samples, 2000)
                    struct.pack_into(">ii", buf, 188, line + 1, trace + 1)
                records["data"] = plane
                stream.write(records.tobytes())
            else:
                dtype = ">f4" if path.suffix == ".bin" else "<f4"
                stream.write(plane.astype(dtype, copy=False).tobytes())
    check(path.stat().st_size == size + overhead, "密集体写入长度错误")
    # Expected amplitudes are evaluated independently, without reopening the source.
    expected = np.fromfunction(
        lambda i, j: (i - lines // 2) * 625 + j + (index - 1000) / 32,
        (lines, traces),
        dtype=np.float32,
    )
    return opts, shape, axes, expected


def invoke(command, operation, path, options=None):
    args = [*command, operation, str(path)]
    if options is not None:
        args.extend(["--options", json.dumps(options)])
    start = time.perf_counter()
    result = subprocess.run(args, capture_output=True, timeout=320, check=False)
    elapsed = time.perf_counter() - start
    check(result.returncode == 0, f"{operation} 失败，退出码 {result.returncode}")
    return json.loads(result.stdout), round(elapsed, 3)


async def mcp_slice(status, path, options):
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    params = StdioServerParameters(**status["mcp"]["mcpServers"]["gfp-studio"])
    async with stdio_client(params) as pipes, ClientSession(*pipes) as session:
        await session.initialize()
        info = await session.call_tool("probe_dataset", {"name": path.name})
        check(
            not info.isError and info.structuredContent["size"] == path.stat().st_size,
            "MCP 探查大文件失败",
        )
        reply = await session.call_tool("import_dataset", {"name": path.name, "options": options})
        check(not reply.isError, "MCP 无法导入切片")
        return reply.structuredContent


def compare_clients(binary, python, root, path, options, baseline):
    from playwright.sync_api import expect, sync_playwright

    from scripts.verify.verify_studio import ok, server

    with server(binary, root, python) as (url, client):
        status = ok(client.get("status")).json()
        via_mcp = asyncio.run(mcp_slice(status, path, options))
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM_BIN"))
            page = browser.new_page()
            posted = []
            page.on("request", lambda r: posted.append(r.url) if r.method == "POST" else None)
            page.goto(url + "#data")
            page.locator("#upload").click()
            page.locator("#volume-mode").click()
            page.locator("[name=inbox]").select_option(path.name)
            if "shape" in options:
                page.locator("[name=shape]").fill(",".join(map(str, options["shape"])))
            for key in ("dtype", "endianness", "order"):
                if key in options:
                    page.locator(f"[name={key}]").select_option(options[key])
            if "offset" in options:
                page.locator("[name=offset]").fill(str(options["offset"]))
            page.locator("[name=axis]").select_option(str(options["slice"]["axis"]))
            page.locator("[name=index]").fill(str(options["slice"]["index"]))
            if options["slice"].get("transpose"):
                page.locator("[name=transpose]").check()
            page.locator("#preview-slice").click()
            expect(page.locator("#plane-image")).to_be_visible(timeout=310000)
            page.locator("#send").click()
            expect(page.locator("#modal")).to_be_hidden(timeout=30000)
            key = page.locator("[data-info]").first.get_attribute("data-info")
            via_browser = ok(client.get("datasets/" + key)).json()
            check(
                len(posted) == 3 and all("/api/volumes" in v for v in posted),
                "本机三维体走了文件上传或发出意外请求",
            )
            browser.close()
        check(via_mcp["id"] != via_browser["id"], "两个入口未独立创建切片")
        for item in (via_mcp, via_browser):
            for key in ("size", "shape", "sha256", "minimum", "maximum", "volume"):
                check(item[key] == baseline[key], f"多入口 {key} 不一致")
        check(not list((root / "tmp").iterdir()), "仍有未清理的临时文件")


def check_sparse_reader(binary, python, root, extension):
    # File allocation counters can miss temporary reservation of each accessed
    # block. Verify the same reader on a 512 MiB sample before the large test.
    path = root / ("pilot." + extension)
    options, _, _, expected = time_fixture(path, pilot=True)
    command = [str(binary), "--workspace", str(root / "pilot")]
    if python:
        command.extend(["--python", str(python)])
    available = shutil.disk_usage(root).free
    record, _ = invoke(command, "import", path, options)
    check(
        available - shutil.disk_usage(root).free < 256 * MIB,
        "预检读取稀疏文件时临时空间消耗异常，停止大体积测试",
    )
    data = root / "pilot" / "data" / record["id"] / "input.npy"
    check(np.array_equal(np.load(data, allow_pickle=False), expected), "预检切片结果不符")


def verify(
    binary, python, extension, *, browser=False, crossline=False, time_slice=False, dense=False
):
    with tempfile.TemporaryDirectory(prefix="foldline-volume-") as folder:
        root = Path(folder)
        check(shutil.disk_usage(root).free >= 1536 * MIB, "请先预留 1.5 GiB 临时空间")
        if time_slice:
            check_sparse_reader(binary, python, root, extension)
        (root / "inbox").mkdir()
        path = root / "inbox" / ("synthetic." + extension)
        if dense:
            options, shape, axes, expected = dense_fixture(path)
        elif time_slice:
            options, shape, axes, expected = time_fixture(path)
        else:
            options, shape, axes, expected = fixture(path, crossline)
        size = path.stat().st_size
        available = shutil.disk_usage(root).free
        workspace = root / "studio"
        command = [str(binary), "--workspace", str(workspace)]
        if python:
            command.extend(["--python", str(python)])
        info, probe_time = invoke(command, "probe", path)
        check(info["size"] == size and info["name"] == path.name, "探测的名称或大小错误")
        if extension == "sgy":
            check(
                info["trace_count"] == shape[0] * shape[1] and info["sample_count"] == shape[2],
                "SEG-Y 道数或样本数错误",
            )
            check(
                info["endian"] == "big" and info["sample_interval_us"] == 2000,
                "SEG-Y 端序或采样间隔错误",
            )
        elif extension in {"npy", "nc"}:
            check(info["choices"][0]["shape"] == shape, "探测维度错误")
        else:
            check(not info["choices"], "不应猜测裸二进制文件的维度")
        check(not any((workspace / "data").iterdir()), "探测不应导入文件")
        # Matplotlib may have populated its font cache during worker startup.
        cache = {p for p in (workspace / "cache").rglob("*") if p.is_file()}
        check(sum(p.stat().st_size for p in cache) < 8 * MIB, "绘图缓存过大")

        record, import_time = invoke(command, "import", path, options)
        check(available - shutil.disk_usage(root).free < 512 * MIB, "读取时磁盘空间占用异常")
        source = record["volume"]
        check(source["size"] == size and source["shape"] == shape, "原始体积或形状记录错误")
        check(
            source["axis"] == options["slice"]["axis"]
            and source["index"] == options["slice"]["index"]
            and source["display_axes"] == axes,
            "记录的切片方向错误",
        )
        check(record["shape"] == list(expected.shape), "切片大小错误")
        check(record["input"] == "input.npy" and record["options"] == {}, "快照不是独立 NPY")
        directory = workspace / "data" / record["id"]
        snapshot = directory / "input.npy"
        manifest = directory / "manifest.json"
        check(
            {p for p in workspace.rglob("*") if p.is_file()} - cache == {snapshot, manifest},
            "工作区存在快照和清单以外的文件",
        )
        check(json.loads(manifest.read_bytes()) == record, "持久化清单与导入回执不一致")
        byte_count = snapshot.stat().st_size
        check(
            record["size"] == byte_count and expected.nbytes < byte_count <= expected.nbytes + 1024,
            "快照字节数错误",
        )
        check(hashlib.sha256(snapshot.read_bytes()).hexdigest() == record["sha256"], "快照哈希错误")
        check(np.array_equal(np.load(snapshot, allow_pickle=False), expected), "切片逐点比对失败")
        if browser:
            compare_clients(binary, python, root, path, options, record)
        return dict(
            format=extension,
            direction="time" if time_slice or dense else "crossline" if crossline else "inline",
            clients=["cli", "mcp", "browser"] if browser else ["cli"],
            synthetic_sparse=not dense,
            logical_bytes=size,
            allocated_bytes=allocated(path),
            snapshot_bytes=byte_count,
            shape=record["shape"],
            sha256=record["sha256"],
            probe_seconds=probe_time,
            import_seconds=import_time,
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--bin", type=Path, default="target/debug/gfp-studio" + (".exe" if os.name == "nt" else "")
    )
    add_python_argument(parser)
    parser.add_argument("--browser", action="store_true", help="同时校验浏览器与 MCP")
    direction = parser.add_mutually_exclusive_group()
    direction.add_argument(
        "--crossline", action="store_true", help="改用跨线取道的 NPY、BIN、DAT 和 SEG-Y 样本"
    )
    direction.add_argument(
        "--time-slice", action="store_true", help="改用时间切片的 NPY 和 SEG-Y 样本"
    )
    direction.add_argument(
        "--dense", action="store_true", help="依次写入四种超过 1 GiB 的密集体并检查时间切片"
    )
    args = parser.parse_args()
    for extension in ("npy", "bin", "dat", "sgy", "nc"):
        if ((args.crossline or args.dense) and extension == "nc") or (
            args.time_slice and extension not in {"npy", "sgy"}
        ):
            continue
        try:
            report = verify(
                args.bin.resolve(),
                args.python,
                extension,
                browser=args.browser,
                crossline=args.crossline,
                time_slice=args.time_slice,
                dense=args.dense,
            )
        except CheckFailed as exc:
            raise SystemExit(f"{extension} 验证失败，{exc}") from None
        except (OSError, subprocess.SubprocessError, ValueError, KeyError, IndexError) as exc:
            raise SystemExit(f"{extension} 验证失败，{type(exc).__name__}") from None
        print(json.dumps(report), flush=True)


if __name__ == "__main__":
    main()
