"""Batch transcript corrections."""

from __future__ import annotations

import json
import threading
from datetime import datetime, timezone
from pathlib import Path

from toolkit._scripts import ensure_scripts_path
from toolkit.progress import ProgressCallback, ProgressEvent, RunResult, stderr_progress

ensure_scripts_path()
from apply_corrections import (  # noqa: E402
    ApplyResult,
    FileReport,
    RunMeta,
    correct_file,
    corrected_output_path,
    find_input_files,
    format_counts,
    format_summary,
    format_terminal_report,
    load_rules,
    should_skip,
    write_corrected_file,
    write_html_report,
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


def run_corrections(
    input_dir: Path,
    corrections_path: Path,
    *,
    output_dir: Path | None = None,
    recursive: bool = False,
    force: bool = False,
    dry_run: bool = False,
    verbose: bool = False,
    remove_bracket_lines: bool = False,
    report_html: Path | None = None,
    on_progress: ProgressCallback | None = None,
    cancel: threading.Event | None = None,
    step: str | None = "correct",
) -> RunResult:
    input_dir = input_dir.resolve()
    output_dir = output_dir.resolve() if output_dir else None
    corrections_path = corrections_path.resolve()

    if not input_dir.is_dir():
        _emit(on_progress, "error", f"Error: input directory does not exist: {input_dir}", step=step)
        return RunResult(0, 0, 0, 1)

    if not corrections_path.is_file():
        _emit(on_progress, "error", f"Error: corrections file not found: {corrections_path}", step=step)
        return RunResult(0, 0, 0, 1)

    try:
        rules = load_rules(corrections_path)
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        _emit(on_progress, "error", f"Error loading corrections: {exc}", step=step)
        return RunResult(0, 0, 0, 1)

    input_files = find_input_files(input_dir, recursive)
    if not input_files:
        _emit(on_progress, "error", f"No .txt or .srt files found in {input_dir}", step=step)
        return RunResult(0, 0, 0, 1)

    enabled_count = sum(1 for rule in rules if rule.enabled)
    _emit(
        on_progress,
        "info",
        f"Found {len(input_files)} file(s) in {input_dir} "
        f"({enabled_count} enabled rule(s) from {corrections_path.name})",
        step=step,
    )
    if dry_run:
        _emit(on_progress, "info", "Dry run: no files will be written", step=step)

    succeeded = skipped = failed = 0
    total = len(input_files)
    file_reports: list[FileReport] = []
    html_paths: list[str] = []

    for i, input_path in enumerate(input_files, start=1):
        if cancel and cancel.is_set():
            _emit(on_progress, "warn", "Cancelled.", step=step)
            break

        label = f"[{i}/{total}] Correcting {input_path.name}"
        out_path = corrected_output_path(input_path, input_dir, output_dir)

        if should_skip(out_path, force) and not dry_run:
            _emit(
                on_progress,
                "skip",
                f"{label} -> {out_path.name} ... skipped (already exists)",
                step=step,
                current=i,
                total=total,
            )
            file_reports.append(FileReport(input_path, out_path, ApplyResult(""), skipped=True))
            skipped += 1
            continue

        try:
            result = correct_file(
                input_path,
                rules,
                verbose,
                remove_bracket_lines,
            )
            if not dry_run:
                write_corrected_file(input_path, input_dir, output_dir, result)
            action = "would apply" if dry_run else "ok"
            bracket_note = (
                f", {result.bracket_lines_removed} bracket line(s) removed"
                if result.bracket_lines_removed
                else ""
            )
            _emit(
                on_progress,
                "ok",
                f"{label} -> {out_path.name} ... {action} "
                f"({format_counts(result.counts)}{bracket_note})",
                step=step,
                current=i,
                total=total,
            )
            if verbose:
                for line in result.verbose_lines:
                    _emit(on_progress, "info", line, step=step)
            file_reports.append(FileReport(input_path, out_path, result))
            succeeded += 1
        except Exception as exc:
            _emit(on_progress, "error", f"{label} ... FAILED", step=step, current=i, total=total)
            _emit(on_progress, "error", f"  Error: {exc}", step=step)
            file_reports.append(
                FileReport(input_path, out_path, ApplyResult(""), failed=True, error=str(exc))
            )
            failed += 1

    _emit(on_progress, "info", format_summary(succeeded, skipped, failed), step=step)

    run_meta = RunMeta(
        corrections_path=corrections_path,
        dry_run=dry_run,
        remove_bracket_lines=remove_bracket_lines,
        timestamp=datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
    )

    if report_html:
        html_path = report_html.resolve()
        write_html_report(file_reports, html_path, run_meta, skipped, failed)
        html_paths.append(str(html_path))
        _emit(on_progress, "info", f"HTML report written to {html_path}", step=step)

    exit_code = 0 if failed == 0 else 1
    return RunResult(
        succeeded,
        skipped,
        failed,
        exit_code,
        details=[{"reports": file_reports, "html_paths": html_paths, "terminal_report": format_terminal_report(file_reports)}],
    )
