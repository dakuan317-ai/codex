"""Core Pydantic schemas for VideoLab standalone workbench."""

from __future__ import annotations

from typing import Any, Literal
from pydantic import BaseModel, Field, model_validator


MotionTexture = Literal["2d_canvas", "spring_ui", "camera_3d", "shader_fx"]

StylePresetId = Literal[
    "magazine_collage",
    "cyber_desk",
    "hyperframes_minimal",
    "cinema_shader",
]

RollType = Literal["A-roll", "B-roll", "Split"]

SfxKind = Literal[
    "none",
    "pop",
    "whoosh",
    "swoosh_deep",
    "tick",
    "chime",
    "slam",
    "stamp_thud",
    "paper_rip",
    "glitch",
    "riser",
    "shutter",
    "keyboard",
    "notification",
    "sparkle",
    "error_buzz",
    "countdown_beep",
    "boom_sub",
    "laser_zap",
    "camera_flash",
    "coin_ping",
    "scratch_dj",
    "heartbeat",
    "typing_burst",
    "alarm_blip",
]

TransitionKind = Literal["cut", "crossfade", "wipe_left", "zoom_punch", "slam", "glitch"]

SpeakerShape = Literal["full", "rounded", "circle", "cutout"]

VideoLabSceneType = Literal[
    "clean_talk",
    "typewriter_board",
    "opener_wall",
    "behind_head",
    "checklist",
    "timeline",
    "prompt_box",
    "stat_counter",
    "diagram_flow",
    "notify_stack",
    "broll_stage",
    "magazine_collage",
    "vs_split",
    "chapter_impact",
    "kinetic_wall",
    "halftone_sticker",
    "spotlight_focus",
    "code_diff_terminal",
    "chart_reveal",
    "chat_bubble_flow",
    "torn_paper_gallery",
    "outro_cta",
]


class ColorPalette(BaseModel):
    bg_primary: str = "#090A0D"
    bg_secondary: str = "#14161D"
    primary_text: str = "#F5F7FA"
    muted_text: str = "#9CA3AF"
    accent: str = "#F5C518"
    secondary_accent: str = "#0F172A"
    danger: str = "#E11D48"


class StylePreset(BaseModel):
    id: StylePresetId
    name: str
    description: str
    default_texture: MotionTexture = "spring_ui"
    avg_shot_sec: float = 2.8
    enable_halftone: bool = False
    enable_film_grain: bool = False
    enable_stop_motion_jitter: bool = False
    palette: ColorPalette = Field(default_factory=ColorPalette)


class StyleRulePack(BaseModel):
    source_name: str
    preset_id: StylePresetId = "magazine_collage"
    palette: ColorPalette = Field(default_factory=ColorPalette)
    avg_shot_sec: float = 2.8
    ab_alternation_max_streak: int = 2
    sticker_safe_zone: str = "chest_or_bottom_corner_no_face"
    rules: list[str] = Field(default_factory=list)
    detected_cuts_per_min: float = 20.0
    motion_energy: float = 0.65


class NormalizedRect(BaseModel):
    """Editroom-style normalized center coordinates:
    x in [-0.5, 0.5] (-0.25 = left-half center, 0 = center, +0.25 = right-half center)
    y in [-0.5, 0.5] (-0.25 = top-half center, 0 = center, +0.25 = bottom-half center)
    width/height are fractions of frame width/height in (0.0, 1.0].
    """

    x: float = 0.0
    y: float = 0.0
    width: float = 1.0
    height: float = 1.0
    rotation_deg: float = 0.0
    opacity: float = 1.0


class TransitionSpec(BaseModel):
    kind: Literal["cut", "crossfade", "wipe_left", "zoom_punch", "slam", "glitch"] = "cut"
    duration_frames: int = 0


class TimelineClip(BaseModel):
    id: str
    track_id: str
    name: str
    media_type: Literal["video", "audio", "image", "motion", "title", "sticker"] = "video"
    source_path: str = ""
    source_duration_sec: float = 0.0
    trim_in_sec: float = 0.0
    start_sec: float = 0.0
    end_sec: float = 0.0
    start_frame: int = 0
    end_frame: int = 0
    rect: NormalizedRect = Field(default_factory=NormalizedRect)
    muted: bool = False
    volume: float = 1.0
    label: str = ""
    transition_in: TransitionSpec = Field(default_factory=TransitionSpec)
    metadata: dict[str, Any] = Field(default_factory=dict)


