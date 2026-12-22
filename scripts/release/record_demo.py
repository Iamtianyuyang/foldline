"""Record the running workbench. Playback pauses are paced for reading, not benchmarking."""

from __future__ import annotations

import argparse
import json
import math
import os
import shutil
import subprocess
import tempfile
import zipfile
from pathlib import Path

from playwright.sync_api import Locator, Page, expect, sync_playwright

from scripts.lib.studio_runtime import add_python_argument
from scripts.release.release_version import ROOT, read_version
from scripts.release.screenshot_manifest import demo_manifest
from scripts.verify.verify_studio import ok, server

FPS = 20
SIZE = (1440, 900)

# Headless Chromium omits the system cursor from screenshots. Show the actual pointer
# coordinates and a short click pulse. Never replace the application's controls or data.
POINTER = """([x, y, radius]) => {
  const parent = document.querySelector('dialog[open]') || document.body;
  let cursor = document.getElementById('recording-pointer');
  if (!cursor) {
    cursor = document.createElement('div');
    cursor.id = 'recording-pointer';
    cursor.setAttribute('aria-hidden', 'true');
    cursor.style.cssText = 'position:fixed;z-index:2147483647;pointer-events:none;' +
        'height:1px;width:1px;overflow:visible;left:0;top:0';
    cursor.innerHTML = '<svg viewBox="-30 -30 60 60" width="60" height="60" ' +
      'style="position:absolute;width:60px;height:60px;left:-30px;top:-30px;overflow:visible">' +
      '<circle fill="none" stroke="#252528" stroke-width="3"/>' +
      '<path d="M0 0L1 23L7 17L11 26L16 24L12 15L21 15Z" fill="#161618" ' +
      'stroke="#fff" stroke-linejoin="round" stroke-width="1.8"/></svg>';
  }
  if (cursor.parentElement !== parent) parent.append(cursor);
  cursor.style.transform = 'none';
  const origin = cursor.getBoundingClientRect();
  cursor.style.transform = 'translate('+(x-origin.x)+'px,'+(y-origin.y)+'px)';
  const pulse = cursor.querySelector('circle');
  pulse.setAttribute('r', radius);
  pulse.setAttribute('opacity', 1-radius/29);
}"""


def smooth(progress: float) -> float:
    return progress * progress * (3 - 2 * progress)


class Recording:
    def __init__(self, page: Page, frames: Path):
        self.page = page
        self.frames = frames
        self.x, self.y = 210, 196
        self.count = 0

    def capture(self, seconds: float = 0, radius: int = 0):
        self.page.evaluate(POINTER, [self.x, self.y, radius])
        path = self.frames / f"{self.count:05}.png"
        self.page.screenshot(path=path, animations="disabled", caret="hide")
        self.count += 1
        for _ in range(round(seconds * FPS) - 1):
            duplicate = self.frames / f"{self.count:05}.png"
            try:
                os.link(path, duplicate)
            except OSError:
                shutil.copyfile(path, duplicate)
            self.count += 1

    def pause(self, seconds: float):
        self.page.evaluate("""async () => {
            await document.fonts.ready;
            await Promise.all(Array.from(document.images)
              .filter(i=>i.clientWidth && i.getBoundingClientRect().top<innerHeight)
              .map(i=>i.decode()));
        }""")
        self.capture(seconds)

    def ready(self):
        expect(self.page.locator("#export")).to_be_enabled(timeout=60000)
        expect(self.page.locator("#overlay")).to_be_hidden()
        expect(self.page.locator("#paper img")).to_be_visible()

    def move(self, x: float, y: float):
        start_x, start_y = self.x, self.y
        distance = math.hypot(x - start_x, y - start_y)
        length = max(6, min(16, int(distance / 73) + 6))
        for step in range(1, length + 1):
            u = smooth(step / length)
            self.x = round(start_x + (x - start_x) * u)
            self.y = round(start_y + (y - start_y) * u)
            self.page.mouse.move(self.x, self.y)
            self.capture()

    def target(self, field: Locator):
        bounds = field.bounding_box()
        assert bounds and 0 < bounds["y"] + bounds["height"] / 2 < SIZE[1], bounds
        self.move(bounds["x"] + bounds["width"] / 2, bounds["y"] + bounds["height"] / 2)
        assert field.evaluate(
            "(el,[x,y]) => el.contains(document.elementFromPoint(x,y))", [self.x, self.y]
        ), field
        for radius in (5, 10, 16, 22, 27):
            self.capture(radius=radius)

    def click(self, field: Locator):
        self.target(field)
        self.page.mouse.click(self.x, self.y)

    def choose(self, field: Locator, value: str):
        self.target(field)
        field.select_option(value)
        self.ready()
        expect(field).to_have_value(value)
        self.pause(0.85)

    def gallery(self, category: str, key: str):
        p = self.page
        expect(p.locator(".figure-item").first).to_be_visible()
        self.pause(1.25)
        self.click(p.locator(f'[data-category="{category}"]'))
        expect(p.locator("#heading")).to_have_text(category)
        self.pause(0.9)
        self.click(p.locator(f'.figure-item a[href="#plot/{key}"]'))
        self.ready()
        self.pause(1.75)

    def compare(self):
        p = self.page
        self.ready()
        self.pause(1.1)
        self.click(p.locator("nav a[href='#gallery']"))
        self.gallery("反演与评价", "multi_method_comparison")
        expect(p.locator("tbody tr")).to_have_count(3)
        self.click(p.locator("#measurements"))
        expect(p.locator("#measure-panel")).to_be_visible()
        self.pause(1.65)
        self.click(p.locator("#measurements"))
        self.pause(0.5)
        self.choose(p.locator("#residuals"), "signed")
        self.click(p.locator("input[name=profile]"))
        self.ready()
        expect(p.locator("input[name=profile_at]")).to_have_value("1.8")
        self.pause(1.05)
        self.click(p.get_by_text("查看残差图", exact=True))
        expect(p.locator("#modal")).to_contain_text("pred - ref")
        self.pause(2.45)
        self.click(p.locator("#close"))
        self.pause(0.4)
        self.click(p.get_by_text("查看曲线 · ", exact=False))
        expect(p.locator("#modal-title")).to_have_text("横向曲线与残差")
        self.pause(2.65)

    def publish(self):
        p = self.page
        self.ready()
        expect(p.locator(".plot-header h1")).to_have_text("单炮记录")
        self.pause(1.45)
        self.click(p.locator("#panel-toggle"))
        expect(p.locator("#inspector")).to_be_hidden()
        self.pause(0.7)
        self.click(p.locator("#expand"))
        expect(p.locator("#expand")).to_have_attribute("aria-pressed", "true")
        self.pause(1.2)
        self.click(p.locator("#zoomin"))
        expect(p.locator("#percent")).to_have_text("120%")
        self.pause(0.65)
        self.click(p.locator("#fit"))
        self.pause(0.4)
        self.click(p.locator("#expand"))
        self.click(p.locator("#panel-toggle"))
        expect(p.locator("#inspector")).to_be_visible()
        self.pause(0.6)
        self.choose(p.locator("#palette"), "gray")
        self.click(p.locator("input[name=svg]"))
        self.ready()
        expect(p.locator("input[name=svg]")).to_be_checked()
        expect(p.locator("#dpi")).to_have_value("600")
        self.pause(0.85)
        self.click(p.locator("#export"))
        expect(p.locator("#modal-title")).to_have_text("图件已导出", timeout=60000)
        expect(p.locator(".success-preview")).to_be_visible()
        self.pause(1.65)
        with p.expect_download() as download:
            self.click(p.get_by_text("下载完整 ZIP", exact=True))
        with zipfile.ZipFile(download.value.path()) as archive:
            assert archive.testzip() is None
            assert {"figure.svg", "figure.pdf", "figure.png", "manifest.json"} <= set(
                archive.namelist()
            )
        self.pause(1.15)


