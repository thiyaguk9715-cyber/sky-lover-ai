"""Tamil Poetry Generator for Sky Lover AI.

Supports optional open-source/remote LLMs (Ollama, OpenAI-compatible APIs,
HuggingFace Inference) plus a natural conversational Tamil Nadu poetry composer
fallback so generation always works with zero API keys.
"""
from __future__ import annotations

import json
import random
import re
from typing import Any

import httpx

from . import config
from .schemas import Category, GeneratePoetryResponse, PoetryProvider, SceneItem, VisualTheme

# Natural conversational Tamil poetry banks — warm, spoken Tamil Nadu tone,
# short rhythmic lines ideal for emotional Instagram poetry Reels.
POETRY_BANK: dict[str, dict[str, Any]] = {
    "Missing someone": {
        "title_ta": "நிலா வெளிச்சத்தில் உன் நினைவு",
        "caption_ta": "நிலா பார்க்கும் போதெல்லாம் உன் நினைவு மட்டும் ஏன் இவ்வளவு பக்கத்துல வருது? 🌙💙 நீங்களும் இந்த இரவில் யாரையாவது மிஸ் பண்றீங்களா?",
        "hashtags": [
            "#TamilPoetry", "#TamilKavithai", "#MoonlightThoughts", "#MissingYou",
            "#NightThoughts", "#TamilReels", "#SkyLoverAI", "#TamilStatus",
            "#LoveQuotesTamil", "#FeelingsTamil", "#Iravaana", "#Nila",
        ],
        "variants": [
            [
                ("இந்த நிலா வெளிச்சத்துல, வானம் எவ்வளவு அமைதியா இருக்கு.", "Moonlight and stars", "zoom_in", 0.45),
                ("ஆனா உன் நினைவு மட்டும், மனசுக்குள்ள தூங்கவே மாட்டேங்குது.", "Beautiful moving clouds", "pan_right", 0.50),
                ("கூட்டமா இருக்கிற நட்சத்திரத்துல கூட, உன் சிரிப்பத் தான் தேடுறேன்.", "Silhouette of a lonely person", "zoom_in", 0.50),
                ("நீ பக்கத்துல இல்லனா என்ன... இந்த இரவும் உன் பேரத் தான் சொல்லுது.", "Lonely beach", "zoom_out", 0.65),
                ("மறக்கணும்னு நினைக்கும் போது தான், இன்னும் ஆழமா நெஞ்சுல வர்ற.", "Rain on windows", "pan_left", 0.55),
                ("இன்னொரு ஜென்மம் இருந்தா, அங்கும் உனக்காக தான் காத்திருப்பேன்.", "Moonlight and stars", "zoom_in", 0.65),
            ],
            [
                ("தூக்கம் வராத இந்த ராத்திரில, என் கண்ணு தானா நிலாவத் தேடுது.", "Moonlight and stars", "zoom_in", 0.45),
                ("நம்ம பேசின பழைய குரல், இன்னும் காதுல கேட்டுக்கிட்டே இருக்கு.", "Beautiful moving clouds", "pan_left", 0.50),
                ("சின்னதா ஒரு மெசேஜ் போதும், இந்த மொத்த இரவும் அழகாயிடும்.", "Empty roads", "zoom_in", 0.50),
                ("ஆனா எவ்வளவு தூரம் போனாலும், என் மனசு உன் கிட்ட தான் நிக்குது.", "Ocean waves", "zoom_out", 0.65),
                ("நினைவுகள் எப்போவும் வலிக்காது... ஆனா பிரிவு ரொம்ப கனமா இருக்கு.", "Misty mountains", "pan_right", 0.55),
                ("நீ நல்லா இருக்கணும்னு, ஒவ்வொரு நட்சத்திரத்து கிட்டயும் வேண்டிக்கிறேன்.", "Moonlight and stars", "zoom_out", 0.65),
            ],
        ],
    },
    "Love": {
        "title_ta": "உன் சிரிப்பில் என் வானம்",
        "caption_ta": "உலகமே அமைதியான பிறகு உன்னை நினைக்கிறது தான் எனக்கு பிடிச்ச நிமிஷம். ✨🤍",
        "hashtags": [
            "#TamilLove", "#KadhalKavithai", "#TamilPoetry", "#RomanticTamil",
            "#TamilReels", "#SkyLoverAI", "#LoveStatus", "#TamilQuotes",
        ],
        "variants": [
            [
                ("உன் ஒரு சின்ன சிரிப்பு போதும், என் மொத்த நாளும் மாறிடும்.", "Emotional sunset", "zoom_in", 0.45),
                ("எத்தனை பேரை பார்த்தாலும், என் மனசு உன் கிட்ட தான் ஓடி வருது.", "Beautiful moving clouds", "pan_right", 0.45),
                ("காதல்னா பெரிய வார்த்தை இல்ல... உன் கைய புடிச்சு நடக்கிற அமைதி.", "Empty roads", "zoom_in", 0.50),
                ("வானமும் நிலாவும் போல, நம்ம கதை எப்போவும் அழகாவே இருக்கும்.", "Moonlight and stars", "zoom_out", 0.65),
                ("நீ பேசும் சின்ன சின்ன விஷயமும், எனக்கு கவிதையா கேக்குது.", "Beautiful Tamil Nadu landscapes", "pan_left", 0.50),
                ("என் ஒவ்வொரு நாளுக்கும் அர்த்தம் நீ மட்டும் தான்.", "Emotional sunset", "zoom_out", 0.65),
            ],
        ],
    },
    "Love failure": {
        "title_ta": "பிரிந்த பிறகும் குறையாத காதல்",
        "caption_ta": "சில பிரிவுகள் கோவத்துல வர்றதில்ல... அமைதியா மனசு உடையிறதால தான் வருது. 💔🌧️",
        "hashtags": [
            "#LoveFailureTamil", "#BrokenHeartTamil", "#TamilPoetry", "#SadReelsTamil",
            "#TamilKavithai", "#SkyLoverAI", "#FeelingsTamil", "#PainQuotes",
        ],
        "variants": [
            [
                ("நான் உன்னை எவ்வளவு நேசிச்சேன்னு, உனக்கு ஒருநாளும் புரியல.", "Rain on windows", "zoom_in", 0.45),
                ("ஆனா என் அமைதியான கண்ணீருக்கு, இந்த இரவு மட்டும் சாட்சி.", "Moonlight and stars", "pan_left", 0.50),
                ("நீ போன பிறகு தான் தெரிஞ்சது, மறக்கிறது எவ்வளவு கஷ்டம்னு.", "Silhouette of a lonely person", "zoom_in", 0.55),
                ("உன்னை வெறுக்க கூட முடியல... ஏன்னா என் மனசு இன்னும் உன்னத் தான் தேடுது.", "Empty roads", "zoom_out", 0.65),
                ("சிரிச்ச முகத்துக்கு பின்னாடி, எத்தனை வலி இருக்குன்னு யாருக்கும் தெரியாது.", "Ocean waves", "pan_right", 0.55),
                ("நீ சந்தோஷமா இரு... அதுவே எனக்கு போதும்.", "Emotional sunset", "zoom_out", 0.65),
            ],
        ],
    },
    "Loneliness": {
        "title_ta": "தனிமையில் ஒரு நிம்மதி",
        "caption_ta": "கூட்டத்துல தனியா இருக்குறத விட, இந்த நிலாவோட தனியா இருக்குறது எவ்வளவோ நிம்மதி. 🌙",
        "hashtags": [
            "#LonelinessTamil", "#AloneQuotes", "#TamilPoetry", "#NightVibesTamil",
            "#SkyLoverAI", "#TamilReels", "#Thanimai", "#DeepThoughtsTamil",
        ],
        "variants": [
            [
                ("சுத்தி எவ்வளவு பேர் இருந்தாலும், சில நேரத்துல மனசு ரொம்ப தனியா உணருது.", "Silhouette of a lonely person", "zoom_in", 0.45),
                ("யாருகிட்டையும் சொல்ல முடியாத பாரத்த, இந்த இரவுகிட்ட மட்டும் சொல்றேன்.", "Moonlight and stars", "pan_right", 0.50),
                ("அமைதி ஒரு தண்டனை இல்ல... அது நம்மள நாமே புரிஞ்சிக்கிற நேரம்.", "Misty mountains", "zoom_in", 0.50),
                ("மழை துளி போல தனியா விழுந்தாலும், கடைசில பூமியத் தான் அழகாக்கும்.", "Rain on windows", "zoom_out", 0.65),
                ("நாளைக்கு எல்லாம் மாறும்... இந்த இருட்டுக்குப் பிறகு கண்டிப்பா விடியும்.", "Emotional sunset", "pan_left", 0.55),
                ("உன் கூட யாரும் இல்லனாலும், உன் கனவு எப்போதும் உன் கூட இருக்கு.", "Empty roads", "zoom_out", 0.65),
            ],
        ],
    },
    "Life motivation": {
        "title_ta": "இருட்டுக்குப் பிறகு விடியல்",
        "caption_ta": "நேரம் கொஞ்சம் தாமதமாகலாம்... ஆனா உன் உழைப்பு ஒருநாளும் தோற்காது. 🌄🔥",
        "hashtags": [
            "#TamilMotivation", "#LifeQuotesTamil", "#SelfLoveTamil", "#PositiveTamil",
            "#SkyLoverAI", "#TamilReels", "#SuccessTamil", "#Hope",
        ],
        "variants": [
            [
                ("இன்னைக்கு பாதை இருட்டா இருக்கலாம், ஆனா காலடி வைக்க பயப்படாதே.", "Empty roads", "zoom_in", 0.40),
                ("எல்லா மலையும் தூரத்துல இருந்து பெருசா தான் தெரியும்.", "Misty mountains", "pan_right", 0.45),
                ("கஷ்டப்படுற ஒவ்வொரு நிமிஷமும், உன்னை இன்னும் வலிமையா ஆக்குது.", "Emotional sunset", "zoom_in", 0.45),
                ("மத்தவங்க நம்பலனா பரவால்ல... நீ உன்னை முதல்ல நம்பு.", "Beautiful Tamil Nadu landscapes", "zoom_out", 0.60),
                ("தோல்வி முடிவு இல்ல, அது வெற்றிக்கான அடுத்த பாடம்.", "Ocean waves", "pan_left", 0.50),
                ("உன் விடியல் வெகு தூரத்துல இல்ல... தொடரு, ஜெயிப்ப!", "Emotional sunset", "zoom_out", 0.65),
            ],
        ],
    },
    "Mother love": {
        "title_ta": "அம்மா — என் முதல் கடவுள்",
        "caption_ta": "உலகத்துல எவ்ளோ அன்பு இருந்தாலும், அம்மாவோட ஒரு அரவணைப்புக்கு ஈடே இல்ல. ❤️🙏",
        "hashtags": [
            "#AmmaLove", "#MotherLoveTamil", "#TamilKavithai", "#AmmaQuotes",
            "#SkyLoverAI", "#TamilReels", "#FamilyLove", "#Amma",
        ],
        "variants": [
            [
                ("நான் பேசாமலே என் மனச படிச்ச, ஒரே உயிர் என் அம்மா தான்.", "Emotional sunset", "zoom_in", 0.45),
                ("உலகமே என் மேல கோவப்பட்டாலும், அம்மா மட்டும் அரவணைப்பாங்க.", "Beautiful Tamil Nadu landscapes", "pan_left", 0.50),
                ("அவங்க சிரிப்புல இருக்குற அமைதி, எந்த கோவில்லையும் கிடைக்காது.", "Misty mountains", "zoom_in", 0.50),
                ("எத்தனை தூரம் வளர்ந்தாலும், அம்மா கிட்ட நான் எப்பவும் குழந்தை தான்.", "Moonlight and stars", "zoom_out", 0.65),
                ("அவங்க தியாகத்த வார்த்தையில சொல்லவே முடியாது.", "Beautiful moving clouds", "pan_right", 0.50),
                ("என் ஒவ்வொரு மூச்சுலயும் இருக்குற முதல் பெயர்... அம்மா.", "Emotional sunset", "zoom_out", 0.65),
            ],
        ],
    },
    "Silent love": {
        "title_ta": "சொல்லாத காதல்",
        "caption_ta": "சொல்ல முடியாம மனசுக்குள்ளயே பூத்த காதல், இன்னும் ரொம்ப அழகா இருக்கு. 🌙🤍",
        "hashtags": [
            "#SilentLoveTamil", "#OneSideLoveTamil", "#TamilPoetry", "#UnspokenWords",
            "#SkyLoverAI", "#TamilReels", "#Kadhal", "#Moonlight",
        ],
        "variants": [
            [
                ("உன் கிட்ட சொல்லாமலேயே, உன்னை நான் ரொம்ப நேசிச்சிருக்கேன்.", "Moonlight and stars", "zoom_in", 0.45),
                ("நீ கடந்து போற ஒவ்வொரு நிமிஷமும், என் மனசு ஆயிரம் வார்த்தை பேசுது.", "Silhouette of a lonely person", "pan_right", 0.50),
                ("எதிர்ல வந்து சொல்ல தைரியம் இல்ல... ஆனா தூரத்துல இருந்து பாக்க ஆசை.", "Rain on windows", "zoom_in", 0.50),
                ("சொல்லாத காதலுக்கு பிரிவு இல்ல, அது எப்போவும் அழகாவே இருக்கும்.", "Beautiful moving clouds", "zoom_out", 0.65),
                ("உன் சின்ன சிரிப்புக்கு பின்னாடி, என் மௌனமான பிரார்த்தனை இருக்கு.", "Lonely beach", "pan_left", 0.55),
                ("நீ புரிஞ்சிக்காட்டியும் பரவால்ல... இந்த நிலாக்கு என் காதல் தெரியும்.", "Moonlight and stars", "zoom_out", 0.65),
            ],
        ],
    },
    "Memories": {
        "title_ta": "பழைய நினைவுகளின் வாசம்",
        "caption_ta": "காலம் முன்னாடி போயிடலாம்... ஆனா அந்த அழகான நினைவுகள் மட்டும் எப்போவும் அப்படியே இருக்கு. ✨",
        "hashtags": [
            "#TamilMemories", "#NostalgiaTamil", "#TamilPoetry", "#OldMemories",
            "#SkyLoverAI", "#TamilReels", "#Ninaivugal", "#Feelings",
        ],
        "variants": [
            [
                ("அந்த பழைய போட்டோவ பார்க்கும் போது, மனம் தானா பின்னாடி ஓடுது.", "Emotional sunset", "zoom_in", 0.45),
                ("சின்ன சின்ன சண்டையும், அப்புறம் அந்த சிரிப்பும் இன்னும் நெஞ்சுல இருக்கு.", "Beautiful Tamil Nadu landscapes", "pan_right", 0.50),
                ("காலம் எல்லாத்தையும் மாத்தும்னு சொல்றாங்க... ஆனா நினைவுகளை மட்டும் இல்ல.", "Misty mountains", "zoom_in", 0.50),
                ("மழை பெய்யும் போதெல்லாம், அந்த பழைய மாலை நேரம் ஞாபகம் வருது.", "Rain on windows", "zoom_out", 0.65),
                ("இனிமே அந்த நாட்கள் திரும்ப வராதுன்னு தெரியும்... இருந்தாலும் நேசிக்கிறேன்.", "Empty roads", "pan_left", 0.55),
                ("சில மனிதர்களும் சில நினைவுகளும், எப்போதும் அழியாது.", "Moonlight and stars", "zoom_out", 0.65),
            ],
        ],
    },
    "Night thoughts": {
        "title_ta": "இரவு வானத்தின் இரகசியங்கள்",
        "caption_ta": "பகல்ல மறைச்ச எல்லா உணர்வுகளும், இரவு பன்னிரண்டு மணிக்கு மேல தான் வெளியே வருது. 🌌",
        "hashtags": [
            "#NightThoughtsTamil", "#MidnightQuotes", "#TamilPoetry", "#SkyLover",
            "#SkyLoverAI", "#TamilReels", "#Iravaana", "#MoonlightVibes",
        ],
        "variants": [
            [
                ("பகல் முழுக்க சிரிச்ச மனசு, இரவானதும் கொஞ்சம் அமைதியாயிடுது.", "Moonlight and stars", "zoom_in", 0.45),
                ("யாரையும் குறை சொல்ல இல்ல... ஆனா சில நேரத்துல வார்த்தைகளே கிடைக்கல.", "Beautiful moving clouds", "pan_left", 0.50),
                ("இந்த வானத்துல இருக்கிற நிலா, எத்தனை பேரோட கதைய கேட்டிருக்கும்.", "Silhouette of a lonely person", "zoom_in", 0.50),
                ("உள்ளுக்குள்ள இருக்கிற எல்லா கேள்விக்கும், அமைதி தான் சரியான பதில்.", "Lonely beach", "zoom_out", 0.65),
                ("கண் மூடுனா பழைய கனவுகள், கண் திறந்தா புதிய நம்பிக்கை.", "Ocean waves", "pan_right", 0.55),
                ("இன்றைய இரவு கடந்து போயிடும்... நாளை உன் நாளா இருக்கும்.", "Emotional sunset", "zoom_out", 0.65),
            ],
        ],
    },
}

