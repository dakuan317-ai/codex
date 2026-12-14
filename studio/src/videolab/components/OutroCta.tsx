import React from "react";
import { interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import { FONT_STACK, MONO_STACK } from "../../theme";
import { VideoLabTheme } from "../types";

export const OutroCta: React.FC<{
  title: string;
  subtitle?: string;
  ctaMain?: string;
  tags?: string[];
  handle?: string;
  startFrame: number;
  theme: VideoLabTheme;
}> = ({
  title,
  subtitle = "",
  ctaMain = "点赞 · 收藏 · 关注不迷路",
  tags = [],
  handle = "@CREATOR",
  startFrame,
  theme,
}) => {
  const frame = useCurrentFrame();
  const { fps, width, height } = useVideoConfig();
  const isPortrait = height > width;
  const local = Math.max(0, frame - startFrame);
  const pop = spring({ frame: local, fps, config: { damping: 12, stiffness: 160 } });

  return (
    <div
      style={{
        width: "92%",
        maxWidth: isPortrait ? 900 : 1140,
        borderRadius: 26,
        background: `linear-gradient(145deg, ${theme.bg_card}, #090A0D)`,
        border: `3px solid ${theme.accent}`,
        padding: isPortrait ? "52px 36px" : "56px 64px",
        textAlign: "center",
        boxShadow: `0 32px 72px rgba(0,0,0,0.75), 0 0 42px ${theme.accent_soft}`,
        fontFamily: FONT_STACK,
        transform: `scale(${interpolate(pop, [0, 1], [0.88, 1])})`,
      }}
    >
      <div style={{ fontFamily: MONO_STACK, fontSize: 20, fontWeight: 800, color: theme.accent, letterSpacing: 4, marginBottom: 14 }}>
        {handle}
      </div>
      <div
        style={{
          fontSize:
            title.length > 10
              ? isPortrait
                ? 54
                : 58
              : isPortrait
                ? 66
                : 70,
          fontWeight: 900,
          color: "#FFFFFF",
          lineHeight: 1.18,
          textWrap: "balance",
          wordBreak: "keep-all",
        }}
      >
        {title}
      </div>
      {subtitle && (
        <div style={{ marginTop: 16, fontSize: isPortrait ? 32 : 30, color: theme.text_muted, fontWeight: 700 }}>
          {subtitle}
        </div>
      )}
      <div
        style={{
          display: "inline-block",
          marginTop: 32,
          backgroundColor: theme.accent,
          color: "#090A0D",
          fontSize: isPortrait ? 34 : 34,
          fontWeight: 900,
          padding: "16px 42px",
          borderRadius: 999,
          boxShadow: `0 12px 32px ${theme.accent_soft}`,
        }}
      >
        {ctaMain}
      </div>
      {tags && tags.filter((tg) => String(tg || "").trim()).length > 0 && (
        <div style={{ marginTop: 28, display: "flex", justifyContent: "center", flexWrap: "wrap", gap: 12 }}>
          {tags
            .map((tg) => String(tg || "").trim().replace(/^#+/, ""))
            .filter(Boolean)
            .map((tg, i) => (
              <span
                key={i}
                style={{
                  fontFamily: MONO_STACK,
                  fontSize: 18,
                  color: "#E2E8F0",
                  background: "rgba(255,255,255,0.08)",
                  border: "1px solid rgba(255,255,255,0.18)",
                  borderRadius: 999,
                  padding: "6px 18px",
                }}
              >
                #{tg}
              </span>
            ))}
        </div>
      )}
    </div>
  );
};
