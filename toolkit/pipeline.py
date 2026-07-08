"""Orchestrate README pipeline steps 1–4."""

from __future__ import annotations

import threading
from pathlib import Path

from toolkit.convert import run_convert
from toolkit.corrections import run_corrections
from toolkit.progress import ProgressCallback, RunResult
from toolkit.validate import run_validate

PIPELINE_STEPS = ("convert", "correct", "regen_txt", "validate")


def run_pipeline(
    project_root: Path,
    *,
    steps: tuple[str, ...] | None = None,
    on_progress: ProgressCallback | None = None,
    cancel: threading.Event | None = None,
) -> RunResult:
    project_root = project_root.resolve()
    interviews = project_root / "interviews"
    corrections = project_root / "config" / "corrections.json"
    active = steps or PIPELINE_STEPS

    total_succeeded = 0
    total_skipped = 0
    total_failed = 0
    details: list = []

    for step_name in active:
        if cancel and cancel.is_set():
            return RunResult(total_succeeded, total_skipped, total_failed, 1, details)

        if step_name == "convert":
            result = run_convert(
                interviews,
                recursive=True,
                pause_threshold=1.5,
                on_progress=on_progress,
                cancel=cancel,
                step="convert",
            )
        elif step_name == "correct":
            result = run_corrections(
                interviews,
                corrections,
                recursive=True,
                force=True,
                remove_bracket_lines=True,
                on_progress=on_progress,
                cancel=cancel,
                step="correct",
            )
        elif step_name == "regen_txt":
            result = run_convert(
                interviews,
                recursive=True,
                force=True,
                remove_bracket_lines=True,
                on_progress=on_progress,
                cancel=cancel,
                step="regen_txt",
            )
        elif step_name == "validate":
            result = run_validate(
                input_dir=interviews,
                recursive=True,
                on_progress=on_progress,
                cancel=cancel,
                step="validate",
            )
        else:
            continue

        total_succeeded += result.succeeded
        total_skipped += result.skipped
        total_failed += result.failed
        details.append({"step": step_name, "result": result})

        if result.exit_code != 0:
            return RunResult(
                total_succeeded,
                total_skipped,
                total_failed,
                result.exit_code,
                details,
            )

    return RunResult(total_succeeded, total_skipped, total_failed, 0, details)
