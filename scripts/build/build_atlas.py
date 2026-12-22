"""Build the indexed Chinese PDF atlas from the same checked figures used by the studio."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import tempfile
from pathlib import Path

import matplotlib as mpl
from pypdf import PdfReader
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

from scripts.build.build_catalog import CATALOG, GROUPS, REFERENCES, ROOT, inputs
from scripts.build.design_tokens import design

mpl.use("Agg")
from matplotlib import pyplot as plt

from geophysics_forward_plotting.studio.datasets.samples import samples
from geophysics_forward_plotting.studio.figures.render import draw, style

W, H = A4
COLORS = design()["colors"]
INK, MUTED, ACCENT, RULE = (COLORS[k] for k in ("ink", "muted", "primary", "hair"))
LEFT, RIGHT = 34, W - 34
NORMAL, BOLD, LATIN, CODE = "Han", "HanBold", "Helvetica-Bold", "Courier"
ORDER = [
    "反演与评价",
    "地震勘探",
    "频谱与信号",
    "重力与磁法",
    "电法与电磁",
    "地震学",
    "测井与岩石物理",
    "测地与观测系统",
    "计算性能",
]


def render(folder, binary):
    catalog = json.loads(subprocess.check_output([binary.resolve(), "catalog"]))
    if {s["id"] for s in catalog["figures"]} != {s["id"] for s in CATALOG}:
        raise RuntimeError("Build Rust and Python from the same revision.")
    for entry in catalog["figures"]:
        key = entry["id"]
        cfg = dict(entry["demo"], title="")
        with style():
            fig, review, _ = draw(cfg, samples(entry, len(cfg["methods"])))
            if review["warnings"]:
                raise ValueError(review["warnings"])
            fig.savefig(folder / (key + ".png"), dpi=150)
            plt.close(fig)


def plain(s):
    return s.translate(str.maketrans("₀₁₂ᵢ–−", "012i--"))


def width(s, font, size):
    return pdfmetrics.stringWidth(plain(s), font, size)


def lines(text, font, size, limit):
    result = []
    current = ""
    for char in plain(text):
        if current and width(current + char, font, size) > limit:
            # Preserve English words when possible and avoid leading punctuation.
            if char.isascii() and char.isalnum() and " " in current:
                a, b = current.rsplit(" ", 1)
                if len(b) < 14:
                    result.append(a)
                    current = b
                else:
                    result.append(current)
                    current = ""
            elif char in "）。，、%]":
                result.append(current + char)
                current = ""
                continue
            else:
                result.append(current)
                current = ""
        current = (current + char).lstrip()
    if current:
        result.append(current)
    return result


class Atlas:
    def __init__(self, file, figures):
        self.figures = figures
        self.pdf = canvas.Canvas(str(file), pagesize=A4, pageCompression=1, invariant=1)
        self.pdf.setTitle("地球物理科研图谱 | GFP Studio")
        self.pdf.setAuthor("GFP Studio")
        self.number = 0
        self.pages = []
        if set(ORDER) != set(GROUPS):
            raise ValueError("Review the atlas topic order")
        for group in ORDER:
            entries = GROUPS[group]
            start = 0
            while start < len(entries):
                n = 2 if len(entries) - start in (2, 4) else 3
                self.pages.append((group, entries[start : start + n]))
                start += n

    def text(self, x, y, s, size=10, font=NORMAL, color=INK, right=False):
        s = plain(s)
        if font in (NORMAL, BOLD):
            chars = pdfmetrics.getFont(font).face.charToGlyph
            missing = {c for c in s if not chars.get(ord(c))}
            if missing:
                raise ValueError(f"Missing glyphs {missing}")
        if not right and x + width(s, font, size) > RIGHT + 3:
            raise ValueError(f"Page overflow {s}")
        self.pdf.setFillColor(HexColor(color))
        self.pdf.setFont(font, size)
        func = self.pdf.drawRightString if right else self.pdf.drawString
        func(x, H - y, s)

    def rule(self, x, y, end=RIGHT, color=RULE, weight=0.6):
        self.pdf.setLineWidth(weight)
        self.pdf.setStrokeColor(HexColor(color))
        self.pdf.line(x, H - y, end, H - y)

    def plot(self, key, x, top, w, h):
        path = self.figures / (key + ".png")
        self.pdf.drawImage(
            str(path),
            x,
            H - top - h,
            width=w,
            height=h,
            preserveAspectRatio=True,
            anchor="c",
            mask="auto",
        )

    def start(self, label, caption):
        self.number += 1
        dest = "page" + str(self.number)
        self.pdf.bookmarkPage(dest)
        self.pdf.addOutlineEntry(label, dest)
        self.text(LEFT, 35, "GFP Studio", 11, LATIN, ACCENT)
        self.text(RIGHT, 35, caption, 9, NORMAL, MUTED, True)
        self.rule(LEFT, 46)
        self.rule(LEFT, 797)
        self.text(LEFT, 817, "地球物理科研图谱    /    图中数据均为合成示例", 8.5, NORMAL, MUTED)
        self.text(
            RIGHT,
            817,
            f"{self.number:02d}    /    {len(self.pages) + 2:02d}",
            9,
            LATIN,
            ACCENT,
            True,
        )

    def contents(self):
        self.start("研究方向索引", "论文绘图与方法对比   /   图型索引")
        self.text(LEFT, 105, "地球物理科研图谱", 32, BOLD)
        self.text(
            LEFT,
            134,
            f"{len(GROUPS)} 个研究方向     /     {len(CATALOG)} 种可执行图型"
            "     /     输入、单位与计算约定",
            12,
            NORMAL,
            ACCENT,
        )
        self.plot("shot_record", LEFT, 158, 255, 165)
        self.plot("gravity_anomaly", W / 2 + 9, 158, 255, 165)
        self.rule(LEFT, 346)
        self.text(LEFT, 370, "选择研究方向", 14, BOLD)
        self.text(RIGHT, 370, "图型数                     页码", 9, NORMAL, MUTED, True)
        for i, group in enumerate(ORDER):
            k = next(j for j, (name, _) in enumerate(self.pages) if name == group) + 2
            n = len(GROUPS[group])
            y = 406 + i * 34
            self.text(LEFT, y, f"{i + 1:02d}", 10, LATIN, ACCENT)
            self.text(LEFT + 35, y, group, 12, BOLD)
            self.rule(244, y - 4, 244 + n * 22, ACCENT, 4)
            self.text(RIGHT - 66, y, str(n), 11, LATIN, INK, True)
            self.text(RIGHT, y, f"{k:02d}", 11, LATIN, ACCENT, True)
            self.pdf.linkAbsolute(
                group, "page" + str(k), (LEFT, H - y - 9, RIGHT, H - y + 16), thickness=0
            )
            self.rule(LEFT, y + 12)
        self.text(LEFT, 726, "方法对比速查与资料来源", 11, BOLD)
        self.text(RIGHT, 726, f"{len(self.pages) + 2:02d}", 11, LATIN, ACCENT, True)
        self.pdf.linkAbsolute(
            "速查", "page" + str(len(self.pages) + 2), (LEFT, H - 740, RIGHT, H - 708), thickness=0
        )
        self.text(
            LEFT,
            761,
            "统计按独立图型标识去重。配色、误差模式和文件格式不重复计数。",
            9,
            NORMAL,
            MUTED,
        )
        self.text(
            LEFT,
            777,
            "数量描述本软件覆盖范围，不表示论文使用频率。点击目录跳转，图型标识可用于 MCP。",
            9,
            NORMAL,
            MUTED,
        )
        self.pdf.showPage()

    def group(self, name, items, offset):
        current = sum(1 for n, _ in self.pages[: offset + 1] if n == name)
        total = sum(1 for n, _ in self.pages if n == name)
        self.start(f"{name}  {current}/{total}", "科研图型   /   点击页眉返回索引")
        self.pdf.linkAbsolute("目录", "page1", (LEFT, H - 45, RIGHT, H - 14), thickness=0)
        self.text(LEFT, 92, name, 24, BOLD)
        self.text(
            RIGHT,
            92,
            f"专题 {ORDER.index(name) + 1:02d}     /     {current} of {total}",
            10,
            BOLD,
            ACCENT,
            True,
        )
        height = 668 / len(items)
        for row, spec in enumerate(items):
            top = 114 + row * height
            key = spec["id"]
            self.rule(LEFT, top)
            self.plot(key, LEFT - 1, top + 11, 277, height - 24)
            x = 327
            y = top + (25 if len(items) == 3 else 55)
            self.text(x, y, spec["name"], 14, BOLD)
            self.text(x, y + 17, spec["en"], 9.5, LATIN, ACCENT)
            self.text(x, y + 32, key, 8.5, CODE, MUTED)
            y += 55
            for heading, detail in [
                ("", spec["purpose"]),
                ("输入", inputs(spec)),
                ("约定", spec["note"]),
            ]:
                if not detail:
                    continue
                if heading:
                    self.text(x, y, heading, 8.5, BOLD, ACCENT)
                    y += 14
                for line in lines(detail, NORMAL, 9.4, RIGHT - x - 6):
                    self.text(x, y, line, 9.4, NORMAL, INK if not heading else MUTED)
                    y += 13.4
                y += 5 if len(items) == 3 else 12
            if y - 15 > top + height:
                raise RuntimeError(f"Not enough room on page {self.number} for {key}")
        self.pdf.showPage()

    def guide(self):
        self.start("方法对比速查与资料来源", "论文绘图与方法对比   /   复核")
        self.text(LEFT, 92, "方法对比速查", 24, BOLD)
        blocks = [
            (
                "01   对齐数据",
                "逐项核对网格、单位、坐标顺序、原点和间距。时间、深度剖面向下，北向坐标向上。"
                "选区只纳入边界内的采样中心。横向曲线取最近一行，清单保留请求值和实际值。",
            ),
            (
                "02   确认基准与符号",
                "多方法对比把第一幅作为基准 R。独立误差图的输入顺序为预测 P、参考 R。"
                "有符号误差为 P - R，绝对误差为 |P - R|，"
                "逐点相对误差为 (P - R) / max(|R|, 1e-10)。",
            ),
            (
                "03   区分图像和统计量",
                "对比图各面板共用一个色限和一条色标。附加残差图另算全局色限。"
                "截幅只影响显示。令 d = P - R，RMSE = sqrt(mean(d²))，"
                "MAE = mean(|d|)，偏差为 mean(d)。",
            ),
            (
                "04   复核和复现",
                "整体相对 L2 为 sqrt(sum(d²) / sum(R²))。参考范数为零时未定义。"
                "保留导出清单、指标表和原始数据。图件压缩包不含原始输入。投稿前按期刊要求核对栏宽和分辨率。",
            ),
        ]
        for i, (heading, body) in enumerate(blocks):
            y = 138 + i * 93
            self.rule(LEFT, y - 22)
            self.text(LEFT, y, heading, 12, BOLD, ACCENT)
            for j, line in enumerate(lines(body, NORMAL, 10.5, RIGHT - LEFT - 10)):
                self.text(LEFT, y + 21 + j * 16, line, 10.5)
        self.rule(LEFT, 490)
        self.text(LEFT, 521, "资料来源", 16, BOLD)
        self.text(
            LEFT,
            546,
            "以下技术文档供选型与算法复核。图中数值均由示例生成器产生。点击右侧名称访问原文。",
            10,
            NORMAL,
            MUTED,
        )
        for i, (topic, source, url) in enumerate(REFERENCES):
            y = 580 + i * 35
            self.text(LEFT, y, topic, 10.5)
            self.text(RIGHT, y, source, 10, LATIN, ACCENT, True)
            self.pdf.linkURL(url, (LEFT, H - y - 10, RIGHT, H - y + 15), relative=0, thickness=0)
            self.rule(LEFT, y + 12)
        self.pdf.showPage()

    def finish(self):
        self.contents()
        for i, (group, rows) in enumerate(self.pages):
            self.group(group, rows, i)
        self.guide()
        self.pdf.save()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--bin",
        type=Path,
        default=ROOT / ("target/debug/gfp-studio" + (".exe" if os.name == "nt" else "")),
    )
    parser.add_argument("--font", default="C:/Windows/Fonts/msyh.ttc")
    parser.add_argument("--bold", default="C:/Windows/Fonts/msyhbd.ttc")
    parser.add_argument("--images", type=Path, help="Use pre-rendered PNGs for a layout review")
    args = parser.parse_args()
    for name, path in [(NORMAL, args.font), (BOLD, args.bold)]:
        pdfmetrics.registerFont(TTFont(name, path, subfontIndex=0))
    out = ROOT / "output/pdf/geophysics-figure-atlas.pdf"
    temp = ROOT / "tmp/pdfs"
    temp.mkdir(parents=True, exist_ok=True)
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=temp) as work:
        folder = Path(work)
        if not args.images:
            render(folder, args.bin)
        staged = folder / "atlas.pdf"
        atlas = Atlas(staged, args.images or folder)
        atlas.finish()
        pdf = PdfReader(staged)
        assert len(pdf.pages) == atlas.number
        text = "\n".join(p.extract_text() for p in pdf.pages)
        for spec in CATALOG:
            assert plain(spec["name"]) in text and spec["id"] in text, spec["id"]
        del pdf
        staged.replace(out)
    print(f"{atlas.number} pages with {len(CATALOG)} reviewed examples in {out}")


if __name__ == "__main__":
    main()
