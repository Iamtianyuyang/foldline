"""Build a portable, offline Windows x64 application, without the developer's venv."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import urllib.request
from importlib import metadata
from pathlib import Path

from scripts.release.release_version import read_version

ROOT = Path(__file__).resolve().parents[2]
VERSION = read_version(ROOT)
ICON = ROOT / "output/brand/foldline.ico"
ICON_ID = 1
LICENSES = {
    "gpl-3.0": "3972dc9744f6499f0f9b2dbf76696f2ae7ad8af9b23dde66d6af86c9dfb36986",
    "lgpl-3.0": "e3a994d82e644b03a792a930f574002658412f62407f5fee083f2555c5f23118",
}


def sha256(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def build_runtime(dest: Path, work: Path, light: bool):
    base = Path(sys.base_prefix)
    if (
        sys.platform != "win32"
        or sys.maxsize < 2**32
        or sys.version_info[:2] != (3, 12)
        or not (base / "BUILD").is_file()
    ):
        raise SystemExit("Use a uv-managed standalone Windows x64 CPython 3.12 to run this script.")
    venv = work / "env"
    env = dict(os.environ, UV_PROJECT_ENVIRONMENT=str(venv))
    env.pop("VIRTUAL_ENV", None)
    command = [
        "uv",
        "sync",
        "--locked",
        "--no-dev",
        "--no-editable",
        # A release candidate can change without a version or pyproject change.
        "--reinstall-package",
        "geophysics-forward-plotting",
        "--extra",
        "studio",
        "--link-mode",
        "copy",
        "--python",
        str(base / "python.exe"),
    ]
    if not light:
        command.extend(("--extra", "cigvis"))
    subprocess.run(command, check=True, env=env, cwd=ROOT)
    dest.mkdir()
    for name in (
        "python.exe",
        "python3.dll",
        "python312.dll",
        "vcruntime140.dll",
        "vcruntime140_1.dll",
        "LICENSE.txt",
        "BUILD",
    ):
        shutil.copyfile(base / name, dest / name)
    shutil.copytree(
        base / "DLLs",
        dest / "DLLs",
        ignore=shutil.ignore_patterns("_test*", "_ctypes_test*", "_tkinter*", "tk86*", "tcl86*"),
    )
    # Copy stdlib separately. Never ship site-packages from the build interpreter.
    shutil.copytree(
        base / "Lib",
        dest / "Lib",
        ignore=shutil.ignore_patterns(
            "__pycache__",
            "site-packages",
            "*.pyc",
            "test",
            "tests",
            "tkinter",
            "turtledemo",
            "idlelib",
            "ensurepip",
        ),
    )
    packages = dest / "Lib" / "site-packages"
    shutil.copytree(
        venv / "Lib" / "site-packages",
        packages,
        ignore=shutil.ignore_patterns(
            "__pycache__",
            "*.pyc",
            "_virtualenv.*",
            "direct_url.json",
            "uv_cache.json",
            "uv_build.json",
            "uv_build_settings.json",
        ),
    )
    verify_sources(packages)
    return packages


def verify_sources(packages: Path, root: Path = ROOT):
    """Do not publish a cached wheel with an old renderer or bundled skill catalog."""
    module = "geophysics_forward_plotting"
    installed = packages / module
    for source, target in (
        (root / "src" / module, installed),
        (root / "skills", installed / "_agent_skills"),
    ):
        for path in source.rglob("*"):
            if path.is_file() and path.suffix in {".py", ".json", ".txt", ".md", ".yaml"}:
                copy = target / path.relative_to(source)
                if not copy.is_file() or path.read_bytes() != copy.read_bytes():
                    raise RuntimeError(f"Installed wheel differs from {path.relative_to(root)}")


def notices(dest, packages):
    directory = dest / "notices"
    directory.mkdir()
    cached = ROOT / "build" / "notices"
    cached.mkdir(exist_ok=True, parents=True)
    for name, digest in LICENSES.items():
        path = cached / (name + ".txt")
        if not path.is_file():
            with urllib.request.urlopen(
                "https://www.gnu.org/licenses/" + path.name, timeout=40
            ) as response:
                path.write_bytes(response.read())
        if sha256(path) != digest:
            raise RuntimeError(f"License checksum mismatch for {name}")
        shutil.copyfile(path, directory / path.name)
    data = json.loads(
        subprocess.check_output(
            [
                "cargo",
                "metadata",
                "--locked",
                "--format-version",
                "1",
                "--filter-platform",
                "x86_64-pc-windows-msvc",
            ],
            cwd=ROOT,
        )
    )
    crates = []
    for crate in data["packages"]:
        if not crate["source"]:
            continue
        path = Path(crate["manifest_path"]).parent
        folder = directory / "rust" / (crate["name"] + "-" + crate["version"])
        for p in path.iterdir():
            if p.name.lower().startswith(("license", "copying", "notice")) and p.is_file():
                folder.mkdir(exist_ok=True, parents=True)
                shutil.copyfile(p, folder / p.name)
        crates.append({k: crate[k] for k in ("name", "version", "license", "repository")})
    wheels = sorted(
        [
            {
                "name": d.name,
                "version": d.version,
                "source": f"https://pypi.org/project/{d.name}/" + d.version + "/",
            }
            for d in metadata.distributions(path=[str(packages)])
            if d.name != "geophysics-forward-plotting"
        ],
        key=lambda r: r["name"].lower(),
    )
    inventory = {
        "application": VERSION,
        "python": sys.version.split()[0],
        "python_build": (dest / "runtime" / "BUILD").read_text().strip(),
        "wheels": wheels,
        "rust": crates,
        "notes": [
            "Python license in runtime/LICENSE.txt. Wheel notices under runtime/Lib/site-packages.",
            "segyio from Equinor ASA, LGPL-3.0-or-later, https://github.com/equinor/segyio.",
            "The Python packages are separate, replaceable files. See the included GPL and LGPL.",
        ],
    }
    (directory / "dependencies.json").write_text(json.dumps(inventory, indent=2), "utf-8")


def resource_compiler() -> Path:
    """Use the developer prompt's SDK or the newest installed x64 compiler."""
    if compiler := shutil.which("rc.exe"):
        return Path(compiler).resolve()
    roots = []
    if sdk := os.environ.get("WINDOWSSDKDIR"):
        roots.append(Path(sdk))
    if programs := os.environ.get("PROGRAMFILES(X86)"):
        roots.append(Path(programs) / "Windows Kits/10")
    for root in roots:
        compilers = {
            tuple(map(int, p.parents[1].name.split("."))): p
            for p in (root / "bin").glob("*/x64/rc.exe")
            if all(part.isdigit() for part in p.parents[1].name.split("."))
        }
        if compilers:
            return compilers[max(compilers)].resolve()
    raise SystemExit("找不到 rc.exe，请安装 Windows SDK 或在开发者命令提示符中打包。")


