import React from "react";
import { interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import { FONT_STACK, MONO_STACK } from "../../theme";
import { VideoLabTheme } from "../types";

export const SpotlightFocus: React.FC<{
  kicker?: string;
  focusText: string;
  subPoints?: string[];
  startFrame: number;
  theme: VideoLabTheme;
}> = ({ kicker = "CORE INSIGHT", focusText, subPoints = [], startFrame, theme }) => {
  const frame = useCurrentFrame();
  const { fps, width, height } = useVideoConfig();
  const isPortrait = height > width;
  const local = Math.max(0, frame - startFrame);
  const pop = spring({ frame: local, fps, config: { damping: 14, stiffness: 150 } });
  const beamSweep = interpolate(local, [0, 35], [-18, 0], { extrapolateRight: "clamp" });

  return (
    <div
      style={{
        position: "relative",
        width: "94%",
        maxWidth: isPortrait ? 940 : 1220,
        borderRadius: 24,
        overflow: "hidden",
        background: `radial-gradient(circle at ${50 + beamSweep}% 28%, ${theme.accent}38 0%, rgba(11,15,25,0.96) 62%)`,
        border: `2px solid ${theme.accent}99`,
        padding: isPortrait ? "48px 36px" : "52px 60px",
        boxShadow: `0 28px 70px rgba(0,0,0,0.72), 0 0 48px ${theme.accent_soft}`,
        fontFamily: FONT_STACK,
        transform: `scale(${interpolate(pop, [0, 1], [0.92, 1])})`,
      }}
    >
      <div
        style={{
          display: "inline-block",
          fontFamily: MONO_STACK,
          fontSize: 16,
          fontWeight: 800,
          letterSpacing: 3,
          color: "#090A0D",
          backgroundColor: theme.accent,
          padding: "6px 16px",
          borderRadius: 999,
          marginBottom: 20,
        }}
      >
        ● {kicker}
      </div>
      <div
        style={{
          fontSize: isPortrait ? 64 : 76,
          fontWeight: 900,
          color: "#FFFFFF",
          lineHeight: 1.12,
          textShadow: `0 0 32px ${theme.accent}66`,
        }}
      >
        {focusText}
      </div>
      {subPoints.length > 0 && (
        <div
          style={{
            marginTop: 28,
            display: "flex",
            flexDirection: isPortrait ? "column" : "row",
            gap: 16,
          }}
        >
          {subPoints.slice(0, 3).map((pt, i) => {
            const pIn = spring({ frame: Math.max(0, local - 8 - i * 6), fps, config: { damping: 14, stiffness: 170 } });
            return (
              <div
                key={i}
                style={{
                  flex: 1,
                  background: "rgba(255,255,255,0.06)",
                  border: "1px solid rgba(255,255,255,0.16)",
                  borderRadius: 14,
                  padding: "16px 20px",
                  fontSize: isPortrait ? 26 : 23,
                  fontWeight: 700,
                  color: theme.text_primary,
                  opacity: pIn,
                  transform: `translateY(${interpolate(pIn, [0, 1], [18, 0])}px)`,
                }}
              >
                <span style={{ color: theme.accent, marginRight: 8 }}>✦</span>
                {pt}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
};
