#!/usr/bin/env python3
"""Filter a full SRT file to cues that appear in an edited review script."""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
from dataclasses import dataclass, field
from datetime import datetime, timezone
from difflib import SequenceMatcher
from pathlib import Path

TIMESTAMP_RE = re.compile(
    r"^\s*(\d{2}:\d{2}:\d{2},\d{3})\s*-->\s*(\d{2}:\d{2}:\d{2},\d{3})\s*$"
)
HTML_TAG_RE = re.compile(r"<[^>]+>")
ELLIPSIS_RE = re.compile(r"…|\.\.\.|\.{3,}")
NARRATION_RE = re.compile(r"^\[[A-Za-z]+\]$")
SPEAKER_HEADING_RE = re.compile(r"^[A-Za-z]+$")
NORMALIZE_RE = re.compile(r"[^\w\s]", re.UNICODE)
SKIP_TEXT = {"[BLANK_AUDIO]"}

# Manual script corrections that differ from auto-captions.
SCRIPT_WORD_ALIASES: dict[str, set[str]] = {
    "luis": {"lewis"},
    "lewis": {"luis"},
    "interrogated": {"terrified"},
    "terrified": {"interrogated"},
    "savior": {"server"},
    "server": {"savior"},
    "hard": {"heart"},
    "heart": {"hard"},
    "ellis": {"eliz", "alice"},
    "eliz": {"ellis", "alice"},
    "alice": {"eliz", "ellis"},
    "gosaw": {"goven"},
    "goven": {"gosaw"},
    "dt": {"devotion"},
    "devotion": {"dt"},
    "rif": {"raf"},
    "raf": {"rif"},
}


@dataclass
class SrtCue:
    index: int
    start_sec: float
    end_sec: float
    timestamp: str
    text: str
    norm: str
    raw_block: str
    words: list[str] = field(default_factory=list)


@dataclass
class FragmentMatch:
    fragment: str
    start_cue: int
    end_cue: int
    ratio: float
    skipped: bool = False
    skip_reason: str = ""


@dataclass
class GapCut:
    start_cue: int
    end_cue: int
    sample: str


@dataclass
class BulletResult:
    number: int
    text: str
    speaker: str = ""
    fragments: list[FragmentMatch] = field(default_factory=list)
    gaps: list[GapCut] = field(default_factory=list)
    kept_cues: set[int] = field(default_factory=set)


@dataclass
class NarrationBlock:
    speaker: str
    text: str


@dataclass
class SpeakerBullet:
    speaker: str
    text: str


@dataclass
class MultiReviewScript:
    narrations: list[NarrationBlock]
    bullets: list[SpeakerBullet]

    @property
    def is_multi_speaker(self) -> bool:
        if self.narrations:
            return True
        speakers = {bullet.speaker for bullet in self.bullets if bullet.speaker}
        return len(speakers) > 1


@dataclass
class TimelineBlock:
    start_cue: int
    end_cue: int
    sample: str


@dataclass
class FilterReport:
    srt_path: Path
    script_path: Path
    cues: list[SrtCue]
    kept_indices: set[int]
    ellipsis_trim: bool
    dry_run: bool
    bullets: list[BulletResult]
    kept_blocks: list[TimelineBlock]
    cut_blocks: list[TimelineBlock]
    warnings: list[FragmentMatch]
    narrations: list[NarrationBlock] = field(default_factory=list)
    timestamp: str = field(
        default_factory=lambda: datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    )

    @property
    def total_cues(self) -> int:
        return len(self.cues)

    @property
    def kept_count(self) -> int:
        return len(self.kept_indices)

    @property
    def cut_count(self) -> int:
        return len(self.cues) - len(self.kept_indices)


@dataclass
class CombinedFilterReport:
    script_path: Path
    reports: list[FilterReport]
    narrations: list[NarrationBlock]
    ellipsis_trim: bool
    dry_run: bool
    timestamp: str = field(
        default_factory=lambda: datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    )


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


def normalize_text(text: str) -> str:
    text = HTML_TAG_RE.sub("", text).lower()
    text = NORMALIZE_RE.sub(" ", text)
    return re.sub(r"\s+", " ", text).strip()


def tokenize(text: str) -> list[str]:
    return [w for w in normalize_text(text).split() if w]


def parse_srt_blocks(content: str) -> list[SrtCue]:
    cues: list[SrtCue] = []
    blocks = re.split(r"\n\s*\n", content.strip())
    for block in blocks:
        lines = block.strip().splitlines()
        if len(lines) < 2:
            continue
        match = TIMESTAMP_RE.match(lines[1])
        if not match:
            continue
        start_sec = parse_srt_time(match.group(1))
        end_sec = parse_srt_time(match.group(2))
        text_lines = [HTML_TAG_RE.sub("", line).strip() for line in lines[2:]]
        text_lines = [line for line in text_lines if line and line not in SKIP_TEXT]
        if not text_lines:
            continue
        text = " ".join(text_lines)
        norm = normalize_text(text)
        if not norm:
            continue
        cues.append(
            SrtCue(
                index=len(cues),
                start_sec=start_sec,
                end_sec=end_sec,
                timestamp=lines[1].strip(),
                text=text,
                norm=norm,
                raw_block=block.strip(),
                words=norm.split(),
            )
        )
    return cues


