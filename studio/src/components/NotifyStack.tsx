import React from "react";
import { interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import { FONT_STACK } from "../theme";
import { ThemeSpec } from "../types";

export interface NotifyItem {
  badge: string;
  title: string;
  desc: string;
  active?: boolean;
}

export const NotifyStack: React.FC<{
  items: NotifyItem[];
  theme: ThemeSpec;
  startFrame: number;
}> = ({ items, theme, startFrame }) => {
  const frame = useCurrentFrame();
  const { fps, width, height } = useVideoConfig();
  const isPortrait = height > width;
  const local = Math.max(0, frame - startFrame);

  return (
    <div
      style={{
        width: isPortrait ? "100%" : 860,
        display: "flex",
        flexDirection: "column",
        gap: 18,
        fontFamily: FONT_STACK,
      }}
    >
      {items.map((it, idx) => {
        const rowLocal = Math.max(0, local - idx * 10);
        const s = spring({ frame: rowLocal, fps, config: { damping: 14, stiffness: 150 } });
        return (
          <div
            key={idx}
            style={{
              display: "flex",
              alignItems: "center",
              gap: 20,
              padding: "22px 28px",
              borderRadius: 18,
              backgroundColor: "rgba(20, 22, 29, 0.94)",
              border: `2px solid ${it.active ? theme.accent : "rgba(255,255,255,0.12)"}`,
              boxShadow: it.active
                ? `0 20px 50px rgba(0,0,0,0.65), 0 0 24px ${theme.accent_soft}`
                : "0 16px 40px rgba(0,0,0,0.5)",
              transform: `translateY(${interpolate(s, [0, 1], [32, 0])}px)`,
              opacity: interpolate(rowLocal, [0, 6], [0, 1], { extrapolateRight: "clamp" }),
            }}
          >
            <div
              style={{
                minWidth: 54,
                height: 54,
                padding: "0 14px",
                flexShrink: 0,
                borderRadius: 14,
                backgroundColor: it.active ? theme.accent : "rgba(255,255,255,0.1)",
                color: it.active ? "#090A0D" : theme.text_primary,
                display: "flex",
                alignItems: "center",
                justifyContent: "center",
                fontSize: String(it.badge || "").length > 2 ? 16 : 24,
                fontWeight: 900,
                letterSpacing: 0.5,
                whiteSpace: "nowrap",
              }}
            >
              {it.badge}
            </div>
            <div style={{ flex: 1, minWidth: 0 }}>
              <div style={{ fontSize: isPortrait ? 28 : 26, fontWeight: 800, color: theme.text_primary }}>
                {it.title}
              </div>
              <div style={{ marginTop: 4, fontSize: isPortrait ? 21 : 19, color: theme.text_muted }}>
                {it.desc}
              </div>
            </div>
            <div style={{ fontSize: 15, color: theme.text_muted, flexShrink: 0 }}>现在</div>
          </div>
        );
      })}
    </div>
  );
};
