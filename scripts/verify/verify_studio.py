"""Cross-transport acceptance tests. Run against a built Rust binary and a fresh workspace."""

from __future__ import annotations

import argparse
import asyncio
import io
import json
import os
import re
import struct
import subprocess
import tempfile
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path
from xml.etree import ElementTree

import httpx
import numpy as np
from PIL import Image
from pypdf import PdfReader

from scripts.lib.studio_runtime import add_python_argument

SAMPLING = dict(dx=0.05, dy=0.004, x0=-2.5, y0=0.7, order="yx")
HEADERS = {"x-gfp": "studio"}


@contextmanager
def server(binary, workspace, python):
    args = [str(binary), "--workspace", str(workspace)]
    if python:
        args.extend(["--python", str(python)])
    with subprocess.Popen(
        args + ["serve", "--port", "0"], stdout=subprocess.PIPE, encoding="utf8"
    ) as process:
        try:
            line = process.stdout.readline()
            assert "http://127.0.0.1:" in line, line
            base = line.split()[2]
            with httpx.Client(
                base_url=base + "/api/", timeout=140, trust_env=False, headers=HEADERS
            ) as client:
                yield base, client
        finally:
            process.terminate()
            process.wait(timeout=10)


def ok(response, code=200):
    assert response.status_code == code, (
        response.request.url,
        response.status_code,
        response.text[:800],
    )
    return response


def upload(client, name, a):
    f = io.BytesIO()
    np.save(f, a, allow_pickle=False)
    return ok(client.post("datasets", params={"name": name}, content=f.getvalue())).json()


def check_bundle(client, job):
    content = ok(client.get("exports/" + job["id"] + "/bundle.zip")).content
    with zipfile.ZipFile(io.BytesIO(content)) as z:
        assert z.testzip() is None
        assert set(z.namelist()) == set(job["report"]["files"]) - {"bundle.zip"}
        assert json.loads(z.read("manifest.json")) == job
        for name in (n for n in z.namelist() if n.endswith(".pdf")):
            (page,) = PdfReader(io.BytesIO(z.read(name))).pages
            expected = 7.0 if name == "profile.pdf" else job["config"]["width"]
            assert abs(float(page.mediabox.width) - 72 * expected) < 0.1
            content = page.extract_text()
            assert content.strip() and r"\mathdefault" not in content
        if job["config"]["svg"]:
            assert ElementTree.fromstring(z.read("figure.svg")).tag.endswith("svg")
        if job["report"]["metadata"].get("metrics"):
            assert "relative_l2" in z.read("metrics.csv").decode("utf-8-sig")
        for file in ("preview.png", "figure.png"):
            img = Image.open(io.BytesIO(z.read(file)))
            dpi = job["config"]["dpi"] if file == "figure.png" else 150
            assert abs(img.info["dpi"][0] - dpi) < 0.1
            assert abs(img.width - job["config"]["width"] * dpi) <= 1
            img.load()
            assert np.asarray(img.convert("L")).std() > 5
    assert not job["report"]["warnings"], job["report"]["warnings"]


def trace_bytes(grid, ext, order):
    """Write a small IEEE float shot gather without using the reader under test."""
    nt = grid.shape[0]
    buf = bytearray()
    if ext != "su":
        buf = bytearray(3600)
        struct.pack_into(order + "5H", buf, 3216, 2000, 0, nt, 0, 5)
    for row in grid.T:
        header = bytearray(240)
        struct.pack_into(order + "HH", header, 114, nt, 2000)
        buf.extend(header)
        buf.extend(row.astype(order + "f4").tobytes())
    return bytes(buf)