def compile_icon() -> Path:
    # rc.exe only sees ASCII filenames, even on workstations with a Unicode path.
    folder = ROOT / "build/windows"
    folder.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        work = Path(tmp)
        shutil.copyfile(ICON, work / "app.ico")
        (work / "app.rc").write_text(f'{ICON_ID} ICON "app.ico"\n', encoding="ascii")
        subprocess.run([resource_compiler(), "/nologo", "app.rc"], cwd=work, check=True)
        compiled = work / "app.res"
        # Cargo fingerprints rustc arguments but not the contents of linker inputs.
        destination = folder / f"foldline-{sha256(compiled)}.res"
        compiled.replace(destination)
        return destination


def build_studio():
    """Keep source paths in Rust diagnostics independent of the build machine."""
    env = os.environ.copy()
    encoded = env.get("CARGO_ENCODED_RUSTFLAGS")
    flags = encoded.split("\x1f") if encoded else env.get("RUSTFLAGS", "").split()
    prefixes = {}
    for folder, label in ((Path.home(), "/build"), (ROOT, "/gfp")):
        for prefix in (str(folder), folder.as_posix()):
            prefixes[prefix] = label
    flags.extend(f"--remap-path-prefix={p}={alias}" for p, alias in prefixes.items())
    env["CARGO_ENCODED_RUSTFLAGS"] = "\x1f".join(flags)
    resource = compile_icon()
    command = ["cargo", "rustc", "--release", "--locked", "--bin", "gfp-studio"]
    subprocess.run([*command, "--", "-C", f"link-arg={resource}"], check=True, cwd=ROOT, env=env)
    exe = ROOT / "target/release/gfp-studio.exe"
    data = exe.read_bytes().lower()
    for prefix in prefixes:
        if any(prefix.encode(enc).lower() in data for enc in ("utf-8", "utf-16-le")):
            raise RuntimeError("Build path found in the release binary")
    return exe


