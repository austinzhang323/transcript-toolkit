"""Batch SRT → plain-text conversion."""

from __future__ import annotations

import threading
from pathlib import Path

from toolkit._scripts import ensure_scripts_path
from toolkit.progress import ProgressCallback, ProgressEvent, RunResult, stderr_progress

ensure_scripts_path()
from srt_to_txt import (  # noqa: E402
    convert_file,
    find_srt_files,
    format_summary,
    output_path_for,
    should_skip,
)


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


def run_convert(
    input_dir: Path,
    *,
    output_dir: Path | None = None,
    recursive: bool = False,
    pause_threshold: float = 1.5,
    force: bool = False,
    remove_bracket_lines: bool = False,
    on_progress: ProgressCallback | None = None,
    cancel: threading.Event | None = None,
    step: str | None = "convert",
) -> RunResult:
    input_dir = input_dir.resolve()
    output_dir = output_dir.resolve() if output_dir else None

    if not input_dir.is_dir():
        _emit(on_progress, "error", f"Error: input directory does not exist: {input_dir}", step=step)
        return RunResult(0, 0, 0, 1)

    srt_files = find_srt_files(input_dir, recursive)
    if not srt_files:
        _emit(on_progress, "error", f"No .srt files found in {input_dir}", step=step)
        return RunResult(0, 0, 0, 1)

    _emit(
        on_progress,
        "info",
        f"Found {len(srt_files)} .srt file(s) in {input_dir}",
        step=step,
    )

    succeeded = skipped = failed = 0
    total = len(srt_files)

    for i, srt_path in enumerate(srt_files, start=1):
        if cancel and cancel.is_set():
            _emit(on_progress, "warn", "Cancelled.", step=step)
            break

        label = f"[{i}/{total}] Converting {srt_path.name}"
        out_path = output_path_for(srt_path, input_dir, output_dir)
        if should_skip(out_path, force):
            _emit(
                on_progress,
                "skip",
                f"{label} -> {out_path.name} ... skipped (already exists)",
                step=step,
                current=i,
                total=total,
            )
            skipped += 1
            continue

        try:
            paragraph_count, cue_count, bracket_removed = convert_file(
                srt_path,
                input_dir,
                output_dir,
                pause_threshold,
                remove_bracket_lines,
            )
            bracket_note = (
                f", {bracket_removed} bracket line(s) removed" if bracket_removed else ""
            )
            _emit(
                on_progress,
                "ok",
                f"{label} -> {out_path.name} ... ok "
                f"({paragraph_count} paragraphs, {cue_count} cues{bracket_note})",
                step=step,
                current=i,
                total=total,
            )
            succeeded += 1
        except Exception as exc:
            _emit(on_progress, "error", f"{label} ... FAILED", step=step, current=i, total=total)
            _emit(on_progress, "error", f"  Error: {exc}", step=step)
            failed += 1

    _emit(on_progress, "info", format_summary(succeeded, skipped, failed), step=step)
    exit_code = 0 if failed == 0 else 1
    return RunResult(succeeded, skipped, failed, exit_code)
