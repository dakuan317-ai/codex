export type MotionTexture = "2d_canvas" | "spring_ui" | "camera_3d" | "shader_fx";

export type StylePresetId =
  | "magazine_collage"
  | "cyber_desk"
  | "hyperframes_minimal"
  | "cinema_shader";

export type WorkbenchMode = "script" | "nle" | "motion" | "planning" | "qa";

export interface ColorPalette {
  bg_primary: string;
  bg_secondary: string;
  primary_text: string;
  muted_text: string;
  accent: string;
  secondary_accent: string;
  danger: string;
}

export interface StylePreset {
  id: StylePresetId;
  name: string;
  description: string;
  default_texture: MotionTexture;
  avg_shot_sec: number;
  enable_halftone: boolean;
  enable_film_grain: boolean;
  enable_stop_motion_jitter: boolean;
  palette: ColorPalette;
}

export interface StyleRulePack {
  source_name: string;
  preset_id: StylePresetId;
  palette: ColorPalette;
  avg_shot_sec: number;
  ab_alternation_max_streak: number;
  sticker_safe_zone: string;
  rules: string[];
  detected_cuts_per_min: number;
  motion_energy: number;
}

export interface ShotcraftRecipe {
  id: string;
  name: string;
  category: string;
  texture: MotionTexture;
  default_duration_sec: number;
  recommended_fps: number;
  description: string;
  low_memory_safe: boolean;
  default_params: Record<string, unknown>;
}

export interface NormalizedRect {
  x: number;
  y: number;
  width: number;
  height: number;
  rotation_deg: number;
  opacity: number;
}

export interface TimelineClip {
  id: string;
  track_id: string;
  name: string;
  media_type: "video" | "audio" | "image" | "motion" | "title" | "sticker";
  source_path: string;
  source_duration_sec: number;
  trim_in_sec: number;
  start_sec: number;
  end_sec: number;
  start_frame: number;
  end_frame: number;
  rect: NormalizedRect;
  muted: boolean;
  volume: number;
  label: string;
  transition_in: { kind: string; duration_frames: number };
  metadata: Record<string, unknown>;
}

export interface Track {
  id: string;
  kind: "video" | "audio";
  role: string;
  muted: boolean;
  locked: boolean;
  clips: TimelineClip[];
}

export interface TimelineProject {
  project_id: string;
  name: string;
  workspace_dir: string;
  width: number;
  height: number;
  fps: number;
  duration_sec: number;
  style_preset: StylePresetId;
  low_memory_2d_mode: boolean;
  tracks: Track[];
}

export type MultiTrackProject = TimelineProject;

export interface UserMediaAsset {
  asset_id: string;
  file_path: string;
  filename: string;
  kind: "video" | "image";
  width?: number;
  height?: number;
  duration_sec?: number;
  thumbnail_url?: string;
  summary: string;
  tags?: string[];
  recommended_style?: "tech_window" | "tilt_3d" | "spotlight_zoom" | "gallery_cards" | "fullscreen";
  badge_text?: string;
  vision_used?: boolean;
  vision_error?: string;
  provider?: string;
}

export interface PlanningRow {
  row_id: number;
  start: number;
  end: number;
  trigger_word: string;
  trigger_time: number;
  roll_type: "A-roll" | "B-roll" | "Split";
  component_type: string;
  texture: MotionTexture;
  speaker_layout: string;
  speaker_x?: number;
  speaker_y?: number;
  speaker_scale?: number;
  speaker_shape?: "full" | "rounded" | "circle" | "cutout";
  speaker_outline?: boolean;
  title: string;
  subtitle: string;
  visual_action: string;
  sticker_text: string;
  sfx: string;
  transition_in?: string;
  auto_snapped: boolean;
  narrative_role?: string;
  director_note?: string;
  data: Record<string, unknown>;
}

export interface AlphaSegment {
  start: number;
  end: number;
  alpha_video: string;
  preview_url?: string;
  provider?: string;
}

export interface DirectorRules {
  content_genre?: string;
  visual_tone?: string;
  recommended_style_preset?: string;
  recommended_bgm_mood?: string;
  pacing_strategy?: string;
  matting_plan?: string;
  broll_strategy?: string;
  cover_art_direction?: string;
  allowed_components?: string[];
  avoid_components?: string[];
  rules_summary?: string;
  generated_by?: string;
}