def build_word_stream(cues: list[SrtCue]) -> list[tuple[str, int]]:
    stream: list[tuple[str, int]] = []
    for cue in cues:
        for word in cue.words:
            stream.append((word, cue.index))
    return stream


def parse_review_script(content: str) -> list[str]:
    bullets: list[str] = []
    for line in content.splitlines():
        stripped = line.strip()
        if stripped.startswith("*"):
            bullets.append(stripped.lstrip("*").strip())
    return bullets


def parse_multi_review_script(content: str) -> MultiReviewScript:
    narrations: list[NarrationBlock] = []
    bullets: list[SpeakerBullet] = []
    current_speaker: str | None = None
    current_narrator: str | None = None
    narration_lines: list[str] = []

    def flush_narration() -> None:
        nonlocal narration_lines, current_narrator
        if current_narrator and narration_lines:
            narrations.append(
                NarrationBlock(
                    speaker=current_narrator,
                    text=" ".join(narration_lines),
                )
            )
        narration_lines = []

    for line in content.splitlines():
        stripped = line.strip()
        if not stripped:
            continue

        if NARRATION_RE.match(stripped):
            flush_narration()
            current_narrator = stripped.strip("[]")
            continue

        if SPEAKER_HEADING_RE.match(stripped):
            flush_narration()
            current_narrator = None
            current_speaker = stripped
            continue

        if stripped.startswith("*"):
            flush_narration()
            current_narrator = None
            bullets.append(
                SpeakerBullet(
                    speaker=current_speaker or "",
                    text=stripped.lstrip("*").strip(),
                )
            )
            continue

        if current_narrator is not None:
            narration_lines.append(stripped)
            continue

        flush_narration()
        current_narrator = None
        current_speaker = stripped

    flush_narration()
    return MultiReviewScript(narrations=narrations, bullets=bullets)


def load_speaker_groups(path: Path) -> dict[str, list[str]]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"speaker groups file must be a JSON object: {path}")
    groups: dict[str, list[str]] = {}
    for key, value in data.items():
        if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
            raise ValueError(f"invalid speaker list for {key!r} in {path}")
        groups[key] = value
    return groups


def resolve_srt_path(srt_name: str, input_dir: Path) -> Path:
    basename = srt_name if srt_name.endswith(".srt") else f"{srt_name}.srt"
    candidate = input_dir / basename
    if candidate.is_file():
        return candidate.resolve()
    matches = sorted(input_dir.rglob(basename))
    if len(matches) == 1:
        return matches[0].resolve()
    if len(matches) > 1:
        paths = ", ".join(str(p.relative_to(input_dir)) for p in matches)
        raise FileNotFoundError(
            f"multiple SRT files named {basename!r} under {input_dir}: {paths}"
        )
    raise FileNotFoundError(f"source SRT not found for {srt_name!r} in {input_dir}")


def group_bullets_by_srt(
    bullets: list[SpeakerBullet],
    groups: dict[str, list[str]],
    input_dir: Path,
) -> dict[Path, list[SpeakerBullet]]:
    speaker_to_srt: dict[str, Path] = {}
    for srt_name, speakers in groups.items():
        srt_path = resolve_srt_path(srt_name, input_dir)
        for speaker in speakers:
            if speaker in speaker_to_srt:
                raise ValueError(
                    f"speaker {speaker!r} mapped to multiple SRT files in speaker groups"
                )
            speaker_to_srt[speaker] = srt_path

    grouped: dict[Path, list[SpeakerBullet]] = {}
    for bullet in bullets:
        if bullet.speaker not in speaker_to_srt:
            raise ValueError(
                f"no SRT mapping for speaker {bullet.speaker!r}; "
                f"update speaker-groups.json"
            )
        srt_path = speaker_to_srt[bullet.speaker]
        grouped.setdefault(srt_path, []).append(bullet)

    return grouped


def bullet_label(bullet: BulletResult) -> str:
    if bullet.speaker:
        return f"{bullet.speaker} — Bullet {bullet.number}"
    return f"Bullet {bullet.number}"


def split_fragments(bullet: str, ellipsis_trim: bool) -> list[str]:
    if not ellipsis_trim or not ELLIPSIS_RE.search(bullet):
        return [bullet.strip()] if bullet.strip() else []
    parts = [part.strip() for part in ELLIPSIS_RE.split(bullet) if part.strip()]
    return parts


def words_fuzzy_equal(a: str, b: str) -> bool:
    if a == b:
        return True
    aliases_a = SCRIPT_WORD_ALIASES.get(a, set())
    if b in aliases_a:
        return True
    aliases_b = SCRIPT_WORD_ALIASES.get(b, set())
    if a in aliases_b:
        return True
    if len(a) < 3 or len(b) < 3:
        return False
    return SequenceMatcher(None, a, b, autojunk=False).ratio() >= 0.85


