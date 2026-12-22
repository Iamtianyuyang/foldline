"""从合成地震体录制本机 NPY 剖面与 SEG-Y 时间切片操作，复核最终快照。"""

from __future__ import annotations

import argparse
import os
import shutil
import tempfile
from pathlib import Path

import numpy as np
from playwright.sync_api import expect, sync_playwright

from scripts.lib.studio_runtime import add_python_argument
from scripts.release.record_demo import FPS, SIZE, Recording, ffmpeg
from scripts.verify.verify_studio import server
from scripts.verify.volume_samples import example_cube, write_data


def record_plane(rec, folder, cube, url, time_slice):
    p = rec.page
    key = "seismic_time_slice" if time_slice else "seismic_section"
    name = "合成地震体.sgy" if time_slice else "合成地震体.npy"
    p.goto(url + "#plot/" + key)
    rec.ready()
    rec.pause(1.3)
    rec.click(p.locator("#tab-data"))
    rec.pause(0.5)
    rec.click(p.get_by_text("我的数据", exact=True))
    rec.pause(0.45)
    rec.click(p.locator("[data-import]"))
    rec.pause(0.65)
    rec.click(p.locator("#volume-mode"))
    inbox = p.locator("[name=inbox]")
    expect(inbox).to_be_visible()
    rec.pause(1.2)
    rec.target(inbox)
    inbox.select_option(name)

    def enter(field, value):
        el = p.locator(f"input[name={field}]")
        rec.click(el)
        el.fill(value)
        rec.pause(0.45)

    if time_slice:
        expect(p.locator("[name=endian]")).to_have_value("big")
        rec.pause(1)
        enter("shape", "11, 301, 801")
        axis = p.locator("[name=axis]")
        rec.target(axis)
        axis.select_option("2")
        rec.pause(0.65)
        enter("index", "600")
    else:
        expect(p.locator("[name=index]")).to_have_value("5")
    rec.pause(1)
    rec.click(p.locator("#preview-slice"))
    expect(p.locator("#plane-image")).to_be_visible(timeout=30000)
    expect(p.locator("#plane-stats")).to_contain_text("第 0 行在" + ("下" if time_slice else "上"))
    rec.pause(2.15)
    rec.click(p.locator("#send"))
    expect(p.locator("#modal")).to_be_hidden(timeout=20000)
    expect(p.locator('[name="file-0"] option:checked')).to_contain_text(name)
    dataset = p.locator('[name="file-0"]').input_value()
    snapshot = np.load(folder / "data" / dataset / "input.npy", allow_pickle=False)
    np.testing.assert_array_equal(snapshot, cube[:, 600, :] if time_slice else cube[5])
    rec.pause(1.1)
    enter("dx", "0.02")
    enter("dy", "0.15" if time_slice else "0.002")
    enter("x0", "0")
    enter("y0", "0")
    rec.ready()
    rec.pause(2.3)
    rec.click(p.locator("#panel-toggle"))
    expect(p.locator("#inspector")).to_be_hidden()
    rec.move(1255, 797)
    rec.pause(2.5)


def run(binary, python, output):
    with tempfile.TemporaryDirectory(prefix="Foldline 三维演示 ") as tmp:
        work = Path(tmp)
        folder, frames = work / "studio", work / "frames"
        frames.mkdir()
        with server(binary, folder, python) as (url, client), sync_playwright() as pw:
            cube = example_cube(client)
            write_data(work, cube)
            for ext in ("npy", "sgy"):
                shutil.copyfile(work / f"foldline.{ext}", folder / "inbox" / f"合成地震体.{ext}")
            browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM_BIN"))
            print("Chromium", browser.version, flush=True)
            total = 0
            for time_slice in (False, True):
                page = browser.new_page(viewport={"width": SIZE[0], "height": SIZE[1]})
                errors = []
                page.on("pageerror", errors.append)
                rec = Recording(page, frames)
                rec.count = total
                try:
                    record_plane(rec, folder, cube, url, time_slice)
                    assert not errors, errors
                finally:
                    page.close()
                total = rec.count
                print("SEG-Y" if time_slice else "NPY", total, "frames so far", flush=True)
            browser.close()
        movie = work / "volume.mp4"
        ffmpeg(
            "-framerate", str(FPS), "-i", frames / "%05d.png",
            "-c:v", "libx264", "-crf", "15", "-pix_fmt", "yuv420p",
            "-threads", "4", "-movflags", "+faststart", movie,
        )
        output.parent.mkdir(parents=True, exist_ok=True)
        with output.open("xb") as dest, movie.open("rb") as source:
            shutil.copyfileobj(source, dest)
        print(output.name, total / FPS, "seconds")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--bin", type=Path, default="target/debug/gfp-studio" + (".exe" if os.name == "nt" else "")
    )
    add_python_argument(parser)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.out.suffix.lower() != ".mp4" or args.out.exists():
        parser.error("请另选一个未使用的 MP4 路径")
    run(args.bin.resolve(), args.python, args.out)
