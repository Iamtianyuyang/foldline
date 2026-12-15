"""Recompute the published four-panel example from archived NPY arrays, without GFP."""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import zipfile
from pathlib import Path

import numpy as np


def vectors(data_zip, sources):
    with zipfile.ZipFile(data_zip) as z:
        for i, source in enumerate(sources, start=1):
            suffix = f"/multi_method_comparison/multi_method_comparison_{i}.npy"
            (name,) = [p for p in z.namelist() if p.endswith(suffix)]
            a = np.load(io.BytesIO(z.read(name)), allow_pickle=False)
            assert source["synthetic"] and list(a.shape) == source["shape"]
            assert hashlib.sha256(a.tobytes()).hexdigest() == source["sha256"]
            yield a


def verify(data_zip, bundle):
    with zipfile.ZipFile(bundle) as z:
        job = json.loads(z.read("manifest.json"))
        rows = list(csv.DictReader(io.StringIO(z.read("metrics.csv").decode("utf-8-sig"))))
        profile = np.loadtxt(io.BytesIO(z.read("profile.csv")), skiprows=1, delimiter=",")
    cfg, report = job["config"], job["report"]
    assert cfg["figure"] == "multi_method_comparison" and cfg["source"] == "demo"
    assert cfg["vertical"] == "depth" and cfg["sampling"]["order"] == "yx"
    assert cfg["residuals"] == "signed" and cfg["clim"] is None
    arrays = np.stack(list(vectors(data_zip, report["sources"])))
    n, ny, nx = arrays.shape
    assert n == 4 and len(rows) == 3
    s = cfg["sampling"]
    x = s["x0"] + np.arange(nx) * s["dx"]
    z = s["y0"] + np.arange(ny) * s["dy"]
    left, right, top, bottom = cfg["region"]
    ix = (x >= left) & (x <= right)
    iz = (z >= top) & (z <= bottom)
    cropped = arrays[:, iz, :][:, :, ix]
    truth = cropped[0]
    residuals = cropped[1:] - truth
    meta = report["metadata"]
    assert truth.shape == (201, 461) and truth.size == meta["samples_per_method"]
    np.testing.assert_allclose(meta["grid_centres"], cfg["region"])
    line = np.argmin(np.abs(z[iz] - cfg["profile_at"]))
    np.testing.assert_allclose(meta["profile"]["actual"], z[iz][line])
    expected = np.column_stack([x[ix], cropped[:, line, :].T, residuals[:, line, :].T])
    np.testing.assert_allclose(profile, expected, rtol=1e-12, atol=1e-15)
    for index, (d, row) in enumerate(zip(residuals, rows, strict=True), start=1):
        assert row["reference"] == cfg["methods"][0] and row["method"] == cfg["methods"][index]
        checks = {
            "mae": np.abs(d).sum() / d.size,
            "bias": d.sum() / d.size,
            "rmse": np.linalg.norm(d) / np.sqrt(d.size),
            "relative_l2": np.linalg.norm(d) / np.linalg.norm(truth),
            "max_abs": np.abs(d).max(),
        }
        for field, expected in checks.items():
            for value in (float(row[field]), meta["metrics"][index - 1][field]):
                np.testing.assert_allclose(value, expected, rtol=1e-12, atol=1e-15)
    for page, stack in [(report, cropped), (meta["residuals"], residuals)]:
        limit = np.percentile(np.abs(stack), cfg["percentile"])
        assert len(page["axes"]) == len(stack)
        for ax in page["axes"]:
            assert ax["ylim"][0] > ax["ylim"][1]
            np.testing.assert_allclose(ax["clim"], [-limit, limit])
    print(f"Verified {n} fields, {truth.size} values each, {len(profile)} profile locations")
    print("Matched 15 metrics, signed differences and both sets of color limits")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data_zip", type=Path)
    parser.add_argument("bundle", type=Path)
    args = parser.parse_args()
    verify(args.data_zip, args.bundle)