def ffmpeg(*args):
    subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-y", *args], check=True)


def encode(frames: Path, name: str):
    """GIF for the project home, full-resolution H.264 for the release."""
    source = ["-framerate", str(FPS), "-i", frames / "%05d.png"]
    palette = frames / "palette.png"
    scale = "scale=1280:800:flags=lanczos"
    ffmpeg(*source, "-vf", f"{scale},palettegen", "-frames:v", "1", palette)
    ffmpeg(
        *source,
        "-i",
        palette,
        "-lavfi",
        f"[0:v]{scale}[scaled];[scaled][1:v]paletteuse=dither=none:diff_mode=rectangle",
        "-loop",
        "0",
        frames.parent / f"{name}.gif",
    )
    ffmpeg(
        *source,
        "-c:v",
        "libx264",
        "-crf",
        "15",
        "-pix_fmt",
        "yuv420p",
        "-threads",
        "4",
        frames.parent / f"{name}.mp4",
    )


def run(binary: Path, python: Path | None, media: Path, dest: Path):
    with tempfile.TemporaryDirectory(prefix="GFP 演示 ") as folder:
        work = Path(folder)
        with server(binary, work / "workspace", python) as (url, client), sync_playwright() as pw:
            info = ok(client.get("status")).json()["engine"]
            assert info["gfp"] == read_version()
            browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM_BIN"))
            version = browser.version
            print("Recording", version, info, flush=True)
            for name in ("compare", "publish"):
                directory = work / name
                directory.mkdir()
                page = browser.new_page(viewport={"width": SIZE[0], "height": SIZE[1]})
                errors = []
                page.on("pageerror", errors.append)
                page.goto(url, wait_until="networkidle")
                recording = Recording(page, directory)
                try:
                    getattr(recording, name)()
                    assert not errors, errors
                except Exception:
                    (ROOT / "build").mkdir(exist_ok=True)
                    page.screenshot(path=ROOT / "build/demo-error.png")
                    raise
                finally:
                    page.close()
                print(name, recording.count / FPS, "seconds", flush=True)
            browser.close()

        for name in ("compare", "publish"):
            encode(work / name, name)
            print(name, (work / f"{name}.gif").stat().st_size, "bytes", flush=True)
        (work / "clips.txt").write_text("file 'compare.mp4'\nfile 'publish.mp4'\n", "ascii")
        movie = f"GFP-Studio-{read_version()}-demo.mp4"
        ffmpeg(
            "-f",
            "concat",
            "-i",
            work / "clips.txt",
            "-c",
            "copy",
            "-movflags",
            "+faststart",
            work / movie,
        )
        dest.mkdir(parents=True, exist_ok=True)
        media.mkdir(parents=True, exist_ok=True)
        for name in ("compare.gif", "publish.gif"):
            shutil.copyfile(work / name, dest / name)
        record = demo_manifest(ROOT, dest, version)
        (dest / "manifest.json").write_text(
            json.dumps(record, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n"
        )
        shutil.copyfile(work / movie, media / movie)
        print(media / movie, flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "--bin",
        type=Path,
        default=ROOT / "target/release" / ("gfp-studio.exe" if os.name == "nt" else "gfp-studio"),
    )
    add_python_argument(cli)
    cli.add_argument("--out", type=Path, default=ROOT / "build" / "demo-preview")
    cli.add_argument("--demos", type=Path, default=ROOT / "docs/demos")
    args = cli.parse_args()
    run(args.bin.resolve(), args.python, args.out, args.demos)
