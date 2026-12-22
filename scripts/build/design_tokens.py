"""Compile the GFP Studio design front matter into the stylesheet shipped with Rust."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
WEB = ROOT / "web"
CSS = WEB / "assets/css/tokens.css"
BRAND = ROOT / "output/brand/foldline-porcelain.png"
SYMBOL = BRAND.with_name("foldline-symbol.svg")
FAVICON = WEB / "assets/media/mark.svg"
MARK = WEB / "assets/media/porcelain.png"
SIDECAR = ROOT / ".impeccable/design.json"


def design():
    _, front, _ = (ROOT / "DESIGN.md").read_text("utf-8").split("---\n", 2)
    return yaml.safe_load(front)


def rem(value):
    if not re.fullmatch(r"\d+px", value):
        raise ValueError(f"Expected whole CSS pixels, got {value!r}")
    return f"{int(value[:-2]) / 16:g}rem"


def css(d):
    result = [
        "/* Generated from DESIGN.md by scripts/build/design_tokens.py. */",
        ":root {",
    ]
    for key, value in d["colors"].items():
        result.append(f"  --{key}: {value};")
    for section, prefix in (("rounded", "radius"), ("spacing", "space")):
        for key, value in d[section].items():
            result.append(f"  --{prefix}-{key}: {rem(value)};")
    for key, t in d["typography"].items():
        size = rem(t["fontSize"])
        result.append(
            f"  --type-{key}: {t['fontWeight']} {size}/{t['lineHeight']} {t['fontFamily']};"
        )
        if t["letterSpacing"] != "0em":
            result.append(f"  --tracking-{key}: {t['letterSpacing']};")
    for key, component in d["components"].items():
        for prop in ("height", "width", "size"):
            if prop in component:
                result.append(f"  --{key}-{prop}: {rem(component[prop])};")
    return "\n".join(result + ["}", ""])


def luminance(value):
    def channel(raw):
        c = raw / 255
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4

    rgb = bytes.fromhex(value.removeprefix("#"))
    return sum(channel(v) * k for v, k in zip(rgb, (0.2126, 0.7152, 0.0722), strict=True))


def favicon(d):
    """The monochrome mark must keep its shape even at 16 px."""
    source = SYMBOL.read_text("utf-8")
    colors = d["colors"]
    return source.replace(
        '  <path fill="currentColor"',
        f'  <rect x="1" y="1" width="98" height="98" rx="24" fill="{colors["paper"]}" '
        f'stroke="{colors["hair"]}" stroke-width="2"/>\n'
        f'  <path fill="{colors["ink"]}"',
    )


def check(d):
    issues = []
    if not CSS.is_file() or CSS.read_text("utf-8") != css(d):
        issues.append("Stale web/assets/css/tokens.css. Run python -m scripts.build.design_tokens")
    if not MARK.is_file() or MARK.read_bytes() != BRAND.read_bytes():
        issues.append("The white porcelain app mark must match the approved master")
    if not FAVICON.is_file() or FAVICON.read_text("utf-8") != favicon(d):
        issues.append("Stale Foldline favicon. Run python -m scripts.build.design_tokens")
    page = (WEB / "index.html").read_text("utf-8")
    for asset in ("css/tokens.css", "media/porcelain.png", "media/mark.svg"):
        if f'/assets/{asset}"' not in page:
            issues.append(f"Missing app asset /assets/{asset}")
    meta = json.loads(SIDECAR.read_text("utf-8"))
    for section, name in (("colors", "colorMeta"), ("typography", "typographyMeta")):
        if set(d[section]) != set(meta["extensions"][name]):
            issues.append(f"Update {name} in {SIDECAR.name}")
    manual = (ROOT / "DESIGN.md").read_text("utf-8").split("---\n", 2)[2]
    for role, spec in d["typography"].items():
        size = int(spec["fontSize"][:-2])
        line_height = round(size * spec["lineHeight"])
        tracking = spec["letterSpacing"] if spec["letterSpacing"] != "0em" else "0"
        row = f"`{role}` | {size} / {line_height} | {spec['fontWeight']} | {tracking} |"
        if row not in manual:
            issues.append(f"Update the typography table in DESIGN.md for {role}")
        if size < 12 or line_height < size:
            issues.append(f"Invalid type size or line height for {role}")
    for section in ("spacing", "rounded"):
        for key, spec in d[section].items():
            if int(spec[:-2]) % 4:
                issues.append(f"{section}.{key} must be a multiple of 4px")
    for item in meta["components"]:
        if item["refersTo"] not in d["components"]:
            issues.append(f"Unknown sample {item['refersTo']}")
    for name, value in d["colors"].items():
        if f"`{name}` | `{value.upper()}` |" not in manual:
            issues.append(f"Update the palette table in DESIGN.md for {name}")
        r, g, b = bytes.fromhex(value[1:])
        if name != "red" and max(r, g, b) - min(r, g, b) > 10:
            issues.append(f"{name} must be a neutral, see DESIGN.md")
    for fg in ("ink", "text", "primary", "deep", "muted", "red", "focus", "border"):
        for bg in ("paper", "ground", "wash"):
            if fg == "border" and bg == "wash":
                continue
            ratio = (luminance(d["colors"][bg]) + 0.05) / (luminance(d["colors"][fg]) + 0.05)
            if ratio < (3 if fg in ("focus", "border") else 4.5):
                issues.append(f"Insufficient contrast {fg} on {bg} ({ratio:.2f})")
    # Data rendered into an image uses a separate scientific palette.
    styles = {p: p.read_text("utf-8") for p in WEB.rglob("*.css") if p != CSS}
    combined = "\n".join(styles.values())
    defined = set(re.findall(r"(--[\w-]+)\s*:", css(d) + combined))
    for missing in sorted(set(re.findall(r"var\((--[\w-]+)", combined)) - defined):
        issues.append(f"Undefined CSS variable {missing}")
    queries = set(re.findall(r"@media \((?:min|max)-width:\s*([\d.]+em)\)", combined))
    if queries != {bp["value"] for bp in meta["extensions"]["breakpoints"]}:
        issues.append("Breakpoint values differ between front end and design metadata")
    allowed_fonts = {f"var(--type-{key})" for key in d["typography"]}
    color_properties = re.compile(
        r"(?:^|[;{\s])(?:background(?:-color)?|color|fill|stroke|border-color|outline-color)"
        r"\s*:\s*([a-zA-Z-]+)"
    )
    for path, contents in styles.items():
        for line_no, line in enumerate(contents.splitlines(), 1):
            if re.search(r"(?:^|[;{\s])(?:font-(?:size|family)|line-height)\s*:", line):
                issues.append(f"{path.name}:{line_no} use a full typography role")
            for font in re.findall(r"(?<![-\w])font\s*:\s*([^;}]+)", line):
                font = font.strip()
                if font != "inherit" and font not in allowed_fonts:
                    issues.append(f"{path.name}:{line_no} unregistered font {font}")
            for value in color_properties.findall(line):
                if value not in {
                    "var",
                    "inherit",
                    "currentColor",
                    "transparent",
                    "none",
                    "radial-gradient",
                }:
                    issues.append(f"{path.name}:{line_no} use a palette variable for {value}")
            for color in re.findall(r"#([a-fA-F0-9]{3,8})\b", line):
                if len(color) != 8 or len(set(bytes.fromhex(color[:6]))) != 1:
                    issues.append(f"{path.name}:{line_no} use palette variable for #{color}")
    if issues:
        raise SystemExit("\n".join(issues))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="check only, without writing files")
    args = parser.parse_args()
    d = design()
    if not args.check:
        CSS.write_text(css(d), encoding="utf-8", newline="\n")
        MARK.write_bytes(BRAND.read_bytes())
        FAVICON.write_text(favicon(d), encoding="utf-8", newline="\n")
    check(d)
    print(f"GFP Studio: {len(d['typography'])} type roles, neutral palette and assets verified")


if __name__ == "__main__":
    main()
