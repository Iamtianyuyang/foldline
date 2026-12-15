"""Unpack a local build into an unrelated Unicode path and exercise the bundled runtime."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

from package_windows import ROOT, sha256


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--all", action="store_true")
    parser.add_argument("--browser", action="store_true")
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
        verify = [
            sys.executable,
            "-u",
            ROOT / "scripts/verify_studio.py",
            "--bin",
            exe,
            "--python",
            "auto",
        ]
        if args.all:
            verify.append("--all")
        if args.browser or args.captures:
            verify.append("--browser")
        if args.captures:
            verify.extend(["--captures", args.captures.resolve()])
        subprocess.run(verify, cwd=parent, env=env, check=True)
    print("Portable archive verified")


if __name__ == "__main__":
    main()
