import { staticFile } from "remotion";
import { SpeakerLayout, SpeakerShape } from "../types";

/**
 * Safely resolve a media path for Remotion <Img> / <OffthreadVideo> / <Audio>.
 * - Returns "" for empty, whitespace, or raw unstaged local filesystem paths so callers skip rendering instead of crashing with 404.
 * - Passes through http(s)://, data:, and blob: URLs directly without wrapping in staticFile().
 * - Wraps staged public/ relative paths in staticFile().
 */
export function resolveMediaSrc(src?: string | null): string {
  if (!src || typeof src !== "string") return "";
  const trimmed = src.trim();
  if (!trimmed) return "";
  if (/^(https?:|data:|blob:|\/api\/)/i.test(trimmed)) {
    return trimmed;
  }
  // Guard against raw unstaged OS paths (Windows drive, UNC, file://, or Unix absolute system/user dirs)
  if (/^(file:|\\\\|[A-Za-z]:[\\/]|\/(home|Users|tmp|var|opt|private|mnt|root|etc)\/)/i.test(trimmed)) {
    return "";
  }
  return staticFile(trimmed);
}

/**
 * Normalize speaker shape strictly enforcing:
 * - PiP layouts (pip_bottom_left / pip_bottom_center) NEVER trigger full-canvas mode ("full").
 * - "cutout" is ONLY allowed when real alpha channel exists (hasAlpha === true).
 */
export function normalizeSpeakerShape(
  layout: SpeakerLayout | "split",
  shape: SpeakerShape | undefined,
  hasAlpha: boolean
): SpeakerShape {
  const isPip = layout === "pip_bottom_left" || layout === "pip_bottom_center";
  let s: SpeakerShape | undefined = isPip && shape === "full" ? undefined : shape;

  if (s === "cutout" && !hasAlpha) {
    s = layout === "fullscreen" ? "full" : "rounded";
  }
  if (hasAlpha && s === "rounded" && layout !== "split") {
    s = "cutout";
  }

  if (!s) {
    if (hasAlpha && layout !== "split") return "cutout";
    if (layout === "fullscreen") return "full";
    if (isPip || layout === "custom") return "rounded";
    return "full";
  }
  return s;
}

/**
 * Find the active scene index at time `t` without ever flashing the final scene
 * (outro_cta) at frame 0 or across 1-frame inter-scene gaps.
 */
export function findActiveSceneIndex<T extends { start: number; end: number }>(
  scenes: T[] | undefined,
  t: number
): number {
  if (!scenes || scenes.length === 0) return -1;
  const exact = scenes.findIndex((s) => t >= s.start && t < s.end);
  if (exact >= 0) return exact;
  if (t < scenes[0].start) return 0;
  let best = 0;
  for (let i = 0; i < scenes.length; i++) {
    if (scenes[i].start <= t) {
      best = i;
    } else {
      break;
    }
  }
  return best;
}