def greedy_align_fragment(
    frag_words: list[str],
    word_stream: list[tuple[str, int]],
    search_start: int,
) -> tuple[float, list[int]]:
    """Return coverage ratio and stream indices of matched words."""
    if not frag_words:
        return 0.0, []

    best_coverage = 0.0
    best_positions: list[int] = []
    stream_len = len(word_stream)

    for start in range(search_start, stream_len):
        frag_idx = 0
        positions: list[int] = []
        stream_idx = start
        skipped_corpus = 0
        max_skip = max(25, len(frag_words) * 2)

        while frag_idx < len(frag_words) and stream_idx < stream_len:
            stream_word, _ = word_stream[stream_idx]
            if words_fuzzy_equal(stream_word, frag_words[frag_idx]):
                positions.append(stream_idx)
                frag_idx += 1
                stream_idx += 1
                skipped_corpus = 0
                continue

            stream_idx += 1
            skipped_corpus += 1
            if skipped_corpus > max_skip:
                break

        coverage = frag_idx / len(frag_words)
        if coverage > best_coverage:
            best_coverage = coverage
            best_positions = positions

        if best_coverage >= 0.98:
            break

    return best_coverage, best_positions


def match_fragment(
    fragment: str,
    cues: list[SrtCue],
    word_stream: list[tuple[str, int]],
    search_start: int,
    min_fragment_words: int,
    min_word_ratio: float,
    min_match_ratio: float,
) -> FragmentMatch | None:
    frag_words = tokenize(fragment)
    if len(frag_words) < min_fragment_words:
        return FragmentMatch(
            fragment=fragment,
            start_cue=-1,
            end_cue=-1,
            ratio=0.0,
            skipped=True,
            skip_reason=f"fewer than {min_fragment_words} words",
        )

    if search_start >= len(word_stream):
        return None

    coverage, positions = greedy_align_fragment(frag_words, word_stream, search_start)
    if coverage < min_match_ratio or not positions:
        return None

    matched_cues = {word_stream[pos][1] for pos in positions}
    cue_hit_counts: dict[int, int] = {}
    cue_word_counts: dict[int, int] = {}
    for pos in positions:
        cue_idx = word_stream[pos][1]
        cue_hit_counts[cue_idx] = cue_hit_counts.get(cue_idx, 0) + 1
    for cue_idx in matched_cues:
        cue_word_counts[cue_idx] = len(cues[cue_idx].words)

    kept_indices = [
        cue_idx
        for cue_idx in matched_cues
        if cue_hit_counts.get(cue_idx, 0) / cue_word_counts[cue_idx] >= min_word_ratio
    ]
    if not kept_indices:
        kept_indices = sorted(matched_cues)

    start_cue = min(kept_indices)
    end_cue = max(kept_indices)

    return FragmentMatch(
        fragment=fragment,
        start_cue=start_cue,
        end_cue=end_cue,
        ratio=coverage,
    )


def next_word_index_after_cue(word_stream: list[tuple[str, int]], cue_index: int) -> int:
    for i, (_, idx) in enumerate(word_stream):
        if idx > cue_index:
            return i
    return len(word_stream)


def process_bullet(
    bullet_number: int,
    bullet_text: str,
    cues: list[SrtCue],
    word_stream: list[tuple[str, int]],
    *,
    speaker: str = "",
    ellipsis_trim: bool,
    min_fragment_words: int,
    min_word_ratio: float,
    min_match_ratio: float,
) -> BulletResult:
    result = BulletResult(number=bullet_number, text=bullet_text, speaker=speaker)
    fragments = split_fragments(bullet_text, ellipsis_trim)
    search_start = 0

    for fragment in fragments:
        match = match_fragment(
            fragment,
            cues,
            word_stream,
            search_start,
            min_fragment_words,
            min_word_ratio,
            min_match_ratio,
        )
        if match is None:
            result.fragments.append(
                FragmentMatch(
                    fragment=fragment,
                    start_cue=-1,
                    end_cue=-1,
                    ratio=0.0,
                    skipped=True,
                    skip_reason="no match found",
                )
            )
            continue

        result.fragments.append(match)
        if match.skipped or match.start_cue < 0:
            continue

        for cue_idx in range(match.start_cue, match.end_cue + 1):
            result.kept_cues.add(cue_idx)

        search_start = next_word_index_after_cue(word_stream, match.end_cue)

    if ellipsis_trim and len(result.fragments) > 1:
        matched = [f for f in result.fragments if not f.skipped and f.start_cue >= 0]
        for prev, curr in zip(matched, matched[1:]):
            gap_start = prev.end_cue + 1
            gap_end = curr.start_cue - 1
            if gap_start <= gap_end:
                sample = cues[gap_start].text
                if gap_end > gap_start:
                    sample = f"{sample} ... {cues[gap_end].text}"
                result.gaps.append(GapCut(gap_start, gap_end, sample))

    return result


def match_from_edit_srt(
    full_cues: list[SrtCue],
    edit_content: str,
) -> set[int]:
    kept: set[int] = set()
    edit_cues = parse_srt_blocks(edit_content)
    if not edit_cues:
        return kept

    for edit_cue in edit_cues:
        edit_words = set(edit_cue.words)
        if not edit_words:
            continue
        best_idx = -1
        best_overlap = 0.0
        for cue in full_cues:
            if not cue.words:
                continue
            overlap = len(edit_words & set(cue.words)) / len(edit_words)
            if overlap > best_overlap:
                best_overlap = overlap
                best_idx = cue.index
        if best_idx >= 0 and best_overlap >= 0.5:
            kept.add(best_idx)
    return kept


def renumber_srt_blocks(blocks: list[str]) -> str:
    renumbered: list[str] = []
    for index, block in enumerate(blocks, start=1):
        lines = block.splitlines()
        lines[0] = str(index)
        renumbered.append("\n".join(lines))
    output = "\n\n".join(renumbered)
    return output + "\n"


