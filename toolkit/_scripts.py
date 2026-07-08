"""Load helpers from scripts/ (dev and PyInstaller bundle)."""

from __future__ import annotations

import sys
from pathlib import Path


def scripts_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys._MEIPASS) / "scripts"  # type: ignore[attr-defined]
    return Path(__file__).resolve().parent.parent / "scripts"


def ensure_scripts_path() -> Path:
    directory = scripts_dir()
    path = str(directory)
    if path not in sys.path:
        sys.path.insert(0, path)
    return directory
