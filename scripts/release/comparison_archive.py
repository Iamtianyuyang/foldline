"""Export the four-method comparison package that ships with a release."""

from __future__ import annotations

import argparse
import json
import os
import tempfile
from pathlib import Path

from scripts.lib.studio_runtime import add_python_argument
from scripts.verify.verify_studio import ok, server

ROOT = Path(__file__).resolve().parents[2]
REQUEST = Path("examples/studio/comparison.json")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--bin", default="target/debug/gfp-studio" + (".exe" if os.name == "nt" else "")
    )
    add_python_argument(parser)
    parser.add_argument("--out", type=Path, required=True, help="ZIP path for the package")
    args = parser.parse_args()
    if args.out.exists():
        parser.error("Comparison package already exists. Select another path.")
    config = json.loads((ROOT / REQUEST).read_text(encoding="utf-8"))
    with (
        tempfile.TemporaryDirectory(prefix="GFP 对比包 ") as folder,
        server(Path(args.bin).resolve(), Path(folder), args.python) as (_, client),
    ):
        job = ok(client.post("exports", json=config)).json()
        assert not job["report"]["warnings"], job["report"]["warnings"]
        bundle = ok(client.get("exports/" + job["id"] + "/bundle.zip")).content
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_bytes(bundle)
    print(f"{args.out}  ({len(bundle)} bytes, {len(job['report']['files'])} files)")


if __name__ == "__main__":
    main()
