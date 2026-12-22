"""Bind documentation screenshots to the UI and the acceptance scenario that produced them."""

from __future__ import annotations

import hashlib
import json
import struct
from pathlib import Path

DESKTOP = (1440, 900)
VIEWPORTS = {
    "gallery": DESKTOP,
    "comparison": DESKTOP,
    "residuals": DESKTOP,
    "profile": DESKTOP,
    "workbench": DESKTOP,
    "volume": DESKTOP,
    "spectrum": DESKTOP,
    "export": DESKTOP,
    "mobile": (390, 844),
    "workbench-mobile": (390, 844),
}


def source_digest(root: Path, scenario: str = "verify/verify_browser.py") -> str:
    """Keep the hash identical on LF and CRLF checkouts, without touching binary assets."""
    sources = [
        root / "scripts" / scenario,
        root / "src/geophysics_forward_plotting/version.txt",
        root / "src/geophysics_forward_plotting/studio/catalog.json",
        *(root / "web").rglob("*"),
    ]
    digest = hashlib.sha256()
    for path in sorted(sources, key=lambda p: p.relative_to(root).as_posix()):
        if not path.is_file() or path.name.startswith("."):
            continue
        data = path.read_bytes()
        if path.suffix in {".html", ".css", ".js", ".svg", ".json", ".py", ".txt"}:
            data = data.replace(b"\r\n", b"\n")
        digest.update(path.relative_to(root).as_posix().encode() + b"\0")
        digest.update(hashlib.sha256(data).digest())
    return digest.hexdigest()


def manifest(root: Path, version: str, images: dict[str, bytes]) -> dict:
    if not version or images.keys() != VIEWPORTS.keys():
        raise ValueError("缺少 Chromium 版本或浏览器截图不完整")
    files = {}
    for name, size in VIEWPORTS.items():
        data = images[name]
        if len(data) < 24 or not data.startswith(b"\x89PNG\r\n\x1a\n\0\0\0\rIHDR"):
            raise ValueError(f"{name}.png 不是有效的 PNG 截图")
        if struct.unpack(">II", data[16:24]) != size:
            raise ValueError(f"{name}.png 的尺寸应为 {size[0]} × {size[1]}")
        files[name + ".png"] = {
            "width": size[0],
            "height": size[1],
            "sha256": hashlib.sha256(data).hexdigest(),
        }
    return {
        "command": "python -m scripts.verify.verify_studio --browser --captures docs/screenshots",
        "chromium": version,
        "data": "工作台合成示例",
        "ui_and_scenario_sha256": source_digest(root),
        "files": files,
    }


def write_captures(folder: Path, version: str, images: dict[str, bytes]) -> None:
    """Write only after the complete browser test and all capture checks have passed."""
    record = manifest(Path(__file__).resolve().parents[2], version, images)
    folder.mkdir(parents=True, exist_ok=True)
    for name, data in images.items():
        (folder / (name + ".png")).write_bytes(data)
    (folder / "manifest.json").write_text(
        json.dumps(record, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n"
    )


def check_captures(root: Path) -> None:
    folder = root / "docs/screenshots"
    record = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    images = {p.stem: p.read_bytes() for p in folder.glob("*.png")}
    if not isinstance(record, dict) or record != manifest(root, record.get("chromium", ""), images):
        raise ValueError("界面、验收流程或图片与截图记录不符，请重新执行浏览器采集")


def demo_manifest(root: Path, folder: Path, version: str) -> dict:
    files = {}
    for name in ("compare.gif", "publish.gif"):
        data = (folder / name).read_bytes()
        if not data.startswith(b"GIF89a") or b"NETSCAPE2.0" not in data:
            raise ValueError(f"{name} 应为循环演示动图")
        width, height = struct.unpack("<HH", data[6:10])
        if (width, height) != (1280, 800):
            raise ValueError(f"{name} 的演示尺寸不符合录制设置")
        files[name] = {
            "width": width,
            "height": height,
            "sha256": hashlib.sha256(data).hexdigest(),
        }
    return {
        "command": "python -m scripts.release.record_demo",
        "chromium": version,
        "data": "工作台合成示例，显示鼠标指示，压缩等待时间",
        "ui_and_scenario_sha256": source_digest(root, "release/record_demo.py"),
        "files": files,
    }


def check_demos(root: Path) -> None:
    folder = root / "docs/demos"
    record = json.loads((folder / "manifest.json").read_text("utf-8"))
    if not isinstance(record, dict) or not record.get("chromium"):
        raise ValueError("缺少浏览器录制版本")
    if record != demo_manifest(root, folder, record["chromium"]):
        raise ValueError("动图或录制流程已变化，请重新录制并复核")