export interface VisualPlanningTable {
  title: string;
  fps: number;
  width: number;
  height: number;
  duration_sec: number;
  style_preset: StylePresetId;
  bgm_mood?: string;
  speaker_has_alpha?: boolean;
  brand_author_tag?: string | null;
  brand_disclaimer?: string | null;
  show_hud?: boolean | null;
  show_chapter_bar?: boolean | null;
  subtitle_position?: "low" | "standard" | "high";
  subtitle_size?: "sm" | "md" | "lg";
  subtitle_style?: "stroke" | "pill" | "magazine";
  face_box?: FaceSafeZone | null;
  style_rules?: StyleRulePack | null;
  director_plan_summary?: string;
  director_rules?: DirectorRules | null;
  alpha_segments?: AlphaSegment[];
  chapters?: string[];
  user_assets?: UserMediaAsset[];
  /** v1.2.1: media + mix persisted on the table so tab switches never lose voice/speaker */
  speaker_src?: string;
  raw_speaker_src?: string;
  audio_src?: string;
  bgm_path?: string;
  bgm_volume?: number;
  sfx_volume?: number;
  rows: PlanningRow[];
}

export interface AssetAmmunition {
  sfx: Array<{ id: string; name: string; category: string; desc: string }>;
  bgm: Array<{ id: string; name: string; mood: string; bpm: number; desc: string }>;
  stickers: Array<{ id: string; name: string; category: string; svg: string }>;
  textures: Array<{ id: string; name: string; category: string; css_bg: string; css_size: string; desc: string }>;
  templates: Array<{ id: string; name: string; style_preset: StylePresetId; bgm_mood: string; aspect: string; duration_sec: number; desc: string }>;
  fonts: Array<{ id: string; name: string; stack: string; desc: string }>;
  counts: Record<string, number>;
}

export interface PreflightIssue {
  rule_id: string;
  severity: "error" | "warning" | "info";
  message: string;
  target_id: string;
  auto_fixable: boolean;
  fixed: boolean;
}

export interface PreflightReport {
  passed: boolean;
  score: number;
  fixed_count: number;
  error_count: number;
  warning_count: number;
  issues: PreflightIssue[];
}

export interface KeyframeAudit {
  scene_id: string;
  label: string;
  timestamp: number;
  frame_index: number;
  image_path: string;
  preview_url?: string;
  mean_luma: number;
  luma_std: number;
  black_border_ratio: number;
  is_blank: boolean;
  has_black_borders: boolean;
  issues: string[];
}

export interface VisualQAReport {
  passed: boolean;
  total_frames: number;
  failed_frames: number;
  audits: KeyframeAudit[];
  audio_present?: boolean | null;
  mean_volume_db?: number | null;
  duration_sec?: number | null;
  audio_issues?: string[];
  summary: string;
}

export interface HealthInfo {
  status: string;
  module: string;
  workspace: string;
  ffmpeg: string;
  ffprobe: string;
  chrome: string;
  ui_attached: boolean;
  render_hardware?: {
    cpu_count: number;
    ram_gb: number;
    has_gpu: boolean;
    gpu_name: string;
    vram_mb: number;
    concurrency: number;
    gl: string;
    hardware_acceleration: string;
  };
  neon_alias_cmd: string;
}

export interface VideoLabSettingsInfo {
  pexels_api_key_masked: string;
  pexels_configured: boolean;
  pixabay_api_key_masked: string;
  pixabay_configured: boolean;
  openai_api_key_masked: string;
  openai_configured: boolean;
  openai_base_url: string;
  llm_provider: "auto" | "antigravity_cli" | "chatgpt_oauth" | "openai_api" | "rules_only";
  llm_model: string;
  vision_model: string;
  agy_model: string;
  codex_model?: string;
  matting_provider: "auto" | "fal_bria" | "replicate_rvm" | "custom_http" | "local";
  fal_api_key_masked: string;
  fal_configured: boolean;
  replicate_api_token_masked: string;
  replicate_configured: boolean;
  matting_custom_url: string;
  matting_custom_key_masked: string;
  matting_custom_configured: boolean;
  matting_segments_only: boolean;
  tts_provider?: "auto" | "minimax" | "elevenlabs" | "local_edge";
  minimax_api_key_masked?: string;
  minimax_configured?: boolean;
  minimax_group_id?: string;
  minimax_region?: "cn" | "global";
  minimax_voice_id?: string;
  minimax_speech_model?: string;
  elevenlabs_api_key_masked?: string;
  elevenlabs_configured?: boolean;
  elevenlabs_voice_id?: string;
  avatar_provider?: "fal_omnihuman" | "fal_lipsync" | "heygen" | "custom_http" | "local_demo";
  fal_avatar_model?: string;
  fal_lipsync_model?: string;
  heygen_api_key_masked?: string;
  heygen_configured?: boolean;
  heygen_avatar_id?: string;
  brand_author_tag?: string;
  brand_disclaimer?: string;
  show_corner_hud?: boolean;
  show_chapter_bar?: boolean;
  render_quality_preset?: "preview" | "commercial";
  avatar_custom_url?: string;
  avatar_green_screen?: boolean;
  daily_budget_usd?: number;
  max_single_job_usd?: number;
  enable_semantic_rough_cut: boolean;
  enable_ai_director_broll: boolean;
  enable_multimodal_style: boolean;
  enable_multimodal_qa: boolean;
  enable_subtitle_polish_copy: boolean;
  providers_status?: Record<string, { available: boolean; path?: string; base_url?: string; url?: string; model?: string; region?: string; email?: string }>;
  settings_file?: string;
}

