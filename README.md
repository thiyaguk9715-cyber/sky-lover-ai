# Sky Lover AI — Tamil Poetry Reel Generator (Mobile-First PWA)

AI-powered Tamil emotional poetry Instagram Reel generator designed for Android smartphones (such as **Nothing Phone 3a**) and cloud backends. No computer, original footage, photos, recorded voice, Gemini video generation, or application watermarks required.

## What's Included

- **Mobile-first Installable PWA** (`frontend/`): React + Vite + Tailwind CSS dark night-sky & moon interface with `manifest.json`, Service Worker (`sw.js`), touch-friendly bottom navigation, voice preview player, editable Tamil scenes, individual scene regeneration, Instagram captions & hashtags copy, and direct MP4 download.
- **FastAPI Backend** (`backend/`):
  - `poetry_engine.py`: 9 categories (`Love`, `Love failure`, `Missing someone`, `Loneliness`, `Life motivation`, `Mother love`, `Silent love`, `Memories`, `Night thoughts`). Supports optional `OLLAMA_URL`, OpenAI-compatible `LLM_BASE_URL`/`LLM_MODEL`, HuggingFace Router `HF_TOKEN`, plus a natural conversational Tamil Nadu poetry composer fallback.
  - `visual_engine.py`: 10 poetic visual themes. Supports `COMFYUI_URL` (remote ComfyUI SDXL/Flux/AnimateDiff), `HF_TOKEN` (HuggingFace Inference), `AI Horde` (free open-source community GPU cluster, watermark-free at `384x576` scaled cleanly), and the **built-in Procedural Cinema Night-Sky renderer** (watermark-free `1080×1920` volumetric clouds, glowing cratered moon, twinkling starfield, Milky Way dust, moonlit ocean glints, misty Western Ghats, empty wet roads, rain-on-window bokeh, Tamil Nadu palms & silhouettes).
    - *Honest disclosure:* Pollinations' free anonymous tier stamps a corner watermark even with `nologo=true`, so it is **disabled by default** unless `POLLINATIONS_ALLOW_WATERMARK=1` is explicitly set.
  - `tts_engine.py`: Free neural Tamil voices via `edge-tts` (`ta-IN-ValluvarNeural` male / `ta-IN-PallaviNeural` female) with **exact `WordBoundary` timestamps**, adjustable speed/pitch, emotional pauses, plus configurable remote **AI4Bharat Indic Parler-TTS** (`INDIC_PARLER_URL`), OpenAI-compatible TTS (`TTS_BASE_URL`), and `gTTS` fallback.
  - `music_engine.py`: Original procedural stereo instrumental music composer (`Emotional piano`, `Romantic flute`, `Sad violin`, `Ambient cinematic`, `Rain and ocean ambience`) plus custom licensed audio uploads (`storage/music/`).
  - `subtitle_engine.py`: **Noto Sans Tamil** (`assets/fonts/NotoSansTamil-Bold.ttf`) shaped accurately via Pillow + HarfBuzz (`raqm`) with word-by-word moonlight-gold highlighting inside Instagram Reels' 9:16 safe zone.
  - `video_engine.py`: FFmpeg pipeline adding moving parallax clouds, floating particles, animated rain, smooth Ken Burns drift, `xfade` cross-dissolves, cinema color grading, film grain, automatic **sidechain audio ducking**, `loudnorm` normalization, and **H.264 `1080×1920` 30 fps MP4** export with provenance metadata (`provenance.json` + MP4 tags).

## Environment Variables (Zero Hardcoded Keys)

All external APIs are optional:

- `OLLAMA_URL`, `OLLAMA_MODEL` — optional local/remote open-source LLM
- `LLM_BASE_URL`, `LLM_MODEL`, `LLM_API_KEY` — optional OpenAI-compatible LLM
- `HF_TOKEN`, `HF_TEXT_MODEL`, `HF_IMAGE_MODEL` — optional HuggingFace Inference API
- `COMFYUI_URL` — optional remote ComfyUI server (recommended for photorealistic SDXL/Flux scenes or AnimateDiff clips)
- `INDIC_PARLER_URL` — optional remote AI4Bharat Indic Parler-TTS server (`/synthesize`)
- `TTS_BASE_URL`, `TTS_API_KEY`, `TTS_MODEL` — optional OpenAI-compatible TTS server
- `AI_HORDE_API_KEY` — defaults to anonymous `"0000000000"` (free community GPUs, watermark-free)

## Mobile Access (Nothing Phone 3a)

Because this backend runs in a remote cloud container, deploy the included `Dockerfile` to a public HTTPS host (such as **Google Cloud Run** or Render/Fly.io) to open Sky Lover AI straight from Chrome on your Nothing Phone 3a and tap **Install App** (PWA).

## Provenance & Watermarks

- **No Gemini video generation** is used.
- **No application watermark** is added.
- Each exported video writes `provenance.json` and MP4 metadata identifying the exact poetry, voice, music, and visual generators used.

## License

Released under the [MIT License](./LICENSE).