def binary_checks(client):
    values = (np.arange(64 * 12) - 375).reshape(64, 12)
    reference = upload(client, "校验基准.npy", values)
    sampling = dict(dx=0.02, dy=0.002, x0=-0.11, y0=0.4, order="yx")
    config = dict(
        figure="multi_method_comparison",
        source="data",
        vertical="time",
        sampling=sampling,
        methods=["Reference", "Import"],
    )

    def compare(filename, data, options):
        response = client.post(
            "datasets",
            params={"name": filename},
            content=data,
            headers={"x-gfp-options": json.dumps(options)},
        )
        info = ok(response).json()
        assert info["name"] == filename and info["shape"] == [64, 12]
        req = dict(config, datasets=[reference["id"], info["id"]])
        if "endian" in options:
            assert info["data_layout"] == "nt_nx" and info["sample_interval_s"] == 0.002
            bad = dict(req, sampling=dict(sampling, dy=0.004))
            assert "采样与头段" in ok(client.post("preview", json=bad), 422).json()["error"]
        result = ok(client.post("preview", json=req)).json()["report"]
        assert not result["warnings"]
        meta = result["metadata"]
        assert meta["samples_per_method"] == values.size and meta["metrics"][0]["rmse"] == 0
        np.testing.assert_allclose(meta["grid_centres"], [-0.11, 0.11, 0.4, 0.526])
        np.testing.assert_allclose(result["axes"][1]["ylim"], [0.527, 0.399])
        ok(client.delete("datasets/" + info["id"]), 204)

    for endian, order, ext in [("big", ">", "sgy"), ("little", "<", "segy")]:
        for kind in (ext, "su"):
            compare(f"测线.{kind}", trace_bytes(values, kind, order), {"endian": endian})
    compare(
        "矩阵.bin",
        b"MAGIC" + values.astype(">i2").tobytes(order="F"),
        dict(dtype="int16", shape=list(values.shape), offset=5, order="F", endianness="big"),
    )
    ok(client.delete("datasets/" + reference["id"]), 204)
    print("Binary: SEG-Y, SU (both byte orders) and BIN match the reference on physical axes")


def api_checks(client, root):
    health = ok(client.get("health"))
    assert health.json()["status"] == "ok" and "content-security-policy" in health.headers
    ok(client.post("preview", headers={"origin": "https://external.invalid"}, json={}), 403)
    ok(client.get("status", headers={"host": "external.invalid"}), 403)
    atlas = PdfReader(io.BytesIO(ok(client.get("atlas.pdf")).content))
    index = "\n".join(page.extract_text() for page in atlas.pages)
    for entry in ok(client.get("catalog")).json()["figures"]:
        assert entry["id"] in index
    ok(client.post("preview", json={"figure": "velocity_model", "source": "data"}), 422)
    ok(client.post("datasets", params={"name": "../outside.npy"}, content=b"x"), 422)
    ok(client.post("datasets", params={"name": "bad.bin"}, content=b"x"), 422)
    ok(client.post("datasets", params={"name": "bad.npy"}, content=b"3"), 422)
    ok(client.post("datasets", params={"name": "invalid.csv"}, content=b"1,2\n3,nan\n"), 422)
    assert not list((root / "tmp").iterdir())
    if os.name == "nt":
        cn = ok(
            client.post(
                "preview", json={"figure": "shot_record", "source": "demo", "title": "炮集记录"}
            )
        ).json()
        assert cn["config"]["title"] == "炮集记录" and not cn["report"]["warnings"]
    a = np.sin(np.arange(1500).reshape(50, 30) / 9.0)
    files = [upload(client, "观测数据.npy", a), upload(client, "Predicted.npy", a * 0.95)]
    assert len(ok(client.get("datasets")).json()) == 2
    req = dict(
        figure="multi_method_comparison",
        source="data",
        datasets=[f["id"] for f in files],
        sampling=SAMPLING,
        vertical="time",
        methods=["Reference", "FD"],
        dpi=300,
        svg=True,
    )
    ok(client.post("preview", json=dict(req, palette="turbo")), 422)
    ok(client.post("preview", json=dict(req, methods=["FD", "FD"])), 422)
    result = ok(client.post("exports", json=req)).json()
    check_bundle(client, result)
    axes = result["report"]["axes"]
    assert len(axes) == 2 and axes[0]["clim"] == axes[1]["clim"]
    np.testing.assert_allclose(axes[1]["ylim"], [0.898, 0.698])
    np.testing.assert_allclose(result["report"]["metadata"]["metrics"][0]["relative_l2"], 0.05)
    ok(client.get(f"exports/{result['id']}/input.npy"), 422)
    ok(client.delete("exports/" + result["id"]), 204)
    ok(client.get("exports/" + result["id"]), 404)
    assert not ok(client.get("exports")).json()
    ok(client.post("preview", json=dict(req, clim=[-1, 2])), 422)
    cropped = dict(
        req, region=[-2.4, -1.4, 0.72, 0.82], profile_at=0.751, clim=[-2, 2], residuals="signed"
    )
    ok(client.post("preview", json=dict(cropped, profile_at=0.85)), 422)
    ok(client.post("preview", json=dict(cropped, region=[-2.4, -1.4, 0.8, 1])), 422)
    zoom = ok(client.post("exports", json=cropped)).json()
    check_bundle(client, zoom)
    assert {"residuals.svg", "residuals.pdf", "residuals.png"} <= set(zoom["report"]["files"])
    assert all(ax["clim"] == [-2, 2] for ax in zoom["report"]["axes"])
    meta = zoom["report"]["metadata"]
    residual = meta["residuals"]
    assert residual["metadata"]["reference"] == "Reference"
    assert residual["metadata"]["formula"] == "pred - ref"
    assert len(residual["axes"]) == 1 and 0 < residual["axes"][0]["clim"][1] <= 0.05
    assert meta["samples_per_method"] == 26 * 21
    np.testing.assert_allclose(meta["grid_centres"], cropped["region"])
    np.testing.assert_allclose(meta["profile"]["actual"], 0.752)
    np.testing.assert_allclose(
        meta["metrics"][0]["rmse"], np.mean((0.05 * a[5:31, 2:23]) ** 2) ** 0.5
    )
    ref = a[13, 2:23]
    csv = ok(client.get("exports/" + zoom["id"] + "/profile.csv")).content
    data = np.loadtxt(io.BytesIO(csv), skiprows=1, delimiter=",")
    np.testing.assert_allclose(
        data, np.column_stack([np.linspace(-2.4, -1.4, 21), ref, ref * 0.95, ref * -0.05])
    )
    assert {"profile.svg", "profile.pdf", "profile.png"} <= set(zoom["report"]["files"])
    ok(client.delete("exports/" + zoom["id"]), 204)
    (root / "data" / files[0]["id"] / "input.npy").write_bytes(
        (root / "data" / files[1]["id"] / "input.npy").read_bytes()
    )
    assert "改变" in ok(client.post("exports", json=req), 422).json()["error"]
    for item in files:
        ok(client.delete("datasets/" + item["id"]), 204)
    ok(client.post("exports", json=req), 404)
    assert not list((root / "tmp").iterdir())
    with ThreadPoolExecutor(max_workers=3) as pool:
        out = list(
            pool.map(
                lambda figure: ok(
                    client.post("preview", json={"figure": figure, "source": "demo"})
                ).json()["config"]["figure"],
                ["mt_response", "azimuth_rose", "shot_record"],
            )
        )
        assert out == ["mt_response", "azimuth_rose", "shot_record"]
    print("HTTP: input validation, provenance, aligned metrics, bundle and concurrency passed")


