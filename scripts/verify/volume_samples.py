"""用同一合成地震体练习四种文件布局，并在真实服务上复核剖面和时间切片。"""

from __future__ import annotations

import argparse
import base64
import io
import json
import os
import shutil
import struct
import tempfile
from pathlib import Path

import numpy as np

from scripts.lib.studio_runtime import add_python_argument
from scripts.release.sample_archive import ROOT, write_archive
from scripts.verify.verify_studio import ok, server, trace_bytes


def write_data(folder, cube):
    lines, samples, traces = cube.shape
    np.save(folder / "foldline.npy", cube, allow_pickle=False)
    cube.tofile(folder / "foldline.bin")
    with (folder / "foldline.dat").open("xb") as file:
        file.write(b"FOLDLINE SYNTHETIC / BIG ENDIAN FLOAT32 / FORTRAN".ljust(64))
        file.write(np.moveaxis(cube, 0, -1).astype(">f4").tobytes(order="F"))
    # Emit real trace headers, line-major. The reference grid is time × trace.
    grid = cube.transpose(0, 2, 1).reshape(-1, samples).T
    data = bytearray(trace_bytes(grid, "sgy", ">"))
    data[:3200] = b"".join(
        s.ljust(80)
        for s in [
            b"C01 FOLDLINE SYNTHETIC EXERCISE - NOT OBSERVATIONS",
            b"C02 11 LINES X 301 TRACES X 801 SAMPLES, IEEE FLOAT32, BIG ENDIAN",
            b"C03 TRACE SPACING 20 M, LINE SPACING 150 M, DT 2 MS, FIRST SAMPLE 0 S",
            *(f"C{i:02}".encode() for i in range(4, 40)),
            b"C40 END TEXTUAL HEADER",
        ]
    )
    struct.pack_into(">5H", data, 3216, 2000, 2000, samples, samples, 5)
    struct.pack_into(">3H", data, 3500, 0x0100, 1, 0)
    for i in range(lines * traces):
        pos = 3600 + i * (240 + 4 * samples)
        line, trace = divmod(i, traces)
        struct.pack_into(">4i", data, pos, trace + 1, i + 1, line + 1, trace + 1)
        struct.pack_into(">ii", data, pos + 188, line + 1, trace + 1)
    (folder / "foldline.sgy").write_bytes(data)
    return {
        "foldline.npy": {"slice": {"axis": 0, "index": 5}},
        "foldline.bin": dict(
            shape=[lines, samples, traces],
            dtype="float32",
            order="C",
            endianness="little",
            offset=0,
            slice=dict(axis=0, index=5),
        ),
        "foldline.dat": dict(
            shape=[samples, traces, lines],
            dtype="float32",
            order="F",
            endianness="big",
            offset=64,
            slice=dict(axis=2, index=5),
        ),
        "foldline.sgy": dict(
            shape=[lines, traces, samples],
            endian="big",
            slice=dict(axis=0, index=5),
        ),
    }


def example_cube(client):
    matrix = np.load(io.BytesIO(ok(client.get("examples/seismic_section/0")).content))
    if matrix.shape != (801, 301):
        raise ValueError("示例剖面已变，需复核使用说明、维度和采样间隔")
    return np.stack([np.roll(matrix, i - 5, axis=0) for i in range(11)]).astype("<f4")


def build(client, workspace, output):
    folder = workspace / "inbox"
    cube = example_cube(client)
    options = write_data(folder, cube)
    sampling = dict(dx=0.02, dy=0.002, x0=0.0, y0=0.0, order="yx")

    def extract(name, params, expected):
        token = ok(client.post("volumes", json={"name": name})).json()["token"]
        record = ok(client.post("volumes/" + token, json=params)).json()
        path = workspace / "data" / record["id"] / "input.npy"
        np.testing.assert_array_equal(np.load(path, allow_pickle=False), expected)
        return record["id"]

    def preview(config, filename):
        result = ok(client.post("preview", json=dict(source="data", **config))).json()
        if result["report"]["warnings"]:
            raise ValueError(result["report"]["warnings"])
        (folder / filename).write_bytes(base64.b64decode(result["image"]))
        return result["report"]["metadata"]

    ids = [extract(name, opts, cube[5]) for name, opts in options.items()]
    comparison = dict(
        figure="multi_method_comparison",
        sampling=sampling,
        datasets=ids,
        methods=["NPY", "BIN", "DAT", "SEG-Y"],
        vertical="time",
        title="Synthetic data / Same line, four encodings",
    )
    result = preview(comparison, "01-section.png")
    if len(result["metrics"]) != 3 or any(m["rmse"] != 0 for m in result["metrics"]):
        raise ValueError("四种格式的测线未逐样本对齐")
    horizontal = dict(options["foldline.sgy"], slice=dict(axis=2, index=600))
    time_id = extract("foldline.sgy", horizontal, cube[:, 600, :])
    time_sampling = dict(sampling, dy=0.15)
    preview(
        dict(
            figure="seismic_time_slice",
            sampling=time_sampling,
            datasets=[time_id],
            title="Synthetic time slice at 1.20 s",
        ),
        "02-time-slice.png",
    )
    guide = dict(
        synthetic=True,
        section=options,
        section_sampling=sampling,
        time_slice={"foldline.sgy": horizontal},
        time_slice_sampling=time_sampling,
    )
    (folder / "options.json").write_text(json.dumps(guide, indent=2) + "\n", "utf-8")
    shutil.copyfile(ROOT / "docs/volume-samples.txt", folder / "使用说明.txt")
    shutil.copyfile(ROOT / "LICENSE", folder / "LICENSE")
    target = workspace / "Foldline-volumes"
    folder.rename(target)
    write_archive(target, output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--bin", type=Path, default="target/debug/gfp-studio" + (".exe" if os.name == "nt" else "")
    )
    parser.add_argument("--out", type=Path, required=True)
    add_python_argument(parser)
    args = parser.parse_args()
    if args.out.exists():
        parser.error("请另选一个未使用的 ZIP 路径")
    with tempfile.TemporaryDirectory(prefix="Foldline 合成地震体 ") as temp:
        root = Path(temp)
        with server(args.bin.resolve(), root, args.python) as (_, client):
            build(client, root, args.out)


if __name__ == "__main__":
    main()
