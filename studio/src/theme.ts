import { ThemeSpec } from "./types";

export const DEFAULT_THEME: ThemeSpec = {
  accent: "#F5C518",
  accent_soft: "rgba(245, 197, 24, 0.16)",
  danger: "#EF4444",
  bg_primary: "#090A0D",
  bg_card: "#14161D",
  text_primary: "#F5F7FA",
  text_muted: "#9CA3AF",
  show_hud: true,
  show_chapter_bar: true,
  show_hex_grid: true,
  author_tag: "CUT DESK",
  disclaimer: "AI 辅助剪辑成片 · 自动编排",
};

export const FONT_STACK =
  '"Noto Sans CJK SC", "PingFang SC", "Microsoft YaHei", "Helvetica Neue", Arial, sans-serif';

export const SANS_STACK = FONT_STACK;

export const SERIF_STACK =
  '"Noto Serif CJK SC", "Songti SC", "STSong", "SimSun", "NSimSun", "Microsoft YaHei", Georgia, serif';

export const MONO_STACK =
  '"JetBrains Mono", "DejaVu Sans Mono", ui-monospace, SFMono-Regular, monospace';

/** Preset-matched cinematic color grading CSS filter for speaker & B-roll footage fusion */
export const getColorGradeFilter = (
  presetId?: string,
  role: "speaker" | "broll" = "speaker",
  hasAlpha = false
): string => {
  if (role === "broll") {
    switch (presetId) {
      case "magazine_collage":
        return "contrast(1.09) saturate(1.12) sepia(0.08) brightness(0.96)";
      case "cyber_desk":
        return "contrast(1.12) saturate(1.14) hue-rotate(-6deg) brightness(0.94)";
      case "hyperframes_minimal":
        return "contrast(1.04) saturate(0.96) brightness(1.02)";
      case "cinema_shader":
        return "contrast(1.14) saturate(1.12) sepia(0.06) hue-rotate(-4deg) brightness(0.92)";
      default:
        return "contrast(1.08) saturate(1.08) brightness(0.95)";
    }
  }
  // Speaker subtle skin-safe broadcast grade
  const base = (() => {
    switch (presetId) {
      case "magazine_collage":
        return "contrast(1.06) saturate(1.08) sepia(0.04) brightness(1.02)";
      case "cyber_desk":
        return "contrast(1.08) saturate(1.06) brightness(1.01)";
      case "hyperframes_minimal":
        return "contrast(1.03) saturate(1.02) brightness(1.04)";
      case "cinema_shader":
        return "contrast(1.10) saturate(1.08) sepia(0.04) brightness(0.98)";
      default:
        return "contrast(1.05) saturate(1.06)";
    }
  })();
  return hasAlpha ? `${base}` : base;
};
