#!/usr/bin/env python3
"""Retime SRT subtitle timestamps to match a sped-up or slowed-down video clip."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from toolkit.srt_utils import Cue, format_timestamp, parse_srt, serialize_srt


def retime_sec(time_sec: float, anchor: float, speed_factor: float) -> float:
    return anchor + (time_sec - anchor) / speed_factor


def build_sped_srt(cues: list[Cue], speed_factor: float) -> str:
    anchor = cues[0].start_sec
    retimed: list[Cue] = []

    for cue in cues:
        start_sec = retime_sec(cue.start_sec, anchor, speed_factor)
        end_sec = retime_sec(cue.end_sec, anchor, speed_factor)
        if end_sec < start_sec:
            end_sec = start_sec
        retimed.append(
            Cue(start_sec=start_sec, end_sec=end_sec, text_lines=list(cue.text_lines))
        )

    return serialize_srt(retimed)


def default_output_path(input_path: Path, speed_percent: float) -> Path:
    speed_label = int(speed_percent) if speed_percent == int(speed_percent) else speed_percent
    return input_path.with_name(f"{input_path.stem}.speed{speed_label}{input_path.suffix}")


def speed_up_file(
    input_path: Path,
    output_path: Path,
    speed_percent: float,
    *,
    dry_run: bool = False,
) -> int:
    if speed_percent <= 0:
        raise ValueError(f"speed must be positive, got {speed_percent}")

    content = input_path.read_text(encoding="utf-8")
    cues, _ = parse_srt(content)
    if not cues:
        raise ValueError("no subtitle cues found")

    speed_factor = speed_percent / 100
    output = build_sped_srt(cues, speed_factor)

    if not dry_run:
        output_path.write_text(output, encoding="utf-8")

    return len(cues)


def validate_output(output_path: Path) -> None:
    scripts_dir = Path(__file__).resolve().parent
    if str(scripts_dir) not in sys.path:
        sys.path.insert(0, str(scripts_dir))
    from validate_srt import validate_srt_file

    report = validate_srt_file(output_path)
    if report.issues:
        print(f"  Warning: {len(report.issues)} validation issue(s) in {output_path.name}", file=sys.stderr)
        for issue in report.issues[:5]:
            cue = f"cue {issue.cue}" if issue.cue is not None else "file"
            print(f"    [{issue.kind}] {cue}: {issue.message}", file=sys.stderr)
        if len(report.issues) > 5:
            print(f"    ... and {len(report.issues) - 5} more", file=sys.stderr)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Retime SRT timestamps to match a sped-up or slowed-down video clip.",
    )
    parser.add_argument(
        "files",
        nargs="+",
        type=Path,
        help="One or more .srt files to retime",
    )
    parser.add_argument(
        "--speed",
        type=float,
        required=True,
        metavar="PERCENT",
        help="Playback speed as a percentage (e.g. 120 for 1.2x faster)",
    )
    parser.add_argument(
        "--output",
        type=Path,
        help="Output path (only valid with exactly one input file)",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Overwrite existing output files",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview output paths without writing files",
    )
    args = parser.parse_args()

    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from toolkit.progress import stderr_progress
    from toolkit.speed_up import run_speed_up

    if args.output is not None and len(args.files) != 1:
        print("Error: --output requires exactly one input file", file=sys.stderr)
        return 1

    result = run_speed_up(
        [p.resolve() for p in args.files],
        args.speed,
        output_path=args.output.resolve() if args.output else None,
        force=args.force,
        dry_run=args.dry_run,
        on_progress=stderr_progress,
    )
    if len(args.files) == 0:
        return 1
    return result.exit_code


if __name__ == "__main__":
    raise SystemExit(main())