async def documented_previews(session, client):
    """Exercise the literal requests readers copy from the public MCP guide."""
    guide = Path(__file__).resolve().parents[2] / "docs" / "mcp.md"
    blocks = re.findall(r"^```json\n(.*?)^```", guide.read_text("utf-8"), re.M | re.S)
    examples = [json.loads(block) for block in blocks]
    (demo,) = [item for item in examples if item.get("source") == "demo"]
    (grid,) = [item for item in examples if item.get("source") == "data"]
    assert grid["datasets"] == ["<reference_id>", "<prediction_id>"]
    # Same time axis as the guide. Each predicted sample exceeds the reference by 1 Pa.
    reference = np.arange(1001 * 12, dtype=float).reshape(1001, 12) % 200 + 1
    grid["datasets"] = [
        upload(client, "reference.npy", reference)["id"],
        upload(client, "prediction.npy", reference + 1)["id"],
    ]
    for request in (demo, grid):
        reply = await session.call_tool("preview_figure", request)
        assert not reply.isError, str(reply)[:300]
        assert sum(part.type == "image" for part in reply.content) == 3
        if request is grid:
            (row,) = reply.structuredContent["report"]["metadata"]["metrics"]
            assert row["rmse"] == row["bias"] == 1 and row["unit"] == "Pa"
    for record in grid["datasets"]:
        ok(client.delete("datasets/" + record), 204)
    print("Documentation: both MCP requests verified, including 1 Pa signed bias")