VISUAL_PROMPT_MAP: dict[str, str] = {
    "Beautiful moving clouds": "cinematic dramatic night sky filled with luminous silver-edged moving clouds drifting across deep indigo darkness, stars peeking through, dreamy atmospheric film photography, ultra clean, no text",
    "Emotional sunset": "cinematic golden amber and deep crimson twilight sunset sky over a calm silhouette horizon, soft emotional clouds, warm nostalgic film grain, ultra clean vertical composition, no text",
    "Moonlight and stars": "cinematic deep midnight blue night sky with a single glowing luminous full moon behind wispy drifting clouds, sparkling stars, soft silver moonlight glow, dreamy poetic atmosphere, vertical 9:16, no text",
    "Rain on windows": "cinematic close-up of raindrops running down a dark glass window at night with blurred warm bokeh street lights and deep blue night reflections outside, emotional melancholic atmosphere, vertical 9:16, no text",
    "Lonely beach": "cinematic quiet moonlit beach at night, silver moonlight shimmering over gentle ocean waves, deep navy starry sky, drifting clouds, peaceful lonely mood, vertical 9:16, no text",
    "Misty mountains": "cinematic misty blue mountains of Western Ghats under moonlight and low drifting clouds, serene atmospheric layers, poetic solitude, vertical 9:16, no text",
    "Empty roads": "cinematic empty quiet road stretching into the twilight night horizon under starry sky and soft moonlight, moody distant warm streetlamp glow, poetic journey, vertical 9:16, no text",
    "Ocean waves": "cinematic dark moody ocean waves illuminated by soft silver moonlight beneath a vast cloudy night sky, poetic serene atmosphere, vertical 9:16, no text",
    "Silhouette of a lonely person": "cinematic dark silhouette of a lone person standing calmly looking up at a vast moonlit starry night sky with glowing drifting clouds, emotional solitude, vertical 9:16, no text",
    "Beautiful Tamil Nadu landscapes": "cinematic scenic Tamil Nadu lush misty hills and coconut palm silhouettes under golden twilight sky fading into indigo moonlit clouds, authentic serene South India mood, vertical 9:16, no text",
}


