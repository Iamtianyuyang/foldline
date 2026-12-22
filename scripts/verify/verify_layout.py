"""Exercise every supported paper width using the Rust catalog and the scientific renderer."""

from __future__ import annotations

import argparse
import io
import json
import os
import subprocess
import warnings
from itertools import pairwise
from pathlib import Path

import numpy as np
from matplotlib import pyplot as plt

from geophysics_forward_plotting.studio.datasets.data import CATALOG
from geophysics_forward_plotting.studio.datasets.samples import samples
from geophysics_forward_plotting.studio.figures.render import PREVIEW_DPI, SCREEN_DPI, draw, style

DOUBLE_COLUMN = {"well_logs", "impedance", "multi_method_comparison", "performance"}


def axis_issues(ax):
    for axis in (ax.xaxis, ax.yaxis):
        if not axis.get_visible():
            continue
        lo, hi = sorted(axis.get_view_interval())
        for side in ("label1", "label2"):
            labels = [
                label
                for tick in axis.get_major_ticks()
                if lo <= tick.get_loc() <= hi
                and (label := getattr(tick, side)).get_visible()
                and label.get_text()
            ]
            for first, second in pairwise(labels):
                if first.get_window_extent().overlaps(second.get_window_extent()):
                    yield f"overlapping ticks {first.get_text()!r} and {second.get_text()!r}"
    legend = ax.get_legend()
    if legend and legend.get_visible():
        page = ax.figure.bbox
        if not all(page.contains(x, y) for x, y in legend.get_window_extent().get_points()):
            yield "legend extends beyond the page"


def check(item, width):
    key = item["id"]
    config = dict(item["demo"], width=width)
    with style(), warnings.catch_warnings(record=True) as messages:
        try:
            figure, report, _ = draw(config, samples(CATALOG[key], len(config["methods"])))
            problems = report["warnings"].copy()
            positions = [ax.get_position().bounds for ax in figure.axes]
            # The pointer readout uses the same normalized bounds at both densities.
            for dpi in (PREVIEW_DPI, SCREEN_DPI):
                figure.set_dpi(dpi)
                figure.savefig(io.BytesIO(), format="png", dpi=dpi)
                for ax, before in zip(figure.axes, positions, strict=True):
                    if ax.get_visible():
                        problems.extend(f"{dpi} dpi: {issue}" for issue in axis_issues(ax))
                        if not np.allclose(ax.get_position().bounds, before, atol=0.0009):
                            problems.append(f"{dpi} dpi: axes moved on export")
            problems.extend(str(item.message) for item in messages)
            return sorted(set(problems))
        finally:
            plt.close("all")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--bin", default="target/debug/gfp-studio" + (".exe" if os.name == "nt" else "")
    )
    parser.add_argument("figures", nargs="*", help="optional figure identifiers")
    args = parser.parse_args()
    items = json.loads(subprocess.check_output([Path(args.bin).resolve(), "catalog"]))["figures"]
    selected = set(args.figures) or set(CATALOG)
    if {item["id"] for item in items} != set(CATALOG):
        parser.error("Rust and Python catalogs differ. Rebuild the executable.")
    if unknown := selected - set(CATALOG):
        parser.error(f"Unknown figures: {sorted(unknown)}")
    failures = 0
    count = 0
    for item in items:
        key = item["id"]
        if key not in selected:
            continue
        widths = (7,) if key in DOUBLE_COLUMN else (3.5, 5.5, 7)
        for width in widths:
            issues = check(item, width)
            if issues:
                failures += 1
                print(key, width, issues, flush=True)
            count += 1
    if failures:
        raise SystemExit(f"Layout issues in {failures} of {count} combinations")
    print(f"Verified {count} figure and width combinations at {PREVIEW_DPI} and {SCREEN_DPI} dpi")


if __name__ == "__main__":
    main()
