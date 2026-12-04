"""Core data models for EDL (Edit Decision List) and Remotion Storyboard."""

from __future__ import annotations

from typing import Any, Literal
from pydantic import BaseModel, Field


class WordTimestamp(BaseModel):
    word: str
    start: float
    end: float
    probability: float = 1.0


class TranscriptSegment(BaseModel):
    id: int
    start: float
    end: float
    text: str
    words: list[WordTimestamp] = Field(default_factory=list)


class EditSegment(BaseModel):
    id: int
    src_start: float
    src_end: float
    out_start: float = 0.0
    out_end: float = 0.0
    text: str
    keep: bool = True
    reason: str = ""
    words: list[WordTimestamp] = Field(default_factory=list)


class ModelCallTrace(BaseModel):
    stage: str
    provider: str
    model: str
    status: str  # success | fallback | error
    duration_ms: int = 0
    prompt_chars: int = 0
    response_preview: str = ""
    error: str = ""


class EDL(BaseModel):
    source_video: str
    clean_video: str = ""
    clean_audio: str = ""
    alpha_video: str = ""
    duration_src: float = 0.0
    duration_out: float = 0.0
    width: int = 1920
    height: int = 1080
    fps: float = 30.0
    is_digital_human: bool = False
    has_alpha: bool = False
    segments: list[EditSegment] = Field(default_factory=list)
    model_calls: list[ModelCallTrace] = Field(default_factory=list)


class Chapter(BaseModel):
    id: str
    title: str
    start: float
    end: float


class SubtitleCue(BaseModel):
    id: int
    start: float
    end: float
    zh: str
    en: str = ""
    highlights: list[str] = Field(default_factory=list)


SceneType = Literal[
    "opener_wall",
    "behind_head",
    "checklist",
    "timeline",
    "prompt_box",
    "stat_counter",
    "diagram_flow",
    "notify_stack",
    "broll_stage",
]

SpeakerLayout = Literal["fullscreen", "pip_bottom_left", "pip_bottom_center", "hidden"]


class SceneBlock(BaseModel):
    id: str
    type: SceneType
    start: float
    end: float
    speaker_layout: SpeakerLayout = "pip_bottom_left"
    title: str = ""
    subtitle: str = ""
    badge: str = ""
    sfx: Literal["none", "pop", "whoosh", "tick", "chime"] = "pop"
    data: dict[str, Any] = Field(default_factory=dict)


class ThemeSpec(BaseModel):
    accent: str = "#F5C518"
    accent_soft: str = "rgba(245, 197, 24, 0.16)"
    danger: str = "#EF4444"
    bg_primary: str = "#090A0D"
    bg_card: str = "#14161D"
    text_primary: str = "#F5F7FA"
    text_muted: str = "#9CA3AF"
    show_hud: bool = True
    show_chapter_bar: bool = True
    show_hex_grid: bool = True
    author_tag: str = "CUT DESK"
    disclaimer: str = "AI 辅助剪辑成片 · 自动编排"


class Storyboard(BaseModel):
    title: str
    fps: int = 30
    width: int = 1920
    height: int = 1080
    duration_sec: float
    speaker_src: str
    speaker_has_alpha: bool = False
    audio_src: str = ""
    theme: ThemeSpec = Field(default_factory=ThemeSpec)
    chapters: list[Chapter] = Field(default_factory=list)
    scenes: list[SceneBlock] = Field(default_factory=list)
    subtitles: list[SubtitleCue] = Field(default_factory=list)
    model_calls: list[ModelCallTrace] = Field(default_factory=list)