def target_scene_count(duration_sec: int) -> int:
    if duration_sec <= 16:
        return 3
    if duration_sec <= 24:
        return 4
    if duration_sec <= 36:
        return 5
    if duration_sec <= 50:
        return 7
    return 8


def build_visual_prompt(theme: str, topic: str, line_ta: str) -> str:
    base = VISUAL_PROMPT_MAP.get(theme, VISUAL_PROMPT_MAP["Moonlight and stars"])
    return f"{base}, mood inspired by '{topic}', poetic composition, no text, no watermark, no logos"


def _build_llm_prompt(topic: str, category: Category, duration_sec: int, visual_theme: VisualTheme) -> str:
    count = target_scene_count(duration_sec)
    themes_list = ", ".join(VISUAL_PROMPT_MAP.keys())
    return (
        f"You are an acclaimed Tamil cinema lyricist and emotional Instagram Reel writer.\n"
        f"Write an original, deeply emotional, natural conversational Tamil poem (spoken Tamil Nadu style, "
        f"avoid robotic textbook Tamil) for a {duration_sec}-second vertical Instagram Reel.\n"
        f"Topic: {topic}\nCategory: {category}\nPreferred visual theme: {visual_theme}\n"
        f"Number of scenes: exactly {count} short spoken lines (each 6-12 words so narration + pauses fit {duration_sec}s).\n"
        f"Include an emotional opening hook and a memorable heartfelt ending.\n"
        f"Allowed visual themes: {themes_list}.\n"
        f"Respond with STRICT JSON ONLY matching:\n"
        f'{{"title_ta":"...","hook_ta":"...","caption_ta":"...","hashtags":["#TamilPoetry",...],'
        f'"scenes":[{{"text_ta":"...","visual_theme":"...","visual_prompt":"vivid English cinematic image prompt, no text","mood":"...","camera_motion":"zoom_in|zoom_out|pan_left|pan_right|tilt_up"}}]}}'
    )


