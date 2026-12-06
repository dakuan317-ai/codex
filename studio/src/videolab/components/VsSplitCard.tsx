import React from "react";
import { interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import { FONT_STACK, MONO_STACK } from "../../theme";
import { VideoLabTheme } from "../types";

export const VsSplitCard: React.FC<{
  title: string;
  leftTitle: string;
  leftDesc: string;
  rightTitle: string;
  rightDesc: string;
  vsText?: string;
  startFrame: number;
  theme: VideoLabTheme;
}> = ({
  title,
  leftTitle,
  leftDesc,
  rightTitle,
  rightDesc,
  vsText = "VS",
  startFrame,
  theme,
}) => {
  const frame = useCurrentFrame();
  const { fps, width, height } = useVideoConfig();
  const isPortrait = height > width;
  const local = Math.max(0, frame - startFrame);

  const leftIn = spring({ frame: local, fps, config: { damping: 14, stiffness: 150 } });
  const rightIn = spring({ frame: Math.max(0, local - 6), fps, config: { damping: 14, stiffness: 150 } });
  const vsIn = spring({ frame: Math.max(0, local - 10), fps, config: { damping: 10, stiffness: 240 } });

  return (
    <div
      style={{
        position: "relative",
        width: "96%",
        maxWidth: isPortrait ? 960 : 1260,
        display: "flex",
        flexDirection: isPortrait ? "column" : "row",
        gap: isPortrait ? 28 : 32,
        alignItems: "stretch",
        fontFamily: FONT_STACK,
      }}
    >
      {/* Left / Top tilted dark card */}
      <div
        style={{
          flex: 1,
          backgroundColor: "#0F172A",
          border: `3px solid ${theme.danger}`,
          borderRadius: 18,
          padding: isPortrait ? "34px 30px" : "42px 36px",
          transform: `translateX(${interpolate(leftIn, [0, 1], [-80, 0])}px) rotate(-2deg)`,
          boxShadow: "0 24px 50px rgba(0,0,0,0.65)",
        }}
      >
        <div
          style={{
            fontFamily: MONO_STACK,
            fontSize: 16,
            fontWeight: 800,
            color: theme.danger,
            letterSpacing: 2,
            marginBottom: 14,
          }}
        >
          ● BEFORE / OLD WAY
        </div>
        <div style={{ fontSize: isPortrait ? 48 : 50, fontWeight: 900, color: "#FFFFFF", lineHeight: 1.15 }}>
          {leftTitle}
        </div>
        <div style={{ marginTop: 16, fontSize: isPortrait ? 26 : 24, color: "#CBD5E1", lineHeight: 1.4 }}>
          {leftDesc}
        </div>
      </div>

      {/* Right / Bottom tilted accent card */}
      <div
        style={{
          flex: 1,
          backgroundColor: theme.accent,
          color: "#0F172A",
          border: "4px solid #FFFFFF",
          borderRadius: 18,
          padding: isPortrait ? "34px 30px" : "42px 36px",
          transform: `translateX(${interpolate(rightIn, [0, 1], [80, 0])}px) rotate(2deg)`,
          boxShadow: `0 24px 54px rgba(0,0,0,0.65), 0 0 36px ${theme.accent_soft}`,
        }}
      >
        <div
          style={{
            fontFamily: MONO_STACK,
            fontSize: 16,
            fontWeight: 900,
            color: "#0F172A",
            letterSpacing: 2,
            marginBottom: 14,
          }}
        >
          ★ AFTER / BETTER WAY
        </div>
        <div style={{ fontSize: isPortrait ? 48 : 50, fontWeight: 900, color: "#0F172A", lineHeight: 1.15 }}>
          {rightTitle}
        </div>
        <div style={{ marginTop: 16, fontSize: isPortrait ? 26 : 24, fontWeight: 700, color: "#1E293B", lineHeight: 1.4 }}>
          {rightDesc}
        </div>
      </div>

      {/* Center VS Blast Badge */}
      <div
        style={{
          position: "absolute",
          left: "50%",
          top: "50%",
          transform: `translate(-50%, -50%) scale(${interpolate(vsIn, [0, 1], [0.1, 1])}) rotate(-6deg)`,
          width: isPortrait ? 116 : 124,
          height: isPortrait ? 116 : 124,
          borderRadius: "50%",
          backgroundColor: theme.danger,
          border: "6px solid #FFFFFF",
          display: "flex",
          alignItems: "center",
          justifyContent: "center",
          fontSize: 48,
          fontWeight: 900,
          fontStyle: "italic",
          color: "#FFFFFF",
          boxShadow: "0 18px 46px rgba(0,0,0,0.75)",
          zIndex: 5,
        }}
      >
        {vsText}
      </div>

      {title && (
        <div
          style={{
            position: "absolute",
            top: -54,
            left: 8,
            fontFamily: MONO_STACK,
            fontSize: 20,
            fontWeight: 800,
            color: theme.accent,
            letterSpacing: 2,
          }}
        >
          {title}
        </div>
      )}
    </div>
  );
};
