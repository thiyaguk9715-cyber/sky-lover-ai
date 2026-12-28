"""Tamil AI Voiceover Engine for Sky Lover AI.

Supports:
- edge_tts (default free online neural Tamil voices with exact WordBoundary timings!)
- indic_parler (configurable remote AI4Bharat Indic Parler-TTS server)
- openai_compatible (any /v1/audio/speech compatible server)
- gtts (free fallback Tamil TTS)
"""
from __future__ import annotations

import asyncio
import json
import subprocess
from pathlib import Path
from typing import Any

import httpx

from . import config
from .schemas import TTSProvider, VoiceId

VOICE_CATALOG: dict[str, dict[str, str]] = {
    "male_emotional": {
        "label": "Young Emotional Male (Valluvar)",
        "gender": "male",
        "edge_voice": "ta-IN-ValluvarNeural",
        "default_pitch": "-4Hz",
        "description": "Warm, intimate Tamil Nadu male storytelling voice.",
        "parler_prompt": "A young Tamil man speaking slowly with soft emotion, warmth, gentle pauses, close microphone, natural Tamil Nadu accent.",
    },
    "male_deep": {
        "label": "Deep Night-Sky Male (Valluvar Deep)",
        "gender": "male",
        "edge_voice": "ta-IN-ValluvarNeural",
        "default_pitch": "-12Hz",
        "description": "Deeper reflective late-night radio narration tone.",
        "parler_prompt": "A calm deep Tamil male voice narrating heartfelt late-night poetry with slow pacing and emotional depth.",
    },
    "female_romantic": {
        "label": "Soft Romantic Female (Pallavi)",
        "gender": "female",
        "edge_voice": "ta-IN-PallaviNeural",
        "default_pitch": "-2Hz",
        "description": "Soft, expressive romantic Tamil female narration.",
        "parler_prompt": "A soft romantic Tamil woman speaking gently and intimately with natural pauses and warm emotion.",
    },
    "female_gentle": {
        "label": "Gentle Storytelling Female (Pallavi)",
        "gender": "female",
        "edge_voice": "ta-IN-PallaviNeural",
        "default_pitch": "+3Hz",
        "description": "Clear, heartfelt conversational Tamil narration.",
        "parler_prompt": "A gentle warm Tamil female narrator delivering emotional lines clearly and naturally.",
    },
}


def probe_audio_duration(audio_path: Path) -> float:
    """Measure audio duration accurately via ffprobe."""
    out = subprocess.check_output(
        [
            "ffprobe", "-v", "error",
            "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1",
            str(audio_path),
        ],
        text=True,
    ).strip()
    return max(0.2, float(out))


def _estimate_word_timings(text: str, duration_sec: float) -> list[dict[str, Any]]:
    """Fallback proportional word timings when a TTS engine doesn't return boundaries."""
    words = [w for w in text.split() if w.strip()]
    if not words:
        return []
    weights = [max(2, len(w)) + (1.8 if w.endswith((",", ".", "...", "!", "?")) else 0) for w in words]
    total_w = sum(weights)
    usable = max(0.2, duration_sec - 0.12)
    cur = 0.05
    timings = []
    for w, wt in zip(words, weights):
        d = usable * (wt / total_w)
        timings.append({"word": w, "start": round(cur, 3), "end": round(cur + d, 3)})
        cur += d
    return timings


async def _synth_edge_tts_async(text: str, output_mp3: Path, voice_id: VoiceId, speed: float) -> list[dict[str, Any]]:
    import edge_tts

    profile = VOICE_CATALOG.get(voice_id, VOICE_CATALOG["male_emotional"])
    pct = int(round((speed - 1.0) * 100))
    rate_str = f"{pct:+d}%"
    comm = edge_tts.Communicate(
        text=text,
        voice=profile["edge_voice"],
        rate=rate_str,
        pitch=profile["default_pitch"],
        boundary="WordBoundary",
    )
    word_timings: list[dict[str, Any]] = []
    with open(output_mp3, "wb") as f:
        async for chunk in comm.stream():
            if chunk["type"] == "audio":
                f.write(chunk["data"])
            elif chunk["type"] == "WordBoundary":
                start = chunk["offset"] / 1e7
                dur = chunk["duration"] / 1e7
                word_timings.append({
                    "word": chunk["text"],
                    "start": round(start, 3),
                    "end": round(start + max(0.08, dur), 3),
                })
    return word_timings