export interface BackgroundJobInfo {
  job_id: string;
  kind: string;
  target_id: string;
  status: "queued" | "running" | "completed" | "failed" | "canceled" | "interrupted" | string;
  progress: number;
  step: string;
  result?: Record<string, unknown>;
  error?: string;
  cancel_requested?: boolean;
}

export interface CostLedgerSummary {
  day_utc: string;
  today_spent_usd: number;
  today_spent_cny: number;
  today_count: number;
  total_spent_usd: number;
  total_spent_cny: number;
  daily_budget_usd: number;
  max_single_job_usd: number;
  remaining_today_usd: number;
  entries: Array<Record<string, unknown>>;
}

export interface StorageSummary {
  workspace: string;
  total_bytes: number;
  total_mb: number;
  total_files: number;
  breakdown: Record<string, { bytes: number; mb: number; files: number }>;
}

export interface VendorSkillInfo {
  id: string;
  upstream_repo: string;
  stars: string;
  role: string;
  installed: boolean;
  path?: string;
  bytes?: number;
}

export interface ScriptSegment {
  seg_id: string;
  role: "hook" | "pain" | "insight" | "proof" | "cta";
  label: string;
  text: string;
  keyword: string;
  visual_cue: string;
  est_duration_sec: number;
  polish_notes?: string;
}

export interface ProofreadIssue {
  seg_id: string;
  severity: "warning" | "error";
  category: "compliance" | "ai_flavor" | "pacing";
  message: string;
  suggestion: string;
}

export interface ScriptDraft {
  draft_id: string;
  idea: string;
  title: string;
  persona: string;
  target_duration_sec: number;
  aspect?: "9:16" | "16:9";
  status: "draft" | "approved" | "tts_ready" | "avatar_rendering" | "avatar_ready" | "nle_imported";
  version: number;
  approved_at: string;
  updated_at: string;
  skills_used: string[];
  segments: ScriptSegment[];
  proofread_issues: ProofreadIssue[];
  audio_path: string;
  audio_duration_sec: number;
  audio_provider: string;
  audio_waveform: number[];
  word_timestamps: Array<{ seg_id: string; role: string; text: string; keyword: string; start: number; end: number }>;
  avatar_video_path: string;
  avatar_provider: string;
  avatar_green_screen: boolean;
  avatar_job: Record<string, unknown>;
  avatar_segments?: AvatarSegmentInfo[];
  imported_project_id: string;
}

export interface AvatarSegmentInfo {
  seg_index: number;
  start: number;
  end: number;
  duration_sec: number;
  audio_path: string;
  video_path: string;
  provider: string;
  status: string;
  rerendered_at?: number;
}

export interface AvatarProfile {
  profile_id: string;
  name: string;
  provider: "fal_omnihuman" | "fal_lipsync" | "heygen" | "local_demo" | string;
  portrait_image: string;
  base_video: string;
  heygen_avatar_id: string;
  voice_id: string;
  green_screen: boolean;
  updated_at?: number;
}

export interface BridgedMedia {
  draft_id: string;
  avatar_url: string;
  audio_url: string;
  bgm_url?: string;
  avatar_video_path: string;
  alpha_video_path?: string;
  has_real_alpha?: boolean;
  needs_cloud_matting?: boolean;
  audio_path: string;
  green_screen: boolean;
  waveform: number[];
}

export interface CostEstimate {
  char_count: number;
  est_duration_sec: number;
  tts_provider: string;
  avatar_provider: string;
  est_tts_usd: number;
  est_avatar_usd: number;
  est_total_usd: number;
  est_total_cny: number;
  approval_required: boolean;
}

export interface FaceSafeZone {
  detected: boolean;
  engine_used: string;
  x_min: number;
  y_min: number;
  width: number;
  height: number;
  x_max: number;
  y_max: number;
  cx: number;
  cy: number;
  norm_x: number;
  norm_y: number;
  recommended_anchor: "chest_left" | "chest_right" | string;
}

export interface MattingResult {
  alpha_video: string;
  download_url: string;
  preview_url?: string;
  engine_used: string;
  cloud_provider?: string;
  fallback_reason?: string;
  quality: "fast" | "high" | string;
  width: number;
  height: number;
  fps: number;
  has_alpha: boolean;
  has_real_alpha?: boolean;
  frame_count: number;
  sliced_segment?: [number, number] | null;
  start_sec?: number;
  end_sec?: number;
  is_partial_segment?: boolean;
  billed_duration_sec?: number;
  cost_saved_pct?: number;
}

export interface PackagingResult {
  segments: Array<Record<string, unknown>>;
  cover_titles: string[];
  social_caption: string;
  hashtags: string[];
  trace?: Record<string, unknown>;
}