def write_kept_srt(cues: list[SrtCue], kept_indices: set[int]) -> str:
    blocks = [cues[i].raw_block for i in sorted(kept_indices)]
    return renumber_srt_blocks(blocks)


def describe_cue_range(cues: list[SrtCue], start: int, end: int) -> str:
    return (
        f"cues {start + 1}-{end + 1} "
        f"@ {format_timestamp(cues[start].start_sec)} --> "
        f"{format_timestamp(cues[end].end_sec)}"
    )


def iter_timeline_blocks(
    cues: list[SrtCue],
    indices: set[int],
    *,
    kept: bool,
) -> list[TimelineBlock]:
    blocks: list[TimelineBlock] = []
    in_block = False
    block_start = 0

    for i in range(len(cues)):
        is_member = (i in indices) if kept else (i not in indices)

        if is_member:
            if not in_block:
                block_start = i
                in_block = True
        elif in_block:
            blocks.append(
                TimelineBlock(
                    start_cue=block_start,
                    end_cue=i - 1,
                    sample=cues[block_start].text,
                )
            )
            in_block = False

    if in_block:
        blocks.append(
            TimelineBlock(
                start_cue=block_start,
                end_cue=len(cues) - 1,
                sample=cues[block_start].text,
            )
        )

    return blocks


def collect_warnings(bullets: list[BulletResult]) -> list[FragmentMatch]:
    return [
        frag
        for bullet in bullets
        for frag in bullet.fragments
        if frag.skipped or frag.ratio < 0.55 or frag.start_cue < 0
    ]


def collect_report(
    cues: list[SrtCue],
    bullets: list[BulletResult],
    kept_indices: set[int],
    *,
    srt_path: Path,
    script_path: Path,
    ellipsis_trim: bool,
    dry_run: bool,
    narrations: list[NarrationBlock] | None = None,
) -> FilterReport:
    return FilterReport(
        srt_path=srt_path,
        script_path=script_path,
        cues=cues,
        kept_indices=kept_indices,
        ellipsis_trim=ellipsis_trim,
        dry_run=dry_run,
        bullets=bullets,
        kept_blocks=iter_timeline_blocks(cues, kept_indices, kept=True),
        cut_blocks=iter_timeline_blocks(cues, kept_indices, kept=False),
        warnings=collect_warnings(bullets),
        narrations=narrations or [],
    )


def format_report_text(report: FilterReport) -> str:
    cues = report.cues
    lines: list[str] = []
    lines.append("SRT Script Filter Report")
    lines.append("=" * 24)
    lines.append("")
    lines.append(f"Total source cues: {report.total_cues}")
    lines.append(f"Kept cues:         {report.kept_count}")
    lines.append(f"Cut cues:          {report.cut_count}")
    lines.append(f"Ellipsis trimming: {'on' if report.ellipsis_trim else 'off'}")
    lines.append("")

    if report.narrations:
        lines.append("Voiceover (not from SRT)")
        lines.append("-" * 28)
        for block in report.narrations:
            preview = block.text[:80] + ("..." if len(block.text) > 80 else "")
            lines.append(f"  [{block.speaker}] {preview}")
        lines.append("")

    lines.append("Per-bullet matches")
    lines.append("-" * 18)
    for bullet in report.bullets:
        preview = bullet.text[:72] + ("..." if len(bullet.text) > 72 else "")
        lines.append(f"\n{bullet_label(bullet)}: {preview}")
        for i, frag in enumerate(bullet.fragments, start=1):
            frag_preview = frag.fragment[:64] + ("..." if len(frag.fragment) > 64 else "")
            if frag.skipped or frag.start_cue < 0:
                reason = frag.skip_reason or "unmatched"
                lines.append(f"  Fragment {i}: SKIPPED ({reason})")
                lines.append(f"    \"{frag_preview}\"")
                continue
            lines.append(
                f"  Fragment {i}: {describe_cue_range(cues, frag.start_cue, frag.end_cue)} "
                f"ratio={frag.ratio:.2f}"
            )
            lines.append(f"    \"{frag_preview}\"")
        for gap in bullet.gaps:
            lines.append(
                f"  [CUT GAP] {describe_cue_range(cues, gap.start_cue, gap.end_cue)}"
            )
            sample = gap.sample[:80] + ("..." if len(gap.sample) > 80 else "")
            lines.append(f"    \"{sample}\"")

    lines.append("")
    lines.append("Kept blocks (timeline order)")
    lines.append("-" * 28)
    if not report.kept_blocks:
        lines.append("(none)")
    else:
        for block in report.kept_blocks:
            lines.append(
                f"  {describe_cue_range(cues, block.start_cue, block.end_cue)} | "
                f"\"{block.sample[:50]}...\""
            )

    lines.append("")
    lines.append("Major cut blocks (timeline order)")
    lines.append("-" * 30)
    for block in report.cut_blocks:
        lines.append(
            f"  {describe_cue_range(cues, block.start_cue, block.end_cue)} | "
            f"\"{block.sample[:50]}...\""
        )

    if report.warnings:
        lines.append("")
        lines.append("Review recommended")
        lines.append("-" * 18)
        for frag in report.warnings:
            preview = frag.fragment[:60] + ("..." if len(frag.fragment) > 60 else "")
            if frag.skipped:
                lines.append(f"  SKIPPED: \"{preview}\" ({frag.skip_reason})")
            else:
                lines.append(f"  LOW CONFIDENCE ({frag.ratio:.2f}): \"{preview}\"")

    lines.append("")
    return "\n".join(lines)


