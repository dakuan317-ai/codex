import { Chapter, SpeakerLayout, SpeakerShape, SubtitleCue, ThemeSpec } from "../types";

export type VideoLabSceneType =
  | "clean_talk"
  | "typewriter_board"
  | "opener_wall"
  | "behind_head"
  | "checklist"
  | "timeline"
  | "prompt_box"
  | "stat_counter"
  | "diagram_flow"
  | "notify_stack"
  | "broll_stage"
  | "magazine_collage"
  | "vs_split"
  | "chapter_impact"
  | "kinetic_wall"
  | "halftone_sticker"
  | "spotlight_focus"
  | "code_diff_terminal"
  | "chart_reveal"
  | "chat_bubble_flow"
  | "torn_paper_gallery"
  | "outro_cta";

export interface VideoLabTheme extends ThemeSpec {
  preset_id?: string;
  secondary_accent?: string;
  enable_halftone?: boolean;
  enable_film_grain?: boolean;
  enable_stop_motion_jitter?: boolean;
  low_memory_2d_mode?: boolean;
}

export interface VideoLabScene {
  id: string;
  type: VideoLabSceneType;
  texture?: string;
  start: number;
  end: number;
  trigger_word?: string;
  trigger_time?: number;
  speaker_layout: SpeakerLayout | "split";
  speaker_x?: number;
  speaker_y?: number;
  speaker_scale?: number;
  speaker_shape?: SpeakerShape;
  speaker_outline?: boolean;
  speaker_override_src?: string;
  speaker_override_has_alpha?: boolean;
  speaker_override_start_sec?: number;
  title: string;
  subtitle: string;
  badge: string;
  sfx: string;
  transition_in?: string;
  backdrop_word?: string;
  sticker_text?: string;
  data: Record<string, any>;
}

export type VideoLabStoryboardProps = {
  title: string;
  fps: number;
  width: number;
  height: number;
  duration_sec: number;
  speaker_src: string;
  speaker_has_alpha: boolean;
  speaker_width?: number;
  speaker_height?: number;
  sticker_src?: string;
  audio_src: string;
  theme: VideoLabTheme;
  chapters: Chapter[];
  scenes: VideoLabScene[];
  subtitles: SubtitleCue[];
};