def _extract_json(text: str) -> dict[str, Any]:
    text = text.strip()
    match = re.search(r"\{.*\}", text, flags=re.DOTALL)
    if not match:
        raise ValueError("LLM response did not contain JSON object")
    return json.loads(match.group(0))


def _parse_llm_payload(
    payload: dict[str, Any],
    default_theme: VisualTheme,
    topic: str,
    provider_used: str,
    model_used: str,
) -> GeneratePoetryResponse:
    valid_themes = set(VISUAL_PROMPT_MAP.keys())
    valid_cams = {"zoom_in", "zoom_out", "pan_left", "pan_right", "tilt_up"}
    raw_scenes = payload.get("scenes") or []
    scenes: list[SceneItem] = []
    for i, s in enumerate(raw_scenes):
        theme = s.get("visual_theme", default_theme)
        if theme not in valid_themes:
            theme = default_theme
        cam = s.get("camera_motion", "zoom_in")
        if cam not in valid_cams:
            cam = "zoom_in"
        txt = str(s.get("text_ta", "")).strip()
        if not txt:
            continue
        rain = 0.65 if theme == "Rain on windows" else 0.0
        prompt = str(s.get("visual_prompt") or build_visual_prompt(theme, topic, txt)).strip()
        scenes.append(
            SceneItem(
                index=len(scenes),
                text_ta=txt,
                visual_theme=theme,  # type: ignore[arg-type]
                visual_prompt=prompt,
                mood=str(s.get("mood", "emotional cinematic")),
                pause_after_sec=0.55 if i == len(raw_scenes) - 1 else 0.45,
                camera_motion=cam,  # type: ignore[arg-type]
                rain_intensity=rain,
            )
        )
    if not scenes:
        raise ValueError("LLM returned empty scenes")
    hashtags = [str(h) if str(h).startswith("#") else f"#{h}" for h in (payload.get("hashtags") or [])]
    return GeneratePoetryResponse(
        title_ta=str(payload.get("title_ta") or topic),
        hook_ta=str(payload.get("hook_ta") or scenes[0].text_ta),
        scenes=scenes,
        caption_ta=str(payload.get("caption_ta") or f"{scenes[0].text_ta} 🌙"),
        hashtags=hashtags or ["#TamilPoetry", "#TamilKavithai", "#SkyLoverAI"],
        provider_used=provider_used,
        model_used=model_used,
    )


