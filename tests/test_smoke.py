"""Smoke tests for toolkit run_* functions."""

from __future__ import annotations

import os
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FIXTURE_ROOT = ROOT / "tests" / "fixtures" / "minimal-project"
TEST_PROJECT = Path(
    os.environ.get("TRANSCRIPT_TOOLKIT_TEST_PROJECT", str(FIXTURE_ROOT))
).resolve()


class ToolkitSmokeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        import sys

        sys.path.insert(0, str(ROOT))

    def test_run_convert_dry_force(self) -> None:
        from toolkit.convert import run_convert

        result = run_convert(
            TEST_PROJECT / "interviews",
            recursive=True,
            force=True,
        )
        self.assertEqual(result.failed, 0)

    def test_run_validate_interviews(self) -> None:
        from toolkit.validate import run_validate

        result = run_validate(
            input_dir=TEST_PROJECT / "interviews",
            recursive=True,
        )
        self.assertIsNotNone(result.exit_code)

    def test_run_corrections_dry_run(self) -> None:
        from toolkit.corrections import run_corrections

        result = run_corrections(
            TEST_PROJECT / "interviews",
            TEST_PROJECT / "config" / "corrections.json",
            recursive=True,
            dry_run=True,
        )
        self.assertEqual(result.failed, 0)

    def test_run_speed_up_dry_run(self) -> None:
        from toolkit.speed_up import run_speed_up

        sample_srt = TEST_PROJECT / "interviews" / "Sample" / "Sharing_Sample.srt"
        result = run_speed_up([sample_srt], 120, dry_run=True)
        self.assertEqual(result.failed, 0)
        self.assertGreater(result.succeeded, 0)

    def test_run_filter_sample(self) -> None:
        from toolkit.filter import run_filter

        script = TEST_PROJECT / "review-scripts" / "sample.txt"
        srt = TEST_PROJECT / "interviews" / "Sample" / "Sharing_Sample.srt"
        if not script.is_file():
            self.skipTest("sample review script not found")
        result = run_filter(
            script,
            srt_path=srt,
            dry_run=True,
        )
        self.assertEqual(result.exit_code, 0)


if __name__ == "__main__":
    unittest.main()
