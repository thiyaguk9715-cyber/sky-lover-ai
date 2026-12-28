"""FastAPI backend for Sky Lover AI — Mobile-first Tamil Poetry Video Generator."""
from __future__ import annotations

import threading
import traceback
from pathlib import Path
from typing import Optional

from fastapi import BackgroundTasks, FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from . import config, storage
from .poetry_engine import POETRY_BANK, VISUAL_PROMPT_MAP, generate_poetry
from .schemas import (
    CreateProjectRequest,
    GeneratePoetryRequest,
    GeneratePoetryResponse,
    ProjectState,
    RegenerateSceneRequest,
    UpdateProjectRequest,
    VoicePreviewRequest,
)
from .tts_engine import VOICE_CATALOG, synthesize_tamil_voice
from .video_engine import render_project_video
from .visual_engine import generate_scene_visual

app = FastAPI(
    title="Sky Lover AI",
    description="AI-powered Tamil Poetry Instagram Reel Generator (mobile-first PWA + open-source FFmpeg pipeline).",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

_render_locks: dict[str, threading.Lock] = {}


def _get_lock(project_id: str) -> threading.Lock:
    if project_id not in _render_locks:
        _render_locks[project_id] = threading.Lock()
    return _render_locks[project_id]


@app.get("/api/health")
def health() -> dict:
    return {
        "status": "ok",
        "app": "Sky Lover AI",
        "providers": config.provider_status(),
    }


@app.get("/api/options")
def options() -> dict:
    local_music = sorted(
        [p.name for p in config.MUSIC_DIR.iterdir() if p.suffix.lower() in {".mp3", ".wav", ".ogg", ".m4a"}]
    )
    return {
        "categories": list(POETRY_BANK.keys()),
        "visual_themes": list(VISUAL_PROMPT_MAP.keys()),
        "music_categories": [
            "Emotional piano",
            "Piano, strings and ocean",
            "Romantic flute",
            "Sad violin",
            "Ambient cinematic",
            "Rain and ocean ambience",
        ],
        "local_music_files": local_music,
        "voices": [
            {"id": vid, **meta}
            for vid, meta in VOICE_CATALOG.items()
        ],
        "durations": [15, 20, 30, 45, 60],
        "providers": config.provider_status(),
    }


@app.post("/api/poetry/generate", response_model=GeneratePoetryResponse)
def api_generate_poetry(req: GeneratePoetryRequest) -> GeneratePoetryResponse:
    try:
        return generate_poetry(
            topic=req.topic,
            category=req.category,
            duration_sec=req.duration_sec,
            visual_theme=req.visual_theme,
            provider=req.provider,
        )
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc))


@app.post("/api/voice/preview")
def api_voice_preview(req: VoicePreviewRequest):
    preview_dir = config.STORAGE_DIR / "previews"
    preview_dir.mkdir(parents=True, exist_ok=True)
    out = preview_dir / f"preview_{req.voice_id}_{int(req.speed * 100)}.mp3"
    try:
        res = synthesize_tamil_voice(
            text_ta=req.text_ta,
            output_path=out,
            voice_id=req.voice_id,
            speed=req.speed,
            provider=req.provider,
        )
        return {
            "audio_url": f"/api/previews/{out.name}",
            "duration_sec": res["duration_sec"],
            "provider_used": res["provider_used"],
            "voice_name": res["voice_name"],
        }
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc))


@app.get("/api/previews/{filename}")
def get_preview(filename: str):
    p = (config.STORAGE_DIR / "previews" / Path(filename).name).resolve()
    if not p.exists():
        raise HTTPException(status_code=404, detail="Preview not found")
    return FileResponse(str(p), media_type="audio/mpeg")


@app.post("/api/music/upload")
async def upload_music(file: UploadFile = File(...)):
    ext = Path(file.filename or "").suffix.lower()
    if ext not in {".mp3", ".wav", ".ogg", ".m4a"}:
        raise HTTPException(status_code=400, detail="Unsupported audio format")
    safe_name = Path(file.filename).name.replace(" ", "_")
    dest = config.MUSIC_DIR / safe_name
    dest.write_bytes(await file.read())
    return {"filename": safe_name, "size": dest.stat().st_size}


@app.get("/api/projects", response_model=list[ProjectState])
def api_list_projects():
    return storage.list_projects()


