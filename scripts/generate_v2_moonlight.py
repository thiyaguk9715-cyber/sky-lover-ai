"""Render Sky Lover AI Version 2.0 — 25s Cinematic Tamil Poetry Reel.

Preserves V1.0 (sky_moonlight_sample.mp4) completely untouched.
Outputs: storage/exports/sky_lover_v2_moonlight_25s.mp4
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from backend import config, storage
from backend.music_engine import generate_background_music
from backend.schemas import ProjectState, SceneItem
from backend.subtitle_engine import render_clean_cinema_subtitle
from backend.tts_engine import _synth_indic_parler_hf_space, probe_audio_duration
from backend.visual_engine import generate_cloud_layer_png

EXACT_STANZAS = [
    (
        0,
        "உன்னை மறந்துட்டேன்னு\nஎல்லார்கிட்டயும் சொல்லிட்டேன்...",
        "Moonlight and stars",
        "zoom_in",
        0.95,
        "Quiet solitary South Indian rooftop balcony at midnight under moonlit clouds",
    ),
    (
        1,
        "ஆனா ஒவ்வொரு இரவும்\nஇந்த நிலாவைப் பார்க்கும்போது...",
        "Beautiful moving clouds",
        "pan_right",
        0.95,
        "Full moon shining through layered volumetric moving clouds in deep midnight blue sky",
    ),
    (
        2,
        "நீயும் இதே நிலாவைத்தானே\nபார்த்துட்டு இருப்பன்னு...",
        "Silhouette of a lonely person",
        "zoom_in",
        1.05,
        "Lonely young South Indian man sitting barefoot near the beach at night gazing at ocean waves and full moon",
    ),
    (
        3,
        "என் மனசு இன்னும்\nஉன்னைத்தான் தேடுது!",
        "Ocean waves",
        "zoom_out",
        1.55,
        "Gentle dark ocean waves and silver moonlight reflections stretching to the horizon",
    ),
]


def _cam_expr(mode: str, frames: int) -> tuple[str, str, str]:
    n = max(1, frames)
    if mode == "zoom_out":
        return (f"1.11-0.09*on/{n}", "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)")
    if mode == "pan_right":
        return ("1.09", f"(iw-iw/zoom)*on/{n}", "ih/2-(ih/zoom/2)")
    if mode == "pan_left":
        return ("1.09", f"(iw-iw/zoom)*(1-on/{n})", "ih/2-(ih/zoom/2)")
    return (f"1.00+0.10*on/{n}", "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)")


def render_v2_scene_clip(
    image_path: Path,
    cloud_png: Path,
    output_mp4: Path,
    duration_sec: float,
    camera_motion: str,
    seed: int = 0,
) -> Path:
    fps = config.VIDEO_FPS
    frames = max(30, int(round(duration_sec * fps)))
    z_expr, x_expr, y_expr = _cam_expr(camera_motion, frames)
    # Slow, silky atmospheric drifting cloud layer over upper sky (adds real volumetric motion!)
    cloud_speed = 18 + (seed % 3) * 6
    cloud_y = 40 + (seed % 2) * 85
    fc = [
        f"[0:v]scale=1440:2560:force_original_aspect_ratio=increase,crop=1440:2560,"
        f"zoompan=z='{z_expr}':x='{x_expr}':y='{y_expr}':d=1:s=1080x1920:fps={fps},format=rgba[bg]",
        "[1:v]format=rgba,colorchannelmixer=aa=0.28[cl]",
        f"[bg][cl]overlay=x='-mod(t*{cloud_speed},1080)':y='{cloud_y}':format=auto,format=yuv420p[vout]",
    ]
    subprocess.run(
        [
            "ffmpeg", "-y",
            "-loop", "1", "-t", f"{duration_sec:.3f}", "-i", str(image_path),
            "-loop", "1", "-t", f"{duration_sec:.3f}", "-i", str(cloud_png),
            "-filter_complex", ";".join(fc),
            "-map", "[vout]",
            "-t", f"{duration_sec:.3f}",
            "-r", str(fps),
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p",
            str(output_mp4),
        ],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
    )
    return output_mp4


def build_v2_narration_and_mix(
    audio_specs: list[tuple[Path, float]],
    music_wav: Path,
    total_duration: float,
    output_m4a: Path,
    work_dir: Path,
) -> Path:
    nar_wav = work_dir / "v2_narration.wav"
    inputs: list[str] = []
    parts: list[str] = []
    labels: list[str] = []
    for i, (ap, start_s) in enumerate(audio_specs):
        inputs += ["-i", str(ap)]
        ms = int(round(start_s * 1000))
        parts.append(
            f"[{i}:a]aresample=44100,aformat=sample_fmts=fltp:channel_layouts=stereo,"
            f"highpass=f=75,equalizer=f=190:t=q:w=1.1:g=2.8,equalizer=f=3200:t=q:w=1.8:g=1.6,"
            f"adelay={ms}|{ms}[v{i}]"
        )
        labels.append(f"[v{i}]")
    parts.append(
        f"{''.join(labels)}amix=inputs={len(labels)}:dropout_transition=0:normalize=0,"
        f"apad=whole_dur={total_duration:.3f},atrim=0:{total_duration:.3f}[voice]"
    )
    subprocess.run(
        ["ffmpeg", "-y", *inputs, "-filter_complex", ";".join(parts), "-map", "[voice]", "-ar", "44100", "-ac", "2", str(nar_wav)],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
    )

    # Professional cinematic voice + piano/strings/ocean balancing with gentle pocket EQ + sidechain ducking
    fc_mix = (
        "[0:a]aresample=44100,aformat=sample_fmts=fltp:channel_layouts=stereo,volume=1.12,asplit=2[vsc][vmix];"
        "[1:a]aresample=44100,aformat=sample_fmts=fltp:channel_layouts=stereo,"
        "equalizer=f=2400:t=q:w=1.4:g=-4.5,volume=0.52[mus];"
        "[mus][vsc]sidechaincompress=threshold=0.020:ratio=4.8:attack=220:release=680:level_in=1:level_sc=1.5[mduck];"
        f"[vmix][mduck]amix=inputs=2:duration=first:dropout_transition=0:normalize=0,"
        f"loudnorm=I=-15:TP=-1.5:LRA=8,atrim=0:{total_duration:.3f},"
        f"afade=t=in:st=0:d=0.45,afade=t=out:st={max(0.5, total_duration - 1.8):.3f}:d=1.8[aout]"
    )
    subprocess.run(
        [
            "ffmpeg", "-y", "-i", str(nar_wav), "-i", str(music_wav),
            "-filter_complex", fc_mix, "-map", "[aout]",
            "-c:a", "aac", "-b:a", "192k", "-ar", "44100",
            str(output_m4a),
        ],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
    )
    return output_m4a


def main() -> None:
    project_id = "sky_v2_moonlight"
    pdir = storage.project_dir(project_id)
    work_dir = pdir / "work"
    scenes_dir = work_dir / "scenes"
    subs_dir = work_dir / "subtitles"
    scenes_dir.mkdir(parents=True, exist_ok=True)
    subs_dir.mkdir(parents=True, exist_ok=True)

    target_total = 25.0
    xfade_sec = 0.95
    lead_in = 0.85

    print("[1/6] Checking/generating AI4Bharat Indic Parler-TTS narration...")
    audio_paths: list[Path] = []
    audio_durs: list[float] = []
    tts_used = "indic_parler_hf_space (ai4bharat/indic-parler-tts Arjun deep emotional Tamil male)"
    for idx, text_ta, _, _, _, _ in EXACT_STANZAS:
        ap = scenes_dir / f"scene_{idx}_voice.mp3"
        if not ap.exists() or ap.stat().st_size < 4000:
            res = _synth_indic_parler_hf_space(text_ta.replace("\n", ", "), ap, "male_deep", speed=0.90)
            tts_used = f"{res['provider_used']} ({res['voice_name']})"
        dur = probe_audio_duration(ap)
        audio_paths.append(ap)
        audio_durs.append(dur)
        print(f"  Scene {idx}: {dur:.2f}s ({ap.stat().st_size:,} bytes)")

    # Compute exact poetic 25.0s timeline with generous emotional breathing room between stanzas
    sum_audio = sum(audio_durs)
    print(f"  Total spoken narration: {sum_audio:.2f}s (leaving {target_total - sum_audio:.2f}s for pauses/intro/outro)")
    pause_weights = [1.0, 1.0, 1.15, 1.85]  # Longest lingering silence after final line!
    rem = max(2.2, target_total - sum_audio - lead_in)
    pw_sum = sum(pause_weights)
    gaps = [rem * (w / pw_sum) for w in pause_weights]

    audio_starts: list[float] = []
    cur_t = lead_in
    for d, g in zip(audio_durs, gaps):
        audio_starts.append(cur_t)
        cur_t += d + g
    total_duration = round(max(target_total, cur_t - 0.1), 3)
    # Trim neatly to 25.0s if barely above
    if abs(total_duration - 25.0) < 1.0:
        total_duration = 25.0

    # Scene visual slots align smoothly with spoken transitions (centered inside crossfades)
    cut_points = [0.0]
    for i in range(1, len(EXACT_STANZAS)):
        mid = (audio_starts[i - 1] + audio_durs[i - 1] + audio_starts[i]) * 0.5
        cut_points.append(mid)
    cut_points.append(total_duration)

    raw_slots: list[float] = []
    for i in range(len(EXACT_STANZAS)):
        s0 = max(0.0, cut_points[i] - (xfade_sec * 0.5 if i > 0 else 0.0))
        s1 = min(total_duration, cut_points[i + 1] + (xfade_sec * 0.5 if i < len(EXACT_STANZAS) - 1 else 0.0))
        raw_slots.append(s1 - s0)

    print("[2/6] Rendering moving volumetric cloud layer & 4 photorealistic clips...")
    cloud_png = generate_cloud_layer_png(work_dir / "v2_clouds.png", seed=303)
    clip_paths: list[Path] = []
    for i, (idx, _, _, cam, _, _) in enumerate(EXACT_STANZAS):
        bg = scenes_dir / f"scene_{idx}_bg.jpg"
        clip = scenes_dir / f"scene_{idx}_clip.mp4"
        render_v2_scene_clip(bg, cloud_png, clip, raw_slots[i], cam, seed=idx)
        clip_paths.append(clip)
        print(f"  Clip {idx}: {raw_slots[i]:.2f}s ({cam})")

    print("[3/6] Cross-dissolving scenes + deep blue cinema color grade + film grain...")
    base_mp4 = work_dir / "v2_base.mp4"
    inputs: list[str] = []
    for cp in clip_paths:
        inputs += ["-i", str(cp)]
    fc: list[str] = []
    prev = "0:v"
    cum = raw_slots[0]
    for i in range(1, len(clip_paths)):
        offset = max(0.2, cum - xfade_sec)
        lbl = f"xf{i}"
        fc.append(f"[{prev}][{i}:v]xfade=transition=fade:duration={xfade_sec:.3f}:offset={offset:.3f}[{lbl}]")
        prev = lbl
        cum = offset + raw_slots[i]
    # Rich deep-blue film grade + subtle Kodak-like organic grain + gentle vignette + fade in/out
    fc.append(
        f"[{prev}]eq=contrast=1.08:saturation=0.92:brightness=-0.015,"
        f"colorbalance=bs=0.06:bm=0.04:bh=0.02:rh=-0.02:gh=0.005,"
        f"noise=alls=4:allf=t+u,"
        f"vignette=PI/5.2,"
        f"fade=t=in:st=0:d=0.95,"
        f"fade=t=out:st={total_duration - 1.5:.3f}:d=1.5,"
        f"format=yuv420p[vgraded]"
    )
    subprocess.run(
        [
            "ffmpeg", "-y", *inputs, "-filter_complex", ";".join(fc),
            "-map", "[vgraded]", "-t", f"{total_duration:.3f}",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p",
            str(base_mp4),
        ],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
    )

    print("[4/6] Rendering borderless white Tamil subtitles with smooth alpha fades...")
    sub_inputs = ["-i", str(base_mp4)]
    sub_fc: list[str] = []
    prev_lbl = "0:v"
    for i, (idx, text_ta, _, _, _, _) in enumerate(EXACT_STANZAS):
        png = subs_dir / f"v2_sub_{idx}.png"
        # Place softly lower for beach scene so man stays heroically framed!
        y_rat = 0.78 if idx == 2 else 0.73
        render_clean_cinema_subtitle(text_ta, png, font_size=50, y_ratio=y_rat)
        s_t = max(0.0, audio_starts[i] - 0.15)
        hold_after = 0.75 if idx == 3 else 0.35
        e_t = min(total_duration - 0.4, audio_starts[i] + audio_durs[i] + hold_after)
        dur_sub = max(1.0, e_t - s_t)
        fade_in = 0.45
        fade_out = 0.50 if idx < 3 else 0.85
        sub_inputs += ["-loop", "1", "-t", f"{dur_sub:.3f}", "-i", str(png)]
        in_i = i + 1
        slbl = f"sf{i}"
        olbl = f"ov{i}"
        sub_fc.append(
            f"[{in_i}:v]format=rgba,"
            f"fade=t=in:st=0:d={fade_in:.2f}:alpha=1,"
            f"fade=t=out:st={max(0.2, dur_sub - fade_out):.2f}:d={fade_out:.2f}:alpha=1,"
            f"setpts=PTS-STARTPTS+{s_t:.3f}/TB[{slbl}]"
        )
        sub_fc.append(f"[{prev_lbl}][{slbl}]overlay=0:0:eof_action=pass:format=auto[{olbl}]")
        prev_lbl = olbl
        print(f"  Subtitle {idx}: {s_t:.2f}s → {e_t:.2f}s (fade in/out)")

    sub_fc.append(f"[{prev_lbl}]format=yuv420p[vfinal]")
    subtitled_mp4 = work_dir / "v2_subtitled.mp4"
    subprocess.run(
        [
            "ffmpeg", "-y", *sub_inputs, "-filter_complex", ";".join(sub_fc),
            "-map", "[vfinal]", "-t", f"{total_duration:.3f}",
            "-c:v", "libx264", "-preset", "medium", "-crf", "17", "-pix_fmt", "yuv420p",
            str(subtitled_mp4),
        ],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
    )

    print("[5/6] Composing original Piano + Strings + Ocean ambience & mastering audio...")
    music_wav = work_dir / "v2_music.wav"
    mres = generate_background_music(music_wav, category="Piano, strings and ocean", duration_sec=total_duration)
    mixed_m4a = work_dir / "v2_mixed.m4a"
    build_v2_narration_and_mix(list(zip(audio_paths, audio_starts)), music_wav, total_duration, mixed_m4a, work_dir)

    print("[6/6] Finalizing sky_lover_v2_moonlight_25s.mp4 (preserving V1.0)...")
    final_mp4 = config.EXPORTS_DIR / "sky_lover_v2_moonlight_25s.mp4"
    subprocess.run(
        [
            "ffmpeg", "-y", "-i", str(subtitled_mp4), "-i", str(mixed_m4a),
            "-c:v", "copy", "-c:a", "copy", "-movflags", "+faststart",
            "-metadata", "title=Sky Lover AI v2.0 — உன்னை மறந்துட்டேன்னு",
            "-metadata", "comment=Generated with Sky Lover AI v2.0 (watermark-free, no Gemini video generation)",
            "-metadata", f"artist={tts_used}",
            "-shortest",
            str(final_mp4),
        ],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
    )

    thumb_jpg = work_dir / "thumbnail.jpg"
    subprocess.run(
        ["ffmpeg", "-y", "-ss", f"{audio_starts[2] + 1.0:.2f}", "-i", str(final_mp4), "-vframes", "1", "-q:v", "2", str(thumb_jpg)],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )

    provenance = {
        "app": "Sky Lover AI v2.0",
        "project_id": project_id,
        "poem_exact_user_provided": True,
        "tts_provider": tts_used,
        "music_provider": f"{mres['provider_used']} ({mres['track_name']})",
        "visuals": [
            {"scene": idx, "description": desc, "generator": "Antigravity built-in AI image generator (generate_image)", "watermark_free": True}
            for idx, _, _, _, _, desc in EXACT_STANZAS
        ],
        "video_assembly": "Python + FFmpeg (local Ken Burns, volumetric moving clouds, xfade, deep-blue grading, Kodak grain, borderless fade Noto Sans Tamil subtitles, sidechain ducking, loudnorm)",
        "gemini_video_used": False,
        "watermark_added_by_app": False,
        "duration_sec": total_duration,
        "resolution": "1080x1920",
        "fps": 30,
    }
    (work_dir / "provenance.json").write_text(json.dumps(provenance, indent=2, ensure_ascii=False), encoding="utf-8")

    scenes = [
        SceneItem(
            index=idx,
            text_ta=txt.replace("\n", " "),
            visual_theme=theme,  # type: ignore[arg-type]
            visual_prompt=desc,
            camera_motion=cam,  # type: ignore[arg-type]
            image_path=str(scenes_dir / f"scene_{idx}_bg.jpg"),
            image_provider="ai_photorealistic_v2",
            audio_path=str(audio_paths[i]),
            audio_duration_sec=audio_durs[i],
        )
        for i, (idx, txt, theme, cam, _, desc) in enumerate(EXACT_STANZAS)
    ]
    state = ProjectState(
        id=project_id,
        created_at=storage.now_iso(),
        updated_at=storage.now_iso(),
        topic="Missing someone under the moonlight (v2.0)",
        category="Missing someone",
        title_ta="உன்னை மறந்துட்டேன்னு... (v2.0)",
        duration_sec=int(round(total_duration)),
        voice_id="male_deep",
        voice_speed=0.90,
        tts_provider="indic_parler",
        tts_provider_used=tts_used,
        visual_theme="Moonlight and stars",
        visual_provider="auto",
        lightweight_mode=False,
        music_category="Piano, strings and ocean",
        music_path=str(music_wav),
        music_provider_used=provenance["music_provider"],
        poetry_provider_used="user_exact_poem",
        scenes=scenes,
        caption_ta="உன்னை மறந்துட்டேன்னு எல்லார்கிட்டயும் சொல்லிட்டேன்... ஆனா நிலா பார்க்கும்போது மனசு இன்னும் உன்னைத்தான் தேடுது. 🌙🌊💔",
        hashtags=["#TamilPoetry", "#TamilKavithai", "#MoonlightThoughts", "#MissingYou", "#SkyLoverAI", "#TamilReels", "#NightVibesTamil", "#Kadhal", "#LoveFailureTamil"],
        status="ready",
        progress=100,
        progress_message="Version 2.0 cinematic Reel ready!",
        video_path=str(final_mp4),
        video_url="/api/exports/sky_lover_v2_moonlight_25s.mp4",
        thumbnail_url="/api/projects/sky_v2_moonlight/thumbnail",
        provenance=provenance,
    )
    storage.save_project(state)
    print(f"\nDONE! Saved: {final_mp4} ({final_mp4.stat().st_size:,} bytes, {total_duration:.2f}s)")


if __name__ == "__main__":
    main()