def _generate_via_ollama(topic: str, category: Category, duration_sec: int, visual_theme: VisualTheme) -> GeneratePoetryResponse:
    prompt = _build_llm_prompt(topic, category, duration_sec, visual_theme)
    resp = httpx.post(
        f"{config.OLLAMA_URL.rstrip('/')}/api/generate",
        json={"model": config.OLLAMA_MODEL, "prompt": prompt, "stream": False, "format": "json"},
        timeout=90,
    )
    resp.raise_for_status()
    data = resp.json()
    return _parse_llm_payload(_extract_json(data.get("response", "")), visual_theme, topic, "ollama", config.OLLAMA_MODEL)


def _generate_via_openai_compat(topic: str, category: Category, duration_sec: int, visual_theme: VisualTheme) -> GeneratePoetryResponse:
    headers = {"Content-Type": "application/json"}
    if config.LLM_API_KEY:
        headers["Authorization"] = f"Bearer {config.LLM_API_KEY}"
    resp = httpx.post(
        f"{config.LLM_BASE_URL.rstrip('/')}/chat/completions",
        headers=headers,
        json={
            "model": config.LLM_MODEL,
            "messages": [{"role": "user", "content": _build_llm_prompt(topic, category, duration_sec, visual_theme)}],
            "temperature": 0.85,
        },
        timeout=90,
    )
    resp.raise_for_status()
    content = resp.json()["choices"][0]["message"]["content"]
    return _parse_llm_payload(_extract_json(content), visual_theme, topic, "openai_compatible", config.LLM_MODEL)


