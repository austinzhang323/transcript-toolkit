"""Project file listing endpoints."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse

from toolkit.web.schemas import FileEntry, FileListResponse, OpenPathRequest

router = APIRouter(tags=["files"])


def _project_or_400(request: Request) -> Path:
    get_project = request.app.state.get_project
    root = get_project()
    if root is None:
        raise HTTPException(status_code=400, detail="No project selected")
    return root


def _list_files(root: Path, subdir: str, suffix: str | None = None) -> list[FileEntry]:
    base = root / subdir
    if not base.is_dir():
        return []
    pattern = f"*{suffix}" if suffix else "*"
    entries: list[FileEntry] = []
    for path in sorted(base.rglob(pattern)):
        if path.is_file():
            rel = path.relative_to(root).as_posix()
            entries.append(FileEntry(path=str(path), name=path.name, relative=rel))
    return entries


@router.get("/files", response_model=FileListResponse)
def list_files(
    request: Request,
    root: str = "interviews",
    suffix: str | None = None,
) -> FileListResponse:
    project = _project_or_400(request)
    if root not in ("interviews", "review-scripts", "reports", "config"):
        raise HTTPException(status_code=400, detail="Invalid root directory")
    files = _list_files(project, root, suffix)
    return FileListResponse(files=files)


@router.get("/files/review-scripts", response_model=FileListResponse)
def list_review_scripts(request: Request) -> FileListResponse:
    project = _project_or_400(request)
    files = _list_files(project, "review-scripts", ".txt")
    return FileListResponse(files=files)


@router.get("/files/corrected-srt", response_model=FileListResponse)
def list_corrected_srt(request: Request) -> FileListResponse:
    project = _project_or_400(request)
    files = _list_files(project, "interviews", ".corrected.srt")
    return FileListResponse(files=files)


@router.get("/reports/{rel_path:path}")
def serve_report(request: Request, rel_path: str):
    project = _project_or_400(request)
    full = (project / rel_path).resolve()
    project_resolved = project.resolve()
    if not str(full).startswith(str(project_resolved)):
        raise HTTPException(status_code=403, detail="Access denied")
    if not full.is_file() or full.suffix.lower() != ".html":
        raise HTTPException(status_code=404, detail="Report not found")
    return FileResponse(full, media_type="text/html")


@router.post("/open")
def open_in_finder(request: Request, body: OpenPathRequest) -> dict:
    path = Path(body.path).expanduser().resolve()
    if not path.exists():
        raise HTTPException(status_code=404, detail="Path not found")
    if sys.platform == "darwin":
        subprocess.run(["open", str(path)], check=False)
    elif sys.platform == "win32":
        subprocess.run(["explorer", str(path)], check=False)
    else:
        subprocess.run(["xdg-open", str(path)], check=False)
    return {"ok": True}