class Track(BaseModel):
    id: str  # e.g. V1, V2, V3, V4, A1, A2, A3
    kind: Literal["video", "audio"]
    role: str
    muted: bool = False
    locked: bool = False
    clips: list[TimelineClip] = Field(default_factory=list)


class TimelineProject(BaseModel):
    project_id: str
    name: str
    workspace_dir: str
    width: int = 1920
    height: int = 1080
    fps: int = 30
    duration_sec: float = 0.0
    style_preset: StylePresetId = "magazine_collage"
    low_memory_2d_mode: bool = True
    face_box: dict[str, Any] | None = None
    tracks: list[Track] = Field(default_factory=list)


class ShotcraftRecipe(BaseModel):
    id: str
    name: str
    category: str
    texture: MotionTexture
    default_duration_sec: float = 3.5
    recommended_fps: int = 60
    description: str
    low_memory_safe: bool = True
    default_params: dict[str, Any] = Field(default_factory=dict)


class MotionScene(BaseModel):
    id: str
    recipe_id: str = "kinetic_20_wall"
    texture: MotionTexture = "2d_canvas"
    width: int = 1920
    height: int = 1080
    fps: int = 60
    duration_sec: float = 4.0
    title: str = ""
    subtitle: str = ""
    palette: ColorPalette = Field(default_factory=ColorPalette)
    custom_html: str = ""
    params: dict[str, Any] = Field(default_factory=dict)


class PlanningRow(BaseModel):
    row_id: int
    start: float
    end: float
    trigger_word: str = ""
    trigger_time: float = 0.0
    roll_type: RollType = "B-roll"
    component_type: VideoLabSceneType = "clean_talk"
    texture: MotionTexture = "spring_ui"
    speaker_layout: Literal["fullscreen", "pip_bottom_left", "pip_bottom_center", "split", "hidden", "custom"] = "fullscreen"
    speaker_x: float = 50.0
    speaker_y: float = 50.0
    speaker_scale: float = 1.0
    speaker_shape: SpeakerShape = "full"
    speaker_outline: bool = False
    title: str = ""
    subtitle: str = ""
    visual_action: str = ""
    sticker_text: str = ""
    sfx: SfxKind = "none"
    transition_in: TransitionKind = "cut"
    auto_snapped: bool = False
    narrative_role: str = ""
    director_note: str = ""
    data: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _normalize_pip_speaker_shape(self) -> "PlanningRow":
        if self.speaker_layout in ("pip_bottom_left", "pip_bottom_center") and self.speaker_shape == "full":
            self.speaker_shape = "rounded"
        return self


class VisualPlanningTable(BaseModel):
    title: str
    fps: int = 30
    width: int = 1920
    height: int = 1080
    duration_sec: float
    style_preset: StylePresetId = "magazine_collage"
    bgm_mood: str = "magazine_funk"
    speaker_has_alpha: bool = False
    brand_author_tag: str | None = None
    brand_disclaimer: str | None = None
    show_hud: bool | None = None
    show_chapter_bar: bool | None = None
    subtitle_position: Literal["low", "standard", "high"] = "standard"
    subtitle_size: Literal["sm", "md", "lg"] = "md"
    subtitle_style: Literal["stroke", "pill", "magazine"] = "stroke"
    face_box: dict[str, Any] | None = None
    style_rules: StyleRulePack | None = None
    director_rules: dict[str, Any] | None = None
    director_plan_summary: str = ""
    chapters: list[str] = Field(default_factory=list)
    user_assets: list[dict[str, Any]] = Field(default_factory=list)
    alpha_segments: list[dict[str, Any]] = Field(default_factory=list)
    speaker_src: str = ""
    raw_speaker_src: str = ""
    audio_src: str = ""
    bgm_path: str = ""
    bgm_volume: float = 0.06
    sfx_volume: float = 0.90
    rows: list[PlanningRow] = Field(default_factory=list)