@app.post("/api/projects", response_model=ProjectState)
def api_create_project(req: CreateProjectRequest):
    pid = storage.new_project_id()
    scenes = req.scenes
    title_ta = req.title_ta
    caption_ta = req.caption_ta
    hashtags = req.hashtags
    poetry_provider_used = "user_edited"

    if not scenes:
        poem = generate_poetry(
            topic=req.topic,
            category=req.category,
            duration_sec=req.duration_sec,
            visual_theme=req.visual_theme,
            provider=req.poetry_provider,
        )
        scenes = poem.scenes
        title_ta = title_ta or poem.title_ta
        caption_ta = caption_ta or poem.caption_ta
        hashtags = hashtags or poem.hashtags
        poetry_provider_used = f"{poem.provider_used} ({poem.model_used})"

    state = ProjectState(
        id=pid,
        created_at=storage.now_iso(),
        updated_at=storage.now_iso(),
        topic=req.topic,
        category=req.category,
        title_ta=title_ta or req.topic,
        duration_sec=req.duration_sec,
        voice_id=req.voice_id,
        voice_speed=req.voice_speed,
        tts_provider=req.tts_provider,
        visual_theme=req.visual_theme,
        visual_provider=req.visual_provider,
        lightweight_mode=req.lightweight_mode,
        music_category=req.music_category,
        music_file=req.music_file,
        poetry_provider_used=poetry_provider_used,
        scenes=scenes,
        caption_ta=caption_ta or "",
        hashtags=hashtags or [],
        status="draft",
    )
    return storage.save_project(state)


@app.get("/api/projects/{project_id}", response_model=ProjectState)
def api_get_project(project_id: str):
    try:
        return storage.load_project(project_id)
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="Project not found")


@app.put("/api/projects/{project_id}", response_model=ProjectState)
def api_update_project(project_id: str, req: UpdateProjectRequest):
    try:
        state = storage.load_project(project_id)
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="Project not found")
    data = req.model_dump(exclude_none=True)
    for k, v in data.items():
        if k == "scenes":
            # Invalidate audio/image only when text or theme changed
            old_map = {s.index: s for s in state.scenes}
            new_scenes = []
            for ns in req.scenes or []:
                old = old_map.get(ns.index)
                if old and old.text_ta == ns.text_ta:
                    ns.audio_path = old.audio_path
                    ns.audio_duration_sec = old.audio_duration_sec
                    ns.word_timings = old.word_timings
                else:
                    ns.audio_path = None
                    ns.word_timings = []
                if old and old.visual_theme == ns.visual_theme and old.visual_prompt == ns.visual_prompt:
                    ns.image_path = old.image_path
                    ns.image_provider = old.image_provider
                    ns.image_provenance = old.image_provenance
                else:
                    ns.image_path = None
                new_scenes.append(ns)
            state.scenes = new_scenes
        else:
            setattr(state, k, v)
    return storage.save_project(state)


def _run_render_bg(project_id: str) -> None:
    lock = _get_lock(project_id)
    if not lock.acquire(blocking=False):
        return
    try:
        state = storage.load_project(project_id)
        state.status = "generating"
        state.error_message = None
        state.progress = 5
        state.progress_message = "Starting render pipeline..."
        storage.save_project(state)

        def on_progress(pct: int, msg: str) -> None:
            state.progress = pct
            state.progress_message = msg
            storage.save_project(state)

        pdir = storage.project_dir(project_id)
        render_project_video(state, pdir / "work", progress_cb=on_progress)
        storage.save_project(state)
    except Exception as exc:
        traceback.print_exc()
        try:
            st = storage.load_project(project_id)
            st.status = "error"
            st.error_message = str(exc)
            st.progress_message = f"Render failed: {exc}"
            storage.save_project(st)
        except Exception:
            pass
    finally:
        lock.release()


@app.post("/api/projects/{project_id}/render", response_model=ProjectState)
def api_render_project(project_id: str, background_tasks: BackgroundTasks):
    try:
        state = storage.load_project(project_id)
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="Project not found")
    state.status = "generating"
    state.progress = 2
    state.progress_message = "Queued for rendering..."
    state.error_message = None
    storage.save_project(state)
    background_tasks.add_task(_run_render_bg, project_id)
    return state


