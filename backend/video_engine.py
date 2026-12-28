"""Python + FFmpeg Cinematic Video Editing Engine for Sky Lover AI.

Assembles:
- 1080x1920 30fps vertical scenes with slow Ken Burns camera motion
- Layered drifting parallax volumetric clouds moving across the night sky
- Twinkling floating particles / moonlit dust motes & optional animated rain
- Smooth cross-dissolve (xfade) transitions between scenes
- Cinema color grading & subtle film grain
- Frame-accurate word-by-word Noto Sans Tamil subtitle PNG overlays
- Tamil narration + original background music with automatic sidechain ducking
- Audio loudness normalization (loudnorm) & provenance metadata tags
"""
from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Callable, Optional

import numpy as np
from PIL import Image, ImageDraw

from . import config
from .music_engine import generate_background_music
from .schemas import ProjectState
from .subtitle_engine import build_scene_subtitle_events
from .tts_engine import probe_audio_duration, synthesize_tamil_voice
from .visual_engine import generate_cloud_layer_png, generate_scene_visual


def _render_particle_overlay_png(output_png: Path, width: int = 1080, height: int = 1920, seed: int = 7) -> Path:
    """Create a delicate floating moonlight dust/star sparkle overlay that drifts smoothly upward."""
    rng = np.random.default_rng(seed)
    img = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    for _ in range(70):
        x = int(rng.integers(20, width - 20))
        y = int(rng.integers(60, height - 100))
        r = float(rng.choice([1.2, 1.8, 2.4, 3.2], p=[0.5, 0.28, 0.16, 0.06]))
        a = int(rng.integers(45, 130))
        col = (232, 240, 255, a) if rng.random() > 0.35 else (255, 228, 168, a)
        d.ellipse([x - r, y - r, x + r, y + r], fill=col)
    output_png.parent.mkdir(parents=True, exist_ok=True)
    img.save(str(output_png), "PNG")
    return output_png


def _render_rain_strip_png(output_png: Path, width: int = 1080, height: int = 1920, intensity: float = 0.6, seed: int = 19) -> Path:
    rng = np.random.default_rng(seed)
    img = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    count = int(60 + intensity * 140)
    for _ in range(count):
        x = int(rng.integers(-40, width + 40))
        y = int(rng.integers(0, height))
        ln = int(rng.integers(26, 72))
        a = int(rng.integers(38, 110))
        d.line([(x, y), (x - int(ln * 0.14), y + ln)], fill=(205, 228, 255, a), width=2)
    output_png.parent.mkdir(parents=True, exist_ok=True)
    img.save(str(output_png), "PNG")
    return output_png


def _ken_burns_expr(camera_motion: str, frames: int) -> tuple[str, str, str]:
    """Return smooth FFmpeg zoompan (z, x, y) expressions at 1080x1920."""
    n = max(1, frames)
    if camera_motion == "zoom_out":
        return (
            f"1.12-0.10*on/{n}",
            "iw/2-(iw/zoom/2)",
            "ih/2-(ih/zoom/2)",
        )
    if camera_motion == "pan_right":
        return (
            "1.10",
            f"(iw-iw/zoom)*on/{n}",
            "ih/2-(ih/zoom/2)",
        )
    if camera_motion == "pan_left":
        return (
            "1.10",
            f"(iw-iw/zoom)*(1-on/{n})",
            "ih/2-(ih/zoom/2)",
        )
    if camera_motion == "tilt_up":
        return (
            "1.10",
            "iw/2-(iw/zoom/2)",
            f"(ih-ih/zoom)*(1-on/{n})",
        )
    # Default smooth slow zoom_in
    return (
        f"1.00+0.11*on/{n}",
        "iw/2-(iw/zoom/2)",
        "ih/2-(ih/zoom/2)",
    )