def preview_launcher(folder: Path):
    """Keep a local preview independent from an already running release on port 8765."""
    path = folder.parent / (folder.name + ".cmd")
    with path.open("x", encoding="ascii", newline="\r\n") as out:
        out.write(
            "@echo off\n"
            "setlocal DisableDelayedExpansion\n"
            'pushd "%~dpn0" || exit /b 1\n'
            'set "GFP_PYTHON="\n'
            'set "launch=--open"\n'
            'if defined FOLDLINE_NO_OPEN set "launch="\n'
            '".\\gfp-studio.exe" serve --port 0 %launch%\n'
            'set "result=%ERRORLEVEL%"\n'
            "popd\n"
            "exit /b %result%\n"
        )
    return path


def package(output, light, preview=False):
    suffix = "-Foldline-preview" if preview else ""
    version = f"GFP-Studio-{VERSION}{suffix}-windows-x64" + ("-light" if light else "")
    output = output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    final = output / version
    archive = output / (version + ".zip")
    checksum = output / (version + ".zip.sha256")
    outputs = [final, archive, checksum]
    if preview:
        outputs.append(output / (version + ".cmd"))
    if any(p.exists() for p in outputs):
        raise SystemExit("Output already exists. Select a new --out directory.")
    exe = build_studio()
    with tempfile.TemporaryDirectory(dir=output, prefix="stage-") as work:
        work = Path(work)
        stage = work / version
        stage.mkdir()
        packages = build_runtime(stage / "runtime", work, light)
        shutil.copyfile(exe, stage / "gfp-studio.exe")
        shutil.copyfile(ROOT / "LICENSE", stage / "LICENSE")
        shutil.copyfile(ROOT / "docs/portable.txt", stage / "使用说明.txt")
        shutil.copyfile(ROOT / "output/pdf/gfp-design-standard.pdf", stage / "排版规范.pdf")
        for name in ("catalog.md", "catalog.csv", "studio.md", "mcp.md"):
            shutil.copyfile(ROOT / "docs" / name, stage / name)
        (stage / "screenshots").mkdir()
        shutil.copyfile(ROOT / "docs/screenshots/volume.png", stage / "screenshots/volume.png")
        for example in ("comparison.json", "spectrum.json"):
            shutil.copyfile(ROOT / "examples" / "studio" / example, stage / example)
        notices(stage, packages)
        env = os.environ.copy()
        env.pop("GFP_PYTHON", None)
        result = json.loads(
            subprocess.check_output(
                [stage / "gfp-studio.exe", "--workspace", work / "test", "doctor"],
                cwd=work,
                env=env,
                timeout=120,
            )
        )
        if Path(result["python"]) != stage / "runtime" / "python.exe":
            raise RuntimeError("Doctor selected a non-bundled renderer")
        if bool(result["engine"]["cigvis"]) == light:
            raise RuntimeError("CIGVis installation differs from requested packaging mode")
        print(result["engine"])
        zipped = Path(shutil.make_archive(str(work / "release"), "zip", work, version))
        stage.rename(final)
        zipped.rename(archive)
    checksum.write_text(f"{sha256(archive)}  {archive.name}\n", encoding="ascii")
    if preview:
        print(preview_launcher(final))
    print(f"{archive}  ({archive.stat().st_size / 2**20:.1f} MiB)")
    print(checksum.read_text().strip())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ROOT / "dist")
    parser.add_argument("--light", action="store_true", help="2D only, omit CIGVis")
    parser.add_argument("--preview", action="store_true", help="使用独立的 Foldline-preview 文件名")
    args = parser.parse_args()
    package(args.out, args.light, args.preview)
