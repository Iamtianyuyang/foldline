"""Shared interpreter selection for scripts that start GFP Studio."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path


def _interpreter(value: str) -> Path | None:
    # A POSIX virtualenv uses a symlink. Resolving it bypasses the environment's pyvenv.cfg.
    return None if value == "auto" else Path(value).absolute()


def add_python_argument(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--python",
        type=_interpreter,
        default=sys.executable,
        help="Path to the Python interpreter, or auto for the portable runtime",
    )