def format_report_html(report: FilterReport) -> str:
    cues = report.cues
    parts: list[str] = [
        "<!DOCTYPE html>",
        "<html lang='en'>",
        "<head>",
        "<meta charset='utf-8'>",
        "<meta name='viewport' content='width=device-width, initial-scale=1'>",
        "<title>SRT Script Filter Report</title>",
        "<style>",
        "body { font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif; "
        "margin: 2rem; line-height: 1.5; color: #1a1a1a; max-width: 960px; }",
        "h1 { margin-bottom: 0.25rem; }",
        ".meta { color: #555; margin-bottom: 2rem; }",
        "section { margin-bottom: 2rem; border: 1px solid #ddd; border-radius: 8px; "
        "padding: 1.25rem; }",
        "h2 { margin-top: 0; font-size: 1.2rem; }",
        "h3 { font-size: 1rem; margin-bottom: 0.5rem; }",
        "table { width: 100%; border-collapse: collapse; margin: 1rem 0; }",
        "th, td { text-align: left; padding: 0.5rem 0.75rem; border-bottom: 1px solid #eee; "
        "vertical-align: top; }",
        "th { background: #f7f7f7; }",
        "details { margin: 0.75rem 0; border: 1px solid #eee; border-radius: 6px; "
        "padding: 0.5rem 0.75rem; }",
        "summary { cursor: pointer; font-weight: 600; }",
        ".quote { font-family: ui-monospace, SFMono-Regular, Menlo, monospace; "
        "font-size: 0.9rem; color: #444; margin-top: 0.35rem; white-space: pre-wrap; }",
        ".badge { display: inline-block; font-size: 0.8rem; padding: 0.1rem 0.45rem; "
        "border-radius: 999px; font-weight: 600; }",
        ".badge-kept { background: #e8f5e9; color: #0a6e0a; }",
        ".badge-skipped { background: #fff3e0; color: #a65c00; }",
        ".badge-cut { background: #ffebee; color: #a40000; }",
        ".badge-warn { background: #fff8e1; color: #8a6d00; }",
        ".cut-gap { background: #fff5f5; }",
        ".summary-table td:last-child { font-weight: 600; }",
        ".bullet-preview { color: #555; font-size: 0.95rem; margin-bottom: 1rem; }",
        ".warning-item { margin: 0.75rem 0; padding: 0.75rem; background: #fff8e1; "
        "border-radius: 6px; border-left: 4px solid #f0b429; }",
        "</style>",
        "</head>",
        "<body>",
        "<h1>SRT Script Filter Report</h1>",
        "<div class='meta'>",
        f"<div>Generated: {html.escape(report.timestamp)}</div>",
        f"<div>Source SRT: {html.escape(report.srt_path.name)}</div>",
        f"<div>Script: {html.escape(report.script_path.name)}</div>",
        f"<div>Ellipsis trimming: {'on' if report.ellipsis_trim else 'off'}</div>",
        f"<div>Dry run: {'yes' if report.dry_run else 'no'}</div>",
        "</div>",
        "<section>",
        "<h2>Summary</h2>",
        "<table class='summary-table'><tbody>",
        f"<tr><td>Total source cues</td><td>{report.total_cues}</td></tr>",
        f"<tr><td>Kept cues</td><td>{report.kept_count}</td></tr>",
        f"<tr><td>Cut cues</td><td>{report.cut_count}</td></tr>",
        "</tbody></table>",
        "</section>",
    ]

    if report.narrations:
        parts.append("<section>")
        parts.append("<h2>Voiceover (not from SRT)</h2>")
        parts.append("<table><thead><tr><th>Speaker</th><th>Text</th></tr></thead><tbody>")
        for block in report.narrations:
            preview = block.text[:120] + ("..." if len(block.text) > 120 else "")
            parts.append("<tr>")
            parts.append(f"<td>{html.escape(block.speaker)}</td>")
            parts.append(f"<td class='quote'>{html.escape(preview)}</td>")
            parts.append("</tr>")
        parts.append("</tbody></table>")
        parts.append("</section>")

    if report.bullets:
        parts.append("<section>")
        parts.append("<h2>Per-bullet matches</h2>")
        for bullet in report.bullets:
            preview = bullet.text[:120] + ("..." if len(bullet.text) > 120 else "")
            parts.append(f"<h3>{html.escape(bullet_label(bullet))}</h3>")
            parts.append(f"<div class='bullet-preview'>{html.escape(preview)}</div>")
            parts.append(
                "<table><thead><tr>"
                "<th>#</th><th>Status</th><th>Cue range</th><th>Coverage</th><th>Text</th>"
                "</tr></thead><tbody>"
            )
            for i, frag in enumerate(bullet.fragments, start=1):
                frag_preview = frag.fragment[:100] + (
                    "..." if len(frag.fragment) > 100 else ""
                )
                if frag.skipped or frag.start_cue < 0:
                    reason = frag.skip_reason or "unmatched"
                    parts.append("<tr>")
                    parts.append(f"<td>{i}</td>")
                    parts.append(
                        f"<td><span class='badge badge-skipped'>SKIPPED</span> "
                        f"{html.escape(reason)}</td>"
                    )
                    parts.append("<td>—</td><td>—</td>")
                    parts.append(f"<td class='quote'>{html.escape(frag_preview)}</td>")
                    parts.append("</tr>")
                    continue
                parts.append("<tr>")
                parts.append(f"<td>{i}</td>")
                parts.append("<td><span class='badge badge-kept'>KEPT</span></td>")
                parts.append(
                    f"<td>{html.escape(describe_cue_range(cues, frag.start_cue, frag.end_cue))}</td>"
                )
                parts.append(f"<td>{frag.ratio:.0%}</td>")
                parts.append(f"<td class='quote'>{html.escape(frag_preview)}</td>")
                parts.append("</tr>")
            for gap in bullet.gaps:
                sample = gap.sample[:100] + ("..." if len(gap.sample) > 100 else "")
                parts.append("<tr class='cut-gap'>")
                parts.append("<td></td>")
                parts.append("<td><span class='badge badge-cut'>CUT GAP</span></td>")
                parts.append(
                    f"<td>{html.escape(describe_cue_range(cues, gap.start_cue, gap.end_cue))}</td>"
                )
                parts.append("<td></td>")
                parts.append(f"<td class='quote'>{html.escape(sample)}</td>")
                parts.append("</tr>")
            parts.append("</tbody></table>")
        parts.append("</section>")

    parts.append("<section>")
    parts.append("<h2>Kept blocks (timeline order)</h2>")
    if not report.kept_blocks:
        parts.append("<p>(none)</p>")
    else:
        parts.append("<table><thead><tr><th>Range</th><th>Sample</th></tr></thead><tbody>")
        for block in report.kept_blocks:
            sample = block.sample[:80] + ("..." if len(block.sample) > 80 else "")
            parts.append("<tr>")
            parts.append(
                f"<td>{html.escape(describe_cue_range(cues, block.start_cue, block.end_cue))}</td>"
            )
            parts.append(f"<td class='quote'>{html.escape(sample)}</td>")
            parts.append("</tr>")
        parts.append("</tbody></table>")
    parts.append("</section>")

    parts.append("<section>")
    parts.append("<h2>Major cut blocks (timeline order)</h2>")
    if not report.cut_blocks:
        parts.append("<p>(none)</p>")
    else:
        parts.append("<table><thead><tr><th>Range</th><th>Sample</th></tr></thead><tbody>")
        for block in report.cut_blocks:
            sample = block.sample[:80] + ("..." if len(block.sample) > 80 else "")
            parts.append("<tr>")
            parts.append(
                f"<td>{html.escape(describe_cue_range(cues, block.start_cue, block.end_cue))}</td>"
            )
            parts.append(f"<td class='quote'>{html.escape(sample)}</td>")
            parts.append("</tr>")
        parts.append("</tbody></table>")
    parts.append("</section>")

    if report.warnings:
        parts.append("<section>")
        parts.append("<h2>Review recommended</h2>")
        for frag in report.warnings:
            preview = frag.fragment[:80] + ("..." if len(frag.fragment) > 80 else "")
            parts.append("<div class='warning-item'>")
            if frag.skipped:
                parts.append(
                    f"<span class='badge badge-skipped'>SKIPPED</span> "
                    f"{html.escape(frag.skip_reason or 'unmatched')}"
                )
            else:
                parts.append(
                    f"<span class='badge badge-warn'>LOW CONFIDENCE</span> "
                    f"{frag.ratio:.0%}"
                )
            parts.append(f"<div class='quote'>{html.escape(preview)}</div>")
            parts.append("</div>")
        parts.append("</section>")

    parts.extend(["</body>", "</html>"])
    return "\n".join(parts)


