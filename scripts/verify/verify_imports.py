"""Cross-check matrix, table and local volume import with real synthetic input files."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import tempfile
import time
from pathlib import Path

import h5py
import numpy as np
from openpyxl import Workbook
from scipy.io import netcdf_file, savemat

from scripts.lib.studio_runtime import add_python_argument
from scripts.verify.verify_studio import check_bundle, ok, server, trace_bytes


def small_files(root):
    matrix = np.arange(24, dtype=np.float32).reshape(8, 3)
    np.savez_compressed(root / "产物.npz", background=-matrix, **{"振幅": matrix})
    savemat(root / "model.mat", {"model": matrix, "reference": -matrix}, do_compression=True)
    cube = np.arange(6 * 8 * 24, dtype=np.float32).reshape(6, 8, 24)
    np.save(root / "cube.npy", cube)
    for ext in ("h5", "hdf5", "nc4"):
        with h5py.File(root / ("cube." + ext), "w") as f:
            f.create_dataset("data/matrix", data=matrix)
            f.create_dataset("data/volume", data=cube, chunks=(1, 8, 24))
    with netcdf_file(root / "model.nc", "w") as f:
        f.createDimension("y", 8)
        f.createDimension("x", 3)
        f.createVariable("model", "f", ("y", "x"))[:] = matrix
    (root / "cube.sgy").write_bytes(trace_bytes(cube.reshape(-1, 24).T, "sgy", ">"))
    (root / "cube.dat").write_bytes(b"TEST" + cube.astype(">f4").tobytes(order="F"))
    for ext, delimiter in (("tsv", "\t"), ("xyz", " "), ("txt", ";"), ("dat", ",")):
        np.savetxt(
            root / ("table." + ext),
            matrix,
            delimiter=delimiter,
            header=delimiter.join("XYZ"),
            comments="",
        )
    book = Workbook()
    book.active.title = "其他"
    book.active.append([100, 200])
    sheet = book.create_sheet("检波器")
    sheet.append(list("XYZ"))
    for row in matrix.tolist():
        sheet.append(row)
    book.save(root / "记录.xlsx")
    book.close()
    return matrix, cube


def streamed(path):
    with path.open("rb") as stream:
        while chunk := stream.read(256 * 1024):
            yield chunk


def verify_http(client, root, matrix, cube):
    inbox = root / "inbox"

    def stage(name):
        result = ok(
            client.post("datasets/probe", params={"name": name}, content=streamed(inbox / name))
        ).json()
        assert "path" not in result and "token" in result
        return "datasets/probe/" + result["token"], result["choices"]

    for name, key in [
        ("产物.npz", "振幅"),
        ("model.mat", "model"),
        ("cube.h5", "data/matrix"),
        ("cube.hdf5", "data/matrix"),
        ("cube.nc4", "data/matrix"),
        ("model.nc", "model"),
        ("记录.xlsx", "检波器"),
    ]:
        endpoint, choices = stage(name)
        assert any(row["key"] == key for row in choices)
        option = "sheet" if name.endswith("xlsx") else "key"
        ok(client.post(endpoint, json={option: "不存在"}), 422)
        opts = {option: key}
        if option == "sheet":
            opts["header"] = True
        result = ok(client.post(endpoint, json=opts)).json()
        assert result[option] == key and result["shape"] == list(matrix.shape)
        assert result["maximum"] == matrix.max()
        ok(client.post(endpoint, json=opts), 404)
        ok(client.delete("datasets/" + result["id"]), 204)
    endpoint, _ = stage("cube.h5")
    result = ok(
        client.post(
            endpoint, json=dict(key="data/volume", slice=dict(axis=1, index=7, transpose=True))
        )
    ).json()
    np.testing.assert_array_equal(
        np.load(root / "data" / result["id"] / "input.npy"), cube[:, 7, :].T
    )
    assert result["key"] == "data/volume"
    endpoint, _ = stage("cube.npy")
    ok(client.delete(endpoint), 204)
    ok(client.post(endpoint, json={}), 404)

    for ext in ("tsv", "txt", "xyz", "dat"):
        name = f"table.{ext}"
        result = ok(
            client.post(
                "datasets",
                params={"name": name},
                headers={"X-GFP-Options": json.dumps({"header": True})},
                content=streamed(inbox / name),
            )
        ).json()
        assert result["shape"] == list(matrix.shape) and result["headers"] == list("XYZ")
    assert "cube.sgy" in ok(client.get("volumes")).json()["inbox"]
    for body in ({"name": "../cube.sgy"}, {"path": str(inbox / "cube.sgy")}, {}):
        ok(client.post("volumes", json=body), 422)
    probe = ok(client.post("volumes", json={"name": "cube.sgy"})).json()
    assert probe["sample_count"] == 24 and probe["trace_count"] == 48
    assert "path" not in probe and str(root) not in json.dumps(probe)
    endpoint = "volumes/" + probe["token"]
    opts = dict(shape=list(cube.shape), slice=dict(axis=2, index=21), endian="big")
    ok(client.post(endpoint, json={}), 422)
    ok(client.post(endpoint, json=dict(opts, shape=[2, 2, 24])), 422)
    before = ok(client.get("datasets")).json()
    thumb = ok(client.post(endpoint + "/preview", json=opts)).json()
    assert thumb["shape"] == [6, 8] and thumb["origin"] == "lower"
    assert thumb["clim"][0] == -thumb["clim"][1]
    assert "snapshot" not in thumb and "path" not in thumb
    staged, = (root / "tmp").glob("*/input.npy")
    staged_info = staged.stat()
    assert ok(client.get("datasets")).json() == before
    entry = ok(client.post(endpoint, json=opts)).json()
    ok(client.post(endpoint, json=opts), 404)
    assert entry["volume"]["sample_interval_s"] == 0.002
    assert "sample_interval_s" not in entry
    path = root / "data" / entry["id"] / "input.npy"
    np.testing.assert_array_equal(np.load(path), cube[:, :, 21])
    assert not staged.exists() and os.path.samestat(staged_info, path.stat())
    config = dict(
        source="data",
        datasets=[entry["id"]],
        dpi=300,
        svg=True,
        sampling=dict(x0=0.1, y0=-0.4, dx=0.025, dy=0.025, order="yx"),
    )
    ok(client.post("preview", json=dict(config, figure="seismic_section")), 422)
    result = ok(client.post("exports", json=dict(config, figure="seismic_time_slice"))).json()
    check_bundle(client, result)
    assert result["report"]["sources"][0]["volume"] == entry["volume"]
    with path.open("ab") as stream:
        stream.write(b"!")
    ok(client.post("preview", json=result["config"]), 422)

    def preview():
        ticket = ok(client.post("volumes", json={"name": "cube.npy"})).json()
        url = "volumes/" + ticket["token"]
        ok(client.post(url + "/preview", json={"slice": {"axis": 1, "index": 0}}))
        return url

    # Alter only a finite sample, leaving the length and shape unchanged.
    endpoint = preview()
    staged, = (root / "tmp").glob("*/input.npy")
    with staged.open("r+b") as stream:
        stream.seek(-4, 2)
        stream.write(b"\x01\x00\x00\x00")
    error = ok(client.post(endpoint, json=dict(slice=dict(axis=1, index=0))), 422)
    assert "暂存的切片已改变" in error.text and not staged.exists()
    ok(client.delete(endpoint), 204)

    endpoint = preview()
    result = ok(client.post(endpoint, json=dict(slice=dict(axis=1, index=1)))).json()
    np.testing.assert_array_equal(np.load(root / "data" / result["id"] / "input.npy"), cube[:, 1])
    assert result["volume"]["index"] == 1
    ok(client.delete("datasets/" + result["id"]), 204)
    endpoints = [preview() for _ in range(3)]
    assert len(list((root / "tmp").glob("*/input.npy"))) == 2
    for url in endpoints:
        ok(client.delete(url), 204)
    assert not list((root / "tmp").iterdir())

    endpoint = preview()
    (inbox / "cube.npy").write_bytes(b"changed")
    ok(client.post(endpoint, json=dict(slice=dict(axis=1, index=0))), 422)
    ok(client.delete(endpoint), 204)
    ok(client.post(endpoint, json=dict(slice=dict(axis=1, index=0))), 404)
    np.save(inbox / "cube.npy", cube)
    assert not list((root / "tmp").iterdir())
    print("Variable/sheet selection, preview reuse, edits, cancellation and slice export passed")


def dense_grid(client, root):
    """A genuine >32 MiB dense array, excluding any padding or sparse allocation."""
    path = root / "dense.npy"
    samples = np.linspace(0, 70, 3072, dtype=np.float32)
    np.save(path, np.sin(samples[:, None] + np.cos(samples)[None, :]))
    assert path.stat().st_size > 32 * 1024**2
    with path.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    start = time.perf_counter()
    entry = ok(client.post("datasets", params={"name": path.name}, content=streamed(path))).json()
    elapsed = time.perf_counter() - start
    assert entry["sha256"] == digest and entry["shape"] == [3072, 3072]
    cfg = dict(
        source="data",
        figure="seismic_section",
        datasets=[entry["id"]],
        sampling=dict(dx=0.02, dy=0.002, x0=0, y0=0, order="yx"),
    )
    report = ok(client.post("preview", json=cfg)).json()["report"]
    assert not report["warnings"] and report["sources"][0]["shape"] == entry["shape"]
    ok(client.delete("datasets/" + entry["id"]), 204)
    print(
        f"Dense {path.stat().st_size:,} bytes, 9,437,184 values, SHA-256 and preview passed. "
        f"Warm local import {elapsed:.2f} s."
    )


def check_limits(client, root):
    """Exercise both limits without a second 1 GiB copy in the test runner."""
    limit = 1 << 30
    if shutil.disk_usage(root).free < 2 * limit:
        raise RuntimeError("The optional upload boundary test needs 2 GiB of free space")
    row = np.linspace(-1, 1, 8000, dtype="<f8").tobytes()
    offset = limit - 8000 * len(row)
    options = dict(
        shape=[8000, 8000], dtype="float64", order="C", endianness="little", offset=offset
    )
    digest = hashlib.sha256()

    def payload():
        padding = bytes(1 << 20)
        count, tail = divmod(offset, len(padding))
        for _ in range(count):
            yield padding
        if tail:
            yield padding[:tail]
        block = row * 16
        for _ in range(500):
            yield block

    def stream(extra=False):
        for chunk in payload():
            if not extra:
                digest.update(chunk)
            yield chunk
        if extra:
            yield b"!"

    def upload(body, opts):
        return client.post(
            "datasets",
            params={"name": "boundary.bin"},
            headers={"X-GFP-Options": json.dumps(opts), "Content-Type": "application/octet-stream"},
            content=body,
            timeout=250,
        )

    before = ok(client.get("datasets")).json()
    start = time.perf_counter()
    entry = ok(upload(stream(), options)).json()
    elapsed = time.perf_counter() - start
    assert entry["sha256"] == digest.hexdigest() and entry["size"] == limit
    assert (root / "data" / entry["id"] / "input.bin").stat().st_size == limit
    assert entry["shape"] == options["shape"]
    assert (entry["minimum"], entry["maximum"]) == (-1.0, 1.0)
    print(f"1 GiB streamed in {elapsed:.2f} s with {offset:,} bytes of prefix, matched SHA-256.")
    cfg = dict(
        source="data",
        figure="seismic_section",
        datasets=[entry["id"]],
        sampling=dict(dx=0.02, dy=0.002, x0=0, y0=0, order="yx"),
    )
    report = ok(client.post("preview", json=cfg, timeout=250)).json()["report"]
    assert not report["warnings"] and report["sources"][0]["shape"] == entry["shape"]
    ok(client.delete("datasets/" + entry["id"]), 204)
    print("64,000,000 float64 values rendered and original deleted.")
    # A generator forces chunked transfer. Rejection must depend on actual bytes received.
    ok(upload(stream(extra=True), options), 413)
    error = ok(upload(b"!", dict(options, shape=[64_000_001], offset=0)), 422)
    assert "6400" in error.text
    assert ok(client.get("datasets")).json() == before
    assert not list((root / "tmp").iterdir())
    print("1 GiB + 1 byte and 64,000,001 values rejected. No partial datasets remain.")


def browser_imports(url, root, cube, client):
    from playwright.sync_api import expect, sync_playwright

    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM_BIN"))
        p = browser.new_page(viewport={"width": 1280, "height": 820})
        p.set_default_timeout(15000)
        errors = []
        p.on("pageerror", lambda err: errors.append(str(err)))
        p.goto(url + "#data")

        def choose(name):
            p.locator("#upload").click()
            p.locator("#pick").set_input_files(root / "inbox" / name)
            expect(p.locator("#send")).to_be_enabled()

        def submit(label):
            with p.expect_response(
                lambda r: r.request.method == "POST" and "/api/datasets" in r.url
            ) as result:
                p.locator("#send").click()
            assert result.value.ok, result.value.text()[:500]
            expect(p.locator("#modal")).to_be_hidden()
            expect(p.locator(".recordlist h2").first).to_contain_text(label)
            dataset = p.locator(".recordlist [data-info]").first.get_attribute("data-info")
            return ok(client.get(f"datasets/{dataset}")).json()

        choose("产物.npz")
        p.locator("[name=key]").select_option("振幅")
        assert submit("振幅")["key"] == "振幅"
        choose("记录.xlsx")
        p.locator("[name=sheet]").select_option("检波器")
        p.locator("[name=header]").check()
        assert submit("检波器")["headers"] == list("XYZ")
        choose("table.txt")
        p.locator("[name=delimiter]").select_option("semicolon")
        expect(p.locator("[name=header]")).to_be_checked()
        assert submit("table.txt")["shape"] == [8, 3]
        choose("cube.dat")
        p.locator("[name=datMode]").select_option("binary")
        p.locator("[name=shape]").fill("6 × 8 × 24")
        p.locator("[name=dtype]").select_option("float32")
        p.locator("[name=order]").select_option("F")
        p.locator("[name=endianness]").select_option("big")
        p.locator("[name=offset]").fill("4")
        p.locator("[name=axis]").select_option("1")
        p.locator("[name=index]").fill("7")
        p.locator("[name=transpose]").check()
        entry = submit("索引 7")
        np.testing.assert_array_equal(
            np.load(root / "data" / entry["id"] / "input.npy"), cube[:, 7, :].T
        )

        choose("cube.sgy")
        p.locator("[name=seismicMode]").select_option("plane")
        p.locator("[name=shape]").fill("6,8,24")
        p.locator("[name=index]").fill("5")
        entry = submit("索引 5")
        assert entry["sample_interval_s"] == 0.002
        np.testing.assert_array_equal(np.load(root / "data" / entry["id"] / "input.npy"), cube[5].T)
        choose("cube.h5")
        p.locator("[name=key]").select_option("data/volume")
        expect(p.locator("[name=axis]")).to_be_visible()
        p.locator("[name=key]").select_option("data/matrix")
        expect(p.locator("[name=axis]")).to_have_count(0)
        with p.expect_response(
            lambda r: r.request.method == "DELETE" and "datasets/probe/" in r.url
        ) as cancel:
            p.keyboard.press("Escape")
        assert cancel.value.status == 204
        assert not list((root / "tmp").iterdir())
        assert not errors, errors
        browser.close()
    print("Browser table, array and cube selectors, snapshot orientation and cancellation passed")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--bin", type=Path, default="target/debug/gfp-studio" + (".exe" if os.name == "nt" else "")
    )
    add_python_argument(parser)
    parser.add_argument("--browser", action="store_true")
    parser.add_argument("--limits", action="store_true", help="Also stream two 1 GiB requests")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="foldline-import-") as directory:
        root = Path(directory)
        with server(args.bin.resolve(), root, args.python) as (url, client):
            matrix, cube = small_files(root / "inbox")
            verify_http(client, root, matrix, cube)
            dense_grid(client, root)
            if args.limits:
                check_limits(client, root)
            if args.browser:
                browser_imports(url, root, cube, client)


if __name__ == "__main__":
    main()
