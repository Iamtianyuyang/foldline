"""Validate the public desktop version against the two normalized package versions."""

from __future__ import annotations

import argparse
import re
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VERSION_FILE = Path("src/geophysics_forward_plotting/version.txt")


def package_version(public: str) -> str:
    """0.2.0 starts the series. Public maintenance tags use four digits, starting at 0001."""
    match = re.fullmatch(r"(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[0-9]{4})", public)
    if not match or match[3] == "0000":
        raise ValueError(f"版本 {public!r} 应以 .0 开始，维护版使用 .0001 至 .9999")
    return f"{match[1]}.{match[2]}.{int(match[3])}"


def next_patch(public: str) -> str:
    series, patch = package_version(public).rsplit(".", 1)
    if int(patch) >= 9999:
        raise ValueError("四位更新号已用完，等待用户明确指定新的版本系列")
    return f"{series}.{int(patch) + 1:04d}"


def read_version(root: Path = ROOT) -> str:
    public = (root / VERSION_FILE).read_text(encoding="ascii").strip()
    expected = package_version(public)
    for manifest, section in [("Cargo.toml", "package"), ("pyproject.toml", "project")]:
        actual = tomllib.loads((root / manifest).read_text("utf-8"))[section]["version"]
        if actual != expected:
            raise ValueError(f"{manifest} 的版本应为 {expected}，对应公开版本 {public}")
    return public


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--next", action="store_true", help="只显示下一维护版，不修改任何文件")
    args = parser.parse_args()
    version = read_version()
    print(next_patch(version) if args.next else version)
