"""Unpack a local build into an unrelated Unicode path and exercise the bundled runtime."""

from __future__ import annotations

import argparse
import ctypes
import json
import os
import struct
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

from scripts.release.package_windows import ICON, ICON_ID, ROOT, sha256


def verify_icon(exe: Path, source: Path = ICON) -> None:
    """Read the actual Windows icon group without executing the binary."""
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    pointer = ctypes.c_void_p
    kernel.LoadLibraryExW.argtypes = [ctypes.c_wchar_p, pointer, ctypes.c_uint32]
    kernel.LoadLibraryExW.restype = pointer
    kernel.FindResourceW.argtypes = [pointer, pointer, pointer]
    kernel.FindResourceW.restype = pointer
    kernel.SizeofResource.argtypes = [pointer, pointer]
    kernel.SizeofResource.restype = ctypes.c_uint32
    kernel.LoadResource.argtypes = [pointer, pointer]
    kernel.LoadResource.restype = pointer
    kernel.LockResource.argtypes = [pointer]
    kernel.LockResource.restype = pointer
    kernel.FreeLibrary.argtypes = [pointer]

    module = kernel.LoadLibraryExW(str(exe.resolve()), None, 0x02)  # LOAD_LIBRARY_AS_DATAFILE
    if not module:
        raise ctypes.WinError(ctypes.get_last_error())

    def resource(kind: int, number: int) -> bytes:
        entry = kernel.FindResourceW(module, number, kind)
        if not entry:
            raise ValueError(f"缺少图标资源 {kind}/{number}")
        length = kernel.SizeofResource(module, entry)
        data = kernel.LockResource(kernel.LoadResource(module, entry))
        if not data or not length:
            raise ctypes.WinError(ctypes.get_last_error())
        return ctypes.string_at(data, length)

    try:
        icon = source.read_bytes()
        group = resource(14, ICON_ID)  # RT_GROUP_ICON
        sizes = (16, 24, 32, 48, 64, 128, 256)
        header = struct.pack("<HHH", 0, 1, len(sizes))
        if group[:6] != header or icon[:6] != header:
            raise ValueError("应用图标的类型或图像数量不匹配")
        for i, size in enumerate(sizes):
            # An ICO's 32-bit image offset becomes a 16-bit RT_ICON resource ID.
            descriptor, offset = struct.unpack_from("<12sI", icon, 6 + 16 * i)
            embedded, number = struct.unpack_from("<12sH", group, 6 + 14 * i)
            if embedded != descriptor or descriptor[:2] != bytes([size % 256] * 2):
                raise ValueError(f"图标目录与原稿不符，尺寸 {size} px")
            length = int.from_bytes(descriptor[8:12], "little")
            if resource(3, number) != icon[offset : offset + length]:  # RT_ICON
                raise ValueError(f"图标内容与原稿不符，尺寸 {size} px")
    finally:
        kernel.FreeLibrary(module)


def module_command(module: str, *arguments: str) -> list[str]:
    """Run a repository script by module name from the extracted archive directory."""
    return [
        sys.executable,
        "-u",
        "-c",
        "import sys; sys.path.insert(0, sys.argv.pop(1)); "
        f"from {module} import main; main()",
        str(ROOT),
        *arguments,
    ]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--all", action="store_true")
    parser.add_argument("--browser", action="store_true")
    parser.add_argument("--check-icon", action="store_true", help="逐尺寸核对程序内嵌的白瓷图标")
    parser.add_argument("--captures", type=Path, help="Capture documentation from the unpacked app")
    args = parser.parse_args()
    archive = args.archive.resolve()
    expected = archive.with_suffix(".zip.sha256").read_text().split()[0]
    assert sha256(archive) == expected, "Archive digest mismatch"
    with tempfile.TemporaryDirectory(prefix="GFP 独立验收 ") as tmp:
        parent = Path(tmp)
        folder = parent / archive.stem
        with zipfile.ZipFile(archive) as z:
            for name in z.namelist():
                path = (parent / name).resolve()
                assert path.is_relative_to(folder) and ".gfp" not in path.parts
            z.extractall(parent)
        exe = folder / "gfp-studio.exe"
        assert (folder / "screenshots/volume.png").read_bytes().startswith(b"\x89PNG")
        if args.check_icon:
            verify_icon(exe)
            print("Foldline icon verified at all seven sizes", flush=True)
        env = os.environ.copy()
        for key in ("GFP_PYTHON", "GFP_WORKSPACE", "VIRTUAL_ENV", "PYTHONPATH", "PYTHONHOME"):
            env.pop(key, None)
        system = Path(os.environ["SYSTEMROOT"])
        env["PATH"] = os.pathsep.join((str(system / "System32"), str(system)))
        info = json.loads(
            subprocess.check_output([exe, "doctor"], cwd=parent, env=env, timeout=120)
        )
        assert info["status"] == "ok"
        assert Path(info["python"]) == folder / "runtime/python.exe"
        print("Relocated runtime", info["engine"], flush=True)
        req = json.loads((folder / "comparison.json").read_text())
        proc = ["--workspace", parent / "论文数据"]
        job = json.loads(
            subprocess.check_output(
                [exe, *proc, "render", folder / "comparison.json"],
                cwd=parent,
                env=env,
                timeout=150,
            )
        )
        assert req.items() <= job["config"].items() and not job["report"]["warnings"]
        manifest = parent / "论文数据" / "exports" / job["id"] / "manifest.json"
        again = json.loads(
            subprocess.check_output(
                [exe, *proc, "render", manifest],
                cwd=parent,
                env=env,
                timeout=150,
            )
        )
        assert job["id"] != again["id"]
        assert job["report"]["metadata"] == again["report"]["metadata"]
        print("Replayed four-panel example in workspace with non-ASCII name", flush=True)
        verify = module_command(
            "scripts.verify.verify_studio",
            "--bin",
            str(exe),
            "--python",
            "auto",
        )
        if args.all:
            verify.append("--all")
        if args.browser or args.captures:
            verify.append("--browser")
        if args.captures:
            verify.extend(["--captures", args.captures.resolve()])
        subprocess.run(verify, cwd=parent, env=env, check=True)
        for script in ("verify_imports.py", "verify_volumes.py"):
            if script == "verify_volumes.py" and not args.all:
                continue
            module = f"scripts.verify.{script.removesuffix('.py')}"
            inputs = module_command(
                module,
                "--bin",
                str(exe),
                "--python",
                "auto",
            )
            if args.browser or args.captures:
                inputs.append("--browser")
            subprocess.run(inputs, cwd=parent, env=env, check=True)
            if script == "verify_volumes.py":
                for option in ("--crossline", "--time-slice"):
                    subprocess.run([*inputs, option], cwd=parent, env=env, check=True)
    print("Portable archive verified")


if __name__ == "__main__":
    main()
