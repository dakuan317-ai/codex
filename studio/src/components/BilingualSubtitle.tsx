import React from "react";
import { AbsoluteFill, interpolate, useCurrentFrame, useVideoConfig } from "remotion";
import { FONT_STACK } from "../theme";
import { SubtitleCue, ThemeSpec } from "../types";

const renderHighlightedText = (text: string, highlights: string[], accent: string) => {
  if (!highlights || highlights.length === 0) return text;
  const escaped = highlights.filter(Boolean).map((h) => h.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"));
  if (escaped.length === 0) return text;
  const regex = new RegExp(`(${escaped.join("|")})`, "gi");
  const parts = text.split(regex);
  return parts.map((part, i) => {
    const isHit = highlights.some((h) => h.toLowerCase() === part.toLowerCase());
    return isHit ? (
      <span key={i} style={{ color: accent, fontWeight: 900 }}>
        {part}
      </span>
    ) : (
      <span key={i}>{part}</span>
    );
  });
};

export const BilingualSubtitle: React.FC<{
  subtitles: SubtitleCue[];
  theme: ThemeSpec;
}> = ({ subtitles, theme }) => {
  const frame = useCurrentFrame();
  const { fps, width, height } = useVideoConfig();
  const isPortrait = height > width;
  const t = frame / fps;

  const cue = subtitles.find((s) => t >= s.start && t <= s.end);
  if (!cue) return null;

  const localFrames = (t - cue.start) * fps;
  const opacity = interpolate(localFrames, [0, 4], [0, 1], { extrapolateRight: "clamp" });

  return (
    <AbsoluteFill
      style={{
        justifyContent: "flex-end",
        alignItems: "center",
        paddingBottom: isPortrait ? 105 : 44,
        paddingLeft: isPortrait ? 48 : 390,
        paddingRight: isPortrait ? 48 : 160,
        pointerEvents: "none",
        fontFamily: FONT_STACK,
      }}
    >
      <div
        style={{
          textAlign: "center",
          opacity,
          maxWidth: isPortrait ? 980 : 1280,
        }}
      >
        <div
          style={{
            fontSize: isPortrait ? 46 : 40,
            fontWeight: 800,
            color: "#FFFFFF",
            lineHeight: 1.32,
            letterSpacing: 1,
            textShadow:
              "0 3px 10px rgba(0,0,0,0.95), 0 0 4px rgba(0,0,0,0.9), 2px 2px 0 rgba(0,0,0,0.85)",
          }}
        >
          {renderHighlightedText(cue.zh, cue.highlights, theme.accent)}
        </div>
        {cue.en && (
          <div
            style={{
              marginTop: 6,
              fontSize: isPortrait ? 24 : 21,
              fontWeight: 500,
              color: "rgba(229, 231, 235, 0.84)",
              textShadow: "0 2px 6px rgba(0,0,0,0.95)",
              letterSpacing: 0.4,
            }}
          >
            {cue.en}
          </div>
        )}
      </div>
    </AbsoluteFill>
  );
};
