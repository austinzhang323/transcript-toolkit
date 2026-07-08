"""Job execution and SSE progress streaming."""

from __future__ import annotations

import queue
import threading
import uuid
from dataclasses import asdict, dataclass, field
from typing import Any, Callable

from toolkit.progress import ProgressCallback, ProgressEvent, RunResult


@dataclass
class Job:
    id: str
    kind: str
    cancel: threading.Event = field(default_factory=threading.Event)
    event_queue: queue.Queue[Any] = field(default_factory=queue.Queue)
    thread: threading.Thread | None = None
    result: RunResult | None = None
    done: bool = False


class JobManager:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._active: Job | None = None
        self._jobs: dict[str, Job] = {}

    @property
    def active_job(self) -> Job | None:
        return self._active

    def is_busy(self) -> bool:
        with self._lock:
            return self._active is not None and not self._active.done

    def start(self, kind: str, worker_fn: Callable[[ProgressCallback, threading.Event], RunResult]) -> Job:
        with self._lock:
            if self._active is not None and not self._active.done:
                raise RuntimeError("A job is already running")

            job_id = uuid.uuid4().hex[:12]
            job = Job(id=job_id, kind=kind)
            self._active = job
            self._jobs[job_id] = job

        def emit(event: ProgressEvent) -> None:
            job.event_queue.put({"type": "progress", "event": asdict(event)})

        def run() -> None:
            try:
                result = worker_fn(emit, job.cancel)
                job.result = result
                job.event_queue.put(
                    {
                        "type": "result",
                        "result": {
                            "succeeded": result.succeeded,
                            "skipped": result.skipped,
                            "failed": result.failed,
                            "exit_code": result.exit_code,
                            "details": _serialize_details(result.details),
                        },
                    }
                )
            except Exception as exc:
                job.event_queue.put(
                    {
                        "type": "progress",
                        "event": {
                            "level": "error",
                            "message": f"Unexpected error: {exc}",
                            "step": None,
                            "current": 0,
                            "total": 0,
                        },
                    }
                )
                job.result = RunResult(0, 0, 1, 1, [str(exc)])
            finally:
                job.done = True
                job.event_queue.put(None)
                with self._lock:
                    if self._active is job:
                        self._active = None

        job.thread = threading.Thread(target=run, daemon=True)
        job.thread.start()
        return job

    def get(self, job_id: str) -> Job | None:
        return self._jobs.get(job_id)

    def cancel(self, job_id: str) -> bool:
        job = self._jobs.get(job_id)
        if job is None or job.done:
            return False
        job.cancel.set()
        job.event_queue.put(
            {
                "type": "progress",
                "event": {
                    "level": "warn",
                    "message": "Stop requested…",
                    "step": None,
                    "current": 0,
                    "total": 0,
                },
            }
        )
        return True


def _serialize_details(details: list) -> list:
    out: list = []
    for entry in details:
        if isinstance(entry, dict):
            serialized: dict = {}
            for key, value in entry.items():
                if key == "result" and isinstance(value, RunResult):
                    serialized[key] = {
                        "succeeded": value.succeeded,
                        "skipped": value.skipped,
                        "failed": value.failed,
                        "exit_code": value.exit_code,
                        "details": _serialize_details(value.details),
                    }
                elif key == "report" and hasattr(value, "path"):
                    serialized[key] = {
                        "path": str(value.path),
                        "issues": [
                            {
                                "kind": issue.kind,
                                "cue": issue.cue,
                                "message": issue.message,
                            }
                            for issue in getattr(value, "issues", [])
                        ],
                    }
                else:
                    serialized[key] = value
            out.append(serialized)
        else:
            out.append(entry)
    return out
