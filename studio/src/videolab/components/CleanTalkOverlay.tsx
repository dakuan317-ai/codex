import React from "react";
import { AbsoluteFill, interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import { FONT_STACK, MONO_STACK } from "../../theme";
import { VideoLabTheme } from "../types";

/**
 * CleanTalkOverlay: Viral breathing talking-head shot (Iman Gadzhi / Ali Abdaal style).
 * Zero bulky full-width card covering the presenter — only a crisp, subtle 2-4 char
 * kinetic keyword accent floating cleanly in the upper-left / upper-right safe zone
 * synced to the exact millisecond the keyword is spoken.
 */
export const CleanTalkOverlay: React.FC<{
  keyword?: string;
  kicker?: string;
  anchor?: "top_left" | "top_right";
  triggerTime?: number;
  startSec: number;
  theme: VideoLabTheme;
}> = ({ keyword = "", kicker = "", anchor = "top_right", triggerTime, startSec, theme }) => {
  const frame = useCurrentFrame();
  const { fps, width, height } = useVideoConfig();
  const isPortrait = height > width;

  const cleanKw = (keyword || "").trim();
  if (!cleanKw) return null;

  const beatSec = triggerTime && triggerTime > startSec ? triggerTime : startSec + 0.25;
  const beatFrame = Math.round(beatSec * fps);
  const local = frame - beatFrame;
  if (local < 0) return null;

  const pop = spring({
    frame: local,
    fps,
    config: { damping: 15, stiffness: 220, mass: 0.7 },
  });
  const underlineW = interpolate(local, [4, 16], [0, 100], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });
  const opacity = interpolate(local, [0, 5], [0, 1], { extrapolateRight: "clamp" });
  const translateY = interpolate(pop, [0, 1], [18, 0]);
  const scale = interpolate(pop, [0, 1], [0.88, 1.0]);

  const alignRight = anchor === "top_right";

  return (
    <AbsoluteFill style={{ pointerEvents: "none" }}>
      <div
        style={{
          position: "absolute",
          top: isPortrait ? 210 : 118,
          left: alignRight ? undefined : isPortrait ? 52 : 76,
          right: alignRight ? (isPortrait ? 52 : 76) : undefined,
          opacity,
          transform: `translateY(${translateY}px) scale(${scale})`,
          transformOrigin: alignRight ? "right top" : "left top",
          display: "flex",
          flexDirection: "column",
          alignItems: alignRight ? "flex-end" : "flex-start",
          gap: 6,
        }}
      >
        {kicker && (
          <div
            style={{
              fontFamily: MONO_STACK,
              fontSize: isPortrait ? 18 : 15,
              fontWeight: 700,
              letterSpacing: 2,
              color: theme.accent,
              textShadow: "0 2px 10px rgba(0,0,0,0.85)",
            }}
          >
            {kicker}
          </div>
        )}
        <div
          style={{
            position: "relative",
            fontFamily: FONT_STACK,
            fontSize: isPortrait ? 60 : 54,
            fontWeight: 900,
            color: "#FFFFFF",
            letterSpacing: 2,
            lineHeight: 1.08,
            WebkitTextStroke: "2px rgba(8, 10, 16, 0.9)",
            paintOrder: "stroke fill",
            textShadow: "0 10px 28px rgba(0,0,0,0.78), 0 2px 4px rgba(0,0,0,0.95)",
            padding: "4px 6px",
          }}
        >
          {cleanKw}
          <div
            style={{
              position: "absolute",
              left: 4,
              bottom: -4,
              height: isPortrait ? 8 : 7,
              width: `${underlineW}%`,
              borderRadius: 4,
              background: `linear-gradient(90deg, ${theme.accent}, ${theme.accent}CC)`,
              boxShadow: `0 4px 16px ${theme.accent}88`,
            }}
          />
        </div>
      </div>
    </AbsoluteFill>
  );
};
