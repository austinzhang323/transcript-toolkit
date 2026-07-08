#!/usr/bin/env python3
"""Apply glossary, regex, and context-guarded corrections to .txt and .srt files."""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

FLAG_MAP = {
    "IGNORECASE": re.IGNORECASE,
    "MULTILINE": re.MULTILINE,
}

# Joins dialogue lines during SRT processing; must not appear in subtitle text.
SRT_DIALOGUE_SEP = "\x1e"
BRACKET_REMOVAL_RULE_ID = "bracket-line-removal"
CONTEXT_RADIUS = 40
CONTEXT_MAX_LEN = 80


@dataclass
class Rule:
    id: str
    type: str
    enabled: bool = True
    find: str = ""
    replace: str = ""
    whole_word: bool = False
    case_sensitive: bool = True
    pattern: str = ""
    flags: list[str] = field(default_factory=list)
    window: int = 30
    near: list[str] = field(default_factory=list)
    before: list[str] | None = None
    after: list[str] | None = None


@dataclass
class Change:
    rule_id: str
    original: str
    replacement: str
    context: str
    location: str | None = None


@dataclass
class DialogueLineMeta:
    cue_number: int
    timestamp: str
    line_in_cue: int


@dataclass
class LocationResolver:
    line_starts: list[int]
    line_lengths: list[int]
    metadata: list[DialogueLineMeta] | None = None

    def resolve(self, offset: int) -> str | None:
        index = self._dialogue_index_at_offset(offset)
        if self.metadata is not None:
            meta = self.metadata[index]
            return f"cue {meta.cue_number} @ {meta.timestamp}"
        return f"line {index + 1}"

    def _dialogue_index_at_offset(self, offset: int) -> int:
        for index, start in enumerate(self.line_starts):
            end = start + self.line_lengths[index]
            if start <= offset < end:
                return index
        return max(0, len(self.line_starts) - 1)


@dataclass
class ApplyResult:
    text: str
    counts: dict[str, int] = field(default_factory=dict)
    verbose_lines: list[str] = field(default_factory=list)
    bracket_lines_removed: int = 0
    changes: list[Change] = field(default_factory=list)


@dataclass
class FileReport:
    input_path: Path
    output_path: Path
    result: ApplyResult
    skipped: bool = False
    failed: bool = False
    error: str | None = None


@dataclass
class RunMeta:
    corrections_path: Path
    dry_run: bool
    remove_bracket_lines: bool
    timestamp: str


def line_has_brackets(text: str) -> bool:
    return "[" in text


def load_rules(path: Path) -> list[Rule]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if "rules" not in data or not isinstance(data["rules"], list):
        raise ValueError('corrections file must contain a "rules" array')

    rules: list[Rule] = []
    for i, raw in enumerate(data["rules"]):
        if not isinstance(raw, dict):
            raise ValueError(f"rule at index {i} must be an object")
        if "id" not in raw or "type" not in raw:
            raise ValueError(f"rule at index {i} must have id and type")

        rule_type = raw["type"]
        if rule_type not in {"glossary", "regex", "context"}:
            raise ValueError(f'rule "{raw["id"]}" has unsupported type: {rule_type}')

        rules.append(
            Rule(
                id=raw["id"],
                type=rule_type,
                enabled=raw.get("enabled", True),
                find=raw.get("find", ""),
                replace=raw.get("replace", ""),
                whole_word=raw.get("whole_word", False),
                case_sensitive=raw.get("case_sensitive", True),
                pattern=raw.get("pattern", ""),
                flags=raw.get("flags", []),
                window=raw.get("window", 30),
                near=raw.get("near", []),
                before=raw.get("before"),
                after=raw.get("after"),
            )
        )
    return rules


def compile_flags(flag_names: list[str], case_sensitive: bool = True) -> int:
    flags = 0
    for name in flag_names:
        if name not in FLAG_MAP:
            raise ValueError(f"unsupported regex flag: {name}")
        flags |= FLAG_MAP[name]
    if not case_sensitive:
        flags |= re.IGNORECASE
    return flags


def glossary_pattern(rule: Rule) -> re.Pattern[str]:
    escaped = re.escape(rule.find)
    body = rf"\b{escaped}\b" if rule.whole_word else escaped
    flags = 0 if rule.case_sensitive else re.IGNORECASE
    return re.compile(body, flags)


