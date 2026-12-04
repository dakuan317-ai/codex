import React from "react";
import { interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import { FONT_STACK, MONO_STACK } from "../theme";
import { ThemeSpec } from "../types";

export const StatCounter: React.FC<{
  value: number;
  suffix?: string;
  unit?: string;
  kicker?: string;
  subtitle?: string;
  theme: ThemeSpec;
  startFrame: number;
}> = ({ value, suffix = "+", unit = "", kicker = "KEY METRIC", subtitle = "", theme, startFrame }) => {
  const frame = useCurrentFrame();
  const { fps, width, height } = useVideoConfig();
  const isPortrait = height > width;
  const local = Math.max(0, frame - startFrame);

  const s = spring({ frame: local, fps, config: { damping: 14, stiffness: 120 } });
  const prog = interpolate(local, [4, 40], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  const eased = 1 - Math.pow(1 - prog, 3);
  const current = Number.isInteger(value) ? Math.round(value * eased) : (value * eased).toFixed(1);

  return (
    <div
      style={{
        display: "flex",
        flexDirection: "column",
        alignItems: "center",
        justifyContent: "center",
        textAlign: "center",
        fontFamily: FONT_STACK,
        transform: `scale(${interpolate(s, [0, 1], [0.88, 1])})`,
      }}
    >
      <div
        style={{
          fontFamily: MONO_STACK,
          fontSize: isPortrait ? 22 : 18,
          letterSpacing: 4,
          color: theme.text_muted,
          marginBottom: 16,
        }}
      >
        {kicker}
      </div>

      <div
        style={{
          display: "flex",
          alignItems: "baseline",
          gap: 14,
        }}
      >
        <span
          style={{
            fontSize: isPortrait ? 168 : 186,
            fontWeight: 900,
            lineHeight: 1,
            color: theme.accent,
            textShadow: `0 0 42px ${theme.accent_soft}, 0 12px 30px rgba(0,0,0,0.8)`,
            fontVariantNumeric: "tabular-nums",
          }}
        >
          {current}
          {suffix}
        </span>
        {unit && (
          <span
            style={{
              fontSize: isPortrait ? 46 : 48,
              fontWeight: 800,
              color: theme.text_primary,
            }}
          >
            {unit}
          </span>
        )}
      </div>

      {subtitle && (
        <div
          style={{
            marginTop: 22,
            padding: "8px 22px",
            borderRadius: 999,
            border: `1px solid ${theme.accent}66`,
            backgroundColor: theme.accent_soft,
            color: theme.text_primary,
            fontSize: isPortrait ? 24 : 22,
            fontWeight: 600,
          }}
        >
          {subtitle}
        </div>
      )}
    </div>
  );
};
