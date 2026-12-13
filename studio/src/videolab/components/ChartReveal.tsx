import React from "react";
import { interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import { FONT_STACK, MONO_STACK } from "../../theme";
import { VideoLabTheme } from "../types";

export const ChartReveal: React.FC<{
  title: string;
  bars?: Array<{ label: string; value: number }>;
  unit?: string;
  highlightLabel?: string;
  startFrame: number;
  theme: VideoLabTheme;
}> = ({
  title,
  bars = [
    { label: "传统", value: 24 },
    { label: "粗剪", value: 48 },
    { label: "卡点", value: 74 },
    { label: "杂志风", value: 96 },
  ],
  unit = "%",
  highlightLabel = "+291% 提升",
  startFrame,
  theme,
}) => {
  const frame = useCurrentFrame();
  const { fps, width, height } = useVideoConfig();
  const isPortrait = height > width;
  const local = Math.max(0, frame - startFrame);
  const safeBars = bars.length > 0 ? bars : [{ label: "数据", value: 100 }];
  const maxVal = Math.max(...safeBars.map((b) => Math.abs(b.value)), 1);
  let maxIdx = safeBars.length - 1;
  let bestV = -Infinity;
  safeBars.forEach((b, idx) => {
    if (b.value >= bestV) {
      bestV = b.value;
      maxIdx = idx;
    }
  });

  return (
    <div
      style={{
        width: "94%",
        maxWidth: isPortrait ? 940 : 1220,
        borderRadius: 22,
        backgroundColor: "rgba(15,23,42,0.92)",
        border: `2px solid ${theme.accent}66`,
        padding: isPortrait ? "34px 28px" : "38px 46px",
        boxShadow: "0 26px 60px rgba(0,0,0,0.68)",
        fontFamily: FONT_STACK,
      }}
    >
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 16, marginBottom: 24 }}>
        <div style={{ fontSize: isPortrait ? 40 : 44, fontWeight: 900, color: "#FFFFFF", lineHeight: 1.15 }}>{title}</div>
        <div
          style={{
            backgroundColor: theme.danger,
            color: "#FFFFFF",
            fontFamily: MONO_STACK,
            fontWeight: 900,
            fontSize: 22,
            padding: "8px 18px",
            borderRadius: 10,
            flexShrink: 0,
          }}
        >
          {highlightLabel}
        </div>
      </div>

      <div style={{ display: "flex", alignItems: "flex-end", gap: isPortrait ? 20 : 34, height: isPortrait ? 380 : 340, paddingTop: 12 }}>
        {safeBars.map((b, i) => {
          const sp = spring({ frame: Math.max(0, local - i * 5), fps, config: { damping: 13, stiffness: 130 } });
          const pct = Math.min(100, Math.max(8, (Math.max(0, b.value) / maxVal) * 100 * sp));
          const isTop = i === maxIdx;
          return (
            <div key={i} style={{ flex: 1, height: "100%", display: "flex", flexDirection: "column", justifyContent: "flex-end", alignItems: "center" }}>
              <div
                style={{
                  fontFamily: MONO_STACK,
                  fontSize: isPortrait ? 28 : 30,
                  fontWeight: 900,
                  color: isTop ? theme.accent : "#E2E8F0",
                  marginBottom: 8,
                  fontVariantNumeric: "tabular-nums",
                  flexShrink: 0,
                }}
              >
                {Math.round(b.value * sp)}
                {unit}
              </div>
              <div style={{ width: "100%", flex: 1, display: "flex", alignItems: "flex-end", minHeight: 0 }}>
                <div
                  style={{
                    width: "100%",
                    height: `${pct}%`,
                    borderRadius: "14px 14px 4px 4px",
                    background: isTop
                      ? `linear-gradient(180deg, ${theme.accent} 0%, ${theme.danger} 100%)`
                      : "linear-gradient(180deg, rgba(148,163,184,0.55) 0%, rgba(51,65,85,0.4) 100%)",
                    border: isTop ? "3px solid #FFFFFF" : "1px solid rgba(255,255,255,0.14)",
                    boxShadow: isTop ? `0 0 32px ${theme.accent_soft}` : "none",
                  }}
                />
              </div>
              <div style={{ marginTop: 12, fontSize: isPortrait ? 22 : 21, fontWeight: 700, color: "#CBD5E1", flexShrink: 0, textAlign: "center" }}>
                {b.label}
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
};