def display_snippet(text: str) -> str:
    return re.sub(r"\s+", " ", text.replace(SRT_DIALOGUE_SEP, " ")).strip()


def make_context(text: str, start: int, end: int) -> str:
    snippet = display_snippet(text[max(0, start - CONTEXT_RADIUS) : end + CONTEXT_RADIUS])
    if len(snippet) <= CONTEXT_MAX_LEN:
        return snippet
    match_text = display_snippet(text[start:end])
    match_at = snippet.find(match_text)
    if match_at < 0:
        return snippet[: CONTEXT_MAX_LEN - 3] + "..."
    before_budget = max(0, (CONTEXT_MAX_LEN - len(match_text)) // 2)
    slice_start = max(0, match_at - before_budget)
    trimmed = snippet[slice_start : slice_start + CONTEXT_MAX_LEN]
    prefix = "..." if slice_start > 0 else ""
    suffix = "..." if slice_start + CONTEXT_MAX_LEN < len(snippet) else ""
    return f"{prefix}{trimmed}{suffix}"


def build_location_resolver_for_text(text: str) -> LocationResolver:
    line_starts: list[int] = []
    line_lengths: list[int] = []
    start = 0
    for line in text.splitlines(keepends=True):
        line_starts.append(start)
        line_lengths.append(len(line.rstrip("\n\r")))
        start += len(line)
    if not line_starts:
        line_starts = [0]
        line_lengths = [len(text)]
    return LocationResolver(line_starts, line_lengths)


def build_location_resolver_for_dialogue(
    dialogue_lines: list[str],
    metadata: list[DialogueLineMeta],
) -> LocationResolver:
    line_starts: list[int] = []
    line_lengths: list[int] = []
    pos = 0
    for index, line in enumerate(dialogue_lines):
        line_starts.append(pos)
        line_lengths.append(len(line))
        pos += len(line)
        if index < len(dialogue_lines) - 1:
            pos += len(SRT_DIALOGUE_SEP)
    return LocationResolver(line_starts, line_lengths, metadata)


def record_change(
    changes: list[Change],
    rule_id: str,
    original: str,
    replacement: str,
    text: str,
    start: int,
    end: int,
    resolver: LocationResolver | None,
) -> None:
    changes.append(
        Change(
            rule_id=rule_id,
            original=original,
            replacement=replacement,
            context=make_context(text, start, end),
            location=resolver.resolve(start) if resolver else None,
        )
    )


def context_allowed(
    text: str,
    start: int,
    end: int,
    rule: Rule,
) -> bool:
    if rule.before is None and rule.after is None:
        surrounding = text[max(0, start - rule.window) : end + rule.window]
        return any(term in surrounding for term in rule.near)

    before_ok = True
    after_ok = True

    if rule.before is not None:
        left = text[max(0, start - rule.window) : start]
        before_ok = any(term in left for term in rule.before)

    if rule.after is not None:
        right = text[end : end + rule.window]
        after_ok = any(term in right for term in rule.after)

    return before_ok and after_ok


def apply_glossary(
    text: str,
    rule: Rule,
    verbose: bool,
    resolver: LocationResolver | None,
) -> ApplyResult:
    pattern = glossary_pattern(rule)
    counts: dict[str, int] = {rule.id: 0}
    verbose_lines: list[str] = []
    changes: list[Change] = []

    def replacer(match: re.Match[str]) -> str:
        counts[rule.id] += 1
        record_change(
            changes,
            rule.id,
            match.group(0),
            rule.replace,
            text,
            match.start(),
            match.end(),
            resolver,
        )
        if verbose:
            verbose_lines.append(
                f"  [{rule.id}] {match.group(0)!r} -> {rule.replace!r} "
                f"... {make_context(text, match.start(), match.end())!r}"
            )
        return rule.replace

    return ApplyResult(
        pattern.sub(replacer, text), counts, verbose_lines, changes=changes
    )


def apply_regex_rule(
    text: str,
    rule: Rule,
    verbose: bool,
    resolver: LocationResolver | None,
) -> ApplyResult:
    flags = compile_flags(rule.flags)
    pattern = re.compile(rule.pattern, flags)
    counts: dict[str, int] = {rule.id: 0}
    verbose_lines: list[str] = []
    changes: list[Change] = []

    def replacer(match: re.Match[str]) -> str:
        counts[rule.id] += 1
        record_change(
            changes,
            rule.id,
            match.group(0),
            rule.replace,
            text,
            match.start(),
            match.end(),
            resolver,
        )
        if verbose:
            verbose_lines.append(
                f"  [{rule.id}] {match.group(0)!r} -> {rule.replace!r} "
                f"... {make_context(text, match.start(), match.end())!r}"
            )
        return rule.replace

    return ApplyResult(
        pattern.sub(replacer, text), counts, verbose_lines, changes=changes
    )


def apply_context_rule(
    text: str,
    rule: Rule,
    verbose: bool,
    resolver: LocationResolver | None,
) -> ApplyResult:
    pattern = glossary_pattern(rule)
    counts: dict[str, int] = {rule.id: 0}
    verbose_lines: list[str] = []
    changes: list[Change] = []
    pieces: list[str] = []
    last = 0

    for match in pattern.finditer(text):
        pieces.append(text[last : match.start()])
        if context_allowed(text, match.start(), match.end(), rule):
            counts[rule.id] += 1
            record_change(
                changes,
                rule.id,
                match.group(0),
                rule.replace,
                text,
                match.start(),
                match.end(),
                resolver,
            )
            if verbose:
                verbose_lines.append(
                    f"  [{rule.id}] {match.group(0)!r} -> {rule.replace!r} "
                    f"... {make_context(text, match.start(), match.end())!r}"
                )
            pieces.append(rule.replace)
        else:
            pieces.append(match.group(0))
        last = match.end()

    pieces.append(text[last:])
    return ApplyResult("".join(pieces), counts, verbose_lines, changes=changes)


def apply_rule(
    text: str,
    rule: Rule,
    verbose: bool,
    resolver: LocationResolver | None,
) -> ApplyResult:
    if rule.type == "glossary":
        if not rule.find:
            raise ValueError(f'glossary rule "{rule.id}" requires "find"')
        return apply_glossary(text, rule, verbose, resolver)
    if rule.type == "regex":
        if not rule.pattern:
            raise ValueError(f'regex rule "{rule.id}" requires "pattern"')
        return apply_regex_rule(text, rule, verbose, resolver)
    if rule.type == "context":
        if not rule.find:
            raise ValueError(f'context rule "{rule.id}" requires "find"')
        if not rule.near and rule.before is None and rule.after is None:
            raise ValueError(
                f'context rule "{rule.id}" requires "near", "before", or "after"'
            )
        return apply_context_rule(text, rule, verbose, resolver)
    raise ValueError(f'unsupported rule type: {rule.type}')


def apply_all_rules(
    text: str,
    rules: list[Rule],
    verbose: bool,
    resolver: LocationResolver | None = None,
) -> ApplyResult:
    total_counts: dict[str, int] = {}
    all_verbose: list[str] = []
    all_changes: list[Change] = []
    current = text

    for rule in rules:
        if not rule.enabled:
            continue
        result = apply_rule(current, rule, verbose, resolver)
        current = result.text
        for rule_id, count in result.counts.items():
            total_counts[rule_id] = total_counts.get(rule_id, 0) + count
        all_verbose.extend(result.verbose_lines)
        all_changes.extend(result.changes)

    return ApplyResult(current, total_counts, all_verbose, changes=all_changes)


def is_corrected_output(path: Path) -> bool:
    return ".corrected." in path.name


def find_input_files(input_dir: Path, recursive: bool) -> list[Path]:
    if recursive:
        patterns = ("**/*.txt", "**/*.srt")
    else:
        patterns = ("*.txt", "*.srt")
    files: list[Path] = []
    for pattern in patterns:
        files.extend(input_dir.glob(pattern))
    return sorted(p for p in files if not is_corrected_output(p))


def corrected_output_path(
    input_path: Path,
    input_dir: Path,
    output_dir: Path | None,
) -> Path:
    name = f"{input_path.stem}.corrected{input_path.suffix}"
    if output_dir is None:
        return input_path.with_name(name)
    if input_dir.resolve() == output_dir.resolve():
        return output_dir / name
    try:
        relative = input_path.relative_to(input_dir)
    except ValueError:
        relative = Path(input_path.name)
    return output_dir / relative.parent / name


def should_skip(out_path: Path, force: bool) -> bool:
    return out_path.exists() and not force


def format_counts(counts: dict[str, int]) -> str:
    active = [f"{rule_id}:{count}" for rule_id, count in counts.items() if count > 0]
    total = sum(counts.values())
    if not active:
        return f"{total} replacements"
    return f"{total} replacements ({', '.join(active)})"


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


def split_srt_blocks(content: str) -> tuple[list[str], str]:
    trailing_newline = content.endswith("\n")
    stripped = content.strip("\n")
    if not stripped:
        return [], "\n" if trailing_newline else ""
    return re.split(r"\n\s*\n", stripped), "\n" if trailing_newline else ""


def parse_srt_dialogue(content: str) -> tuple[list[str], list[DialogueLineMeta], list[str], list[int], str]:
    blocks, trailing = split_srt_blocks(content)
    dialogue_lines: list[str] = []
    metadata: list[DialogueLineMeta] = []
    block_dialogue_counts: list[int] = []

    for block in blocks:
        lines = block.splitlines()
        if len(lines) < 2:
            block_dialogue_counts.append(0)
            continue
        cue_number = int(lines[0].strip()) if lines[0].strip().isdigit() else 0
        timestamp = lines[1].strip()
        block_lines = lines[2:]
        block_dialogue_counts.append(len(block_lines))
        for line_in_cue, line in enumerate(block_lines, start=1):
            dialogue_lines.append(line)
            metadata.append(
                DialogueLineMeta(cue_number, timestamp, line_in_cue)
            )

    return dialogue_lines, metadata, blocks, block_dialogue_counts, trailing


def rebuild_srt(
    blocks: list[str],
    block_dialogue_counts: list[int],
    corrected_lines: list[str],
    trailing: str,
) -> str:
    line_index = 0
    corrected_blocks: list[str] = []
    for block, dialogue_count in zip(blocks, block_dialogue_counts):
        lines = block.splitlines()
        if dialogue_count == 0:
            corrected_blocks.append(block)
            continue
        header = lines[:2]
        new_dialogue = corrected_lines[line_index : line_index + dialogue_count]
        line_index += dialogue_count
        corrected_blocks.append("\n".join(header + new_dialogue))

    output = "\n\n".join(corrected_blocks)
    if trailing:
        output += "\n"
    return output


def correct_srt_content(content: str, rules: list[Rule], verbose: bool) -> ApplyResult:
    dialogue_lines, metadata, blocks, block_dialogue_counts, trailing = parse_srt_dialogue(
        content
    )
    if not dialogue_lines:
        return ApplyResult(content, {}, [])

    if any(SRT_DIALOGUE_SEP in line for line in dialogue_lines):
        raise ValueError("subtitle text contains unsupported separator character")

    joined = SRT_DIALOGUE_SEP.join(dialogue_lines)
    resolver = build_location_resolver_for_dialogue(dialogue_lines, metadata)
    result = apply_all_rules(joined, rules, verbose, resolver)
    corrected_lines = result.text.split(SRT_DIALOGUE_SEP)
    if len(corrected_lines) != len(dialogue_lines):
        raise ValueError(
            "correction changed dialogue line count in SRT "
            f"(expected {len(dialogue_lines)}, got {len(corrected_lines)})"
        )

    output = rebuild_srt(blocks, block_dialogue_counts, corrected_lines, trailing)
    return ApplyResult(
        output,
        result.counts,
        result.verbose_lines,
        changes=result.changes,
    )


def correct_txt_content(content: str, rules: list[Rule], verbose: bool) -> ApplyResult:
    resolver = build_location_resolver_for_text(content)
    return apply_all_rules(content, rules, verbose, resolver)


def remove_bracket_lines_from_txt(content: str) -> tuple[str, list[Change]]:
    lines = content.splitlines(keepends=True)
    kept: list[str] = []
    changes: list[Change] = []
    line_number = 0

    for line in lines:
        line_number += 1
        stripped = line.rstrip("\n\r")
        if line_has_brackets(stripped):
            changes.append(
                Change(
                    rule_id=BRACKET_REMOVAL_RULE_ID,
                    original=stripped,
                    replacement="(removed)",
                    context=stripped[:CONTEXT_MAX_LEN],
                    location=f"line {line_number}",
                )
            )
        else:
            kept.append(line)

    return "".join(kept), changes


def remove_bracket_lines_from_srt(content: str) -> tuple[str, list[Change]]:
    blocks, trailing = split_srt_blocks(content)
    changes: list[Change] = []
    new_blocks: list[str] = []

    for block in blocks:
        lines = block.splitlines()
        if len(lines) < 2:
            continue
        header = lines[:2]
        cue_number = header[0].strip()
        timestamp = header[1].strip()
        dialogue = lines[2:]
        kept: list[str] = []
        for line in dialogue:
            if line_has_brackets(line):
                changes.append(
                    Change(
                        rule_id=BRACKET_REMOVAL_RULE_ID,
                        original=line,
                        replacement="(removed)",
                        context=line[:CONTEXT_MAX_LEN],
                        location=f"cue {cue_number} @ {timestamp}",
                    )
                )
            else:
                kept.append(line)
        if kept:
            new_blocks.append("\n".join(header + kept))

    renumbered: list[str] = []
    for index, block in enumerate(new_blocks, start=1):
        block_lines = block.splitlines()
        block_lines[0] = str(index)
        renumbered.append("\n".join(block_lines))

    output = "\n\n".join(renumbered)
    if trailing and output:
        output += "\n"
    return output, changes


def apply_bracket_line_removal(
    content: str,
    is_srt: bool,
) -> tuple[str, list[Change]]:
    if is_srt:
        return remove_bracket_lines_from_srt(content)
    return remove_bracket_lines_from_txt(content)


def merge_apply_results(base: ApplyResult, bracket_changes: list[Change]) -> ApplyResult:
    counts = dict(base.counts)
    if bracket_changes:
        counts[BRACKET_REMOVAL_RULE_ID] = counts.get(
            BRACKET_REMOVAL_RULE_ID, 0
        ) + len(bracket_changes)
    return ApplyResult(
        base.text,
        counts,
        base.verbose_lines,
        bracket_lines_removed=len(bracket_changes),
        changes=[*base.changes, *bracket_changes],
    )


def correct_file(
    input_path: Path,
    rules: list[Rule],
    verbose: bool,
    remove_bracket_lines: bool = False,
) -> ApplyResult:
    content = input_path.read_text(encoding="utf-8")
    is_srt = input_path.suffix.lower() == ".srt"
    if is_srt:
        result = correct_srt_content(content, rules, verbose)
    else:
        result = correct_txt_content(content, rules, verbose)

    if remove_bracket_lines:
        text, bracket_changes = apply_bracket_line_removal(result.text, is_srt)
        result = merge_apply_results(
            ApplyResult(
                text,
                result.counts,
                result.verbose_lines,
                changes=result.changes,
            ),
            bracket_changes,
        )
    return result


def write_corrected_file(
    input_path: Path,
    input_dir: Path,
    output_dir: Path | None,
    result: ApplyResult,
) -> Path:
    out_path = corrected_output_path(input_path, input_dir, output_dir)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(result.text, encoding="utf-8")
    return out_path


def rule_counts_from_changes(changes: list[Change]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for change in changes:
        counts[change.rule_id] = counts.get(change.rule_id, 0) + 1
    return counts


def changes_by_rule(changes: list[Change]) -> dict[str, list[Change]]:
    grouped: dict[str, list[Change]] = {}
    for change in changes:
        grouped.setdefault(change.rule_id, []).append(change)
    return grouped


def format_terminal_report(reports: list[FileReport]) -> str:
    lines: list[str] = []
    active_reports = [
        report
        for report in reports
        if not report.skipped and not report.failed and report.result.changes
    ]

    if not active_reports:
        return "No changes to report.\n"

    lines.append("=" * 72)
    lines.append("CORRECTIONS CHANGE REPORT")
    lines.append("=" * 72)

    for report in active_reports:
        changes = report.result.changes
        counts = rule_counts_from_changes(changes)
        total = len(changes)
        bracket_note = (
            f", {report.result.bracket_lines_removed} bracket line(s) removed"
            if report.result.bracket_lines_removed
            else ""
        )

        lines.append("")
        lines.append(report.input_path.name)
        lines.append("-" * len(report.input_path.name))
        lines.append(f"Total changes: {total}{bracket_note}")
        lines.append("")
        lines.append(f"{'Rule':<32} {'Count':>5}")
        lines.append(f"{'-' * 32} {'-' * 5}")
        for rule_id, count in sorted(counts.items(), key=lambda item: (-item[1], item[0])):
            lines.append(f"{rule_id:<32} {count:>5}")

        lines.append("")
        lines.append("Details:")
        grouped = changes_by_rule(changes)
        for rule_id in sorted(
            grouped.keys(),
            key=lambda rid: (-len(grouped[rid]), rid),
        ):
            lines.append(f"  [{rule_id}] ({len(grouped[rule_id])})")
            for change in grouped[rule_id]:
                location = f"  ({change.location})" if change.location else ""
                lines.append(
                    f'    "{change.original}" -> "{change.replacement}"{location}'
                )
                lines.append(f"      {change.context}")

    lines.append("")
    return "\n".join(lines)


def write_html_report(
    reports: list[FileReport],
    path: Path,
    meta: RunMeta,
    skipped_count: int,
    failed_count: int,
) -> None:
    active_reports = [
        report
        for report in reports
        if not report.skipped and not report.failed and report.result.changes
    ]

    parts: list[str] = [
        "<!DOCTYPE html>",
        "<html lang='en'>",
        "<head>",
        "<meta charset='utf-8'>",
        "<meta name='viewport' content='width=device-width, initial-scale=1'>",
        "<title>Corrections Report</title>",
        "<style>",
        "body { font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif; "
        "margin: 2rem; line-height: 1.5; color: #1a1a1a; max-width: 960px; }",
        "h1 { margin-bottom: 0.25rem; }",
        ".meta { color: #555; margin-bottom: 2rem; }",
        "section { margin-bottom: 2.5rem; border: 1px solid #ddd; border-radius: 8px; "
        "padding: 1.25rem; }",
        "h2 { margin-top: 0; font-size: 1.2rem; }",
        "table { width: 100%; border-collapse: collapse; margin: 1rem 0; }",
        "th, td { text-align: left; padding: 0.5rem 0.75rem; border-bottom: 1px solid #eee; }",
        "th { background: #f7f7f7; }",
        "details { margin: 0.75rem 0; border: 1px solid #eee; border-radius: 6px; "
        "padding: 0.5rem 0.75rem; }",
        "summary { cursor: pointer; font-weight: 600; }",
        ".change { margin: 0.75rem 0; padding: 0.75rem; background: #fafafa; "
        "border-radius: 6px; }",
        ".badge { display: inline-block; font-size: 0.8rem; background: #eef3ff; "
        "color: #2947a9; padding: 0.1rem 0.45rem; border-radius: 999px; margin-left: 0.5rem; }",
        "del { color: #a40000; text-decoration: line-through; }",
        "ins { color: #0a6e0a; text-decoration: none; background: #e8f5e9; "
        "padding: 0 0.2rem; }",
        ".context { font-family: ui-monospace, SFMono-Regular, Menlo, monospace; "
        "font-size: 0.9rem; color: #444; margin-top: 0.35rem; white-space: pre-wrap; }",
        ".footer { color: #666; font-size: 0.9rem; margin-top: 2rem; }",
        "</style>",
        "</head>",
        "<body>",
        "<h1>Corrections Report</h1>",
        "<div class='meta'>",
        f"<div>Generated: {html.escape(meta.timestamp)}</div>",
        f"<div>Rules file: {html.escape(meta.corrections_path.name)}</div>",
        f"<div>Dry run: {'yes' if meta.dry_run else 'no'}</div>",
        f"<div>Remove bracket lines: {'yes' if meta.remove_bracket_lines else 'no'}</div>",
        f"<div>Files with changes: {len(active_reports)}</div>",
        "</div>",
    ]

    if not active_reports:
        parts.append("<p>No changes to report.</p>")
    else:
        for report in active_reports:
            changes = report.result.changes
            counts = rule_counts_from_changes(changes)
            grouped = changes_by_rule(changes)
            total = len(changes)
            bracket_note = (
                f" ({report.result.bracket_lines_removed} bracket line(s) removed)"
                if report.result.bracket_lines_removed
                else ""
            )

            parts.append("<section>")
            parts.append(f"<h2>{html.escape(report.input_path.name)}</h2>")
            parts.append(
                f"<p><strong>{total}</strong> change(s){html.escape(bracket_note)} "
                f"→ {html.escape(report.output_path.name)}</p>"
            )
            parts.append("<table><thead><tr><th>Rule</th><th>Count</th></tr></thead><tbody>")
            for rule_id, count in sorted(counts.items(), key=lambda item: (-item[1], item[0])):
                parts.append(
                    f"<tr><td>{html.escape(rule_id)}</td><td>{count}</td></tr>"
                )
            parts.append("</tbody></table>")

            for rule_id in sorted(
                grouped.keys(),
                key=lambda rid: (-len(grouped[rid]), rid),
            ):
                rule_changes = grouped[rule_id]
                parts.append("<details>")
                parts.append(
                    f"<summary>{html.escape(rule_id)} "
                    f"({len(rule_changes)} change(s))</summary>"
                )
                for change in rule_changes:
                    location_html = (
                        f"<span class='badge'>{html.escape(change.location)}</span>"
                        if change.location
                        else ""
                    )
                    parts.append("<div class='change'>")
                    parts.append(
                        f"<div><del>{html.escape(change.original)}</del> "
                        f"→ <ins>{html.escape(change.replacement)}</ins>"
                        f"{location_html}</div>"
                    )
                    parts.append(
                        f"<div class='context'>{html.escape(change.context)}</div>"
                    )
                    parts.append("</div>")
                parts.append("</details>")
            parts.append("</section>")

    footer_bits: list[str] = []
    if skipped_count:
        footer_bits.append(f"{skipped_count} file(s) skipped")
    if failed_count:
        footer_bits.append(f"{failed_count} file(s) failed")
    if footer_bits:
        parts.append(
            f"<div class='footer'>Also: {html.escape(', '.join(footer_bits))}</div>"
        )

    parts.extend(["</body>", "</html>"])
    path.write_text("\n".join(parts), encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Apply corrections.json rules to .txt and .srt transcript files."
    )
    parser.add_argument(
        "--input-dir",
        type=Path,
        default=Path("."),
        help="Folder to scan for .txt and .srt files (default: current directory)",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=None,
        help="Folder for corrected outputs (default: next to each source file)",
    )
    parser.add_argument(
        "--corrections",
        type=Path,
        default=Path("corrections.json"),
        help="Path to corrections rules file (default: corrections.json)",
    )
    parser.add_argument(
        "--recursive",
        action="store_true",
        help="Search subfolders for .txt and .srt files",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Overwrite existing corrected files (default: skip if output exists)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Log changes without writing files",
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="Log each individual replacement",
    )
    parser.add_argument(
        "--remove-bracket-lines",
        action="store_true",
        help="Remove lines containing [ ] annotations (e.g. [laughter]); renumbers SRT cues",
    )
    parser.add_argument(
        "--show-changes",
        action="store_true",
        help="Print a formatted change report to stdout after processing",
    )
    parser.add_argument(
        "--report-html",
        type=Path,
        default=None,
        help="Write an HTML change report to this path (e.g. corrections-report.html)",
    )
    args = parser.parse_args()

    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from toolkit.corrections import run_corrections
    from toolkit.progress import stderr_progress

    input_dir = args.input_dir.resolve()
    output_dir = args.output_dir.resolve() if args.output_dir else None
    corrections_path = args.corrections.resolve()

    if not input_dir.is_dir():
        print(f"Error: input directory does not exist: {input_dir}", file=sys.stderr)
        return 1

    if not corrections_path.is_file():
        print(f"Error: corrections file not found: {corrections_path}", file=sys.stderr)
        return 1

    result = run_corrections(
        input_dir,
        corrections_path,
        output_dir=output_dir,
        recursive=args.recursive,
        force=args.force,
        dry_run=args.dry_run,
        verbose=args.verbose,
        remove_bracket_lines=args.remove_bracket_lines,
        report_html=args.report_html.resolve() if args.report_html else None,
        on_progress=stderr_progress,
    )

    if args.show_changes and result.details:
        detail = result.details[0]
        terminal_report = detail.get("terminal_report", "")
        if terminal_report:
            print(terminal_report, end="")

    return result.exit_code


if __name__ == "__main__":
    raise SystemExit(main())
