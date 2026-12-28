"""Generate the first-priority 20-second Tamil emotional poetry sample Reel.

Theme: Missing someone under the moonlight.
Uses the exact Sky Lover AI backend pipeline with zero watermarks and zero paid APIs.
"""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from backend import config, storage
from backend.poetry_engine import generate_poetry
from backend.schemas import ProjectState, SceneItem
from backend.video_engine import render_project_video


def main() -> None:
    topic = "Missing someone under the moonlight"
    poem = generate_poetry(
        topic=topic,
        category="Missing someone",
        duration_sec=20,
        visual_theme="Moonlight and stars",
        provider="auto",
    )

    # Craft tight, deeply emotional conversational Tamil lines tuned to land cleanly at ~20.0s
    custom_scenes = [
        SceneItem(
            index=0,
            text_ta="இந்த நிலா வெளிச்சத்துல, வானம் எவ்வளவு அமைதியா இருக்கு.",
            visual_theme="Moonlight and stars",
            visual_prompt=poem.scenes[0].visual_prompt,
            mood="missing someone, moonlit",
            pause_after_sec=0.35,
            camera_motion="zoom_in",
        ),
        SceneItem(
            index=1,
            text_ta="ஆனா உன் நினைவு மட்டும், தூங்கவே மாட்டேங்குது.",
            visual_theme="Beautiful moving clouds",
            visual_prompt=poem.scenes[1].visual_prompt,
            mood="yearning, clouds",
            pause_after_sec=0.35,
            camera_motion="pan_right",
        ),
        SceneItem(
            index=2,
            text_ta="நீ பக்கத்துல இல்லனா என்ன... இந்த இரவும் உன் பேரத் தான் சொல்லுது.",
            visual_theme="Lonely beach",
            visual_prompt=poem.scenes[2].visual_prompt,
            mood="lonely beach, ocean",
            pause_after_sec=0.35,
            camera_motion="zoom_out",
        ),
        SceneItem(
            index=3,
            text_ta="எங்கிருந்தாலும், என் மனசு உனக்காக தான் காத்திருக்கு.",
            visual_theme="Moonlight and stars",
            visual_prompt=poem.scenes[3].visual_prompt,
            mood="heartfelt ending, stars",
            pause_after_sec=0.45,
            camera_motion="zoom_in",
        ),
    ]

    project_id = "sky_moonlight_sample"
    state = ProjectState(
        id=project_id,
        created_at=storage.now_iso(),
        updated_at=storage.now_iso(),
        topic=topic,
        category="Missing someone",
        title_ta=poem.title_ta,
        duration_sec=20,
        voice_id="male_emotional",
        voice_speed=0.96,
        tts_provider="auto",
        visual_theme="Moonlight and stars",
        visual_provider="procedural_cinema",
        lightweight_mode=True,
        music_category="Emotional piano",
        poetry_provider_used=f"{poem.provider_used} ({poem.model_used})",
        scenes=custom_scenes,
        caption_ta=poem.caption_ta,
        hashtags=poem.hashtags,
        status="generating",
    )
    storage.save_project(state)

    pdir = storage.project_dir(project_id)
    work_dir = pdir / "work"
    # Clean previous work artifacts if re-running
    if work_dir.exists():
        shutil.rmtree(work_dir)

    def cb(pct: int, msg: str) -> None:
        print(f"[{pct:3d}%] {msg}", flush=True)
        state.progress = pct
        state.progress_message = msg
        storage.save_project(state)

    final_state = render_project_video(state, work_dir, progress_cb=cb)
    storage.save_project(final_state)

    print("\n--- RENDER COMPLETE ---")
    print("Video:", final_state.video_path)
    print("Title:", final_state.title_ta)
    print("Duration:", final_state.duration_sec, "sec")
    print("TTS:", final_state.tts_provider_used)
    print("Music:", final_state.music_provider_used)
    print("Scenes:")
    for sc in final_state.scenes:
        print(f"  [{sc.index}] ({sc.visual_theme}, {sc.audio_duration_sec:.2f}s, {len(sc.word_timings)} words) {sc.text_ta}")


if __name__ == "__main__":
    main()
