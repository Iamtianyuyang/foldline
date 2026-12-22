"""Check the display version, package versions and provenance of the embedded Python code."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def release(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT))
    from scripts.release import release_version

    return release_version


def test_patch_number_never_rolls_the_series(release):
    assert release.next_patch("0.2.0") == "0.2.0001"
    assert release.next_patch("0.2.0099") == "0.2.0100"
    assert release.package_version("0.2.0001") == "0.2.1"
    assert release.package_version("0.2.0100") == "0.2.100"
    with pytest.raises(ValueError):
        release.next_patch("0.2.9999")
    for malformed in ("0.2.0000", "0.2.1", "0.2.00", "0.2.10000", "v0.2.0"):
        with pytest.raises(ValueError):
            release.package_version(malformed)


def test_application_and_package_versions_agree(release, tmp_path):
    from geophysics_forward_plotting import __version__

    assert release.read_version() == __version__
    source = tmp_path / release.VERSION_FILE
    source.parent.mkdir(parents=True)
    source.write_text("0.2.0032\n", encoding="ascii")
    cargo = tmp_path / "Cargo.toml"
    cargo.write_text('[package]\nversion = "0.2.32"\n', encoding="ascii")
    project = tmp_path / "pyproject.toml"
    project.write_text('[project]\nversion = "0.2.32"\n', encoding="ascii")
    assert release.read_version(tmp_path) == "0.2.0032"
    project.write_text('[project]\nversion = "0.2.31"\n', encoding="ascii")
    with pytest.raises(ValueError, match="pyproject.toml"):
        release.read_version(tmp_path)


def test_stale_wheel_rejected_even_at_same_version(monkeypatch, tmp_path):
    monkeypatch.syspath_prepend(str(ROOT))
    from scripts.release.package_windows import verify_sources

    packages = tmp_path / "packages"
    src = tmp_path / "src/geophysics_forward_plotting"
    installed = packages / src.name
    skill = tmp_path / "skills/example/SKILL.md"
    bundled = installed / "_agent_skills/example/SKILL.md"
    for folder in (src, installed, skill.parent, bundled.parent):
        folder.mkdir(parents=True)
    for folder in (src, installed):
        (folder / "version.txt").write_text("0.2.0", encoding="ascii")
    skill.write_text("current", encoding="ascii")
    bundled.write_text("old", encoding="ascii")
    with pytest.raises(RuntimeError, match="SKILL.md"):
        verify_sources(packages, tmp_path)
    bundled.write_text("current", encoding="ascii")
    verify_sources(packages, tmp_path)
    (src / "renderer.py").write_text("print(1)", encoding="ascii")
    with pytest.raises(RuntimeError, match="renderer.py"):
        verify_sources(packages, tmp_path)


def test_release_remaps_paths_and_checks_result(monkeypatch, tmp_path):
    monkeypatch.syspath_prepend(str(ROOT))
    from scripts.release import package_windows

    monkeypatch.setattr(package_windows, "ROOT", tmp_path)
    monkeypatch.setenv("CARGO_ENCODED_RUSTFLAGS", "-C\x1fdebuginfo=0")
    resource = tmp_path / "测试 图标.res"
    monkeypatch.setattr(package_windows, "compile_icon", lambda: resource)
    exe = tmp_path / "target/release/gfp-studio.exe"
    exe.parent.mkdir(parents=True)

    def check_command(command, *, check, cwd, env):
        assert check and cwd == tmp_path and "--locked" in command
        assert command[:2] == ["cargo", "rustc"]
        assert command[-3:] == ["--", "-C", f"link-arg={resource}"]
        flags = env["CARGO_ENCODED_RUSTFLAGS"].split("\x1f")
        assert flags[:2] == ["-C", "debuginfo=0"]
        assert f"--remap-path-prefix={tmp_path}=/gfp" in flags
        assert f"--remap-path-prefix={Path.home()}=/build" in flags

    monkeypatch.setattr(package_windows.subprocess, "run", check_command)
    exe.write_bytes(b"/gfp/studio/src/main.rs")
    assert package_windows.build_studio() == exe
    for encoding in ("utf-8", "utf-16-le"):
        exe.write_bytes(str(tmp_path).encode(encoding))
        with pytest.raises(RuntimeError, match="Build path"):
            package_windows.build_studio()


def test_windows_icon_resource_tracks_changes(monkeypatch, tmp_path):
    monkeypatch.syspath_prepend(str(ROOT))
    from scripts.release import package_windows as package

    monkeypatch.setattr(package, "ROOT", tmp_path)
    source = tmp_path / "品牌 图标.ico"
    monkeypatch.setattr(package, "ICON", source)
    monkeypatch.setattr(package.shutil, "which", lambda _: None)
    sdk = tmp_path / "Windows Kits"
    monkeypatch.setenv("WINDOWSSDKDIR", str(sdk))
    for version in ("10.0.9999.0", "10.0.26100.0"):
        compiler = sdk / "bin" / version / "x64/rc.exe"
        compiler.parent.mkdir(parents=True)
        compiler.touch()

    def simulate_compiler(command, *, check, cwd):
        assert check and command[0] == compiler.resolve()
        assert (cwd / "app.rc").read_text().strip() == f'{package.ICON_ID} ICON "app.ico"'
        (cwd / "app.res").write_bytes((cwd / "app.ico").read_bytes())

    monkeypatch.setattr(package.subprocess, "run", simulate_compiler)
    source.write_bytes(b"initial")
    first = package.compile_icon()
    assert first.is_file() and first == package.compile_icon()
    source.write_bytes(b"changed")
    assert first != package.compile_icon()


def test_preview_launcher_is_relative_and_keeps_existing_files(monkeypatch, tmp_path):
    monkeypatch.syspath_prepend(str(ROOT))
    from scripts.release.package_windows import preview_launcher

    folder = tmp_path / "预览 0.2.0001"
    folder.mkdir()
    path = preview_launcher(folder)
    assert path.name == folder.name + ".cmd"
    content = path.read_bytes()
    assert b'pushd "%~dpn0"' in content and b"serve --port 0 " in content
    assert b"--open" in content and b"\n" not in content.replace(b"\r\n", b"")
    with pytest.raises(FileExistsError):
        preview_launcher(folder)
    assert path.read_bytes() == content


def test_studio_scripts_keep_virtual_environment_interpreter(monkeypatch, tmp_path):
    monkeypatch.syspath_prepend(str(ROOT))
    from scripts.lib.studio_runtime import add_python_argument

    monkeypatch.chdir(tmp_path)
    link = Path(".venv/bin/python")
    link.parent.mkdir(parents=True)
    if os.name == "posix":
        link.symlink_to(sys.executable)
        assert link.absolute() != link.resolve()
    monkeypatch.setattr(sys, "executable", str(tmp_path / link))
    parser = argparse.ArgumentParser()
    add_python_argument(parser)
    assert parser.parse_args([]).python == tmp_path / link
    assert parser.parse_args(["--python", str(link)]).python == tmp_path / link
    assert parser.parse_args(["--python", "auto"]).python is None
