import React from "react";
import { AbsoluteFill, interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import { FONT_STACK, MONO_STACK } from "../theme";
import { ThemeSpec } from "../types";

export const BehindHeadTitle: React.FC<{
  bigText: string;
  kicker?: string;
  theme: ThemeSpec;
  startFrame: number;
  hasAlpha: boolean;
}> = ({ bigText, kicker = "KEY INSIGHT", theme, startFrame, hasAlpha }) => {
  const frame = useCurrentFrame();
  const { fps, width, height } = useVideoConfig();
  const isPortrait = height > width;
  const local = Math.max(0, frame - startFrame);

  const s = spring({ frame: local, fps, config: { damping: 14, stiffness: 120 } });
  const translateY = interpolate(s, [0, 1], [40, 0]);
  const opacity = interpolate(local, [0, 8], [0, 1], { extrapolateRight: "clamp" });
  const lineW = interpolate(local, [4, 24], [0, 100], { extrapolateRight: "clamp" });

  // ~1/6 of frame height for strong visual punch
  const fontSize = isPortrait ? 154 : Math.round(height / 5.8);

  return (
    <AbsoluteFill
      style={{
        alignItems: "center",
        justifyContent: "flex-start",
        paddingTop: isPortrait ? 230 : hasAlpha ? 105 : 72,
        pointerEvents: "none",
      }}
    >
      <div
        style={{
          display: "flex",
          flexDirection: "column",
          alignItems: "center",
          opacity,
          transform: `translateY(${translateY}px)`,
        }}
      >
        <div
          style={{
            fontFamily: MONO_STACK,
            fontSize: isPortrait ? 20 : 16,
            letterSpacing: 4,
            color: theme.accent,
            marginBottom: 8,
            textTransform: "uppercase",
          }}
        >
          {kicker}
        </div>
        <div
          style={{
            fontFamily: FONT_STACK,
            fontSize,
            fontWeight: 900,
            lineHeight: 1.05,
            letterSpacing: isPortrait ? 4 : 8,
            textAlign: "center",
            background: `linear-gradient(180deg, #FFFFFF 35%, ${theme.accent} 100%)`,
            WebkitBackgroundClip: "text",
            WebkitTextFillColor: "transparent",
            filter: "drop-shadow(0 12px 32px rgba(0,0,0,0.8))",
            padding: "0 36px",
          }}
        >
          {bigText}
        </div>
        <div
          style={{
            marginTop: 12,
            height: 5,
            width: `${lineW}%`,
            maxWidth: isPortrait ? 420 : 520,
            borderRadius: 99,
            backgroundColor: theme.accent,
            boxShadow: `0 0 18px ${theme.accent}`,
          }}
        />
      </div>
    </AbsoluteFill>
  );
};
