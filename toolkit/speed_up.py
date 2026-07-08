"""Batch SRT speed-up / retime."""

from __future__ import annotations

import threading
from pathlib import Path

from toolkit._scripts import ensure_scripts_path
from toolkit.progress import ProgressCallback, ProgressEvent, RunResult, stderr_progress

ensure_scripts_path()
from speed_up_srt import default_output_path, speed_up_file  # noqa: E402
from validate_srt import validate_srt_file  # noqa: E402


def _emit(
    on_progress: ProgressCallback | None,
    level: str,
    message: str,
    *,
    step: str | None = None,
    current: int = 0,
    total: int = 0,
) -> None:
    event = ProgressEvent(
        level=level,
        message=message,
        step=step,
        current=current,
        total=total,
    )
    if on_progress:
        on_progress(event)
    else:
        stderr_progress(event)


def _validate_output(
    output_path: Path,
    on_progress: ProgressCallback | None,
    step: str | None,
) -> None:
    report = validate_srt_file(output_path)
    if report.issues:
        _emit(
            on_progress,
            "warn",
            f"  Warning: {len(report.issues)} validation issue(s) in {output_path.name}",
            step=step,
        )
        for issue in report.issues[:5]:
            cue = f"cue {issue.cue}" if issue.cue is not None else "file"
            _emit(
                on_progress,
                "warn",
                f"    [{issue.kind}] {cue}: {issue.message}",
                step=step,
            )
        if len(report.issues) > 5:
            _emit(
                on_progress,
                "warn",
                f"    ... and {len(report.issues) - 5} more",
                step=step,
            )


def run_speed_up(
    files: list[Path],
    speed_percent: float,
    *,
    output_path: Path | None = None,
    force: bool = False,
    dry_run: bool = False,
    on_progress: ProgressCallback | None = None,
    cancel: threading.Event | None = None,
    step: str | None = "speed_up",
) -> RunResult:
    if output_path is not None and len(files) != 1:
        _emit(on_progress, "error", "Error: --output requires exactly one input file", step=step)
        return RunResult(0, 0, 0, 1)

    succeeded = skipped = failed = 0
    total = len(files)

    if total == 0:
        return RunResult(0, 0, 0, 1)

    for i, input_path in enumerate(files, start=1):
        if cancel and cancel.is_set():
            _emit(on_progress, "warn", "Cancelled.", step=step)
            break

        input_path = input_path.resolve()
        if not input_path.is_file():
            _emit(
                on_progress,
                "error",
                f"[{i}/{total}] {input_path} ... FAILED",
                step=step,
                current=i,
                total=total,
            )
            _emit(on_progress, "error", "  Error: file not found", step=step)
            failed += 1
            continue

        if output_path is not None:
            out_path = output_path.resolve()
        else:
            out_path = default_output_path(input_path, speed_percent)

        label = (
            f"[{i}/{total}] Speeding up {input_path.name} -> {out_path.name} "
            f"({speed_percent:g}%)"
        )

        if out_path.exists() and not force and not dry_run:
            _emit(
                on_progress,
                "skip",
                f"{label} ... skipped (already exists)",
                step=step,
                current=i,
                total=total,
            )
            skipped += 1
            continue

        try:
            cue_count = speed_up_file(
                input_path,
                out_path,
                speed_percent,
                dry_run=dry_run,
            )
            suffix = "dry-run" if dry_run else "ok"
            _emit(
                on_progress,
                "ok",
                f"{label} ... {suffix} ({cue_count} cues)",
                step=step,
                current=i,
                total=total,
            )
            if not dry_run:
                _validate_output(out_path, on_progress, step)
            succeeded += 1
        except (OSError, ValueError) as exc:
            _emit(on_progress, "error", f"{label} ... FAILED", step=step, current=i, total=total)
            _emit(on_progress, "error", f"  Error: {exc}", step=step)
            failed += 1

    _emit(
        on_progress,
        "info",
        f"Done: {succeeded} succeeded, {skipped} skipped, {failed} failed",
        step=step,
    )
    exit_code = 1 if failed else 0
    return RunResult(succeeded, skipped, failed, exit_code)