def _synth_edge_tts(text: str, output_mp3: Path, voice_id: VoiceId, speed: float) -> dict[str, Any]:
    timings = asyncio.run(_synth_edge_tts_async(text, output_mp3, voice_id, speed))
    dur = probe_audio_duration(output_mp3)
    if not timings:
        timings = _estimate_word_timings(text, dur)
    return {
        "audio_path": str(output_mp3),
        "duration_sec": dur,
        "word_timings": timings,
        "provider_used": "edge_tts",
        "voice_name": VOICE_CATALOG[voice_id]["edge_voice"],
    }


def _synth_indic_parler_hf_space(text: str, output_mp3: Path, voice_id: VoiceId, speed: float) -> dict[str, Any]:
    """Call public AI4Bharat Indic Parler-TTS Gradio Space (zero-a10g, free, watermark-free)."""
    base = (config.INDIC_PARLER_URL or "https://eurekaamit-indic-parler-tts.hf.space").rstrip("/")
    # Keep rich natural emotional male narration prompt for Indic Parler-TTS
    desc_map = {
        "male_emotional": (
            "Arjun speaks slowly in a deep, warm, intimate and emotional Tamil male voice with gentle "
            "natural pauses and heartfelt longing. Studio-quality close microphone recording with no background noise."
        ),
        "male_deep": (
            "Arjun speaks very slowly in a rich, deep, husky warm Tamil male voice full of late-night emotion "
            "and quiet sadness. Very expressive close microphone recording with no background noise."
        ),
        "female_romantic": (
            "Anjali speaks slowly in a soft, warm, intimate romantic Tamil female voice with gentle pauses. "
            "Studio-quality close microphone recording with no background noise."
        ),
        "female_gentle": (
            "Anjali speaks gently in a warm calm Tamil female voice with clear natural emotion. "
            "Studio-quality close microphone recording with no background noise."
        ),
    }
    description = desc_map.get(voice_id, desc_map["male_emotional"])
    min_expected_dur = max(1.6, len([w for w in text.split() if w.strip()]) * 0.42)
    last_res: dict[str, Any] | None = None
    for _attempt in range(3):
        sub = httpx.post(
            f"{base}/gradio_api/call/generate_finetuned",
            json={"data": [text, description]},
            timeout=30,
        )
        sub.raise_for_status()
        eid = sub.json()["event_id"]
        raw = ""
        ev = None
        with httpx.stream("GET", f"{base}/gradio_api/call/generate_finetuned/{eid}", timeout=120) as s:
            event = None
            for line in s.iter_lines():
                if line.startswith("event:"):
                    event = line.split(":", 1)[1].strip()
                elif line.startswith("data:"):
                    data_s = line.split(":", 1)[1].strip()
                    if event in ("complete", "error"):
                        ev, raw = event, data_s
                        break
        if ev != "complete" or not raw:
            raise RuntimeError(f"Indic Parler-TTS Space returned {ev}: {raw[:180]}")
        payload = json.loads(raw)
        audio_info = payload[0] if isinstance(payload, list) else payload
        raw_url = audio_info.get("url", "")
        if "/gradio_api/c/gradio_api/" in raw_url:
            raw_url = raw_url.replace("/gradio_api/c/gradio_api/", "/gradio_api/")
        if not raw_url.startswith("http"):
            raw_url = f"{base}/gradio_api/file={audio_info.get('path', '')}"
        ab = httpx.get(raw_url, timeout=45).content
        if len(ab) < 2000:
            raise RuntimeError(f"Indic Parler-TTS returned suspiciously tiny audio ({len(ab)} bytes)")
        raw_tmp = output_mp3.with_suffix(".parler_raw")
        raw_tmp.write_bytes(ab)
        atempo = max(0.78, min(1.22, speed))
        subprocess.run(
            [
                "ffmpeg", "-y", "-i", str(raw_tmp),
                "-af", f"atempo={atempo},loudnorm=I=-16:TP=-1.5:LRA=9",
                "-ar", str(config.AUDIO_SAMPLE_RATE), "-ac", "1",
                "-c:a", "libmp3lame", "-b:a", "192k",
                str(output_mp3),
            ],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        raw_tmp.unlink(missing_ok=True)
        dur = probe_audio_duration(output_mp3)
        last_res = {
            "audio_path": str(output_mp3),
            "duration_sec": dur,
            "word_timings": _estimate_word_timings(text, dur),
            "provider_used": "indic_parler_hf_space",
            "voice_name": "ai4bharat/indic-parler-tts (Arjun emotional Tamil male)" if "male" in voice_id else "ai4bharat/indic-parler-tts (Anjali Tamil female)",
        }
        if dur >= min_expected_dur:
            return last_res
    assert last_res is not None
    return last_res


def _synth_indic_parler(text: str, output_mp3: Path, voice_id: VoiceId, speed: float) -> dict[str, Any]:
    """Call configurable remote AI4Bharat Indic Parler-TTS HTTP endpoint or public HF Space."""
    if not config.INDIC_PARLER_URL or "hf.space" in config.INDIC_PARLER_URL:
        return _synth_indic_parler_hf_space(text, output_mp3, voice_id, speed)
    profile = VOICE_CATALOG[voice_id]
    wav_tmp = output_mp3.with_suffix(".wav")
    resp = httpx.post(
        f"{config.INDIC_PARLER_URL.rstrip('/')}/synthesize",
        json={"text": text, "description": profile["parler_prompt"], "speed": speed, "language": "ta"},
        timeout=120,
    )
    resp.raise_for_status()
    wav_tmp.write_bytes(resp.content)
    subprocess.run(
        ["ffmpeg", "-y", "-i", str(wav_tmp), "-ar", str(config.AUDIO_SAMPLE_RATE), "-ac", "1", str(output_mp3)],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    wav_tmp.unlink(missing_ok=True)
    dur = probe_audio_duration(output_mp3)
    return {
        "audio_path": str(output_mp3),
        "duration_sec": dur,
        "word_timings": _estimate_word_timings(text, dur),
        "provider_used": "indic_parler_remote",
        "voice_name": "ai4bharat/indic-parler-tts",
    }


def _synth_openai_compat(text: str, output_mp3: Path, voice_id: VoiceId, speed: float) -> dict[str, Any]:
    if not config.TTS_BASE_URL:
        raise RuntimeError("TTS_BASE_URL is not configured.")
    headers = {"Content-Type": "application/json"}
    if config.TTS_API_KEY:
        headers["Authorization"] = f"Bearer {config.TTS_API_KEY}"
    resp = httpx.post(
        f"{config.TTS_BASE_URL.rstrip('/')}/audio/speech",
        headers=headers,
        json={"model": config.TTS_MODEL, "voice": voice_id, "input": text, "speed": speed},
        timeout=90,
    )
    resp.raise_for_status()
    output_mp3.write_bytes(resp.content)
    dur = probe_audio_duration(output_mp3)
    return {
        "audio_path": str(output_mp3),
        "duration_sec": dur,
        "word_timings": _estimate_word_timings(text, dur),
        "provider_used": "openai_compatible_tts",
        "voice_name": config.TTS_MODEL,
    }


def _synth_gtts(text: str, output_mp3: Path, voice_id: VoiceId, speed: float) -> dict[str, Any]:
    from gtts import gTTS

    raw_mp3 = output_mp3.with_suffix(".raw.mp3")
    gTTS(text=text, lang="ta", slow=(speed < 0.85)).save(str(raw_mp3))
    atempo = max(0.75, min(1.3, speed))
    subprocess.run(
        ["ffmpeg", "-y", "-i", str(raw_mp3), "-filter:a", f"atempo={atempo}", str(output_mp3)],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    raw_mp3.unlink(missing_ok=True)
    dur = probe_audio_duration(output_mp3)
    return {
        "audio_path": str(output_mp3),
        "duration_sec": dur,
        "word_timings": _estimate_word_timings(text, dur),
        "provider_used": "gtts",
        "voice_name": "gTTS Tamil fallback",
    }


def synthesize_tamil_voice(
    text_ta: str,
    output_path: Path,
    voice_id: VoiceId = "male_emotional",
    speed: float = 0.92,
    provider: TTSProvider = "auto",
) -> dict[str, Any]:
    """Synthesize Tamil narration to MP3 with word-level timings."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    clean_text = text_ta.strip()
    if not clean_text:
        raise ValueError("Cannot synthesize empty Tamil text.")

    order: list[tuple[str, Any]] = []
    if provider == "indic_parler":
        order.append(("indic_parler", _synth_indic_parler))
    elif provider == "openai_compatible":
        order.append(("openai_compatible", _synth_openai_compat))
    elif provider == "edge_tts":
        order.append(("edge_tts", _synth_edge_tts))
    elif provider == "gtts":
        order.append(("gtts", _synth_gtts))
    else:
        if config.INDIC_PARLER_URL:
            order.append(("indic_parler", _synth_indic_parler))
        if config.TTS_BASE_URL:
            order.append(("openai_compatible", _synth_openai_compat))
        order.append(("edge_tts", _synth_edge_tts))
        order.append(("gtts", _synth_gtts))

    errors: list[str] = []
    for name, fn in order:
        try:
            return fn(clean_text, output_path, voice_id, speed)
        except Exception as exc:
            errors.append(f"{name}: {exc}")
            if provider != "auto":
                raise RuntimeError(f"TTS provider '{name}' failed: {exc}") from exc

    raise RuntimeError("All Tamil TTS providers failed: " + " | ".join(errors))
