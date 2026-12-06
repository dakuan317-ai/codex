import React from "react";
import { AbsoluteFill, interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import { FONT_STACK, MONO_STACK, SERIF_STACK } from "../../theme";
import { VideoLabTheme } from "../types";

export const ChapterImpact: React.FC<{
  chapterNum: string;
  chapterTitle: string;
  kicker?: string;
  startFrame: number;
  theme: VideoLabTheme;
}> = ({ chapterNum, chapterTitle, kicker = "CHAPTER", startFrame, theme }) => {
  const frame = useCurrentFrame();
  const { fps, width, height } = useVideoConfig();
  const isPortrait = height > width;
  const local = Math.max(0, frame - startFrame);

  const slam = spring({ frame: local, fps, config: { damping: 11, stiffness: 220 } });
  const scale = interpolate(slam, [0, 1], [1.45, 1.0]);
  const barW = interpolate(local, [4, 20], [0, 100], { extrapolateRight: "clamp" });

  return (
    <AbsoluteFill
      style={{
        backgroundColor: theme.danger,
        backgroundImage:
          "radial-gradient(rgba(15, 23, 42, 0.2) 2px, transparent 2px)",
        backgroundSize: "16px 16px",
        alignItems: "center",
        justifyContent: "center",
        fontFamily: FONT_STACK,
      }}
    >
      <div
        style={{
          display: "flex",
          flexDirection: "column",
          alignItems: "center",
          transform: `scale(${scale})`,
        }}
      >
        <div
          style={{
            fontFamily: MONO_STACK,
            fontSize: isPortrait ? 28 : 24,
            fontWeight: 900,
            letterSpacing: 8,
            color: "#0F172A",
            backgroundColor: theme.accent,
            padding: "8px 26px",
            borderRadius: 6,
            border: "3px solid #0F172A",
            marginBottom: 16,
          }}
        >
          {kicker}
        </div>
        <div
          style={{
            fontSize: isPortrait ? 280 : 320,
            fontWeight: 900,
            lineHeight: 0.9,
            color: "#FFFFFF",
            textShadow: "12px 12px 0px #0F172A",
            letterSpacing: -6,
            fontVariantNumeric: "tabular-nums",
          }}
        >
          {chapterNum}
        </div>
        <div
          style={{
            marginTop: 22,
            fontFamily: SERIF_STACK,
            fontSize: isPortrait ? 64 : 72,
            fontWeight: 900,
            color: "#FAF7F0",
            letterSpacing: 4,
            textShadow: "0 8px 24px rgba(0,0,0,0.45)",
          }}
        >
          {chapterTitle}
        </div>
        <div
          style={{
            marginTop: 24,
            height: 8,
            width: `${barW}%`,
            maxWidth: 520,
            backgroundColor: theme.accent,
            border: "2px solid #0F172A",
          }}
        />
      </div>
    </AbsoluteFill>
  );
};
