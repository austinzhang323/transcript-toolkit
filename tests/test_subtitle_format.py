"""Tests for subtitle formatting."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from toolkit.subtitle_format import SubtitleFormat, SubtitleFormatter, Word, wrap_words
from toolkit.srt_utils import Cue


class WrapWordsTests(unittest.TestCase):
    def test_wraps_at_char_limit(self) -> None:
        lines = wrap_words(["hello", "world", "from", "python"], chars_per_line=11)
        self.assertEqual(lines, ["hello world", "from python"])

    def test_single_long_word_stays_intact(self) -> None:
        lines = wrap_words(["supercalifragilistic"], chars_per_line=10)
        self.assertEqual(lines, ["supercalifragilistic"])


class SubtitleFormatterTests(unittest.TestCase):
    def test_splits_long_cues_by_max_lines(self) -> None:
        fmt = SubtitleFormat(chars_per_line=20, max_lines=2, gap_frames=0, min_cue_frames=0)
        words = [
            Word("This", 0.0, 0.2),
            Word("is", 0.2, 0.4),
            Word("a", 0.4, 0.5),
            Word("long", 0.5, 0.7),
            Word("subtitle", 0.7, 1.0),
            Word("that", 1.0, 1.2),
            Word("needs", 1.2, 1.4),
            Word("splitting", 1.4, 1.8),
        ]
        cues = SubtitleFormatter(fmt).format_words(words)
        self.assertGreater(len(cues), 1)
        for cue in cues:
            self.assertLessEqual(len(cue.text_lines), 2)
            for line in cue.text_lines:
                self.assertLessEqual(len(line), 20)

    def test_enforces_gap_between_cues(self) -> None:
        fmt = SubtitleFormat(
            chars_per_line=42,
            max_lines=2,
            gap_frames=2,
            fps=24.0,
            min_cue_frames=0,
        )
        cues = [
            Cue(0.0, 1.0, ["First cue"]),
            Cue(1.0, 2.0, ["Second cue"]),
        ]
        adjusted = SubtitleFormatter(fmt).format_words([])
        self.assertEqual(adjusted, [])

        from toolkit.subtitle_format import enforce_timing

        result = enforce_timing(cues, fmt)
        gap = result[1].start_sec - result[0].end_sec
        self.assertAlmostEqual(gap, 2 / 24.0, places=4)

    def test_segment_fallback(self) -> None:
        fmt = SubtitleFormat(chars_per_line=15, max_lines=2, gap_frames=0, min_cue_frames=0)
        segments = [
            ("Hello world this is a test segment", 0.0, 3.0),
        ]
        cues = SubtitleFormatter(fmt).format_segments(segments)
        self.assertGreaterEqual(len(cues), 1)
        self.assertIn("Hello", cues[0].text)


if __name__ == "__main__":
    unittest.main()
