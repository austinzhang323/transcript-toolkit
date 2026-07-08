"""Orchestrate audio transcription and optional post-processing."""

from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path

from toolkit.progress import ProgressCallback, ProgressEvent, RunResult, stderr_progress
from toolkit.srt_utils import cues_to_txt, serialize_srt
from toolkit.subtitle_format import SubtitleFormat
from toolkit.transcribe import is_audio_file, transcribe_audio


@dataclass
class TranscribeOptions:
    model: str = "base"
    language: str | None = None
    subtitle_format: SubtitleFormat | None = None
    also_txt: bool = True
    pause_threshold: float = 1.5
    apply_corrections: bool = False
    corrections_path: Path | None = None
    validate: bool = False
    force: bool = False
    compute_type: str = "int8"


def output_paths_for(audio_path: Path, output_dir: Path | None) -> tuple[Path, Path]:
    base_dir = output_dir if output_dir is not None else audio_path.parent
    stem = audio_path.stem
    return base_dir / f"{stem}.srt", base_dir / f"{stem}.txt"


def _import_script_module(name: str):
    scripts_dir = Path(__file__).resolve().parent.parent / "scripts"
    if str(scripts_dir) not in sys.path:
        sys.path.insert(0, str(scripts_dir))
    return __import__(name)


def transcribe_file(
    audio_path: Path,
    *,
    output_dir: Path | None = None,
    options: TranscribeOptions | None = None,
    on_progress: ProgressCallback | None = None,
) -> tuple[Path, Path | None, int]:
    opts = options or TranscribeOptions()
    progress = on_progress or stderr_progress

    srt_path, txt_path = output_paths_for(audio_path, output_dir)
    srt_path.parent.mkdir(parents=True, exist_ok=True)

    if srt_path.exists() and not opts.force:
        raise FileExistsError(f"output already exists: {srt_path.name}")

    cues = transcribe_audio(
        audio_path,
        model=opts.model,
        language=opts.language,
        subtitle_format=opts.subtitle_format,
        compute_type=opts.compute_type,
        on_progress=progress,
    )
    if not cues:
        raise ValueError("transcription produced no subtitle cues")

    srt_path.write_text(serialize_srt(cues), encoding="utf-8")
    progress(ProgressEvent(level="ok", message=f"Wrote {srt_path}"))

    written_txt: Path | None = None
    if opts.also_txt:
        written_txt = txt_path
        written_txt.write_text(cues_to_txt(cues, opts.pause_threshold), encoding="utf-8")
        progress(ProgressEvent(level="ok", message=f"Wrote {written_txt}"))

    final_srt = srt_path
    if opts.apply_corrections:
        corrections = opts.corrections_path or Path("config/corrections.json")
        apply_corrections = _import_script_module("apply_corrections")
        rules = apply_corrections.load_rules(corrections)
        result = apply_corrections.correct_file(srt_path, rules, verbose=False)
        corrected_path = srt_path.with_name(f"{srt_path.stem}.corrected{srt_path.suffix}")
        corrected_path.write_text(result.text, encoding="utf-8")
        final_srt = corrected_path
        progress(
            ProgressEvent(
                level="ok",
                message=f"Applied corrections -> {corrected_path.name}",
            )
        )

    if opts.validate:
        validate_srt = _import_script_module("validate_srt")
        report = validate_srt.validate_srt_file(final_srt)
        if report.issues:
            progress(
                ProgressEvent(
                    level="warn",
                    message=(
                        f"Validation found {len(report.issues)} issue(s) in "
                        f"{final_srt.name}"
                    ),
                )
            )
        else:
            progress(
                ProgressEvent(
                    level="ok",
                    message=f"Validation passed for {final_srt.name}",
                )
            )

    return srt_path, written_txt, len(cues)


def run_transcribe(
    files: list[Path],
    *,
    output_dir: Path | None = None,
    options: TranscribeOptions | None = None,
    on_progress: ProgressCallback | None = None,
) -> RunResult:
    opts = options or TranscribeOptions()
    progress = on_progress or stderr_progress
    succeeded = 0
    skipped = 0
    failed = 0
    details: list[str] = []
    total = len(files)

    for index, audio_path in enumerate(files, start=1):
        label = f"[{index}/{total}] Transcribing {audio_path.name}"
        if not audio_path.is_file():
            progress(ProgressEvent(level="error", message=f"{label} ... FAILED (not found)"))
            failed += 1
            continue

        if not is_audio_file(audio_path):
            progress(
                ProgressEvent(
                    level="error",
                    message=f"{label} ... FAILED (unsupported format: {audio_path.suffix})",
                )
            )
            failed += 1
            continue

        srt_path, _, _ = output_paths_for(audio_path, output_dir)
        if srt_path.exists() and not opts.force:
            progress(ProgressEvent(level="skip", message=f"{label} ... skipped (already exists)"))
            skipped += 1
            continue

        try:
            _, _, cue_count = transcribe_file(
                audio_path,
                output_dir=output_dir,
                options=opts,
                on_progress=progress,
            )
            progress(
                ProgressEvent(
                    level="ok",
                    message=f"{label} ... ok ({cue_count} cues)",
                    current=index,
                    total=total,
                )
            )
            succeeded += 1
            details.append(str(srt_path))
        except FileExistsError:
            progress(ProgressEvent(level="skip", message=f"{label} ... skipped (already exists)"))
            skipped += 1
        except Exception as exc:
            progress(ProgressEvent(level="error", message=f"{label} ... FAILED"))
            progress(ProgressEvent(level="error", message=f"  Error: {exc}"))
            failed += 1

    exit_code = 1 if failed or (not succeeded and not skipped) else 0
    progress(
        ProgressEvent(
            level="info",
            message=f"Done: {succeeded} succeeded, {skipped} skipped, {failed} failed",
        )
    )
    return RunResult(
        succeeded=succeeded,
        skipped=skipped,
        failed=failed,
        exit_code=exit_code,
        details=details,
    )
