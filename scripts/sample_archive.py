"""Package the validated, public synthetic data collected by verify_roundtrip."""

from __future__ import annotations

import csv
import hashlib
import json
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def pack(root: Path, output: Path, catalog: list[dict]):
    (root / "使用说明.txt").write_bytes((ROOT / "docs/sample-data.txt").read_bytes())
    (root / "LICENSE").write_bytes((ROOT / "LICENSE").read_bytes())
    (root / "catalog.json").write_text(
        json.dumps(catalog, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    with (root / "图型与参数.csv").open("w", newline="", encoding="utf-8-sig") as stream:
        writer = csv.writer(stream)
        writer.writerow(
            [
                "方向",
                "图型",
                "目录",
                "文件（按导入顺序）",
                "数据列或物理量",
                "纵轴",
                "dx (km)",
                "dy",
                "x0 (km)",
                "y0",
                "轴顺序",
                "方法名",
                "研究用途",
                "注意事项",
            ]
        )
        for spec in catalog:
            key = spec["id"]
            inputs = sorted(f.name for f in (root / key).glob(f"{key}_*"))
            config = spec["demo"]
            grid = config["sampling"] or {}
            axis = {
                "time": "时间 (s)",
                "depth": "深度 (km)",
                "map": "测线 Y (km)" if key == "seismic_time_slice" else "北向 (km)",
                "table": "按列",
            }[spec["layout"]]
            assert inputs
            writer.writerow(
                [
                    spec["group"],
                    spec["name"],
                    key,
                    " / ".join(inputs),
                    " / ".join(spec["columns"]) or spec["quantity"],
                    axis,
                    *[grid.get(k, "") for k in ("dx", "dy", "x0", "y0", "order")],
                    " / ".join(config["methods"]),
                    spec["purpose"],
                    spec["note"],
                ]
            )
    write_archive(root, output)


def write_archive(root: Path, output: Path):
    """Write checksums of the validated exercise files before compressing them."""
    files = sorted(p for p in root.rglob("*") if p.is_file())
    checks = root / "SHA256SUMS.txt"
    with checks.open("w", encoding="utf-8", newline="\n") as out:
        for path in files:
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            out.write(f"{digest}  {path.relative_to(root).as_posix()}\n")
    output.parent.mkdir(exist_ok=True, parents=True)
    with zipfile.ZipFile(output, "x", zipfile.ZIP_DEFLATED) as z:
        for path in [*files, checks]:
            z.write(path, path.relative_to(root.parent))
    with zipfile.ZipFile(output) as z:
        assert z.testzip() is None
    print(f"Sample archive {output} ({output.stat().st_size / 2**20:.1f} MiB)")
