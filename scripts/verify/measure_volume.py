"""Measure one fresh Python reader per synthetic volume, excluding Rust, UI and figure rendering."""

from __future__ import annotations

import argparse
import gc
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

MIB = 1024**2
ROOT = Path(__file__).resolve().parents[2]


def peak_bytes():
    if os.name != "nt":
        import resource

        peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        return peak if sys.platform == "darwin" else peak * 1024

    import ctypes as c
    from ctypes import wintypes as w

    # PROCESS_MEMORY_COUNTERS: two DWORDs and eight SIZE_T fields, also on x64.
    class Counters(c.Structure):
        _fields_ = [
            ("cb", w.DWORD),
            ("faults", w.DWORD),
            ("peak", c.c_size_t),
            ("remaining", c.c_size_t * 7),
        ]

    current = c.WinDLL("kernel32").GetCurrentProcess
    current.restype = w.HANDLE
    read = c.WinDLL("psapi", use_last_error=True).GetProcessMemoryInfo
    read.argtypes = (w.HANDLE, c.POINTER(Counters), w.DWORD)
    read.restype = w.BOOL
    info = Counters()
    info.cb = c.sizeof(info)
    if not read(current(), c.byref(info), info.cb):
        raise c.WinError(c.get_last_error())
    return info.peak


def reader(path, options):
    # Isolate the measured process from the fixture generator and its imports.
    from geophysics_forward_plotting.studio.worker import process

    out = path.parent / "snapshot"
    out.mkdir()
    process(dict(op="probe", path=str(path)))
    gc.collect()
    result = process(
        dict(op="slice", path=str(path), folder=str(out), options=options, preview=True)
    )
    digest = result["snapshot"]["sha256"]
    del result
    gc.collect()
    result = process(dict(op="inspect", path=str(out / "input.npy"), options={}))
    if result["sha256"] != digest:
        raise ValueError("复核切片时 SHA-256 不一致")
    return dict(peak_mib=round(peak_bytes() / MIB, 2), snapshot_bytes=result["size"])


def compressed_fixture(path):
    import h5py
    import numpy as np

    shape = (32768, 256, 1024)
    plane = np.arange(256 * 1024, dtype="<f4").reshape(256, 1024) - 1024
    matlab = path.suffix == ".mat"
    with h5py.File(path, "w", userblock_size=512 if matlab else None) as f:
        ds = f.create_dataset(
            "data",
            shape[::-1] if matlab else shape,
            dtype="<f4",
            chunks=(512, 128, 1) if matlab else (1, 128, 512),
            compression="gzip",
        )
        if matlab:
            ds.attrs["MATLAB_class"] = np.bytes_("single")
            ds[:, :, -1] = plane.T
        else:
            ds[-1, :, :] = plane
    return dict(key="data", slice=dict(axis=0, index=32767)), shape, [1, 2], plane


def measure(runtime, ext, *, dense=None, pilot=False):
    import numpy as np

    from scripts.verify.verify_volumes import check, dense_fixture, fixture, time_fixture

    with tempfile.TemporaryDirectory(prefix="foldline-memory-") as tmp:
        path = Path(tmp) / ("volume." + ext)
        free = shutil.disk_usage(tmp).free
        check(free >= 1536 * MIB, "临时盘可用空间不足")
        if dense is not None:
            opts, shape, _, expected = dense_fixture(path, lines=dense)
        elif ext in ("h5", "mat"):
            opts, shape, _, expected = compressed_fixture(path)
        elif ext in ("npy", "sgy"):
            opts, shape, _, expected = time_fixture(path, pilot=pilot)
        else:
            opts, shape, _, expected = fixture(path, crossline=ext in ("bin", "dat"))
        before = shutil.disk_usage(tmp).free
        env = dict(os.environ, MPLCONFIGDIR=str(Path(tmp) / "cache"), OPENBLAS_NUM_THREADS="1")
        result = subprocess.run(
            [
                runtime,
                "-I",
                "-B",
                "-X",
                "utf8",
                "-c",
                "import sys; sys.path.insert(0, sys.argv.pop(1)); "
                "from scripts.verify.measure_volume import main; main()",
                str(ROOT),
                "--reader",
                path,
            ],
            input=json.dumps(opts).encode(),
            timeout=320,
            env=env,
            capture_output=True,
        )
        check(result.returncode == 0, f"{ext} 读取失败，请检查解释器、依赖和工作台版本")
        report = json.loads(result.stdout)
        check(before - shutil.disk_usage(tmp).free < 256 * MIB, "读取时磁盘空间消耗异常")
        actual = np.load(Path(tmp) / "snapshot" / "input.npy", allow_pickle=False)
        np.testing.assert_array_equal(actual, expected)
        return dict(
            format=ext,
            dense=dense is not None,
            array_bytes=math.prod(shape) * 4,
            input_bytes=path.stat().st_size,
            **report,
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runtime", type=Path, default=sys.executable)
    parser.add_argument(
        "--dense", type=int, nargs="?", const=272, metavar="LINES",
        help="每条测线 4 MiB，可选 2 至 272 条，默认 272 条",
    )
    parser.add_argument("--reader", type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.reader:
        print(json.dumps(reader(args.reader, json.load(sys.stdin))))
        return
    from scripts.verify.verify_volumes import CheckFailed

    if args.dense is not None and not 2 <= args.dense <= 272:
        parser.error("测线数范围为 2 至 272")
    extensions = ["npy", "sgy", "bin", "dat"]
    if not args.dense:
        extensions.extend(["nc", "h5", "mat"])
    try:
        for ext in extensions:
            if not args.dense and ext in ("npy", "sgy"):
                measure(args.runtime, ext, pilot=True)
            print(json.dumps(measure(args.runtime, ext, dense=args.dense)), flush=True)
    except CheckFailed as exc:
        raise SystemExit(f"{ext} 内存测量中止，{exc}") from None


if __name__ == "__main__":
    main()
