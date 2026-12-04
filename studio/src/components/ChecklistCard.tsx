import React from "react";
import { interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import { FONT_STACK, MONO_STACK } from "../theme";
import { ThemeSpec } from "../types";

export interface ChecklistItem {
  num: string;
  text: string;
  highlight?: boolean;
  tag?: string;
}

export const ChecklistCard: React.FC<{
  title: string;
  badge?: string;
  items: ChecklistItem[];
  theme: ThemeSpec;
  startFrame: number;
}> = ({ title, badge = "REPORT", items, theme, startFrame }) => {
  const frame = useCurrentFrame();
  const { fps, width, height } = useVideoConfig();
  const isPortrait = height > width;
  const local = Math.max(0, frame - startFrame);

  const cardSpring = spring({ frame: local, fps, config: { damping: 16, stiffness: 130 } });

  return (
    <div
      style={{
        width: isPortrait ? "100%" : 1020,
        backgroundColor: "#F4F5F7",
        color: "#111827",
        borderRadius: 22,
        padding: isPortrait ? "34px 32px" : "38px 46px",
        boxShadow: "0 28px 70px rgba(0,0,0,0.65)",
        borderTop: `8px solid ${theme.accent}`,
        fontFamily: FONT_STACK,
        transform: `translateY(${interpolate(cardSpring, [0, 1], [32, 0])}px) scale(${interpolate(
          cardSpring,
          [0, 1],
          [0.96, 1]
        )})`,
        opacity: interpolate(local, [0, 6], [0, 1], { extrapolateRight: "clamp" }),
      }}
    >
      <div
        style={{
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          paddingBottom: 18,
          borderBottom: "2px solid #E5E7EB",
          marginBottom: 22,
        }}
      >
        <div style={{ fontSize: isPortrait ? 38 : 36, fontWeight: 900 }}>{title}</div>
        <div
          style={{
            fontFamily: MONO_STACK,
            fontSize: 14,
            fontWeight: 700,
            padding: "5px 12px",
            borderRadius: 8,
            backgroundColor: "#111827",
            color: theme.accent,
          }}
        >
          {badge}
        </div>
      </div>

      <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
        {items.map((item, idx) => {
          const rowLocal = Math.max(0, local - idx * 7);
          const rowS = spring({ frame: rowLocal, fps, config: { damping: 16, stiffness: 150 } });
          const isHi = Boolean(item.highlight);
          return (
            <div
              key={idx}
              style={{
                display: "flex",
                alignItems: "center",
                gap: 18,
                padding: isHi ? "16px 20px" : "10px 14px",
                borderRadius: 14,
                backgroundColor: isHi ? `${theme.accent}33` : "rgba(17,24,39,0.03)",
                border: isHi ? `2px solid ${theme.accent}` : "1px solid transparent",
                transform: `translateX(${interpolate(rowS, [0, 1], [24, 0])}px)`,
                opacity: interpolate(rowLocal, [0, 6], [0, 1], { extrapolateRight: "clamp" }),
              }}
            >
              <span
                style={{
                  fontFamily: MONO_STACK,
                  fontSize: isPortrait ? 22 : 20,
                  fontWeight: 800,
                  color: isHi ? "#111827" : "#6B7280",
                  minWidth: 38,
                }}
              >
                {item.num}
              </span>
              <span
                style={{
                  flex: 1,
                  fontSize: isPortrait ? 28 : 27,
                  fontWeight: isHi ? 800 : 600,
                  lineHeight: 1.35,
                }}
              >
                {item.text}
              </span>
              {item.tag && (
                <span
                  style={{
                    fontSize: 16,
                    fontWeight: 800,
                    padding: "4px 12px",
                    borderRadius: 999,
                    backgroundColor: theme.danger,
                    color: "#FFFFFF",
                  }}
                >
                  {item.tag}
                </span>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
};