def format_combined_report_text(combined: CombinedFilterReport) -> str:
    lines: list[str] = [
        "SRT Script Filter Report (Combined)",
        "=" * 37,
        "",
        f"Script: {combined.script_path.name}",
        f"Ellipsis trimming: {'on' if combined.ellipsis_trim else 'off'}",
        f"Dry run: {'yes' if combined.dry_run else 'no'}",
        "",
    ]

    if combined.narrations:
        lines.append("Voiceover (not from SRT)")
        lines.append("-" * 28)
        for block in combined.narrations:
            preview = block.text[:80] + ("..." if len(block.text) > 80 else "")
            lines.append(f"  [{block.speaker}] {preview}")
        lines.append("")

    for report in combined.reports:
        lines.append(f"=== {report.srt_path.name} ===")
        lines.append(
            f"Kept {report.kept_count}/{report.total_cues} cues → "
            f"{report.srt_path.stem}.kept.srt"
        )
        lines.append("")
        lines.append(format_report_text(report))
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def format_combined_report_html(combined: CombinedFilterReport) -> str:
    parts: list[str] = [
        "<!DOCTYPE html>",
        "<html lang='en'>",
        "<head>",
        "<meta charset='utf-8'>",
        "<meta name='viewport' content='width=device-width, initial-scale=1'>",
        "<title>SRT Script Filter Report (Combined)</title>",
        "<style>",
        "body { font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif; "
        "margin: 2rem; line-height: 1.5; color: #1a1a1a; max-width: 960px; }",
        "h1 { margin-bottom: 0.25rem; }",
        ".meta { color: #555; margin-bottom: 2rem; }",
        "section { margin-bottom: 2rem; border: 1px solid #ddd; border-radius: 8px; "
        "padding: 1.25rem; }",
        "h2 { margin-top: 0; font-size: 1.2rem; }",
        ".quote { font-family: ui-monospace, SFMono-Regular, Menlo, monospace; "
        "font-size: 0.9rem; color: #444; white-space: pre-wrap; }",
        "table { width: 100%; border-collapse: collapse; margin: 1rem 0; }",
        "th, td { text-align: left; padding: 0.5rem 0.75rem; border-bottom: 1px solid #eee; }",
        "th { background: #f7f7f7; }",
        ".file-section { border-top: 3px solid #2947a9; }",
        "</style>",
        "</head>",
        "<body>",
        "<h1>SRT Script Filter Report (Combined)</h1>",
        "<div class='meta'>",
        f"<div>Generated: {html.escape(combined.timestamp)}</div>",
        f"<div>Script: {html.escape(combined.script_path.name)}</div>",
        f"<div>Ellipsis trimming: {'on' if combined.ellipsis_trim else 'off'}</div>",
        f"<div>Dry run: {'yes' if combined.dry_run else 'no'}</div>",
        "</div>",
    ]

    if combined.narrations:
        parts.append("<section>")
        parts.append("<h2>Voiceover (not from SRT)</h2>")
        parts.append("<table><thead><tr><th>Speaker</th><th>Text</th></tr></thead><tbody>")
        for block in combined.narrations:
            preview = block.text[:120] + ("..." if len(block.text) > 120 else "")
            parts.append("<tr>")
            parts.append(f"<td>{html.escape(block.speaker)}</td>")
            parts.append(f"<td class='quote'>{html.escape(preview)}</td>")
            parts.append("</tr>")
        parts.append("</tbody></table>")
        parts.append("</section>")

    for report in combined.reports:
        parts.append("<section class='file-section'>")
        parts.append(f"<h2>{html.escape(report.srt_path.name)}</h2>")
        parts.append(
            f"<p>Kept <strong>{report.kept_count}</strong> of "
            f"<strong>{report.total_cues}</strong> cues → "
            f"<code>{html.escape(report.srt_path.stem)}.kept.srt</code></p>"
        )
        inner = format_report_html(report)
        body_start = inner.find("<section>")
        body_end = inner.rfind("</body>")
        if body_start >= 0 and body_end > body_start:
            parts.append(inner[body_start:body_end])
        parts.append("</section>")

    parts.extend(["</body>", "</html>"])
    return "\n".join(parts)


