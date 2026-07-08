"""Project root selection and persistence (UI-agnostic)."""

from __future__ import annotations

import json
import os
from pathlib import Path

CONFIG_NAME = ".transcript_toolkit.json"


def config_path() -> Path:
    return Path.home() / CONFIG_NAME


def detect_default_project() -> Path | None:
    """Use repo root when launched from source."""
    candidates = [
        Path.cwd(),
        Path(__file__).resolve().parent.parent,
    ]
    seen: set[Path] = set()
    for candidate in candidates:
        resolved = candidate.resolve()
        if resolved in seen:
            continue
        seen.add(resolved)
        if validate_project(resolved):
            return resolved
    return None


def load_last_project() -> Path | None:
    env_root = os.environ.get("TRANSCRIPT_TOOLKIT_PROJECT")
    if env_root:
        candidate = Path(env_root).expanduser()
        if validate_project(candidate):
            return candidate.resolve()

    path = config_path()
    if path.is_file():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            root = Path(data.get("project_root", ""))
            if validate_project(root):
                return root.resolve()
        except (OSError, json.JSONDecodeError, TypeError):
            pass
    return detect_default_project()


def save_project(root: Path) -> None:
    config_path().write_text(
        json.dumps({"project_root": str(root.resolve())}, indent=2) + "\n",
        encoding="utf-8",
    )


def validate_project(root: Path) -> bool:
    root = root.resolve()
    return (root / "interviews").is_dir() and (root / "config").is_dir()


def set_project(path: str) -> Path | None:
    """Validate and persist a project path from a string (web/API use)."""
    root = Path(path).expanduser()
    if not validate_project(root):
        return None
    resolved = root.resolve()
    save_project(resolved)
    return resolved


def project_status(root: Path | None) -> dict:
    if root is None or not validate_project(root):
        return {
            "valid": False,
            "path": str(root) if root else None,
            "srt_count": 0,
        }
    srt_count = len(list((root / "interviews").rglob("*.srt")))
    return {
        "valid": True,
        "path": str(root.resolve()),
        "srt_count": srt_count,
    }
