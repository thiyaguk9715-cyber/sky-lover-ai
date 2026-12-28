"""Local JSON filesystem project store for Sky Lover AI."""
from __future__ import annotations

import json
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path

from . import config
from .schemas import ProjectState

_ID_RE = re.compile(r"^[a-zA-Z0-9_-]{4,48}$")


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def new_project_id() -> str:
    return f"sky_{uuid.uuid4().hex[:10]}"


def project_dir(project_id: str) -> Path:
    if not _ID_RE.match(project_id):
        raise ValueError("Invalid project ID")
    p = (config.PROJECTS_DIR / project_id).resolve()
    if not str(p).startswith(str(config.PROJECTS_DIR.resolve())):
        raise ValueError("Path traversal blocked")
    p.mkdir(parents=True, exist_ok=True)
    return p


def save_project(state: ProjectState) -> ProjectState:
    state.updated_at = now_iso()
    p = project_dir(state.id) / "project.json"
    tmp = p.with_suffix(".tmp")
    tmp.write_text(state.model_dump_json(indent=2), encoding="utf-8")
    tmp.replace(p)
    return state


def load_project(project_id: str) -> ProjectState:
    p = project_dir(project_id) / "project.json"
    if not p.exists():
        raise FileNotFoundError(f"Project '{project_id}' not found")
    return ProjectState.model_validate_json(p.read_text(encoding="utf-8"))


def list_projects() -> list[ProjectState]:
    items: list[ProjectState] = []
    for d in sorted(config.PROJECTS_DIR.iterdir(), key=lambda x: x.stat().st_mtime, reverse=True):
        pj = d / "project.json"
        if pj.is_file():
            try:
                items.append(ProjectState.model_validate_json(pj.read_text(encoding="utf-8")))
            except Exception:
                continue
    return items
