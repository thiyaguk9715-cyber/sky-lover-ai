"""Environment-driven configuration for Sky Lover AI.

No API keys are hardcoded. All external AI providers are optional and configured
via environment variables (or .env loaded at runtime).
"""
from __future__ import annotations

import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

ASSETS_DIR = BASE_DIR / "assets"
FONTS_DIR = ASSETS_DIR / "fonts"
NOTO_TAMIL_REGULAR = FONTS_DIR / "NotoSansTamil-Regular.ttf"
NOTO_TAMIL_BOLD = FONTS_DIR / "NotoSansTamil-Bold.ttf"

STORAGE_DIR = Path(os.getenv("STORAGE_DIR", str(BASE_DIR / "storage")))
PROJECTS_DIR = STORAGE_DIR / "projects"
MUSIC_DIR = STORAGE_DIR / "music"
EXPORTS_DIR = STORAGE_DIR / "exports"
FRONTEND_DIST_DIR = BASE_DIR / "frontend" / "dist"

for _d in (PROJECTS_DIR, MUSIC_DIR, EXPORTS_DIR):
    _d.mkdir(parents=True, exist_ok=True)

# Export defaults (Instagram Reels 9:16 Full HD)
VIDEO_WIDTH = 1080
VIDEO_HEIGHT = 1920
VIDEO_FPS = 30
AUDIO_SAMPLE_RATE = 44100

# Optional LLM providers (zero hardcoded keys)
OLLAMA_URL = os.getenv("OLLAMA_URL", "").strip()
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "qwen2.5:7b").strip()
LLM_BASE_URL = os.getenv("LLM_BASE_URL", "").strip()
LLM_MODEL = os.getenv("LLM_MODEL", "").strip()
LLM_API_KEY = os.getenv("LLM_API_KEY", "").strip()

# Optional Visual providers
COMFYUI_URL = os.getenv("COMFYUI_URL", "").strip()
HF_TOKEN = os.getenv("HF_TOKEN", "").strip()
HF_IMAGE_MODEL = os.getenv("HF_IMAGE_MODEL", "black-forest-labs/FLUX.1-schnell").strip()
HF_TEXT_MODEL = os.getenv("HF_TEXT_MODEL", "Qwen/Qwen2.5-7B-Instruct").strip()
AI_HORDE_API_KEY = os.getenv("AI_HORDE_API_KEY", "0000000000").strip()
AI_HORDE_MODEL = os.getenv("AI_HORDE_MODEL", "stable_diffusion").strip()
# Pollinations free anonymous endpoint stamps a corner watermark even with nologo=true.
# Disabled by default to honor watermark-free export requirements unless explicitly opted in.
POLLINATIONS_ALLOW_WATERMARK = os.getenv("POLLINATIONS_ALLOW_WATERMARK", "0").strip() == "1"

# Optional TTS providers
INDIC_PARLER_URL = os.getenv("INDIC_PARLER_URL", "").strip()
TTS_BASE_URL = os.getenv("TTS_BASE_URL", "").strip()
TTS_API_KEY = os.getenv("TTS_API_KEY", "").strip()
TTS_MODEL = os.getenv("TTS_MODEL", "tts-1").strip()


def provider_status() -> dict:
    """Report which free and optional remote AI providers are configured."""
    return {
        "poetry": {
            "ollama": bool(OLLAMA_URL),
            "openai_compatible": bool(LLM_BASE_URL and LLM_MODEL),
            "hf_inference": bool(HF_TOKEN),
            "builtin_tamil_composer": True,
        },
        "visuals": {
            "comfyui": bool(COMFYUI_URL),
            "hf_inference": bool(HF_TOKEN),
            "ai_horde": True,  # Free open-source community GPU cluster, watermark-free
            "procedural_cinema": True,  # 100% offline layered night-sky renderer
            "pollinations_opt_in": POLLINATIONS_ALLOW_WATERMARK,
            "pollinations_note": "Free anonymous tier adds a corner watermark; disabled by default.",
        },
        "tts": {
            "edge_tts": True,  # Free online neural Tamil voices (Valluvar / Pallavi)
            "indic_parler_remote": bool(INDIC_PARLER_URL),
            "openai_compatible_tts": bool(TTS_BASE_URL),
            "gtts_fallback": True,
        },
        "music": {
            "procedural_composer": True,  # Free original stereo piano/flute/violin/ambient/rain
            "local_music_library": True,
        },
        "fonts": {
            "noto_sans_tamil_regular": NOTO_TAMIL_REGULAR.exists(),
            "noto_sans_tamil_bold": NOTO_TAMIL_BOLD.exists(),
        },
        "notes": [
            "No Gemini video generation is used.",
            "No application watermarks are added.",
            "No API keys are hardcoded; configure optional remote GPUs via environment variables.",
        ],
    }
