"""Progress reporting for toolkit jobs (CLI stderr and GUI callbacks)."""

from __future__ import annotations

import sys
from dataclasses import dataclass, field
from typing import Callable


@dataclass
class ProgressEvent:
    level: str
    message: str
    step: str | None = None
    current: int = 0
    total: int = 0


@dataclass
class RunResult:
    succeeded: int
    skipped: int
    failed: int
    exit_code: int
    details: list = field(default_factory=list)


ProgressCallback = Callable[[ProgressEvent], None]


def stderr_progress(event: ProgressEvent) -> None:
    print(event.message, file=sys.stderr)
