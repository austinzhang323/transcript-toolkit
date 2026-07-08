"""FastAPI application for the Transcript Toolkit web UI."""

from __future__ import annotations

import sys
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from toolkit.project import load_last_project, project_status, set_project
from toolkit.web.jobs import JobManager
from toolkit.web.routes import files, jobs
from toolkit.web.schemas import ProjectResponse, ProjectSetRequest

FRONTEND_DIST = Path(__file__).resolve().parent.parent.parent / "web" / "frontend" / "dist"

if not FRONTEND_DIST.is_dir() and getattr(sys, "frozen", False):
    FRONTEND_DIST = Path(sys._MEIPASS) / "web" / "frontend" / "dist"  # type: ignore[attr-defined]

job_manager = JobManager()
_current_project: Path | None = load_last_project()


def get_project_root() -> Path | None:
    return _current_project


def set_project_root(root: Path | None) -> None:
    global _current_project
    _current_project = root


def create_app() -> FastAPI:
    app = FastAPI(title="Transcript Toolkit", version="1.0.0")

    app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://localhost:5173",
            "http://127.0.0.1:5173",
            "http://localhost:8000",
            "http://127.0.0.1:8000",
        ],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.state.job_manager = job_manager
    app.state.get_project = get_project_root
    app.state.set_project = set_project_root

    @app.get("/api/health")
    def health() -> dict:
        return {"status": "ok"}

    @app.get("/api/project", response_model=ProjectResponse)
    def get_project() -> ProjectResponse:
        return ProjectResponse(**project_status(get_project_root()))

    @app.post("/api/project", response_model=ProjectResponse)
    def post_project(body: ProjectSetRequest) -> ProjectResponse:
        resolved = set_project(body.path)
        if resolved is None:
            raise HTTPException(
                status_code=400,
                detail="Invalid project folder (must contain interviews/ and config/)",
            )
        set_project_root(resolved)
        return ProjectResponse(**project_status(resolved))

    app.include_router(files.router, prefix="/api")
    app.include_router(jobs.router, prefix="/api")

    if FRONTEND_DIST.is_dir():
        assets_dir = FRONTEND_DIST / "assets"
        if assets_dir.is_dir():
            app.mount("/assets", StaticFiles(directory=assets_dir), name="assets")

        @app.get("/{full_path:path}")
        def spa_fallback(full_path: str):
            if full_path.startswith("api/"):
                raise HTTPException(status_code=404)
            index = FRONTEND_DIST / "index.html"
            if index.is_file():
                return FileResponse(index)
            raise HTTPException(status_code=404)

    return app


app = create_app()
