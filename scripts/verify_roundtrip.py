"""Download each synthetic example, then plot it through the user's file-import path."""

from __future__ import annotations

import argparse
import base64
import hashlib
import io
import json
import os
import sys
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image
from verify_studio import ok, server


def pixels(preview):
    with Image.open(io.BytesIO(base64.b64decode(preview["image"]))) as pic:
        return np.asarray(pic.convert("RGB"), dtype=float)


def check(client, item, destination=None):
    original = ok(client.post("preview", json=item["demo"])).json()
    report = original["report"]
    ids = []
    if destination:
        root = destination / item["id"]
        root.mkdir()
        (root / "preview.png").write_bytes(base64.b64decode(original["image"]))
        (root / "demo.json").write_text(
            json.dumps(item["demo"], indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
    for index, source in enumerate(report["sources"]):
        assert source["synthetic"]
        response = ok(client.get(f"examples/{item['id']}/{index}"))
        name = response.headers["content-disposition"].split('filename="')[1].rstrip('"')
        options = {"header": True} if name.endswith(".csv") else {}
        record = ok(
            client.post(
                "datasets",
                params={"name": name},
                headers={"x-gfp-options": json.dumps(options)},
                content=response.content,
            )
        ).json()
        assert record["sha256"] == hashlib.sha256(response.content).hexdigest()
        assert record["shape"] == source["shape"] or record["shape"] == source["shape"] + [1]
        for field in ("minimum", "maximum"):
            np.testing.assert_allclose(record[field], source[field], rtol=1e-13)
        if options:
            assert record["headers"] == item["columns"]
        if destination:
            assert name == f"{item['id']}_{index + 1}." + ("csv" if options else "npy")
            (root / name).write_bytes(response.content)
        ids.append(record["id"])
    req = dict(item["demo"], datasets=ids, source="data")
    imported = ok(client.post("preview", json=req)).json()
    comparison = imported["report"]
    assert not comparison["warnings"], comparison["warnings"]
    assert [s["id"] for s in comparison["sources"]] == ids
    for a, b in zip(report["axes"], comparison["axes"], strict=True):
        for key in ("x", "y", "xlabel_scale", "ylabel_scale", "panel", "cmap"):
            assert a.get(key) == b.get(key), key
        for key in ("xlim", "ylim", "clim"):
            np.testing.assert_allclose(a.get(key, []), b.get(key, []), rtol=1e-9, atol=1e-12)
    assert comparison["metadata"].get("metrics") == report["metadata"].get("metrics")
    # A last decimal place lost in a CSV can change raster anti-aliasing slightly.
    delta = np.mean(np.abs(pixels(original) - pixels(imported)))
    assert delta <= 0.05, delta
    for dataset in ids:
        ok(client.delete(f"datasets/{dataset}"), 204)
    return len(ids), delta


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--bin", default="target/debug/gfp-studio" + (".exe" if os.name == "nt" else "")
    )
    parser.add_argument("--python", default=sys.executable, help="use auto for a portable build")
    parser.add_argument("--samples", type=Path, help="optional new ZIP of verified examples")
    args = parser.parse_args()
    if args.samples and args.samples.exists():
        parser.error("Sample archive already exists. Select another path.")
    py = None if args.python == "auto" else Path(args.python).resolve()
    failures = []
    files = 0
    worst = 0
    with (
        tempfile.TemporaryDirectory(prefix="GFP 数据校验 ") as folder,
        server(Path(args.bin).resolve(), Path(folder), py) as (_, client),
    ):
        catalog = ok(client.get("catalog")).json()["figures"]
        destination = None
        if args.samples:
            version = ok(client.get("health")).json()["version"]
            destination = Path(folder) / f"GFP-{version}-samples"
            destination.mkdir()
        for item in catalog:
            try:
                count, delta = check(client, item, destination)
                files += count
                worst = max(worst, delta)
            except Exception as error:
                failures.append((item["id"], repr(error)))
                print("FAILED", failures[-1], flush=True)
        assert not failures, failures
        assert not ok(client.get("datasets")).json() and not ok(client.get("exports")).json()
        if destination:
            from sample_archive import pack

            pack(destination, args.samples, catalog)
    print(f"Verified {files} files across {len(catalog)} figures, max mean RGB error {worst:g}")


if __name__ == "__main__":
    main()