async def mcp_checks(status, client):
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    params = StdioServerParameters(**status["mcp"]["mcpServers"]["gfp-studio"])
    async with stdio_client(params) as pipes, ClientSession(*pipes) as session:
        hello = await session.initialize()
        identity = hello.serverInfo
        assert identity.name == "gfp-studio" and identity.title == "层迹 Foldline", identity
        assert identity.version == status["engine"]["gfp"], identity
        assert hello.capabilities.tools is not None
        print(f"MCP server: {identity.name} {identity.version} ({identity.title})")
        names = {tool.name for tool in (await session.list_tools()).tools}
        expected = {
            "list_figures",
            "describe_figure",
            "list_datasets",
            "probe_dataset",
            "inspect_dataset",
            "import_dataset",
            "preview_figure",
            "render_figure",
            "get_export",
        }
        assert names >= expected

        async def call(name, /, **args):
            reply = await session.call_tool(name, args)
            assert not reply.isError, (name, str(reply)[:500])
            return reply.structuredContent

        assert (await call("list_figures"))["total"] == status["engine"]["figures"]
        assert (await call("list_figures", query="电磁"))["total"] >= 1
        multi = await session.call_tool(
            "preview_figure",
            {
                "figure": "multi_method_comparison",
                "source": "demo",
                "profile_at": 1.8,
                "residuals": "relative",
            },
        )
        assert not multi.isError, str(multi)[:300]
        assert sum(b.type == "image" for b in multi.content) == 3
        rows = multi.structuredContent["report"]["metadata"]["residuals"]["axes"]
        assert len(rows) == 3 and len({tuple(row["clim"]) for row in rows}) == 1
        desc = await call("describe_figure", figure="amplitude_spectrum")
        assert desc["demo"]["source"] == "demo"
        inbox = Path((await call("list_datasets"))["inbox"])
        cube = np.arange(7 * 8 * 9, dtype=">f4").reshape(7, 8, 9)
        volume = inbox / "合成体.npy"
        np.save(volume, cube, allow_pickle=False)
        denied = await session.call_tool("probe_dataset", {"name": "../合成体.npy"})
        assert denied.isError
        header = await call("probe_dataset", name=volume.name)
        assert header["choices"][0]["shape"] == [7, 8, 9] and "path" not in header
        plane = await call(
            "import_dataset", name=volume.name,
            options={"slice": {"axis": 1, "index": 7, "transpose": True}},
        )
        assert plane["shape"] == [9, 7] and plane["volume"]["display_axes"] == [2, 0]
        volume.unlink()
        replay = await call(
            "preview_figure", source="data", figure="seismic_section",
            datasets=[plane["id"]], sampling=SAMPLING,
        )
        source = replay["report"]["sources"][0]
        assert source["volume"] == plane["volume"] and source["sha256"] == plane["sha256"]
        assert "path" not in source and "path" not in source["volume"]
        t = np.arange(1000) * 0.002
        np.savetxt(
            inbox / "trace.csv",
            np.column_stack([t, np.sin(2 * np.pi * 46 * t)]),
            delimiter=",",
            header="Time (s),Amplitude",
            comments="",
        )
        err = await session.call_tool("import_dataset", {"name": "../trace.csv"})
        assert err.isError
        data = await call("import_dataset", name="trace.csv", options={"header": True})
        assert data == await call("inspect_dataset", id=data["id"])
        args = dict(figure="amplitude_spectrum", source="data", datasets=[data["id"]], svg=True)
        result = await session.call_tool("preview_figure", args)
        assert not result.isError and result.content[-1].type == "image"
        job = await call("render_figure", **args)
        assert np.isclose(job["report"]["metadata"]["peak_hz"], 46)
        assert Path(job.pop("directory")).is_dir()
        assert await call("get_export", id=job["id"]) == job
        assert ok(client.get("exports/" + job["id"])).json() == job
        check_bundle(client, job)
        await documented_previews(session, client)
        print(f"MCP: {len(names)} tools, preview image and 46 Hz spectral peak verified")


def all_figures(client):
    catalog = ok(client.get("catalog")).json()
    assert catalog["total"] == sum(n for _, n in catalog["groups"])
    errors = []
    for s in catalog["figures"]:
        start = time.monotonic()
        try:
            response = ok(client.post("exports", json={**s["demo"], "svg": True}))
            job = response.json()
            check_bundle(client, job)
            print(
                s["id"], job["config"]["dpi"], f"dpi in {time.monotonic() - start:.2f}s", flush=True
            )
            ok(client.delete("exports/" + job["id"]), 204)
        except Exception as exc:
            errors.append((s["id"], repr(exc)))
            print("FAILED", errors[-1], flush=True)
    assert not errors, errors
    print("Verified", catalog["total"], "complete multi-format exports")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--bin", default="target/debug/gfp-studio" + (".exe" if os.name == "nt" else "")
    )
    add_python_argument(parser)
    parser.add_argument(
        "--all", action="store_true", help="export every template at publication DPI"
    )
    parser.add_argument("--browser", action="store_true")
    parser.add_argument("--captures", type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="GFP 测线 ") as folder:
        root = Path(folder)
        with server(Path(args.bin).resolve(), root, args.python) as (url, client):
            status = ok(client.get("status")).json()
            print(url, status["engine"], flush=True)
            api_checks(client, root)
            binary_checks(client)
            asyncio.run(mcp_checks(status, client))
            if args.browser:
                from scripts.verify.verify_browser import browser_checks

                browser_checks(url, root, args.captures)
            if args.all:
                all_figures(client)


if __name__ == "__main__":
    main()
