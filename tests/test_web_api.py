"""Tests for the Transcript Toolkit web API."""

from __future__ import annotations

import json
import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FIXTURE_ROOT = ROOT / "tests" / "fixtures" / "minimal-project"
TEST_PROJECT = Path(
    os.environ.get("TRANSCRIPT_TOOLKIT_TEST_PROJECT", str(FIXTURE_ROOT))
).resolve()


class WebApiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        sys.path.insert(0, str(ROOT))
        try:
            from fastapi.testclient import TestClient
            import toolkit.web.app as web_app

            cls.client = TestClient(web_app.app)
            cls.web_app = web_app
        except ImportError:
            raise unittest.SkipTest("fastapi not installed")

    def setUp(self) -> None:
        self.web_app.set_project_root(TEST_PROJECT)

    def test_health(self) -> None:
        res = self.client.get("/api/health")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["status"], "ok")

    def test_get_project(self) -> None:
        res = self.client.get("/api/project")
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertTrue(data["valid"])
        self.assertGreater(data["srt_count"], 0)

    def test_set_project_invalid(self) -> None:
        res = self.client.post("/api/project", json={"path": "/nonexistent"})
        self.assertEqual(res.status_code, 400)

    def test_list_files(self) -> None:
        res = self.client.get("/api/files?root=interviews&suffix=.srt")
        self.assertEqual(res.status_code, 200)
        self.assertGreater(len(res.json()["files"]), 0)

    def test_pipeline_job_stream(self) -> None:
        res = self.client.post(
            "/api/jobs/pipeline",
            json={"steps": ["validate"]},
        )
        self.assertEqual(res.status_code, 200)
        job_id = res.json()["job_id"]

        with self.client.stream("GET", f"/api/jobs/{job_id}/stream") as stream:
            events = []
            for line in stream.iter_lines():
                if line.startswith("data: "):
                    events.append(json.loads(line[6:]))
                if line.startswith("event: done"):
                    break

        self.assertTrue(any(e.get("type") == "result" for e in events))


if __name__ == "__main__":
    unittest.main()