def _generate_via_hf(topic: str, category: Category, duration_sec: int, visual_theme: VisualTheme) -> GeneratePoetryResponse:
    headers = {"Authorization": f"Bearer {config.HF_TOKEN}"}
    resp = httpx.post(
        "https://router.huggingface.co/v1/chat/completions",
        headers=headers,
        json={
            "model": config.HF_TEXT_MODEL,
            "messages": [{"role": "user", "content": _build_llm_prompt(topic, category, duration_sec, visual_theme)}],
            "temperature": 0.85,
            "max_tokens": 900,
        },
        timeout=90,
    )
    resp.raise_for_status()
    content = resp.json()["choices"][0]["message"]["content"]
    return _parse_llm_payload(_extract_json(content), visual_theme, topic, "hf_inference", config.HF_TEXT_MODEL)


def _generate_builtin(topic: str, category: Category, duration_sec: int, visual_theme: VisualTheme) -> GeneratePoetryResponse:
    bank = POETRY_BANK.get(category, POETRY_BANK["Missing someone"])
    # Stable deterministic selection when topic mentions moonlight/missing, else varied
    topic_lower = topic.lower()
    if "moon" in topic_lower or "நிலா" in topic or "missing" in topic_lower:
        lines = POETRY_BANK["Missing someone"]["variants"][0]
    else:
        rng = random.Random(topic + category)
        lines = rng.choice(bank["variants"])

    count = target_scene_count(duration_sec)
    if count <= len(lines):
        # Always keep opening hook (index 0) and memorable ending (last index)
        if count == 3:
            chosen = [lines[0], lines[2], lines[-1]]
        elif count == 4:
            chosen = [lines[0], lines[1], lines[3], lines[-1]]
        elif count == 5:
            chosen = [lines[0], lines[1], lines[2], lines[4], lines[-1]]
        else:
            chosen = list(lines[:count])
    else:
        chosen = list(lines)
        extras = [
            ("இன்னும் ஒரு நிமிஷம் இந்த வானத்தையே பாத்துட்டே இருக்கணும் போல இருக்கு.", visual_theme, "zoom_in", 0.50),
            ("நம்ம நெனப்பு மட்டும் எப்போவும் மாறாது, காலமும் கூட.", "Beautiful moving clouds", "pan_left", 0.55),
            ("இரவு முடிஞ்சாலும், இந்த நினைவுகள் எப்போவும் உயிரோட இருக்கும்.", "Moonlight and stars", "zoom_out", 0.65),
        ]
        while len(chosen) < count:
            chosen.insert(-1, extras[(len(chosen) - len(lines)) % len(extras)])

    # Prioritize user's chosen visual theme on the opening & closing hero scenes
    scenes: list[SceneItem] = []
    for i, (text_ta, suggested_theme, cam, pause) in enumerate(chosen):
        theme = visual_theme if i in (0, len(chosen) - 1) else suggested_theme
        rain = 0.6 if theme == "Rain on windows" else 0.0
        scenes.append(
            SceneItem(
                index=i,
                text_ta=text_ta,
                visual_theme=theme,  # type: ignore[arg-type]
                visual_prompt=build_visual_prompt(theme, topic, text_ta),
                mood=f"{category.lower()}, cinematic, heartfelt",
                pause_after_sec=0.65 if i == len(chosen) - 1 else pause,
                camera_motion=cam,  # type: ignore[arg-type]
                rain_intensity=rain,
            )
        )

    return GeneratePoetryResponse(
        title_ta=bank["title_ta"],
        hook_ta=scenes[0].text_ta,
        scenes=scenes,
        caption_ta=f"{bank['caption_ta']}\n\nதலைப்பு: {topic}",
        hashtags=list(bank["hashtags"]),
        provider_used="builtin_tamil_composer",
        model_used="SkyLover Tamil Conversational Composer v1",
    )


def generate_poetry(
    topic: str,
    category: Category = "Missing someone",
    duration_sec: int = 20,
    visual_theme: VisualTheme = "Moonlight and stars",
    provider: PoetryProvider = "auto",
) -> GeneratePoetryResponse:
    """Generate original conversational Tamil poetry with scene breakdowns."""
    attempts: list[tuple[str, Any]] = []
    if provider == "ollama" or (provider == "auto" and config.OLLAMA_URL):
        attempts.append(("ollama", _generate_via_ollama))
    if provider == "openai_compatible" or (provider == "auto" and config.LLM_BASE_URL and config.LLM_MODEL):
        attempts.append(("openai_compatible", _generate_via_openai_compat))
    if provider == "hf_inference" or (provider == "auto" and config.HF_TOKEN):
        attempts.append(("hf_inference", _generate_via_hf))

    if provider != "builtin_tamil_composer":
        for name, fn in attempts:
            try:
                return fn(topic, category, duration_sec, visual_theme)
            except Exception as exc:
                if provider == name:
                    raise RuntimeError(f"Poetry provider '{name}' failed: {exc}") from exc

    return _generate_builtin(topic, category, duration_sec, visual_theme)
