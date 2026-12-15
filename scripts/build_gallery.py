"""Rebuild web thumbnails from real, reviewed artists, using resolved Rust requests."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

import matplotlib as mpl

mpl.use("Agg")
from matplotlib import pyplot as plt

from geophysics_forward_plotting.studio.data import CATALOG
from geophysics_forward_plotting.studio.render import draw, style
from geophysics_forward_plotting.studio.samples import samples


def main():
    args = argparse.ArgumentParser()
    args.add_argument(
        "--bin", default="target/debug/gfp-studio" + (".exe" if sys.platform == "win32" else "")
    )
    args.add_argument("--only", nargs="*")
    opts = args.parse_args()
    data = json.loads(subprocess.check_output([Path(opts.bin).resolve(), "catalog"]))
    path = Path("web/thumbs")
    path.mkdir(exist_ok=True, parents=True)
    for item in data["figures"]:
        key = item["id"]
        if opts.only and key not in opts.only:
            continue
        config = item["demo"]
        config["title"] = ""
        with style():
            fig, review, _ = draw(config, samples(CATALOG[key], len(config["methods"])))
            if review["warnings"]:
                raise RuntimeError(review["warnings"])
            fig.savefig(path / f"{key}.webp", format="webp", dpi=95, pil_kwargs={"quality": 91})
            plt.close(fig)


if __name__ == "__main__":
    main()
