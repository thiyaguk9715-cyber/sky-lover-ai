"""Pydantic schemas for Sky Lover AI API and project storage."""
from __future__ import annotations

from typing import Literal, Optional
from pydantic import BaseModel, Field

Category = Literal[
    "Love",
    "Love failure",
    "Missing someone",
    "Loneliness",
    "Life motivation",
    "Mother love",
    "Silent love",
    "Memories",
    "Night thoughts",
]

VisualTheme = Literal[
    "Beautiful moving clouds",
    "Emotional sunset",
    "Moonlight and stars",
    "Rain on windows",
    "Lonely beach",
    "Misty mountains",
    "Empty roads",
    "Ocean waves",
    "Silhouette of a lonely person",
    "Beautiful Tamil Nadu landscapes",
]

MusicCategory = Literal[
    "Emotional piano",
    "Piano, strings and ocean",
    "Romantic flute",
    "Sad violin",
    "Ambient cinematic",
    "Rain and ocean ambience",
]

VoiceId = Literal[
    "male_emotional",
    "male_deep",
    "female_romantic",
    "female_gentle",
]

PoetryProvider = Literal["auto", "ollama", "openai_compatible", "hf_inference", "builtin_tamil_composer"]
VisualProvider = Literal["auto", "ai_horde", "comfyui", "hf_inference", "procedural_cinema", "pollinations"]
TTSProvider = Literal["auto", "edge_tts", "indic_parler", "openai_compatible", "gtts"]


class SceneItem(BaseModel):
    index: int
    text_ta: str
    visual_theme: VisualTheme = "Moonlight and stars"
    visual_prompt: str = ""
    mood: str = "melancholic moonlit"
    pause_after_sec: float = Field(default=0.45, ge=0.0, le=2.5)
    camera_motion: Literal["zoom_in", "zoom_out", "pan_left", "pan_right", "tilt_up"] = "zoom_in"
    rain_intensity: float = Field(default=0.0, ge=0.0, le=1.0)
    image_path: Optional[str] = None
    image_provider: Optional[str] = None
    image_provenance: Optional[dict] = None
    audio_path: Optional[str] = None
    audio_duration_sec: Optional[float] = None
    word_timings: list[dict] = Field(default_factory=list)


class GeneratePoetryRequest(BaseModel):
    topic: str = Field(..., min_length=2, max_length=240)
    category: Category = "Missing someone"
    duration_sec: int = Field(default=20, ge=10, le=60)
    visual_theme: VisualTheme = "Moonlight and stars"
    provider: PoetryProvider = "auto"


class GeneratePoetryResponse(BaseModel):
    title_ta: str
    hook_ta: str
    scenes: list[SceneItem]
    caption_ta: str
    hashtags: list[str]
    provider_used: str
    model_used: str


class VoicePreviewRequest(BaseModel):
    text_ta: str = Field(default="இந்த நிலா வெளிச்சத்துல உன் நினைவு தான் மனசுல ஓடிக்கிட்டே இருக்கு.", min_length=2, max_length=400)
    voice_id: VoiceId = "male_emotional"
    speed: float = Field(default=0.92, ge=0.72, le=1.25)
    provider: TTSProvider = "auto"


class CreateProjectRequest(BaseModel):
    topic: str = Field(..., min_length=2, max_length=240)
    category: Category = "Missing someone"
    duration_sec: int = Field(default=20, ge=10, le=60)
    voice_id: VoiceId = "male_emotional"
    voice_speed: float = Field(default=0.92, ge=0.72, le=1.25)
    tts_provider: TTSProvider = "auto"
    visual_theme: VisualTheme = "Moonlight and stars"
    visual_provider: VisualProvider = "auto"
    lightweight_mode: bool = True
    music_category: MusicCategory = "Emotional piano"
    music_file: Optional[str] = None
    poetry_provider: PoetryProvider = "auto"
    title_ta: Optional[str] = None
    scenes: Optional[list[SceneItem]] = None
    caption_ta: Optional[str] = None
    hashtags: Optional[list[str]] = None


class UpdateProjectRequest(BaseModel):
    title_ta: Optional[str] = None
    scenes: Optional[list[SceneItem]] = None
    voice_id: Optional[VoiceId] = None
    voice_speed: Optional[float] = Field(default=None, ge=0.72, le=1.25)
    visual_theme: Optional[VisualTheme] = None
    visual_provider: Optional[VisualProvider] = None
    lightweight_mode: Optional[bool] = None
    music_category: Optional[MusicCategory] = None
    music_file: Optional[str] = None
    duration_sec: Optional[int] = Field(default=None, ge=10, le=60)
    caption_ta: Optional[str] = None
    hashtags: Optional[list[str]] = None


class RegenerateSceneRequest(BaseModel):
    text_ta: Optional[str] = None
    visual_theme: Optional[VisualTheme] = None
    visual_prompt: Optional[str] = None
    visual_provider: VisualProvider = "auto"
    rain_intensity: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    regenerate_audio: bool = True
    regenerate_image: bool = True


class ProjectState(BaseModel):
    id: str
    created_at: str
    updated_at: str
    topic: str
    category: Category
    title_ta: str
    duration_sec: int
    voice_id: VoiceId
    voice_speed: float
    tts_provider: TTSProvider
    tts_provider_used: Optional[str] = None
    visual_theme: VisualTheme
    visual_provider: VisualProvider
    lightweight_mode: bool = True
    music_category: MusicCategory
    music_file: Optional[str] = None
    music_path: Optional[str] = None
    music_provider_used: Optional[str] = None
    poetry_provider_used: Optional[str] = None
    scenes: list[SceneItem] = Field(default_factory=list)
    caption_ta: str = ""
    hashtags: list[str] = Field(default_factory=list)
    status: Literal["draft", "generating", "ready", "error"] = "draft"
    progress: int = 0
    progress_message: str = ""
    video_path: Optional[str] = None
    video_url: Optional[str] = None
    thumbnail_url: Optional[str] = None
    provenance: dict = Field(default_factory=dict)
    error_message: Optional[str] = None
