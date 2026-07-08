#!/usr/bin/env python3
"""Convert SRT subtitle files to plain-text transcripts."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from toolkit.srt_utils import join_cues, line_has_brackets, parse_srt


def find_srt_files(input_dir: Path, recursive: bool) -> list[Path]:
    pattern = "**/*.srt" if recursive else "*.srt"
    return sorted(input_dir.glob(pattern))


def should_skip(out_path: Path, force: bool) -> bool:
    return out_path.exists() and not force


def format_summary(succeeded: int, skipped: int, failed: int) -> str:
    parts: list[str] = []
    if succeeded:
        parts.append(f"{succeeded} succeeded")
    if skipped:
        parts.append(f"{skipped} skipped")
    if failed:
        parts.append(f"{failed} failed")
    if not parts:
        return "Done: no files processed"
    return f"Done: {', '.join(parts)}"


def output_path_for(srt_path: Path, input_dir: Path, output_dir: Path | None) -> Path:
    if output_dir is None:
        return srt_path.with_suffix(".txt")
    if input_dir.resolve() == output_dir.resolve():
        return output_dir / srt_path.with_suffix(".txt").name
    try:
        relative = srt_path.relative_to(input_dir)
    except ValueError:
        relative = Path(srt_path.name)
    return output_dir / relative.with_suffix(".txt")


def remove_bracket_lines_from_text(content: str) -> tuple[str, int]:
    lines = content.splitlines()
    kept = [line for line in lines if not line_has_brackets(line)]
    return "\n".join(kept), len(lines) - len(kept)


def convert_file(
    srt_path: Path,
    input_dir: Path,
    output_dir: Path | None,
    pause_threshold: float,
    remove_bracket_lines: bool = False,
) -> tuple[int, int, int]:
    cues, bracket_cues_removed = parse_srt(
        srt_path.read_text(encoding="utf-8"),
        remove_bracket_lines=remove_bracket_lines,
    )
    transcript, paragraph_count = join_cues(cues, pause_threshold)
    out_path = output_path_for(srt_path, input_dir, output_dir)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    bracket_lines_removed = 0
    if remove_bracket_lines:
        transcript, bracket_lines_removed = remove_bracket_lines_from_text(transcript)

    out_path.write_text(transcript, encoding="utf-8")
    return paragraph_count, len(cues), bracket_cues_removed + bracket_lines_removed


def main() -> int:
    from toolkit.convert import run_convert
    from toolkit.progress import stderr_progress

    parser = argparse.ArgumentParser(
        description="Convert SRT subtitle files to plain-text transcripts."
    )
    parser.add_argument(
        "--input-dir",
        type=Path,
        default=Path("."),
        help="Folder to scan for .srt files (default: current directory)",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=None,
        help="Folder for .txt outputs (default: next to each .srt file)",
    )
    parser.add_argument(
        "--recursive",
        action="store_true",
        help="Search subfolders for .srt files",
    )
    parser.add_argument(
        "--pause-threshold",
        type=float,
        default=1.5,
        help="Insert paragraph breaks when pause between cues exceeds this many seconds (default: 1.5)",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Re-convert and overwrite existing .txt files (default: skip if output exists)",
    )
    parser.add_argument(
        "--remove-bracket-lines",
        action="store_true",
        help="Skip subtitle cues and output lines containing [ ] annotations (e.g. [laughter])",
    )
    args = parser.parse_args()

    input_dir = args.input_dir.resolve()
    output_dir = args.output_dir.resolve() if args.output_dir else None

    if not input_dir.is_dir():
        print(f"Error: input directory does not exist: {input_dir}", file=sys.stderr)
        return 1

    result = run_convert(
        input_dir,
        output_dir=output_dir,
        recursive=args.recursive,
        pause_threshold=args.pause_threshold,
        force=args.force,
        remove_bracket_lines=args.remove_bracket_lines,
        on_progress=stderr_progress,
    )
    return result.exit_code


if __name__ == "__main__":
    raise SystemExit(main())
