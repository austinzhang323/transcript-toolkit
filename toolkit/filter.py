"""Batch SRT filtering by review script."""

from __future__ import annotations

import threading
from pathlib import Path

from toolkit._scripts import ensure_scripts_path
from toolkit.progress import ProgressCallback, ProgressEvent, RunResult, stderr_progress

ensure_scripts_path()
from filter_srt_by_script import (  # noqa: E402
    CombinedFilterReport,
    collect_report,
    filter_srt_by_script,
    format_combined_report_html,
    format_combined_report_text,
    format_report_html,
    format_report_text,
    parse_multi_review_script,
    run_multi_filter,
    write_kept_srt,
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


def run_filter(
    script_path: Path,
    *,
    srt_path: Path | None = None,
    input_dir: Path | None = None,
    speaker_groups: Path | None = None,
    output_path: Path | None = None,
    report_path: Path | None = None,
    report_html: str | Path | None = None,
    combined_report: Path | None = None,
    use_corrected: bool = False,
    min_word_ratio: float = 0.5,
    min_match_ratio: float = 0.55,
    min_fragment_words: int = 4,
    ellipsis_trim: bool = True,
    dry_run: bool = False,
    on_progress: ProgressCallback | None = None,
    cancel: threading.Event | None = None,
    step: str | None = "filter",
) -> RunResult:
    script_path = script_path.resolve()
    input_dir = (input_dir or Path(".")).resolve()

    if not script_path.is_file():
        _emit(on_progress, "error", f"Error: script file not found: {script_path}", step=step)
        return RunResult(0, 0, 0, 1)

    if cancel and cancel.is_set():
        return RunResult(0, 0, 0, 1)

    multi_script = parse_multi_review_script(script_path.read_text(encoding="utf-8"))
    groups_path = speaker_groups.resolve() if speaker_groups else None
    if groups_path is None:
        default_groups = input_dir / "speaker-groups.json"
        if default_groups.is_file():
            groups_path = default_groups.resolve()
        else:
            config_groups = input_dir.parent / "config" / "speaker-groups.json"
            if config_groups.is_file():
                groups_path = config_groups.resolve()

    use_multi = multi_script.is_multi_speaker and groups_path is not None

    if use_multi:
        if groups_path is None or not groups_path.is_file():
            _emit(
                on_progress,
                "error",
                f"Error: speaker groups file not found: {groups_path}",
                step=step,
            )
            return RunResult(0, 0, 0, 1)
        try:
            reports, narrations = run_multi_filter(
                script_path,
                input_dir,
                groups_path,
                use_corrected=use_corrected,
                ellipsis_trim=ellipsis_trim,
                dry_run=dry_run,
                min_fragment_words=min_fragment_words,
                min_word_ratio=min_word_ratio,
                min_match_ratio=min_match_ratio,
                write_html=report_html is not None,
            )
        except Exception as exc:
            _emit(on_progress, "error", f"Error: {exc}", step=step)
            return RunResult(0, 0, 0, 1)

        for report in reports:
            _emit(
                on_progress,
                "ok",
                f"{report.srt_path.name}: {report.kept_count}/{report.total_cues} cues kept",
                step=step,
            )

        if combined_report:
            combined_path = combined_report.resolve()
            combined = CombinedFilterReport(
                script_path=script_path,
                reports=reports,
                narrations=narrations,
                ellipsis_trim=ellipsis_trim,
                dry_run=dry_run,
            )
            if combined_path.suffix.lower() == ".html":
                combined_path.write_text(
                    format_combined_report_html(combined),
                    encoding="utf-8",
                )
            else:
                combined_path.write_text(
                    format_combined_report_text(combined),
                    encoding="utf-8",
                )
            _emit(on_progress, "info", f"Combined report: {combined_path}", step=step)

        if not reports:
            _emit(on_progress, "error", "Error: no interview groups processed.", step=step)
            return RunResult(0, 0, 0, 1)
        return RunResult(len(reports), 0, 0, 0, details=[{"reports": reports}])

    if srt_path is None:
        _emit(
            on_progress,
            "error",
            "Error: --srt is required for single-interview scripts "
            "(or add speaker-groups.json for multi-interview scripts).",
            step=step,
        )
        return RunResult(0, 0, 0, 1)

    srt_path = srt_path.resolve()
    out_path = (
        output_path.resolve()
        if output_path
        else srt_path.with_name(f"{srt_path.stem}.kept.srt")
    )
    rpt_path = (
        report_path.resolve()
        if report_path
        else srt_path.with_name(f"{srt_path.stem}.cut-report.txt")
    )

    if not srt_path.is_file():
        _emit(on_progress, "error", f"Error: SRT file not found: {srt_path}", step=step)
        return RunResult(0, 0, 0, 1)

    try:
        kept, bullet_results, cues = filter_srt_by_script(
            srt_path,
            script_path,
            use_corrected=use_corrected,
            ellipsis_trim=ellipsis_trim,
            min_fragment_words=min_fragment_words,
            min_word_ratio=min_word_ratio,
            min_match_ratio=min_match_ratio,
        )
    except Exception as exc:
        _emit(on_progress, "error", f"Error: {exc}", step=step)
        return RunResult(0, 0, 0, 1)

    report_data = collect_report(
        cues,
        bullet_results,
        kept,
        srt_path=srt_path,
        script_path=script_path,
        ellipsis_trim=ellipsis_trim,
        dry_run=dry_run,
    )
    rpt_path.write_text(format_report_text(report_data), encoding="utf-8")
    _emit(
        on_progress,
        "info",
        f"Report: {rpt_path} ({len(kept)}/{len(cues)} cues kept)",
        step=step,
    )

    html_paths: list[str] = []
    if report_html is not None:
        html_path = (
            srt_path.with_name(f"{srt_path.stem}.cut-report.html")
            if report_html == ""
            else Path(report_html).resolve()
        )
        html_path.write_text(format_report_html(report_data), encoding="utf-8")
        html_paths.append(str(html_path))
        _emit(on_progress, "info", f"HTML report: {html_path}", step=step)

    if dry_run:
        _emit(on_progress, "info", "Dry run: SRT output not written.", step=step)
        return RunResult(1, 0, 0, 0, details=[{"html_paths": html_paths}])

    if not kept:
        _emit(on_progress, "error", "Error: no cues matched; refusing to write empty SRT.", step=step)
        return RunResult(0, 0, 1, 1)

    out_path.write_text(write_kept_srt(cues, kept), encoding="utf-8")
    _emit(on_progress, "ok", f"Output: {out_path}", step=step)
    return RunResult(1, 0, 0, 0, details=[{"output": str(out_path), "html_paths": html_paths}])
