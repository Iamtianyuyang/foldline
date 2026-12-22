"""Render the bilingual signature and package seven native Windows icon sizes."""

from __future__ import annotations

import argparse
import base64
import os
import struct
from pathlib import Path

from playwright.sync_api import sync_playwright

from scripts.build.design_tokens import BRAND, FAVICON, check, design

ASSETS = BRAND.parent
SIZES = (16, 24, 32, 48, 64, 128, 256)


def data_uri(path: Path) -> str:
    mime = "image/svg+xml" if path.suffix == ".svg" else "image/png"
    return f"data:{mime};base64,{base64.b64encode(path.read_bytes()).decode('ascii')}"


def windows_icon(page, original: str) -> bytes:
    # Each directory entry points to the browser's lossless PNG with its own alpha.
    header = bytearray(struct.pack("<HHH", 0, 1, len(SIZES)))
    body = bytearray()
    for size in SIZES:
        src = data_uri(FAVICON) if size < 32 else original
        page.set_viewport_size({"width": size, "height": size})
        page.set_content(
            "<!doctype html><style>body{margin:0}img{display:block}</style>"
            f'<img src="{src}" width="{size}" height="{size}" alt="">'
        )
        page.locator("img").evaluate("el => el.decode()")
        png = page.screenshot(omit_background=True)
        assert struct.unpack(">II", png[16:24]) == (size, size)
        offset = 6 + 16 * len(SIZES) + len(body)
        header.extend(
            struct.pack("<BBBBHHII", size % 256, size % 256, 0, 0, 1, 32, len(png), offset)
        )
        body.extend(png)
    return bytes(header + body)


def signature(page, original, colors):
    word = (ASSETS / "foldline-wordmark.svg").read_text("utf-8")
    page.set_viewport_size({"width": 1200, "height": 408})
    page.set_content(
        f"""<!doctype html><html lang="zh-CN"><meta charset="utf-8"><style>
        body{{margin:0;color:{colors["ink"]};background:{colors["paper"]}}}
        main{{width:1200px;height:408px;display:flex;align-items:center;justify-content:center;gap:34px}}
        img{{width:176px;height:176px}}svg{{width:430px;display:block}}
        span{{display:block;border-left:1.5px solid {colors["dot"]};padding-left:38px;
          font:600 63px/1.08 "PingFang SC","Microsoft YaHei",sans-serif;
          letter-spacing:3px;white-space:nowrap}}
        </style><main><img src="{original}" alt="">{word}<span>层迹</span></main></html>"""
    )
    page.evaluate("async()=>{await document.fonts.ready;await document.images[0].decode()}")
    return page.screenshot()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Compare on the same build host")
    args = parser.parse_args()
    spec = design()
    check(spec)
    original = data_uri(BRAND)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM_BIN"))
        page = browser.new_page()
        files = {
            "foldline.ico": windows_icon(page, original),
            "foldline-lockup.png": signature(page, original, spec["colors"]),
        }
        browser.close()
    for name, data in files.items():
        path = ASSETS / name
        if args.check:
            if not path.exists() or path.read_bytes() != data:
                raise SystemExit(f"{name} differs. Check Chromium and fonts, then rebuild.")
        elif not path.exists() or path.read_bytes() != data:
            path.write_bytes(data)
    print("Foldline: bilingual signature and seven Windows icon sizes verified")


if __name__ == "__main__":
    main()