def load_srt_cues(srt_path: Path, use_corrected: bool) -> tuple[list[SrtCue], Path]:
    srt_source = srt_path
    if use_corrected:
        corrected = srt_path.with_name(f"{srt_path.stem}.corrected.srt")
        if corrected.exists():
            srt_source = corrected

    cues = parse_srt_blocks(srt_source.read_text(encoding="utf-8"))
    if not cues:
        raise ValueError(f"no cues found in {srt_source}")
    return cues, srt_source


def filter_bullets_for_srt(
    srt_path: Path,
    speaker_bullets: list[SpeakerBullet],
    *,
    use_corrected: bool,
    ellipsis_trim: bool,
    min_fragment_words: int,
    min_word_ratio: float,
    min_match_ratio: float,
) -> tuple[set[int], list[BulletResult], list[SrtCue]]:
    cues, _ = load_srt_cues(srt_path, use_corrected)
    word_stream = build_word_stream(cues)
    bullet_results: list[BulletResult] = []
    kept: set[int] = set()

    for number, speaker_bullet in enumerate(speaker_bullets, start=1):
        bullet_result = process_bullet(
            number,
            speaker_bullet.text,
            cues,
            word_stream,
            speaker=speaker_bullet.speaker,
            ellipsis_trim=ellipsis_trim,
            min_fragment_words=min_fragment_words,
            min_word_ratio=min_word_ratio,
            min_match_ratio=min_match_ratio,
        )
        bullet_results.append(bullet_result)
        kept.update(bullet_result.kept_cues)

    return kept, bullet_results, cues


def filter_srt_by_script(
    srt_path: Path,
    script_path: Path,
    *,
    use_corrected: bool,
    ellipsis_trim: bool,
    min_fragment_words: int,
    min_word_ratio: float,
    min_match_ratio: float,
) -> tuple[set[int], list[BulletResult], list[SrtCue]]:
    cues, srt_source = load_srt_cues(srt_path, use_corrected)

    script_content = script_path.read_text(encoding="utf-8")
    if script_path.suffix.lower() == ".srt":
        kept = match_from_edit_srt(cues, script_content)
        return kept, [], cues

    bullets_text = parse_review_script(script_content)
    if not bullets_text:
        raise ValueError(f"no bullet sections found in {script_path}")

    speaker_bullets = [SpeakerBullet(speaker="", text=text) for text in bullets_text]
    return filter_bullets_for_srt(
        srt_path,
        speaker_bullets,
        use_corrected=use_corrected,
        ellipsis_trim=ellipsis_trim,
        min_fragment_words=min_fragment_words,
        min_word_ratio=min_word_ratio,
        min_match_ratio=min_match_ratio,
    )


