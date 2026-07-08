"""Subtitle line wrapping, cue splitting, and frame-gap enforcement."""

from __future__ import annotations

from dataclasses import dataclass

from toolkit.srt_utils import Cue


@dataclass
class Word:
    text: str
    start_sec: float
    end_sec: float


@dataclass
class SubtitleFormat:
    chars_per_line: int = 42
    max_lines: int = 2
    gap_frames: int = 2
    fps: float = 23.976
    min_cue_frames: int = 12

    @property
    def gap_sec(self) -> float:
        if self.gap_frames <= 0 or self.fps <= 0:
            return 0.0
        return self.gap_frames / self.fps

    @property
    def min_cue_sec(self) -> float:
        if self.min_cue_frames <= 0 or self.fps <= 0:
            return 0.0
        return self.min_cue_frames / self.fps

    @property
    def max_chars_per_cue(self) -> int:
        return self.chars_per_line * self.max_lines


def wrap_words(words: list[str], chars_per_line: int) -> list[str]:
    if not words:
        return []

    lines: list[str] = []
    current: list[str] = []
    current_len = 0

    for word in words:
        add_len = len(word) + (1 if current else 0)
        if current and current_len + add_len > chars_per_line:
            lines.append(" ".join(current))
            current = [word]
            current_len = len(word)
        else:
            current.append(word)
            current_len += add_len

    if current:
        lines.append(" ".join(current))

    return lines


def _word_char_weight(words: list[Word]) -> list[float]:
    weights = [max(len(word.text), 1) for word in words]
    total = sum(weights) or 1.0
    return [weight / total for weight in weights]


def _distribute_time(
    words: list[Word],
    start_sec: float,
    end_sec: float,
) -> list[tuple[float, float]]:
    if not words:
        return []

    duration = max(end_sec - start_sec, 0.0)
    if duration == 0:
        point = start_sec
        return [(point, point) for _ in words]

    weights = _word_char_weight(words)
    bounds: list[tuple[float, float]] = []
    cursor = start_sec
    for weight in weights:
        segment = duration * weight
        bounds.append((cursor, cursor + segment))
        cursor += segment

    bounds[-1] = (bounds[-1][0], end_sec)
    return bounds


def _chunk_words_by_char_budget(
    words: list[Word],
    max_chars: int,
) -> list[list[Word]]:
    if not words:
        return []

    chunks: list[list[Word]] = []
    current: list[Word] = []
    current_chars = 0

    for word in words:
        word_len = len(word.text)
        separator = 1 if current else 0
        if current and current_chars + separator + word_len > max_chars:
            chunks.append(current)
            current = [word]
            current_chars = word_len
        else:
            current.append(word)
            current_chars += separator + word_len

    if current:
        chunks.append(current)

    return chunks


def _split_lines_into_cues(
    lines: list[str],
    words: list[Word],
    start_sec: float,
    end_sec: float,
    fmt: SubtitleFormat,
) -> list[Cue]:
    if not lines:
        return []

    cues: list[Cue] = []
    line_groups = [
        lines[i : i + fmt.max_lines] for i in range(0, len(lines), fmt.max_lines)
    ]

    if len(line_groups) == 1:
        return [Cue(start_sec=start_sec, end_sec=end_sec, text_lines=line_groups[0])]

    word_bounds = _distribute_time(words, start_sec, end_sec)
    words_per_group = max(1, len(words) // len(line_groups))
    word_index = 0

    for group_index, group_lines in enumerate(line_groups):
        group_words: list[Word] = []
        if group_index < len(line_groups) - 1:
            while word_index < len(words) and len(group_words) < words_per_group:
                group_words.append(words[word_index])
                word_index += 1
        else:
            group_words = words[word_index:]
            word_index = len(words)

        if group_words:
            group_start = group_words[0].start_sec
            group_end = group_words[-1].end_sec
        elif word_bounds:
            start_i = min(group_index * words_per_group, len(word_bounds) - 1)
            end_i = min(start_i + max(words_per_group - 1, 0), len(word_bounds) - 1)
            group_start = word_bounds[start_i][0]
            group_end = word_bounds[end_i][1]
        else:
            share = (end_sec - start_sec) / len(line_groups)
            group_start = start_sec + group_index * share
            group_end = group_start + share

        if group_end < group_start:
            group_end = group_start

        cues.append(
            Cue(
                start_sec=group_start,
                end_sec=group_end,
                text_lines=group_lines,
            )
        )

    return cues


def _words_to_raw_cues(words: list[Word], fmt: SubtitleFormat) -> list[Cue]:
    cues: list[Cue] = []
    for chunk in _chunk_words_by_char_budget(words, fmt.max_chars_per_cue):
        chunk_words = [word.text for word in chunk]
        lines = wrap_words(chunk_words, fmt.chars_per_line)
        start_sec = chunk[0].start_sec
        end_sec = chunk[-1].end_sec
        cues.extend(_split_lines_into_cues(lines, chunk, start_sec, end_sec, fmt))
    return cues


def _segment_to_cues(text: str, start_sec: float, end_sec: float, fmt: SubtitleFormat) -> list[Cue]:
    words = text.split()
    lines = wrap_words(words, fmt.chars_per_line)
    if not lines:
        return []

    pseudo_words: list[Word] = []
    if words:
        bounds = _distribute_time(
            [Word(word, start_sec, end_sec) for word in words],
            start_sec,
            end_sec,
        )
        pseudo_words = [
            Word(word, bounds[i][0], bounds[i][1]) for i, word in enumerate(words)
        ]

    return _split_lines_into_cues(lines, pseudo_words, start_sec, end_sec, fmt)


def enforce_timing(cues: list[Cue], fmt: SubtitleFormat) -> list[Cue]:
    if not cues:
        return []

    adjusted: list[Cue] = []
    for cue in cues:
        start = cue.start_sec
        end = max(cue.end_sec, start)
        if fmt.min_cue_sec > 0 and end - start < fmt.min_cue_sec:
            end = start + fmt.min_cue_sec
        adjusted.append(Cue(start_sec=start, end_sec=end, text_lines=list(cue.text_lines)))

    if fmt.gap_sec <= 0:
        return adjusted

    for index in range(1, len(adjusted)):
        prev = adjusted[index - 1]
        current = adjusted[index]
        required_start = prev.end_sec + fmt.gap_sec
        if current.start_sec < required_start:
            start = required_start
            end = max(current.end_sec, start + fmt.min_cue_sec)
            adjusted[index] = Cue(
                start_sec=start,
                end_sec=end,
                text_lines=current.text_lines,
            )

    return adjusted


class SubtitleFormatter:
    def __init__(self, fmt: SubtitleFormat | None = None) -> None:
        self.fmt = fmt or SubtitleFormat()

    def format_words(self, words: list[Word]) -> list[Cue]:
        if not words:
            return []
        raw = _words_to_raw_cues(words, self.fmt)
        return enforce_timing(raw, self.fmt)

    def format_segments(self, segments: list[tuple[str, float, float]]) -> list[Cue]:
        cues: list[Cue] = []
        for text, start_sec, end_sec in segments:
            text = text.strip()
            if not text:
                continue
            cues.extend(_segment_to_cues(text, start_sec, end_sec, self.fmt))
        return enforce_timing(cues, self.fmt)
