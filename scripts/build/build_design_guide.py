"""Print the editable GFP Studio guide and reject stale or clipped examples."""

from __future__ import annotations

import argparse
import base64
import hashlib
import os
import re
from pathlib import Path
from tempfile import TemporaryDirectory

from playwright.sync_api import sync_playwright
from pypdf import PdfReader

from scripts.build.design_tokens import ROOT, check, design

SOURCE = ROOT / "docs/design.html"
PDF = ROOT / "output/pdf/gfp-design-standard.pdf"
STANDALONE = ROOT / "dist/porcelain/GFP-Studio-design-1.0.html"
PAGES = ("identity", "type", "library", "desk", "narrow", "print", "comparison")


def standalone_html():
    """Embed local assets while retaining the contents links and print styles."""
    mime = {".png": "image/png", ".webp": "image/webp", ".svg": "image/svg+xml", ".css": "text/css"}

    def embed(match):
        attr, url = match.groups()
        if url.startswith("#"):
            return match[0]
        asset = (SOURCE.parent / url).resolve()
        if not asset.is_relative_to(ROOT) or asset.suffix not in mime:
            raise ValueError(f"Unsupported guide asset: {url}")
        encoded = base64.b64encode(asset.read_bytes()).decode("ascii")
        return f'{attr}="data:{mime[asset.suffix]};base64,{encoded}"'

    return re.sub(r'\b(src|href)="([^"]+)"', embed, SOURCE.read_text("utf-8"))


def verify_page(page, roles):
    page.evaluate("""async () => {
        await document.fonts.ready
        await Promise.all([...document.images].map(img => img.decode()))
    }""")
    layout = page.evaluate("""() => {
        const $$ = selector => [...document.querySelectorAll(selector)]
        return {
          sheets: $$('.sheet').map(el => {
            const foot = el.querySelector('footer')
            const {top,bottom} = foot.getBoundingClientRect()
            return [el.id, el.scrollWidth - el.clientWidth,
              top - foot.previousElementSibling.getBoundingClientRect().bottom,
              el.getBoundingClientRect().bottom - bottom]
          }),
          samples: $$('[data-role]').map(el => {
            const style = getComputedStyle(el)
            return [el.dataset.role, [...el.parentElement.cells].slice(2).map(c=> c.innerText),
              [style.fontSize, style.lineHeight, style.fontWeight, style.letterSpacing]
                .map(v => parseFloat(v) || 0)]
          }),
          rulers: $$('[data-inches]').map(el => el.getBoundingClientRect().width),
          screenshots: $$('.shot').map(el => [el.naturalWidth,el.naturalHeight]),
          links: $$('a').every(a => a.hash && document.getElementById(a.hash.slice(1))),
          palette: $$('.swatch').map(el => [
            getComputedStyle(el).backgroundColor,
            el.parentElement.querySelector('code').textContent])
        }
    }""")
    assert tuple(m[0] for m in layout["sheets"]) == PAGES
    for name, overflow, clearance, edge in layout["sheets"]:
        if overflow > 1 or clearance < 10 or edge < 40:
            raise ValueError(f"Check page {name}: {overflow=}, {clearance=}, {edge=}")
    assert layout["links"]
    assert layout["rulers"] == [96 * v for v in (3.5, 5.5, 7)]
    assert layout["screenshots"] == [[1440, 900], [1440, 900], [390, 844]]
    for color, label in layout["palette"]:
        r, g, b = bytes.fromhex(label[1:])
        assert color == f"rgb({r}, {g}, {b})", label
    assert [sample[0] for sample in layout["samples"]] == list(roles)
    for name, labels, values in layout["samples"]:
        role = roles[name]
        size = int(role["fontSize"][:-2])
        height = round(role["lineHeight"] * size)
        weight = role["fontWeight"]
        tracking = float(role["letterSpacing"][:-2])
        assert labels == [f"{size} / {height}", str(weight), f"{tracking:g}"], name
        for val, actual in zip((size, height, weight, size * tracking), values, strict=True):
            assert abs(val - actual) < 0.01, (name, val, actual)


def verify_pdf(path):
    reader = PdfReader(path)
    assert len(reader.pages) == len(PAGES)
    contents = {}
    for name, page in zip(PAGES, reader.pages, strict=True):
        assert abs(float(page.mediabox.width) - 595.28) < 1.2, name
        assert abs(float(page.mediabox.height) - 841.89) < 1.2, name
        text = page.extract_text()
        assert len(text) > 210 and "GFP Studio" in text, name
        # A version string in a screenshot is invisible to PDF text extraction.
        images = tuple(hashlib.sha256(image.data).digest() for image in page.images)
        contents[name] = ("".join(text.split()), images)
    return contents


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="review only, leave the PDF intact")
    parser.add_argument(
        "--standalone",
        action="store_true",
        help="target a single-file offline HTML edition and leave the printed PDF intact",
    )
    args = parser.parse_args()
    d = design()
    check(d)
    temp = ROOT / "tmp/pdfs"
    temp.mkdir(exist_ok=True, parents=True)
    with TemporaryDirectory(dir=temp) as scratch, sync_playwright() as pw:
        staged = Path(scratch) / PDF.name
        browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM_BIN"))
        page = browser.new_page(viewport={"width": 1280, "height": 1200})
        page.emulate_media(media="print")
        page.goto(SOURCE.as_uri())
        verify_page(page, d["typography"])
        page.pdf(
            path=staged, prefer_css_page_size=True, print_background=True, tagged=True, outline=True
        )
        current = verify_pdf(staged)
        if args.standalone:
            offline = Path(scratch) / STANDALONE.name
            offline.write_text(standalone_html(), encoding="utf-8", newline="\n")
            page.goto(offline.as_uri())
            verify_page(page, d["typography"])
        page.emulate_media(media="screen")
        for width in (320, 390, 540, 672, 673, 880, 881, 1440):
            page.set_viewport_size({"width": width, "height": 900})
            assert page.evaluate("""() => document.documentElement.scrollWidth <= innerWidth &&
              [...document.querySelectorAll('.sheet')].every(s =>
                s.scrollWidth <= s.clientWidth + 1 && s.scrollHeight <= s.clientHeight + 1)"""), (
                width
            )
        browser.close()
        if args.check or args.standalone:
            saved = verify_pdf(PDF)
            stale = [name for name in PAGES if current[name] != saved[name]]
            if stale:
                raise ValueError(
                    f"Stale guide text or images on {', '.join(stale)}. "
                    "Run python -m scripts.build.build_design_guide"
                )
        if args.standalone:
            if args.check:
                if offline.read_bytes() != STANDALONE.read_bytes():
                    raise ValueError("Stale offline HTML. Rebuild with --standalone")
            else:
                STANDALONE.parent.mkdir(parents=True, exist_ok=True)
                offline.replace(STANDALONE)
        elif not args.check:
            PDF.parent.mkdir(parents=True, exist_ok=True)
            staged.replace(PDF)
    print("Guide: 7 A4 sheets, 10 type samples, 3 print rulers and 8 screen widths verified")


if __name__ == "__main__":
    main()
