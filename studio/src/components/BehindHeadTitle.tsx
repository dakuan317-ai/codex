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

  const cleanText = String(bigText || "").trim() || "KEY INSIGHT";
  const charLen = cleanText.length;

  // P1-24: Position portrait non-alpha title in upper safe band (above speaker face) and dynamically scale font size for long titles.
  const baseLandscape = Math.round(height / 5.8);
  const fontSize = isPortrait
    ? hasAlpha
      ? charLen <= 4
        ? 148
        : charLen <= 8
          ? 112
          : charLen <= 12
            ? 84
            : 66
      : charLen <= 4
        ? 102
        : charLen <= 8
          ? 78
          : charLen <= 12
            ? 62
            : 50
    : charLen <= 6
      ? baseLandscape
      : charLen <= 10
        ? Math.round(baseLandscape * 0.78)
        : charLen <= 16
          ? Math.round(baseLandscape * 0.6)
          : Math.round(baseLandscape * 0.48);

  const letterSpacing = charLen > 8 ? (isPortrait ? 2 : 3) : isPortrait ? 4 : 8;
  const topPad = isPortrait ? (hasAlpha ? 220 : 112) : hasAlpha ? 105 : 68;

  return (
    <AbsoluteFill
      style={{
        alignItems: "center",
        justifyContent: "flex-start",
        paddingTop: topPad,
        pointerEvents: "none",
      }}
    >
      <div
        style={{
          display: "flex",
          flexDirection: "column",
          alignItems: "center",
          maxWidth: isPortrait ? "92%" : "90%",
          opacity,
          transform: `translateY(${translateY}px)`,
        }}
      >
        {kicker && (
          <div
            style={{
              fontFamily: MONO_STACK,
              fontSize: isPortrait ? 18 : 16,
              letterSpacing: 4,
              color: theme.accent,
              marginBottom: 6,
              textTransform: "uppercase",
              textShadow: "0 2px 10px rgba(0,0,0,0.85)",
            }}
          >
            {kicker}
          </div>
        )}
        <div
          style={{
            fontFamily: FONT_STACK,
            fontSize,
            fontWeight: 900,
            lineHeight: 1.08,
            letterSpacing,
            textAlign: "center",
            maxWidth: "100%",
            overflowWrap: "anywhere",
            wordBreak: "break-word",
            textWrap: "balance",
            display: "-webkit-box",
            WebkitLineClamp: isPortrait && !hasAlpha ? 2 : 3,
            WebkitBoxOrient: "vertical",
            overflow: "hidden",
            background: `linear-gradient(180deg, #FFFFFF 35%, ${theme.accent} 100%)`,
            WebkitBackgroundClip: "text",
            WebkitTextFillColor: "transparent",
            filter: "drop-shadow(0 12px 32px rgba(0,0,0,0.85))",
            padding: "0 28px",
          }}
        >
          {cleanText}
        </div>
        <div
          style={{
            marginTop: 10,
            height: 5,
            width: `${lineW}%`,
            maxWidth: isPortrait ? 380 : 520,
            borderRadius: 99,
            backgroundColor: theme.accent,
            boxShadow: `0 0 18px ${theme.accent}`,
          }}
        />
      </div>
    </AbsoluteFill>
  );
};
