"""Batch SRT validation."""

from __future__ import annotations

import threading
from pathlib import Path

from toolkit._scripts import ensure_scripts_path
from toolkit.progress import ProgressCallback, ProgressEvent, RunResult, stderr_progress

ensure_scripts_path()
from validate_srt import FileReport, find_srt_files, format_summary, validate_srt_file  # noqa: E402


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


def run_validate(
    *,
    input_dir: Path | None = None,
    recursive: bool = False,
    files: list[Path] | None = None,
    on_progress: ProgressCallback | None = None,
    cancel: threading.Event | None = None,
    step: str | None = "validate",
) -> RunResult:
    if files:
        srt_files = [p.resolve() for p in files]
    else:
        if input_dir is None:
            _emit(on_progress, "error", "Error: input_dir or files required", step=step)
            return RunResult(0, 0, 0, 1)
        input_dir = input_dir.resolve()
        if not input_dir.is_dir():
            _emit(
                on_progress,
                "error",
                f"Error: input directory does not exist: {input_dir}",
                step=step,
            )
            return RunResult(0, 0, 0, 1)
        srt_files = find_srt_files(input_dir, recursive)

    if not srt_files:
        _emit(on_progress, "error", "No .srt files found to validate", step=step)
        return RunResult(0, 0, 0, 1)

    _emit(on_progress, "info", f"Validating {len(srt_files)} .srt file(s)", step=step)

    reports: list[FileReport] = []
    failed = 0
    total = len(srt_files)

    for i, path in enumerate(srt_files, start=1):
        if cancel and cancel.is_set():
            _emit(on_progress, "warn", "Cancelled.", step=step)
            break

        if not path.is_file():
            _emit(on_progress, "error", f"Error: file not found: {path}", step=step)
            return RunResult(0, 0, 0, 1)

        report = validate_srt_file(path)
        reports.append(report)
        status = "ok" if not report.issues else f"{len(report.issues)} issue(s)"
        level = "ok" if not report.issues else "warn"
        _emit(
            on_progress,
            level,
            f"{path.name} ({report.cue_count} cues) ... {status}",
            step=step,
            current=i,
            total=total,
        )
        for issue in report.issues:
            cue = f"cue {issue.cue}" if issue.cue is not None else "file"
            _emit(
                on_progress,
                "warn",
                f"  [{issue.kind}] {cue}: {issue.message}",
                step=step,
            )
        if report.issues:
            failed += 1

    _emit(on_progress, "info", format_summary(reports), step=step)
    clean = sum(1 for r in reports if not r.issues)
    exit_code = 0 if all(not r.issues for r in reports) else 1
    return RunResult(
        clean,
        0,
        failed,
        exit_code,
        details=[{"path": str(r.path), "issues": len(r.issues), "report": r} for r in reports],
    )