def run_multi_filter(
    script_path: Path,
    input_dir: Path,
    groups_path: Path,
    *,
    use_corrected: bool,
    ellipsis_trim: bool,
    dry_run: bool,
    min_fragment_words: int,
    min_word_ratio: float,
    min_match_ratio: float,
    write_html: bool,
) -> tuple[list[FilterReport], list[NarrationBlock]]:
    script_content = script_path.read_text(encoding="utf-8")
    multi_script = parse_multi_review_script(script_content)
    groups = load_speaker_groups(groups_path)
    grouped = group_bullets_by_srt(multi_script.bullets, groups, input_dir)

    reports: list[FilterReport] = []
    for srt_path, speaker_bullets in sorted(grouped.items(), key=lambda item: item[0].name):
        kept, bullet_results, cues = filter_bullets_for_srt(
            srt_path,
            speaker_bullets,
            use_corrected=use_corrected,
            ellipsis_trim=ellipsis_trim,
            min_fragment_words=min_fragment_words,
            min_word_ratio=min_word_ratio,
            min_match_ratio=min_match_ratio,
        )

        output_path = srt_path.with_name(f"{srt_path.stem}.kept.srt")
        report_path = srt_path.with_name(f"{srt_path.stem}.cut-report.txt")
        report_data = collect_report(
            cues,
            bullet_results,
            kept,
            srt_path=srt_path,
            script_path=script_path,
            ellipsis_trim=ellipsis_trim,
            dry_run=dry_run,
            narrations=multi_script.narrations,
        )
        reports.append(report_data)

        report_path.write_text(format_report_text(report_data), encoding="utf-8")
        print(
            f"Report: {report_path} ({len(kept)}/{len(cues)} cues kept)",
            file=sys.stderr,
        )

        if write_html:
            html_path = srt_path.with_name(f"{srt_path.stem}.cut-report.html")
            html_path.write_text(format_report_html(report_data), encoding="utf-8")
            print(f"HTML report: {html_path}", file=sys.stderr)

        if dry_run:
            continue

        if not kept:
            print(
                f"Warning: no cues matched for {srt_path.name}; skipping SRT output.",
                file=sys.stderr,
            )
            continue

        output_path.write_text(write_kept_srt(cues, kept), encoding="utf-8")
        print(f"Output: {output_path}", file=sys.stderr)

    return reports, multi_script.narrations


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Filter a full SRT to cues that match an edited review script."
    )
    parser.add_argument(
        "--srt",
        type=Path,
        default=None,
        help="Full source .srt file (required for single-interview scripts)",
    )
    parser.add_argument(
        "--script",
        type=Path,
        required=True,
        help="Edited review script (.txt with * bullets) or edited .srt",
    )
    parser.add_argument(
        "--input-dir",
        type=Path,
        default=Path("."),
        help="Folder containing Sharing_*.srt files for multi-interview scripts",
    )
    parser.add_argument(
        "--speaker-groups",
        type=Path,
        default=None,
        help="JSON mapping speakers to source SRT files (default: speaker-groups.json)",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Trimmed .srt output (single-interview mode; default: {srt_stem}.kept.srt)",
    )
    parser.add_argument(
        "--report",
        type=Path,
        default=None,
        help="Match report output (default: {srt_stem}.cut-report.txt)",
    )
    parser.add_argument(
        "--report-html",
        nargs="?",
        const="",
        default=None,
        metavar="PATH",
        help="Write HTML report (default: {srt_stem}.cut-report.html per output)",
    )
    parser.add_argument(
        "--combined-report",
        type=Path,
        default=None,
        help="Write a combined summary report (.txt; use .html extension for HTML)",
    )
    parser.add_argument(
        "--use-corrected",
        action="store_true",
        help="Match against .corrected.srt sidecar when present",
    )
    parser.add_argument(
        "--min-word-ratio",
        type=float,
        default=0.5,
        help="Fraction of cue words that must match a fragment (default: 0.5)",
    )
    parser.add_argument(
        "--min-match-ratio",
        type=float,
        default=0.55,
        help="Minimum fragment word coverage to accept a match (default: 0.55)",
    )
    parser.add_argument(
        "--min-fragment-words",
        type=int,
        default=4,
        help="Skip script fragments shorter than this many words (default: 4)",
    )
    parser.add_argument(
        "--no-ellipsis-trim",
        action="store_true",
        help="Disable ellipsis-based sub-cue trimming; match whole bullets only",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Write report only; do not write trimmed SRT",
    )
    args = parser.parse_args()

    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from toolkit.filter import run_filter
    from toolkit.progress import stderr_progress

    script_path = args.script.resolve()
    input_dir = args.input_dir.resolve()
    ellipsis_trim = not args.no_ellipsis_trim

    result = run_filter(
        script_path,
        srt_path=args.srt.resolve() if args.srt else None,
        input_dir=input_dir,
        speaker_groups=args.speaker_groups.resolve() if args.speaker_groups else None,
        output_path=args.output.resolve() if args.output else None,
        report_path=args.report.resolve() if args.report else None,
        report_html=args.report_html,
        combined_report=args.combined_report.resolve() if args.combined_report else None,
        use_corrected=args.use_corrected,
        min_word_ratio=args.min_word_ratio,
        min_match_ratio=args.min_match_ratio,
        min_fragment_words=args.min_fragment_words,
        ellipsis_trim=ellipsis_trim,
        dry_run=args.dry_run,
        on_progress=stderr_progress,
    )
    return result.exit_code


if __name__ == "__main__":
    raise SystemExit(main())