class PreflightIssue(BaseModel):
    rule_id: str
    severity: Literal["error", "warning", "info"]
    message: str
    target_id: str = ""
    auto_fixable: bool = True
    fixed: bool = False


class PreflightReport(BaseModel):
    passed: bool
    score: int = 100
    fixed_count: int = 0
    error_count: int = 0
    warning_count: int = 0
    issues: list[PreflightIssue] = Field(default_factory=list)


class KeyframeAudit(BaseModel):
    scene_id: str
    label: str
    timestamp: float
    frame_index: int
    image_path: str
    mean_luma: float
    luma_std: float
    black_border_ratio: float
    is_blank: bool = False
    has_black_borders: bool = False
    issues: list[str] = Field(default_factory=list)


class VisualQAReport(BaseModel):
    passed: bool
    total_frames: int
    failed_frames: int
    audits: list[KeyframeAudit] = Field(default_factory=list)
    audio_present: bool | None = None
    mean_volume_db: float | None = None
    duration_sec: float | None = None
    audio_issues: list[str] = Field(default_factory=list)
    summary: str = ""


class VideoLabChapter(BaseModel):
    id: str
    title: str
    start: float
    end: float


class VideoLabSubtitle(BaseModel):
    id: int
    start: float
    end: float
    zh: str
    en: str = ""
    highlights: list[str] = Field(default_factory=list)
    words: list[dict[str, Any]] = Field(default_factory=list)


class VideoLabScene(BaseModel):
    id: str
    type: VideoLabSceneType
    texture: MotionTexture = "spring_ui"
    start: float
    end: float
    trigger_word: str = ""
    trigger_time: float = 0.0
    speaker_layout: Literal["fullscreen", "pip_bottom_left", "pip_bottom_center", "split", "hidden", "custom"] = "fullscreen"
    speaker_x: float = 50.0
    speaker_y: float = 50.0
    speaker_scale: float = 1.0
    speaker_shape: SpeakerShape = "full"
    speaker_outline: bool = False
    speaker_override_src: str = ""
    speaker_override_has_alpha: bool = False
    speaker_override_start_sec: float = 0.0
    title: str = ""
    subtitle: str = ""
    badge: str = ""
    sfx: SfxKind = "none"
    transition_in: TransitionKind = "cut"
    data: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _normalize_pip_speaker_shape(self) -> "VideoLabScene":
        if self.speaker_layout in ("pip_bottom_left", "pip_bottom_center") and self.speaker_shape == "full":
            self.speaker_shape = "rounded"
        return self


class VideoLabTheme(BaseModel):
    preset_id: StylePresetId = "magazine_collage"
    accent: str = "#F5C518"
    accent_soft: str = "rgba(245, 197, 24, 0.18)"
    secondary_accent: str = "#0F172A"
    danger: str = "#E11D48"
    bg_primary: str = "#0F172A"
    bg_card: str = "#1E293B"
    text_primary: str = "#FAF7F0"
    text_muted: str = "#94A3B8"
    enable_halftone: bool = True
    enable_film_grain: bool = False
    enable_stop_motion_jitter: bool = True
    low_memory_2d_mode: bool = True
    show_hud: bool = True
    show_chapter_bar: bool = True
    author_tag: str = ""
    disclaimer: str = ""
    subtitle_position: Literal["low", "standard", "high"] = "standard"
    subtitle_size: Literal["sm", "md", "lg"] = "md"
    subtitle_style: Literal["stroke", "pill", "magazine"] = "stroke"


class VideoLabStoryboard(BaseModel):
    title: str
    fps: int = 30
    width: int = 1920
    height: int = 1080
    duration_sec: float
    speaker_src: str = ""
    raw_speaker_src: str = ""
    speaker_has_alpha: bool = False
    speaker_width: int = 0
    speaker_height: int = 0
    sticker_src: str = ""
    audio_src: str = ""
    bgm_mood: str = ""
    theme: VideoLabTheme = Field(default_factory=VideoLabTheme)
    chapters: list[VideoLabChapter] = Field(default_factory=list)
    scenes: list[VideoLabScene] = Field(default_factory=list)
    subtitles: list[VideoLabSubtitle] = Field(default_factory=list)
