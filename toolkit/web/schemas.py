"""Pydantic request/response models for the web API."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

PipelineStep = Literal["convert", "correct", "regen_txt", "validate"]


class ProjectSetRequest(BaseModel):
    path: str


class ProjectResponse(BaseModel):
    valid: bool
    path: str | None = None
    srt_count: int = 0


class FileEntry(BaseModel):
    path: str
    name: str
    relative: str


class FileListResponse(BaseModel):
    files: list[FileEntry]


class JobStartResponse(BaseModel):
    job_id: str


class PipelineJobRequest(BaseModel):
    steps: list[PipelineStep] = Field(
        default_factory=lambda: ["convert", "correct", "regen_txt", "validate"]
    )


class ConvertJobRequest(BaseModel):
    recursive: bool = True
    force: bool = False
    remove_bracket_lines: bool = False
    pause_threshold: float = 1.5


class CorrectJobRequest(BaseModel):
    recursive: bool = True
    force: bool = True
    remove_bracket_lines: bool = True
    dry_run: bool = False
    report_html: str | None = None


class ValidateJobRequest(BaseModel):
    recursive: bool = True


class FilterJobRequest(BaseModel):
    script_path: str
    srt_path: str | None = None
    use_corrected: bool = False
    dry_run: bool = False
    report_html: bool = True


class SpeedUpJobRequest(BaseModel):
    files: list[str]
    speed: float = 120
    force: bool = False
    dry_run: bool = False


class TranscribeJobRequest(BaseModel):
    files: list[str]
    model: str = "base"
    language: str | None = None
    chars_per_line: int = 42
    max_lines: int = 2
    gap_frames: int = 2
    fps: float = 23.976
    pause_threshold: float = 1.5
    also_txt: bool = True
    apply_corrections: bool = False
    run_validate: bool = False
    force: bool = False
    output_dir: str | None = None


class OpenPathRequest(BaseModel):
    path: str