@app.post("/api/projects/{project_id}/scenes/{scene_idx}/regenerate", response_model=ProjectState)
def api_regenerate_scene(project_id: str, scene_idx: int, req: RegenerateSceneRequest):
    try:
        state = storage.load_project(project_id)
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="Project not found")
    target = next((s for s in state.scenes if s.index == scene_idx), None)
    if target is None:
        raise HTTPException(status_code=404, detail="Scene not found")

    if req.text_ta is not None:
        target.text_ta = req.text_ta.strip()
    if req.visual_theme is not None:
        target.visual_theme = req.visual_theme
    if req.visual_prompt is not None:
        target.visual_prompt = req.visual_prompt
    if req.rain_intensity is not None:
        target.rain_intensity = req.rain_intensity

    scenes_dir = storage.project_dir(project_id) / "work" / "scenes"
    scenes_dir.mkdir(parents=True, exist_ok=True)

    if req.regenerate_image:
        ip = scenes_dir / f"scene_{scene_idx}_bg.jpg"
        ip.unlink(missing_ok=True)
        vres = generate_scene_visual(
            theme=target.visual_theme,
            prompt=target.visual_prompt or f"cinematic {target.visual_theme}",
            output_path=ip,
            provider=req.visual_provider,
            seed=abs(hash(f"{project_id}:{scene_idx}:{storage.now_iso()}")) % 99999,
            lightweight_mode=state.lightweight_mode,
        )
        target.image_path = vres["path"]
        target.image_provider = vres["provider_used"]
        target.image_provenance = vres["provenance"]

    if req.regenerate_audio:
        ap = scenes_dir / f"scene_{scene_idx}_voice.mp3"
        ap.unlink(missing_ok=True)
        ares = synthesize_tamil_voice(
            text_ta=target.text_ta,
            output_path=ap,
            voice_id=state.voice_id,
            speed=state.voice_speed,
            provider=state.tts_provider,
        )
        target.audio_path = ares["audio_path"]
        target.audio_duration_sec = ares["duration_sec"]
        target.word_timings = ares["word_timings"]

    state.status = "draft"
    return storage.save_project(state)


@app.get("/api/projects/{project_id}/thumbnail")
def get_thumbnail(project_id: str):
    p = storage.project_dir(project_id) / "work" / "thumbnail.jpg"
    if not p.exists():
        raise HTTPException(status_code=404, detail="Thumbnail not found")
    return FileResponse(str(p), media_type="image/jpeg")


@app.get("/api/projects/{project_id}/provenance")
def get_provenance(project_id: str):
    p = storage.project_dir(project_id) / "work" / "provenance.json"
    if not p.exists():
        raise HTTPException(status_code=404, detail="Provenance not found")
    return FileResponse(str(p), media_type="application/json")


@app.get("/api/projects/{project_id}/scenes/{scene_idx}/image")
def get_scene_image(project_id: str, scene_idx: int):
    p = storage.project_dir(project_id) / "work" / "scenes" / f"scene_{scene_idx}_bg.jpg"
    if not p.exists():
        raise HTTPException(status_code=404, detail="Scene image not found")
    return FileResponse(str(p), media_type="image/jpeg")


@app.get("/api/exports/{filename}")
def get_export(filename: str):
    p = (config.EXPORTS_DIR / Path(filename).name).resolve()
    if not p.exists():
        raise HTTPException(status_code=404, detail="Export not found")
    return FileResponse(
        str(p),
        media_type="video/mp4",
        filename=p.name,
        headers={"Accept-Ranges": "bytes"},
    )


# Serve built React PWA frontend (supports SPA fallback)
if config.FRONTEND_DIST_DIR.exists():
    assets_dir = config.FRONTEND_DIST_DIR / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

    @app.get("/{full_path:path}")
    def serve_spa(full_path: str):
        if full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="API endpoint not found")
        target = (config.FRONTEND_DIST_DIR / full_path).resolve()
        if full_path and target.is_file() and str(target).startswith(str(config.FRONTEND_DIST_DIR.resolve())):
            return FileResponse(str(target))
        index_html = config.FRONTEND_DIST_DIR / "index.html"
        if index_html.exists():
            return FileResponse(str(index_html))
        return JSONResponse({"app": "Sky Lover AI", "status": "frontend not built yet"})
