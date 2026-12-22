"""Generate the searchable research inventory from the executable data contracts."""

from __future__ import annotations

import argparse
import csv
import io
import json
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "src/geophysics_forward_plotting/studio/catalog.json"
CATALOG = json.loads(RAW.read_text("utf8"))
GROUPS = defaultdict(list)
for spec in CATALOG:
    GROUPS[spec["group"]].append(spec)

REFERENCES = [
    (
        "勘探地震图件与可视化",
        "CIGVis Gallery",
        "https://cigvis.readthedocs.io/en/latest/gallery/index.html",
    ),
    (
        "地震目录和空间剖面",
        "PyGMT Cross section",
        "https://www.pygmt.org/latest/gallery/images/cross_section.html",
    ),
    ("重力异常建模", "SimPEG Gravity", "https://simpeg.xyz/user-tutorials/fwd-gravity-anomaly-3d/"),
    (
        "磁异常建模",
        "SimPEG Magnetics",
        "https://simpeg.xyz/user-tutorials/fwd-magnetics-induced-3d/",
    ),
    (
        "大地电磁剖面",
        "MTpy Profiles",
        "https://mtpy-v2.readthedocs.io/en/stable/notebooks/2_MTData_profile.html",
    ),
    (
        "离散频率和归一化约定",
        "NumPy FFT",
        "https://numpy.org/doc/stable/reference/routines.fft.html",
    ),
]
INPUTS = {
    "multi_method_comparison": "2-4 份同网格的场值，首幅为基准",
    "error_map": "预测与参考两份同网格的场值",
    "horizontal_gradient": "总场异常 (nT)",
    "fk_spectrum": "振幅 (a.u.)",
}
LAYOUTS = {
    "time": "时间 (s) × 距离 (km)",
    "depth": "深度 (km) × 距离 (km)",
    "map": "北向 (km) × 东向 (km)",
}


def inputs(spec):
    if spec["id"] == "seismic_time_slice":
        return f"{spec['quantity']}，测线 Y (km) × 道 X (km)"
    if spec["layout"] == "table":
        return " / ".join(spec["columns"])
    key = spec["id"]
    kind = INPUTS.get(key, spec["quantity"])
    grid = (
        "深度 (km) 或时间 (s) × 距离 (km)"
        if key in ("multi_method_comparison", "error_map")
        else LAYOUTS[spec["layout"]]
    )
    return f"{kind}，{grid}"


def csv_data():
    buf = io.StringIO(newline="")
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(["研究方向", "图型", "English", "figure", "科研用途", "输入与单位", "计算及约定"])
    for group, items in GROUPS.items():
        for s in items:
            w.writerow([group, s["name"], s["en"], s["id"], s["purpose"], inputs(s), s["note"]])
    return buf.getvalue().encode("utf-8-sig")


def escape(text):
    return text.replace("|", "\\|")


def inventory():
    rows = [
        "# 地球物理科研图型清单",
        "",
        f"按研究问题归类，共 {len(GROUPS)} 个方向、{len(CATALOG)} 种可执行图型。"
        "每个 figure 标识只计一次。",
        "更换配色、导出格式、栏宽和误差模式不另计。这里统计工作台的支持范围，不代表论文使用频率或学科重要程度。",
        "",
        "[下载 CSV](catalog.csv) · [工作台操作](studio.md) · [MCP 说明](mcp.md)",
        "",
        "| 方向 | 数量 | 全部图型 |",
        "|---|---:|---|",
    ]
    for group, items in GROUPS.items():
        rows.append(f"| {group} | {len(items)} | " + "、".join(s["name"] for s in items) + " |")
    rows.extend(
        [
            "",
            "网格默认纵轴在前，横轴在后。转置矩阵须明确指定 `xy`。"
            "地图用本地平面坐标，表格按列顺序读入。",
        ]
    )
    for group, items in GROUPS.items():
        rows.extend(
            [
                "",
                f"## {group}",
                "",
                "| 图型与调用标识 | 用途 | 输入与单位 | 注记 |",
                "|---|---|---|---|",
            ]
        )
        for s in items:
            cells = [
                s["name"] + "<br>`" + s["id"] + "`",
                s["purpose"],
                inputs(s),
                s["note"] or "见输入单位",
            ]
            rows.append("| " + " | ".join(escape(c) for c in cells) + " |")
    rows.extend(
        [
            "",
            "## 选型依据",
            "",
            "图型选用结合本仓库的科研流程和下列公开技术资料。合成示例由本项目生成，引用仅用于说明研究问题与计算约定。",
            "",
        ]
    )
    rows.extend(f"- {purpose}参见 [{name}]({url})。" for purpose, name, url in REFERENCES)
    return "\n".join(rows) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    if len({s["id"] for s in CATALOG}) != len(CATALOG):
        raise SystemExit("Duplicate figure id")
    for s in CATALOG:
        thumb = ROOT / "web" / "assets" / "thumbs" / (s["id"] + ".webp")
        if not thumb.is_file():
            raise SystemExit(f"Missing thumbnail for {s['id']}")
    for name, content in [("catalog.csv", csv_data()), ("catalog.md", inventory().encode())]:
        path = ROOT / "docs" / name
        if args.check:
            if path.read_bytes().replace(b"\r\n", b"\n") != content:
                raise SystemExit(f"Run python -m scripts.build.build_catalog to update {name}")
        else:
            path.write_bytes(content)
    print(f"{len(CATALOG)} templates across {len(GROUPS)} categories")


if __name__ == "__main__":
    main()
