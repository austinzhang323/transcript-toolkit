"""Job start, stream, and cancel endpoints."""

from __future__ import annotations

import asyncio
import json
import queue
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse

from toolkit.convert import run_convert
from toolkit.corrections import run_corrections
from toolkit.filter import run_filter
from toolkit.pipeline import run_pipeline
from toolkit.progress import ProgressEvent, RunResult
from toolkit.run_transcribe import TranscribeOptions, run_transcribe
from toolkit.speed_up import run_speed_up
from toolkit.subtitle_format import SubtitleFormat
from toolkit.validate import run_validate
from toolkit.web.jobs import JobManager
from toolkit.web.schemas import (
    ConvertJobRequest,
    CorrectJobRequest,
    FilterJobRequest,
    JobStartResponse,
    PipelineJobRequest,
    SpeedUpJobRequest,
    TranscribeJobRequest,
    ValidateJobRequest,
)

router = APIRouter(prefix="/jobs", tags=["jobs"])


def _manager(request: Request) -> JobManager:
    return request.app.state.job_manager


def _project_or_400(request: Request) -> Path:
    root = request.app.state.get_project()
    if root is None:
        raise HTTPException(status_code=400, detail="No project selected")
    return root


def _start(request: Request, kind: str, worker_fn) -> JobStartResponse:
    manager = _manager(request)
    if manager.is_busy():
        raise HTTPException(status_code=409, detail="A job is already running")
    job = manager.start(kind, worker_fn)
    return JobStartResponse(job_id=job.id)


@router.post("/pipeline", response_model=JobStartResponse)
def start_pipeline(request: Request, body: PipelineJobRequest) -> JobStartResponse:
    root = _project_or_400(request)
    steps = tuple(body.steps)

    def worker(emit, cancel):
        result = run_pipeline(root, steps=steps, on_progress=emit, cancel=cancel)
        if result.exit_code != 0:
            emit(
                ProgressEvent(
                    level="error",
                    message=f"Pipeline finished with errors (exit {result.exit_code})",
                )
            )
        else:
            emit(ProgressEvent(level="ok", message="Pipeline finished successfully."))
        return result

    return _start(request, "pipeline", worker)


@router.post("/convert", response_model=JobStartResponse)
def start_convert(request: Request, body: ConvertJobRequest) -> JobStartResponse:
    root = _project_or_400(request)

    def worker(emit, cancel):
        return run_convert(
            root / "interviews",
            recursive=body.recursive,
            pause_threshold=body.pause_threshold,
            force=body.force,
            remove_bracket_lines=body.remove_bracket_lines,
            on_progress=emit,
            cancel=cancel,
        )

    return _start(request, "convert", worker)


@router.post("/correct", response_model=JobStartResponse)
def start_correct(request: Request, body: CorrectJobRequest) -> JobStartResponse:
    root = _project_or_400(request)
    report_path = Path(body.report_html) if body.report_html else None

    def worker(emit, cancel):
        return run_corrections(
            root / "interviews",
            root / "config" / "corrections.json",
            recursive=body.recursive,
            force=body.force,
            dry_run=body.dry_run,
            remove_bracket_lines=body.remove_bracket_lines,
            report_html=report_path,
            on_progress=emit,
            cancel=cancel,
        )

    return _start(request, "correct", worker)


@router.post("/validate", response_model=JobStartResponse)
def start_validate(request: Request, body: ValidateJobRequest) -> JobStartResponse:
    root = _project_or_400(request)

    def worker(emit, cancel):
        return run_validate(
            input_dir=root / "interviews",
            recursive=body.recursive,
            on_progress=emit,
            cancel=cancel,
        )

    return _start(request, "validate", worker)


@router.post("/filter", response_model=JobStartResponse)
def start_filter(request: Request, body: FilterJobRequest) -> JobStartResponse:
    root = _project_or_400(request)
    script = Path(body.script_path)
    srt = Path(body.srt_path) if body.srt_path else None

    def worker(emit, cancel):
        return run_filter(
            script,
            srt_path=srt,
            input_dir=root / "interviews",
            speaker_groups=root / "config" / "speaker-groups.json",
            use_corrected=body.use_corrected,
            dry_run=body.dry_run,
            report_html="" if body.report_html else None,
            on_progress=emit,
            cancel=cancel,
        )

    return _start(request, "filter", worker)


@router.post("/speed-up", response_model=JobStartResponse)
def start_speed_up(request: Request, body: SpeedUpJobRequest) -> JobStartResponse:
    files = [Path(f) for f in body.files]
    if not files:
        raise HTTPException(status_code=400, detail="No files selected")

    def worker(emit, cancel):
        return run_speed_up(
            files,
            body.speed,
            force=body.force,
            dry_run=body.dry_run,
            on_progress=emit,
            cancel=cancel,
        )

    return _start(request, "speed-up", worker)


@router.post("/transcribe", response_model=JobStartResponse)
def start_transcribe(request: Request, body: TranscribeJobRequest) -> JobStartResponse:
    files = [Path(f) for f in body.files]
    if not files:
        raise HTTPException(status_code=400, detail="No audio files selected")

    root = request.app.state.get_project()
    corrections_path = None
    if body.apply_corrections and root is not None:
        corrections_path = root / "config" / "corrections.json"

    options = TranscribeOptions(
        model=body.model,
        language=body.language or None,
        subtitle_format=SubtitleFormat(
            chars_per_line=body.chars_per_line,
            max_lines=body.max_lines,
            gap_frames=body.gap_frames,
            fps=body.fps,
        ),
        also_txt=body.also_txt,
        pause_threshold=body.pause_threshold,
        apply_corrections=body.apply_corrections,
        corrections_path=corrections_path,
        validate=body.run_validate,
        force=body.force,
    )
    output_dir = Path(body.output_dir) if body.output_dir else None

    def worker(emit, cancel):
        return run_transcribe(
            files,
            output_dir=output_dir,
            options=options,
            on_progress=emit,
        )

    return _start(request, "transcribe", worker)


@router.get("/{job_id}/stream")
async def stream_job(request: Request, job_id: str):
    manager = _manager(request)
    job = manager.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")

    async def event_generator():
        loop = asyncio.get_event_loop()
        while True:
            try:
                item = await loop.run_in_executor(
                    None, lambda: job.event_queue.get(timeout=0.5)
                )
            except queue.Empty:
                if job.done:
                    break
                await asyncio.sleep(0.05)
                continue

            if item is None:
                yield f"event: done\ndata: {json.dumps({'job_id': job_id})}\n\n"
                break

            yield f"data: {json.dumps(item)}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.post("/{job_id}/cancel")
def cancel_job(request: Request, job_id: str) -> dict:
    manager = _manager(request)
    if not manager.cancel(job_id):
        raise HTTPException(status_code=404, detail="Job not found or already finished")
    return {"ok": True}
