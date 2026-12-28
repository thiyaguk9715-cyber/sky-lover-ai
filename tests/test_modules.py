"""Automated module tests for Sky Lover AI backend."""
from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from backend import config, storage
from backend.main import app
from backend.music_engine import generate_background_music
from backend.poetry_engine import generate_poetry
from backend.subtitle_engine import render_subtitle_frame
from backend.visual_engine import render_procedural_scene


def test_poetry_generator_all_categories():
    for cat in [
        "Love", "Love failure", "Missing someone", "Loneliness",
        "Life motivation", "Mother love", "Silent love", "Memories", "Night thoughts",
    ]:
        res = generate_poetry(topic=f"Test {cat}", category=cat, duration_sec=20, provider="builtin_tamil_composer")
        assert res.title_ta
        assert len(res.scenes) >= 3
        assert len(res.hashtags) >= 3
        assert res.caption_ta


def test_procedural_visual_theme_render(tmp_path: Path):
    out = tmp_path / "moon.jpg"
    render_procedural_scene("Moonlight and stars", out, seed=42, width=540, height=960)
    assert out.exists() and out.stat().st_size > 10000


def test_original_music_generation(tmp_path: Path):
    out = tmp_path / "piano.wav"
    res = generate_background_music(out, category="Emotional piano", duration_sec=3.0)
    assert out.exists() and out.stat().st_size > 50000
    assert res["provider_used"] == "procedural_composer"


def test_tamil_subtitle_frame_render(tmp_path: Path):
    out = tmp_path / "sub.png"
    render_subtitle_frame(["இந்த", "நிலா", "வெளிச்சத்துல"], active_index=1, output_png=out, title_badge="நிலா நினைவு")
    assert out.exists() and out.stat().st_size > 2000


def test_fastapi_endpoints():
    client = TestClient(app)
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"

    ro = client.get("/api/options")
    assert ro.status_code == 200
    data = ro.json()
    assert len(data["categories"]) == 9
    assert len(data["visual_themes"]) == 10
    assert len(data["music_categories"]) == 6
    assert "Piano, strings and ocean" in data["music_categories"]
    assert len(data["voices"]) == 4

    rp = client.post("/api/poetry/generate", json={
        "topic": "Missing someone under the moonlight",
        "category": "Missing someone",
        "duration_sec": 20,
        "visual_theme": "Moonlight and stars",
        "provider": "builtin_tamil_composer",
    })
    assert rp.status_code == 200
    assert len(rp.json()["scenes"]) >= 3

    rc = client.post("/api/projects", json={
        "topic": "Rain thoughts",
        "category": "Night thoughts",
        "duration_sec": 15,
        "visual_theme": "Rain on windows",
        "music_category": "Rain and ocean ambience",
        "poetry_provider": "builtin_tamil_composer",
    })
    assert rc.status_code == 200
    pid = rc.json()["id"]
    assert client.get(f"/api/projects/{pid}").status_code == 200
    import shutil
    shutil.rmtree(storage.project_dir(pid), ignore_errors=True)


def test_v2_clean_cinema_subtitle(tmp_path: Path):
    from backend.subtitle_engine import render_clean_cinema_subtitle
    out = tmp_path / "clean_sub.png"
    render_clean_cinema_subtitle("உன்னை மறந்துட்டேன்னு\nஎல்லார்கிட்டயும் சொல்லிட்டேன்...", out)
    assert out.exists() and out.stat().st_size > 2000


def test_sample_moonlight_reels_preserved():
    v1 = config.EXPORTS_DIR / "sky_moonlight_sample.mp4"
    v2 = config.EXPORTS_DIR / "sky_lover_v2_moonlight_25s.mp4"
    assert v1.exists() and v1.stat().st_size > 500_000
    assert v2.exists() and v2.stat().st_size > 5_000_000
