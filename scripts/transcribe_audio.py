#!/usr/bin/env python3
"""Transcribe audio files to .srt and .txt using local faster-whisper."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from toolkit.progress import stderr_progress
from toolkit.run_transcribe import TranscribeOptions, run_transcribe
from toolkit.subtitle_format import SubtitleFormat


def build_options(args: argparse.Namespace) -> TranscribeOptions:
    subtitle_format = SubtitleFormat(
        chars_per_line=args.chars_per_line,
        max_lines=args.max_lines,
        gap_frames=args.gap_frames,
        fps=args.fps,
        min_cue_frames=args.min_cue_frames,
    )
    corrections_path = Path(args.corrections) if args.corrections else None
    return TranscribeOptions(
        model=args.model,
        language=args.language,
        subtitle_format=subtitle_format,
        also_txt=args.also_txt,
        pause_threshold=args.pause_threshold,
        apply_corrections=args.apply_corrections,
        corrections_path=corrections_path,
        validate=args.validate,
        force=args.force,
        compute_type=args.compute_type,
    )


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Transcribe audio files to .srt and .txt subtitles.",
    )
    parser.add_argument(
        "files",
        nargs="+",
        type=Path,
        help="One or more audio files to transcribe",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=None,
        help="Write outputs to this folder (default: next to each audio file)",
    )
    parser.add_argument("--chars-per-line", type=int, default=42)
    parser.add_argument("--max-lines", type=int, default=2)
    parser.add_argument("--gap-frames", type=int, default=2)
    parser.add_argument("--fps", type=float, default=23.976)
    parser.add_argument("--min-cue-frames", type=int, default=12)
    parser.add_argument(
        "--model",
        default="base",
        choices=["tiny", "base", "small", "medium", "large-v2", "large-v3"],
    )
    parser.add_argument(
        "--language",
        default=None,
        help="ISO language code (default: auto-detect)",
    )
    parser.add_argument(
        "--compute-type",
        default="int8",
        help="faster-whisper compute type (default: int8)",
    )
    parser.add_argument(
        "--also-txt",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Also write a plain-text transcript (default: on)",
    )
    parser.add_argument("--pause-threshold", type=float, default=1.5)
    parser.add_argument("--apply-corrections", action="store_true")
    parser.add_argument(
        "--corrections",
        default="config/corrections.json",
        help="Corrections rules file for --apply-corrections",
    )
    parser.add_argument("--validate", action="store_true")
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()

    output_dir = args.output_dir.resolve() if args.output_dir else None
    result = run_transcribe(
        [path.resolve() for path in args.files],
        output_dir=output_dir,
        options=build_options(args),
        on_progress=stderr_progress,
    )
    return result.exit_code


if __name__ == "__main__":
    raise SystemExit(main())
