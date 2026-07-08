#!/usr/bin/env python3
"""Validate .srt subtitle files for structural issues and common caption defects."""

from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

TIMESTAMP_RE = re.compile(
    r"^\s*(\d{2}:\d{2}:\d{2},\d{3})\s*-->\s*(\d{2}:\d{2}:\d{2},\d{3})\s*$"
)
MALFORMED_BRACKET_RE = re.compile(
    r"(?<!\[)(?:sound effect\]|BLANK_AUDIO\]|laughter\])",
    re.IGNORECASE,
)
UNCLOSED_MARKER_RE = re.compile(
    r"\[(?:sound effect|BLANK_AUDIO|laughter)(?!\])",
    re.IGNORECASE,
)


@dataclass
class Issue:
    cue: int | None
    kind: str
    message: str


@dataclass
class FileReport:
    path: Path
    cue_count: int = 0
    issues: list[Issue] = field(default_factory=list)


def parse_srt_time(ts: str) -> float:
    h, m, rest = ts.split(":")
    s, ms = rest.split(",")
    return int(h) * 3600 + int(m) * 60 + int(s) + int(ms) / 1000


def is_corrected_output(path: Path) -> bool:
    return ".corrected." in path.name


def find_srt_files(input_dir: Path, recursive: bool) -> list[Path]:
    pattern = "**/*.srt" if recursive else "*.srt"
    return sorted(p for p in input_dir.glob(pattern) if not is_corrected_output(p))


def check_dialogue_text(cue_index: int | None, text: str, issues: list[Issue]) -> None:
    if MALFORMED_BRACKET_RE.search(text):
        issues.append(
            Issue(
                cue_index,
                "malformed_tag",
                'missing opening bracket in caption marker (e.g. "sound effect]")',
            )
        )
    if UNCLOSED_MARKER_RE.search(text):
        issues.append(
            Issue(
                cue_index,
                "malformed_tag",
                "unclosed caption marker (missing closing ])",
            )
        )

    opens = text.count("<b>")
    closes = text.count("</b>")
    if opens != closes:
        issues.append(
            Issue(
                cue_index,
                "html",
                f"unbalanced <b> tags ({opens} open, {closes} close) in cue",
            )
        )


def validate_srt_file(path: Path) -> FileReport:
    content = path.read_text(encoding="utf-8")
    report = FileReport(path=path)

    if content.startswith("\ufeff"):
        report.issues.append(Issue(None, "encoding", "file starts with UTF-8 BOM"))

    blocks = re.split(r"\n\s*\n", content.strip()) if content.strip() else []
    report.cue_count = len(blocks)
    prev_end: float | None = None
    prev_index: int | None = None

    for block_number, block in enumerate(blocks, start=1):
        lines = block.splitlines()
        cue_index: int | None = None

        if len(lines) < 2:
            report.issues.append(
                Issue(None, "structure", f"block {block_number}: expected index and timestamp")
            )
            continue

        index_line = lines[0].strip()
        if not index_line.isdigit():
            report.issues.append(
                Issue(None, "structure", f"block {block_number}: bad index {index_line!r}")
            )
        else:
            cue_index = int(index_line)
            if prev_index is not None and cue_index != prev_index + 1:
                report.issues.append(
                    Issue(
                        cue_index,
                        "index",
                        f"index gap: expected {prev_index + 1}, got {cue_index}",
                    )
                )
            prev_index = cue_index

        timestamp_line = lines[1]
        match = TIMESTAMP_RE.match(timestamp_line)
        if not match:
            report.issues.append(
                Issue(
                    cue_index,
                    "timestamp",
                    f"invalid timestamp: {timestamp_line.strip()!r}",
                )
            )
        else:
            start = parse_srt_time(match.group(1))
            end = parse_srt_time(match.group(2))
            if end < start:
                report.issues.append(
                    Issue(cue_index, "timestamp", "end time is before start time")
                )
            if prev_end is not None and start < prev_end - 0.001:
                report.issues.append(
                    Issue(
                        cue_index,
                        "timestamp",
                        f"overlaps previous cue (starts at {match.group(1)})",
                    )
                )
            prev_end = end

        dialogue_lines = lines[2:]
        if not dialogue_lines or not any(line.strip() for line in dialogue_lines):
            report.issues.append(Issue(cue_index, "content", "no dialogue text"))

        dialogue = "\n".join(dialogue_lines)
        check_dialogue_text(cue_index, dialogue, report.issues)

    return report


def format_summary(reports: list[FileReport]) -> str:
    total_issues = sum(len(r.issues) for r in reports)
    clean = sum(1 for r in reports if not r.issues)
    parts = [f"{clean} clean"]
    if total_issues:
        parts.append(f"{total_issues} issue(s) across {len(reports) - clean} file(s)")
    return f"Done: {', '.join(parts)}"


def main() -> int:
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from toolkit.progress import stderr_progress
    from toolkit.validate import run_validate

    parser = argparse.ArgumentParser(
        description="Validate .srt files for structural and caption-tag issues."
    )
    parser.add_argument(
        "--input-dir",
        type=Path,
        default=Path("."),
        help="Folder to scan for .srt files (default: current directory)",
    )
    parser.add_argument(
        "--recursive",
        action="store_true",
        help="Search subfolders for .srt files",
    )
    parser.add_argument(
        "files",
        nargs="*",
        type=Path,
        help="Optional specific .srt files to validate",
    )
    args = parser.parse_args()

    files = [p.resolve() for p in args.files] if args.files else None
    input_dir = args.input_dir.resolve() if not args.files else None

    result = run_validate(
        input_dir=input_dir,
        recursive=args.recursive,
        files=files,
        on_progress=stderr_progress,
    )
    return result.exit_code


if __name__ == "__main__":
    raise SystemExit(main())
