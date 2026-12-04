import React from "react";
import { AbsoluteFill, interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import { FONT_STACK, MONO_STACK } from "../theme";
import { ThemeSpec } from "../types";

export const OpenerWall: React.FC<{
  title: string;
  subtitle: string;
  cards: string[];
  sticker?: string;
  theme: ThemeSpec;
  startFrame: number;
}> = ({ title, subtitle, cards, sticker = "同款包装效果", theme, startFrame }) => {
  const frame = useCurrentFrame();
  const { fps, width, height } = useVideoConfig();
  const isPortrait = height > width;
  const local = Math.max(0, frame - startFrame);

  // Fast 0.5s title reveal per distilled rule #1
  const titleSpring = spring({ frame: local, fps, config: { damping: 14, stiffness: 160 } });
  const stickerSpring = spring({ frame: Math.max(0, local - 18), fps, config: { damping: 12, stiffness: 180 } });
  const drift = interpolate(local, [0, 120], [0, -35]);

  const cardList = cards.length >= 4 ? cards : ["0.6s 首屏大标题", "卡片撑起节奏", "单强调色规范", "结构化输出"];

  return (
    <AbsoluteFill style={{ overflow: "hidden", fontFamily: FONT_STACK }}>
      {/* Tilted perspective preview card wall in right/background */}
      <div
        style={{
          position: "absolute",
          right: isPortrait ? -80 : -60,
          top: isPortrait ? 420 : 90,
          width: isPortrait ? 920 : 1080,
          display: "grid",
          gridTemplateColumns: "1fr 1fr",
          gap: 24,
          transform: `perspective(1200px) rotateY(-14deg) rotateX(6deg) translateY(${drift}px)`,
          opacity: 0.78,
        }}
      >
        {cardList.slice(0, 6).map((label, idx) => (
          <div
            key={idx}
            style={{
              background: "linear-gradient(145deg, rgba(28,32,44,0.92), rgba(15,17,23,0.95))",
              border: `1px solid ${idx % 2 === 0 ? theme.accent + "66" : "rgba(255,255,255,0.12)"}`,
              borderRadius: 18,
              padding: "24px 26px",
              boxShadow: "0 20px 50px rgba(0,0,0,0.55)",
            }}
          >
            <div
              style={{
                display: "flex",
                justifyContent: "space-between",
                fontFamily: MONO_STACK,
                fontSize: 13,
                color: theme.accent,
                marginBottom: 14,
              }}
            >
              <span>● PLAYBACK · 0{idx + 1}</span>
              <span>READY</span>
            </div>
            <div
              style={{
                fontSize: isPortrait ? 30 : 28,
                fontWeight: 800,
                color: theme.text_primary,
                lineHeight: 1.3,
              }}
            >
              {label}
            </div>
            <div
              style={{
                marginTop: 18,
                height: 6,
                width: `${55 + (idx % 3) * 15}%`,
                borderRadius: 4,
                background: idx % 2 === 0 ? theme.accent : "rgba(255,255,255,0.18)",
              }}
            />
          </div>
        ))}
      </div>

      {/* Left gradient scrim so foreground title always pops */}
      <div
        style={{
          position: "absolute",
          inset: 0,
          background: isPortrait
            ? "linear-gradient(180deg, rgba(9,10,13,0.95) 0%, rgba(9,10,13,0.6) 52%, rgba(9,10,13,0.92) 100%)"
            : "linear-gradient(90deg, rgba(9,10,13,0.96) 0%, rgba(9,10,13,0.82) 48%, rgba(9,10,13,0.22) 100%)",
        }}
      />

      {/* Giant 0.5s Opener Headline */}
      <div
        style={{
          position: "absolute",
          top: isPortrait ? 165 : 155,
          left: isPortrait ? 56 : 78,
          maxWidth: isPortrait ? 960 : 940,
          transform: `translateY(${interpolate(titleSpring, [0, 1], [36, 0])}px) scale(${interpolate(
            titleSpring,
            [0, 1],
            [0.95, 1]
          )})`,
          opacity: interpolate(local, [0, 6], [0, 1], { extrapolateRight: "clamp" }),
        }}
      >
        <div
          style={{
            fontSize: isPortrait ? 104 : 112,
            fontWeight: 900,
            color: theme.text_primary,
            lineHeight: 1.08,
            letterSpacing: 2,
            textShadow: "0 12px 32px rgba(0,0,0,0.85)",
          }}
        >
          {title}
        </div>
        {subtitle && (
          <div
            style={{
              marginTop: 18,
              fontSize: isPortrait ? 44 : 46,
              fontWeight: 800,
              color: theme.accent,
              lineHeight: 1.25,
            }}
          >
            {subtitle}
          </div>
        )}
      </div>

      {/* Sticker Callout Badge */}
      <div
        style={{
          position: "absolute",
          right: isPortrait ? 80 : 180,
          bottom: isPortrait ? 650 : 210,
          transform: `rotate(-4deg) scale(${stickerSpring})`,
          backgroundColor: theme.accent,
          color: "#090A0D",
          fontWeight: 900,
          fontSize: isPortrait ? 34 : 36,
          padding: "14px 28px",
          borderRadius: 12,
          boxShadow: `0 16px 38px rgba(0,0,0,0.6), 0 0 28px ${theme.accent_soft}`,
          border: "3px solid #FFFFFF",
        }}
      >
        {sticker}
      </div>
    </AbsoluteFill>
  );
};
