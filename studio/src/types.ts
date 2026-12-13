export interface Chapter {
  id: string;
  title: string;
  start: number;
  end: number;
}

export interface SubtitleWord {
  word: string;
  start: number;
  end: number;
}

export interface SubtitleCue {
  id: number;
  start: number;
  end: number;
  zh: string;
  en: string;
  highlights: string[];
  words?: SubtitleWord[];
}

export type SceneType =
  | "opener_wall"
  | "behind_head"
  | "checklist"
  | "timeline"
  | "prompt_box"
  | "stat_counter"
  | "diagram_flow"
  | "notify_stack"
  | "broll_stage";

export type SpeakerLayout =
  | "fullscreen"
  | "split"
  | "pip_bottom_left"
  | "pip_bottom_center"
  | "hidden"
  | "custom";

export type SpeakerShape = "full" | "rounded" | "circle" | "cutout";

export interface SceneBlock {
  id: string;
  type: SceneType;
  start: number;
  end: number;
  speaker_layout: SpeakerLayout;
  title: string;
  subtitle: string;
  badge: string;
  sfx: string;
  backdrop_word?: string;
  sticker_text?: string;
  data: Record<string, any>;
}

export interface ThemeSpec {
  accent: string;
  accent_soft: string;
  danger: string;
  bg_primary: string;
  bg_card: string;
  text_primary: string;
  text_muted: string;
  show_hud: boolean;
  show_chapter_bar: boolean;
  show_hex_grid: boolean;
  author_tag: string;
  disclaimer: string;
  preset_id?: string;
  subtitle_position?: "low" | "standard" | "high";
  subtitle_size?: "sm" | "md" | "lg";
  subtitle_style?: "stroke" | "pill" | "magazine";
}

export type StoryboardProps = {
  title: string;
  fps: number;
  width: number;
  height: number;
  duration_sec: number;
  speaker_src: string;
  speaker_has_alpha: boolean;
  audio_src: string;
  theme: ThemeSpec;
  chapters: Chapter[];
  scenes: SceneBlock[];
  subtitles: SubtitleCue[];
};