def _render_scene_video_clip(
    image_path: Path,
    cloud_png: Path,
    particle_png: Path,
    rain_png: Optional[Path],
    output_mp4: Path,
    duration_sec: float,
    camera_motion: str,
    seed: int = 0,
) -> Path:
    """Render one animated 1080x1920 30fps scene clip with moving clouds, particles, rain & Ken Burns."""
    fps = config.VIDEO_FPS
    frames = max(15, int(round(duration_sec * fps)))
    z_expr, x_expr, y_expr = _ken_burns_expr(camera_motion, frames)

    # Upscale source gently before zoompan to prevent shimmer
    inputs = [
        "-loop", "1", "-t", f"{duration_sec:.3f}", "-i", str(image_path),
        "-loop", "1", "-t", f"{duration_sec:.3f}", "-i", str(cloud_png),
        "-loop", "1", "-t", f"{duration_sec:.3f}", "-i", str(particle_png),
    ]
    cloud_speed = 28 + (seed % 3) * 10
    cloud_y = 220 + (seed % 3) * 95
    fc = [
        f"[0:v]scale=1350:2400:force_original_aspect_ratio=increase,crop=1350:2400,"
        f"zoompan=z='{z_expr}':x='{x_expr}':y='{y_expr}':d=1:s={config.VIDEO_WIDTH}x{config.VIDEO_HEIGHT}:fps={fps},format=rgba[bg]",
        f"[1:v]format=rgba,colorchannelmixer=aa=0.74[cl]",
        f"[bg][cl]overlay=x='-mod(t*{cloud_speed},1080)':y='{cloud_y}':format=auto[bgc]",
        f"[2:v]format=rgba,colorchannelmixer=aa=0.72[pt]",
        f"[bgc][pt]overlay=x='0':y='-mod(t*22,420)':format=auto[bgm]",
    ]
    last_label = "bgm"
    if rain_png is not None:
        inputs += ["-loop", "1", "-t", f"{duration_sec:.3f}", "-i", str(rain_png)]
        fc.append("[3:v]format=rgba,colorchannelmixer=aa=0.72[rn]")
        fc.append(f"[{last_label}][rn]overlay=x='-mod(t*70,220)':y='mod(t*520,600)-300':format=auto[bgr]")
        last_label = "bgr"

    fc.append(f"[{last_label}]format=yuv420p[vout]")

    cmd = [
        "ffmpeg", "-y", *inputs,
        "-filter_complex", ";".join(fc),
        "-map", "[vout]",
        "-t", f"{duration_sec:.3f}",
        "-r", str(fps),
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
        str(output_mp4),
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    return output_mp4


def _build_narration_track(
    scene_audio_specs: list[tuple[Path, float, float]],
    total_duration_sec: float,
    output_wav: Path,
) -> Path:
    """Place each scene's narration audio at its exact start time onto a clean stereo WAV."""
    inputs: list[str] = []
    fc_parts: list[str] = []
    labels: list[str] = []
    for idx, (ap, start_s, _dur) in enumerate(scene_audio_specs):
        inputs += ["-i", str(ap)]
        ms = int(round(start_s * 1000))
        lbl = f"a{idx}"
        fc_parts.append(f"[{idx}:a]aresample={config.AUDIO_SAMPLE_RATE},aformat=sample_fmts=fltp:channel_layouts=stereo,adelay={ms}|{ms}[{lbl}]")
        labels.append(f"[{lbl}]")
    fc_parts.append(f"{''.join(labels)}amix=inputs={len(labels)}:dropout_transition=0:normalize=0,apad=whole_dur={total_duration_sec:.3f},atrim=0:{total_duration_sec:.3f}[voice]")

    cmd = [
        "ffmpeg", "-y", *inputs,
        "-filter_complex", ";".join(fc_parts),
        "-map", "[voice]",
        "-ar", str(config.AUDIO_SAMPLE_RATE), "-ac", "2",
        str(output_wav),
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    return output_wav


def _mix_audio_with_ducking(narration_wav: Path, music_wav: Path, total_duration_sec: float, output_aac: Path) -> Path:
    """Automatically duck background music during Tamil narration and normalize loudness."""
    fc = (
        f"[0:a]aresample={config.AUDIO_SAMPLE_RATE},aformat=sample_fmts=fltp:channel_layouts=stereo,asplit=2[vsc][vmix];"
        f"[1:a]aresample={config.AUDIO_SAMPLE_RATE},aformat=sample_fmts=fltp:channel_layouts=stereo,volume=0.38[mus];"
        f"[mus][vsc]sidechaincompress=threshold=0.025:ratio=4.5:attack=180:release=520:level_in=1:level_sc=1.4[mduck];"
        f"[vmix][mduck]amix=inputs=2:duration=first:dropout_transition=0:normalize=0,"
        f"loudnorm=I=-15:TP=-1.5:LRA=9,atrim=0:{total_duration_sec:.3f},"
        f"afade=t=out:st={max(0.5, total_duration_sec - 1.2):.3f}:d=1.2[aout]"
    )
    cmd = [
        "ffmpeg", "-y",
        "-i", str(narration_wav),
        "-i", str(music_wav),
        "-filter_complex", fc,
        "-map", "[aout]",
        "-c:a", "aac", "-b:a", "192k",
        "-ar", str(config.AUDIO_SAMPLE_RATE),
        str(output_aac),
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    return output_aac


def render_project_video(
    state: ProjectState,
    work_dir: Path,
    progress_cb: Optional[Callable[[int, str], None]] = None,
) -> ProjectState:
    """Run full pipeline: voice synthesis, visuals, music, animated Tamil subtitles, and MP4 export."""
    def report(pct: int, msg: str) -> None:
        state.progress = pct
        state.progress_message = msg
        if progress_cb:
            progress_cb(pct, msg)

    work_dir.mkdir(parents=True, exist_ok=True)
    scenes_dir = work_dir / "scenes"
    subs_dir = work_dir / "subtitles"
    scenes_dir.mkdir(exist_ok=True)
    subs_dir.mkdir(exist_ok=True)

    if not state.scenes:
        raise ValueError("Project has no poetry scenes.")

    # 1. Generate/refresh Tamil narration audio per scene
    report(10, "Generating natural Tamil voiceover...")
    voice_providers: list[str] = []
    for scene in state.scenes:
        ap = scenes_dir / f"scene_{scene.index}_voice.mp3"
        if not scene.audio_path or not Path(scene.audio_path).exists():
            res = synthesize_tamil_voice(
                scene.text_ta,
                ap,
                voice_id=state.voice_id,
                speed=state.voice_speed,
                provider=state.tts_provider,
            )
            scene.audio_path = res["audio_path"]
            scene.audio_duration_sec = res["duration_sec"]
            scene.word_timings = res["word_timings"]
            voice_providers.append(f"{res['provider_used']} ({res['voice_name']})")
        else:
            scene.audio_duration_sec = probe_audio_duration(Path(scene.audio_path))
    state.tts_provider_used = ", ".join(sorted(set(voice_providers))) if voice_providers else state.tts_provider_used

    # 2. Calculate synchronized scene timeline (exact fit around requested duration_sec)
    xfade_sec = 0.65
    lead_in_sec = 0.30
    tail_hold_sec = 1.05
    raw_slots = []
    for i, sc in enumerate(state.scenes):
        adur = sc.audio_duration_sec or 3.0
        extra_pad = (lead_in_sec if i == 0 else 0.25) + sc.pause_after_sec + (tail_hold_sec if i == len(state.scenes) - 1 else xfade_sec * 0.6)
        raw_slots.append(adur + extra_pad)

    total_est = sum(raw_slots) - xfade_sec * max(0, len(state.scenes) - 1)
    # Honor requested duration closely (especially 15/20/30/45/60s) without cutting speech!
    target_dur = float(state.duration_sec)
    if total_est < target_dur:
        extra = target_dur - total_est
        # Distribute gentle breathing room naturally (more on opening/closing scenes)
        weights = [1.2 if i == 0 or i == len(state.scenes) - 1 else 1.0 for i in range(len(state.scenes))]
        sw = sum(weights)
        for i in range(len(state.scenes)):
            raw_slots[i] += extra * (weights[i] / sw)

    # Compute exact start timestamps accounting for crossfades
    scene_starts: list[float] = []
    audio_starts: list[float] = []
    cur = 0.0
    for i, dur in enumerate(raw_slots):
        scene_starts.append(cur)
        a_off = lead_in_sec if i == 0 else xfade_sec * 0.45
        audio_starts.append(cur + a_off)
        cur += dur - (xfade_sec if i < len(state.scenes) - 1 else 0.0)
    total_duration = round(max(cur, target_dur), 3)

    # 3. Generate AI / procedural visuals per scene
    report(28, "Creating cinematic night-sky visuals...")
    visual_prov_list: list[dict] = []
    for sc in state.scenes:
        ip = scenes_dir / f"scene_{sc.index}_bg.jpg"
        if not sc.image_path or not Path(sc.image_path).exists():
            vres = generate_scene_visual(
                theme=sc.visual_theme,
                prompt=sc.visual_prompt,
                output_path=ip,
                provider=state.visual_provider,
                seed=abs(hash(f"{state.id}:{sc.index}:{sc.visual_theme}")) % 99999,
                lightweight_mode=state.lightweight_mode,
            )
            sc.image_path = vres["path"]
            sc.image_provider = vres["provider_used"]
            sc.image_provenance = vres["provenance"]
        visual_prov_list.append(sc.image_provenance or {"provider": sc.image_provider})

    # Shared seamless animated cloud & particle overlays
    cloud_png = generate_cloud_layer_png(work_dir / "clouds_layer.png", seed=abs(hash(state.id)) % 5000 + 7)
    particle_png = _render_particle_overlay_png(work_dir / "particles.png", seed=abs(hash(state.id)) % 5000 + 13)
    rain_png = _render_rain_strip_png(work_dir / "rain.png", intensity=0.65)

    # 4. Render animated scene clips with moving clouds, parallax, particles & rain
    report(48, "Animating moving clouds, camera motion & transitions...")
    clip_paths: list[Path] = []
    for i, sc in enumerate(state.scenes):
        clip_mp4 = scenes_dir / f"scene_{sc.index}_clip.mp4"
        r_png = rain_png if sc.rain_intensity > 0.1 else None
        _render_scene_video_clip(
            image_path=Path(sc.image_path),  # type: ignore[arg-type]
            cloud_png=cloud_png,
            particle_png=particle_png,
            rain_png=r_png,
            output_mp4=clip_mp4,
            duration_sec=raw_slots[i],
            camera_motion=sc.camera_motion,
            seed=i,
        )
        clip_paths.append(clip_mp4)

    # 5. Stitch clips with smooth cross-dissolve (xfade) + cinematic color grade + subtle film grain
    report(65, "Stitching cinematic transitions, color grade & film grain...")
    base_video = work_dir / "base_scenes.mp4"
    if len(clip_paths) == 1:
        vf = "eq=contrast=1.06:saturation=1.08:brightness=-0.02,noise=alls=5:allf=t+u,vignette=PI/5"
        subprocess.run(
            ["ffmpeg", "-y", "-i", str(clip_paths[0]), "-vf", vf, "-c:v", "libx264", "-preset", "veryfast", "-crf", "19", "-pix_fmt", "yuv420p", str(base_video)],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
        )
    else:
        inputs = []
        for cp in clip_paths:
            inputs += ["-i", str(cp)]
        fc = []
        prev = "0:v"
        cum = raw_slots[0]
        for i in range(1, len(clip_paths)):
            offset = max(0.2, cum - xfade_sec)
            out_lbl = f"xf{i}"
            fc.append(f"[{prev}][{i}:v]xfade=transition=fade:duration={xfade_sec:.3f}:offset={offset:.3f}[{out_lbl}]")
            prev = out_lbl
            cum = offset + raw_slots[i]
        # Subtle moody cinema color grading + organic film grain
        fc.append(
            f"[{prev}]eq=contrast=1.06:saturation=1.09:brightness=-0.015,"
            f"colorbalance=bs=0.05:bm=0.02:rh=0.03:gh=0.01,"
            f"noise=alls=4:allf=t+u,"
            f"fade=t=in:st=0:d=0.6,"
            f"fade=t=out:st={max(0.5, total_duration - 1.1):.3f}:d=1.1,"
            f"format=yuv420p[vgraded]"
        )
        subprocess.run(
            [
                "ffmpeg", "-y", *inputs,
                "-filter_complex", ";".join(fc),
                "-map", "[vgraded]",
                "-t", f"{total_duration:.3f}",
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "19", "-pix_fmt", "yuv420p",
                str(base_video),
            ],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
        )

    # 6. Render synchronized word-by-word Noto Sans Tamil subtitle PNG overlays
    report(78, "Rendering synchronized Noto Sans Tamil subtitles...")
    sub_events: list[dict] = []
    for i, sc in enumerate(state.scenes):
        badge = state.title_ta if i == 0 else None
        ev = build_scene_subtitle_events(
            text_ta=sc.text_ta,
            word_timings=sc.word_timings,
            scene_start_sec=audio_starts[i],
            scene_dur_sec=sc.audio_duration_sec or 3.0,
            work_dir=subs_dir,
            scene_idx=i,
            title_badge=badge,
        )
        sub_events.extend(ev)

    # Composite subtitles onto graded video cleanly in a single FFmpeg pass
    subtitled_video = work_dir / "video_subtitled.mp4"
    if sub_events:
        inputs = ["-i", str(base_video)]
        fc = []
        prev = "0:v"
        for idx, ev in enumerate(sub_events):
            inputs += ["-i", ev["png"]]
            in_i = idx + 1
            out_lbl = f"sv{idx}"
            s_t = max(0.0, float(ev["start"]))
            e_t = min(total_duration, float(ev["end"]))
            fc.append(f"[{prev}][{in_i}:v]overlay=0:0:enable='between(t,{s_t:.3f},{e_t:.3f})'[{out_lbl}]")
            prev = out_lbl
        fc.append(f"[{prev}]format=yuv420p[vfinal]")
        subprocess.run(
            [
                "ffmpeg", "-y", *inputs,
                "-filter_complex", ";".join(fc),
                "-map", "[vfinal]",
                "-t", f"{total_duration:.3f}",
                "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p",
                str(subtitled_video),
            ],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
        )
    else:
        subtitled_video = base_video

    # 7. Generate original background music & mix with sidechain ducking + loudnorm
    report(88, "Composing original music & balancing audio...")
    music_wav = work_dir / "bgm.wav"
    mres = generate_background_music(
        music_wav,
        category=state.music_category,
        duration_sec=total_duration,
        custom_music_file=state.music_file,
    )
    state.music_path = mres["path"]
    state.music_provider_used = f"{mres['provider_used']} ({mres['track_name']})"

    narration_wav = work_dir / "narration.wav"
    audio_specs = [(Path(sc.audio_path), audio_starts[i], sc.audio_duration_sec or 3.0) for i, sc in enumerate(state.scenes)]  # type: ignore[arg-type]
    _build_narration_track(audio_specs, total_duration, narration_wav)

    mixed_aac = work_dir / "mixed_audio.m4a"
    _mix_audio_with_ducking(narration_wav, music_wav, total_duration, mixed_aac)

    # 8. Final mux with H.264 1080x1920 30fps MP4 + faststart + provenance tags (NO app watermark!)
    report(95, "Exporting Instagram Reels MP4 (1080×1920, 30 fps)...")
    final_mp4 = config.EXPORTS_DIR / f"{state.id}.mp4"
    provenance = {
        "app": "Sky Lover AI",
        "project_id": state.id,
        "topic": state.topic,
        "category": state.category,
        "poetry_provider": state.poetry_provider_used,
        "tts_provider": state.tts_provider_used,
        "music_provider": state.music_provider_used,
        "visuals": visual_prov_list,
        "watermark_added_by_app": False,
        "gemini_video_used": False,
        "duration_sec": total_duration,
        "resolution": f"{config.VIDEO_WIDTH}x{config.VIDEO_HEIGHT}",
        "fps": config.VIDEO_FPS,
    }
    prov_path = work_dir / "provenance.json"
    prov_path.write_text(json.dumps(provenance, indent=2, ensure_ascii=False), encoding="utf-8")

    subprocess.run(
        [
            "ffmpeg", "-y",
            "-i", str(subtitled_video),
            "-i", str(mixed_aac),
            "-c:v", "copy",
            "-c:a", "copy",
            "-movflags", "+faststart",
            "-metadata", f"title={state.title_ta}",
            "-metadata", "comment=Generated with Sky Lover AI (watermark-free open-source pipeline)",
            "-metadata", f"artist={state.tts_provider_used or 'Sky Lover AI'}",
            "-shortest",
            str(final_mp4),
        ],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
    )

    # Save thumbnail frame for fast mobile UI preview
    thumb_jpg = work_dir / "thumbnail.jpg"
    subprocess.run(
        ["ffmpeg", "-y", "-ss", "1.2", "-i", str(final_mp4), "-vframes", "1", "-q:v", "2", str(thumb_jpg)],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )

    state.video_path = str(final_mp4)
    state.video_url = f"/api/exports/{state.id}.mp4"
    state.thumbnail_url = f"/api/projects/{state.id}/thumbnail"
    state.provenance = provenance
    state.duration_sec = int(round(total_duration))
    state.status = "ready"
    report(100, "Your Tamil Poetry Reel is ready!")
    return state
