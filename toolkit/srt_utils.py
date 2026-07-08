"""Shared SRT parsing, serialization, and plain-text export helpers."""

from __future__ import annotations

import re
from dataclasses import dataclass

TIMESTAMP_RE = re.compile(
    r"^\s*(\d{2}:\d{2}:\d{2},\d{3})\s*-->\s*(\d{2}:\d{2}:\d{2},\d{3})\s*$"
)
HTML_TAG_RE = re.compile(r"<[^>]+>")
SKIP_TEXT = {"[BLANK_AUDIO]"}


@dataclass
class Cue:
    start_sec: float
    end_sec: float
    text_lines: list[str]

    @property
    def text(self) -> str:
        return " ".join(line.strip() for line in self.text_lines if line.strip())


def parse_srt_time(ts: str) -> float:
    h, m, rest = ts.split(":")
    s, ms = rest.split(",")
    return int(h) * 3600 + int(m) * 60 + int(s) + int(ms) / 1000


def format_timestamp(sec: float) -> str:
    h = int(sec // 3600)
    m = int((sec % 3600) // 60)
    s = int(sec % 60)
    ms = int(round((sec % 1) * 1000))
    if ms == 1000:
        s += 1
        ms = 0
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def parse_timestamp_line(line: str) -> tuple[float, float]:
    match = TIMESTAMP_RE.match(line)
    if not match:
        raise ValueError(f'invalid timestamp: "{line.strip()}"')
    return parse_srt_time(match.group(1)), parse_srt_time(match.group(2))


def line_has_brackets(text: str) -> bool:
    return "[" in text


def clean_text_line(line: str) -> str:
    return HTML_TAG_RE.sub("", line).strip()


def parse_srt(
    content: str,
    *,
    remove_bracket_lines: bool = False,
) -> tuple[list[Cue], int]:
    cues: list[Cue] = []
    bracket_cues_removed = 0
    blocks = re.split(r"\n\s*\n", content.strip())
    if not blocks or blocks == [""]:
        return cues, bracket_cues_removed

    for block in blocks:
        lines = block.strip().splitlines()
        if len(lines) < 2:
            continue

        start_sec, end_sec = parse_timestamp_line(lines[1])
        text_lines = [clean_text_line(line) for line in lines[2:]]

        if remove_bracket_lines:
            filtered = [line for line in text_lines if line and not line_has_brackets(line)]
            if text_lines and not filtered:
                bracket_cues_removed += 1
            text_lines = filtered

        text_lines = [line for line in text_lines if line and line not in SKIP_TEXT]
        if not text_lines:
            continue

        cues.append(Cue(start_sec=start_sec, end_sec=end_sec, text_lines=text_lines))

    return cues, bracket_cues_removed


def serialize_srt(cues: list[Cue]) -> str:
    blocks: list[str] = []
    for index, cue in enumerate(cues, start=1):
        timestamp = (
            f"{format_timestamp(cue.start_sec)} --> {format_timestamp(cue.end_sec)}"
        )
        block_lines = [str(index), timestamp, *cue.text_lines]
        blocks.append("\n".join(block_lines))

    output = "\n\n".join(blocks)
    return output + "\n" if output else ""


def join_cues(cues: list[Cue], pause_threshold: float = 1.5) -> tuple[str, int]:
    paragraphs: list[str] = []
    current_parts: list[str] = []

    for i, cue in enumerate(cues):
        if i > 0:
            gap = cue.start_sec - cues[i - 1].end_sec
            if gap > pause_threshold:
                paragraphs.append(" ".join(current_parts))
                current_parts = []
        current_parts.append(cue.text)

    if current_parts:
        paragraphs.append(" ".join(current_parts))

    paragraphs = [re.sub(r"\s+", " ", p).strip() for p in paragraphs if p.strip()]
    return "\n\n".join(paragraphs), len(paragraphs)


def cues_to_txt(cues: list[Cue], pause_threshold: float = 1.5) -> str:
    text, _ = join_cues(cues, pause_threshold)
    return text
