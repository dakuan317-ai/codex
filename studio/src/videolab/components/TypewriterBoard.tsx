import React from "react";
import { interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import { FONT_STACK, MONO_STACK } from "../../theme";
import { VideoLabTheme } from "../types";

/**
 * TypewriterBoard: Ray / 小Lin说 viral Typewriter B-roll board.
 * Clean dark editorial blackboard with character-by-character typewriter reveal,
 * blinking accent cursor, and smooth highlighter sweep on the salient keyword.
 */
export const TypewriterBoard: React.FC<{
  header?: string;
  lines: string[];
  highlight?: string;
  footer?: string;
  startFrame: number;
  theme: VideoLabTheme;
}> = ({ header = "KEY TAKEAWAY", lines = [], highlight = "", footer = "", startFrame, theme }) => {
  const frame = useCurrentFrame();
  const { fps, width, height } = useVideoConfig();
  const isPortrait = height > width;
  const local = Math.max(0, frame - startFrame);

  const safeLines = lines.length > 0 ? lines.slice(0, 3) : ["核心观点提炼"];
  const totalChars = safeLines.reduce((acc, s) => acc + s.length, 0) || 1;
  // Crisp natural typing pace (~20-26 chars/sec)
  const charsShown = Math.min(totalChars, Math.floor(local * (24 / Math.max(1, fps)) + 1));

  const cardIn = spring({
    frame: local,
    fps,
    config: { damping: 18, stiffness: 160 },
  });
  const cursorVisible = Math.floor(local / Math.max(1, Math.round(fps * 0.28))) % 2 === 0;
  const hlSweep = interpolate(local, [Math.min(28, totalChars), Math.min(42, totalChars + 14)], [0, 100], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });

  let remaining = charsShown;

  return (
    <div
      style={{
        width: isPortrait ? 940 : 1080,
        maxWidth: "94%",
        borderRadius: 22,
        background: "linear-gradient(155deg, rgba(16, 19, 28, 0.94) 0%, rgba(10, 12, 18, 0.97) 100%)",
        border: `1.5px solid rgba(255, 255, 255, 0.14)`,
        boxShadow: `0 28px 70px rgba(0, 0, 0, 0.72), 0 0 0 1px ${theme.accent}22`,
        padding: isPortrait ? "34px 36px" : "34px 44px",
        transform: `translateY(${interpolate(cardIn, [0, 1], [24, 0])}px) scale(${interpolate(cardIn, [0, 1], [0.96, 1])})`,
        opacity: interpolate(local, [0, 6], [0, 1], { extrapolateRight: "clamp" }),
        position: "relative",
        overflow: "hidden",
      }}
    >
      {/* Subtle top editorial hairline */}
      <div
        style={{
          position: "absolute",
          top: 0,
          left: 0,
          right: 0,
          height: 4,
          background: `linear-gradient(90deg, ${theme.accent}, ${theme.accent}33, transparent)`,
        }}
      />

      {/* Minimal Header */}
      <div
        style={{
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
          marginBottom: 24,
          fontFamily: MONO_STACK,
          fontSize: isPortrait ? 18 : 16,
          color: theme.text_muted,
          letterSpacing: 1.8,
        }}
      >
        <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
          <span style={{ width: 9, height: 9, borderRadius: "50%", backgroundColor: theme.accent }} />
          <span>{header}</span>
        </div>
        <span style={{ color: `${theme.accent}CC`, fontWeight: 700 }}>LIVE NOTE</span>
      </div>

      {/* Typewriter Lines */}
      <div style={{ display: "flex", flexDirection: "column", gap: isPortrait ? 18 : 14 }}>
        {safeLines.map((line, li) => {
          const take = Math.max(0, Math.min(line.length, remaining));
          const shown = line.slice(0, take);
          const isCurrentLine = remaining >= 0 && remaining <= line.length && (remaining < line.length || li === safeLines.length - 1);
          remaining -= line.length;

          const hl = (highlight || "").trim();
          const hlIdx = hl && shown.includes(hl) ? shown.indexOf(hl) : -1;

          return (
            <div
              key={li}
              style={{
                fontFamily: FONT_STACK,
                fontSize: isPortrait ? (li === 0 ? 48 : 38) : li === 0 ? 44 : 34,
                fontWeight: li === 0 ? 900 : 700,
                lineHeight: 1.32,
                color: li === 0 ? "#F8FAFC" : "#CBD5E1",
                minHeight: isPortrait ? 60 : 48,
                letterSpacing: 1,
              }}
            >
              {hlIdx >= 0 ? (
                <>
                  <span>{shown.slice(0, hlIdx)}</span>
                  <span
                    style={{
                      position: "relative",
                      color: hlSweep > 55 ? "#090A0D" : theme.accent,
                      background: `linear-gradient(90deg, ${theme.accent} ${hlSweep}%, ${theme.accent}24 ${hlSweep}%)`,
                      borderBottom: `3px solid ${theme.accent}`,
                      padding: "2px 10px",
                      borderRadius: 6,
                      fontWeight: 900,
                      textShadow: hlSweep > 55 ? "none" : `0 0 18px ${theme.accent}66`,
                    }}
                  >
                    {shown.slice(hlIdx, hlIdx + hl.length)}
                  </span>
                  <span>{shown.slice(hlIdx + hl.length)}</span>
                </>
              ) : (
                <span>{shown}</span>
              )}
              {isCurrentLine && (
                <span
                  style={{
                    display: "inline-block",
                    width: 4,
                    height: isPortrait ? 44 : 38,
                    backgroundColor: theme.accent,
                    marginLeft: 6,
                    verticalAlign: "middle",
                    opacity: cursorVisible ? 1 : 0,
                  }}
                />
              )}
            </div>
          );
        })}
      </div>

      {footer && (
        <div
          style={{
            marginTop: 26,
            paddingTop: 16,
            borderTop: "1px solid rgba(255,255,255,0.1)",
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
            fontFamily: MONO_STACK,
            fontSize: isPortrait ? 18 : 15,
            color: theme.accent,
            fontWeight: 700,
          }}
        >
          <span>{footer}</span>
          <span style={{ color: theme.text_muted, fontWeight: 500 }}>TYPEWRITER // PRO</span>
        </div>
      )}
    </div>
  );
};
