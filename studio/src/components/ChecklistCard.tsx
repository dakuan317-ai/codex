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

export type ChecklistItemInput =
  | string
  | (Partial<ChecklistItem> & { title?: string; label?: string });

export const ChecklistCard: React.FC<{
  title: string;
  badge?: string;
  items: ChecklistItemInput[];
  theme: ThemeSpec;
  startFrame: number;
}> = ({ title, badge = "REPORT", items, theme, startFrame }) => {
  const frame = useCurrentFrame();
  const { fps, width, height } = useVideoConfig();
  const isPortrait = height > width;
  const local = Math.max(0, frame - startFrame);

  const normalizedItems: ChecklistItem[] = (Array.isArray(items) ? items : [])
    .map((raw, idx): ChecklistItem | null => {
      if (typeof raw === "string") {
        const t = raw.trim();
        return t ? { num: String(idx + 1).padStart(2, "0"), text: t, highlight: idx === 0 } : null;
      }
      if (raw && typeof raw === "object") {
        const t = String(raw.text || raw.title || raw.label || "").trim();
        if (!t) return null;
        return {
          num: String(raw.num || String(idx + 1).padStart(2, "0")),
          text: t,
          highlight: typeof raw.highlight === "boolean" ? raw.highlight : idx === 0,
          tag: raw.tag ? String(raw.tag) : undefined,
        };
      }
      return null;
    })
    .filter((x): x is ChecklistItem => x !== null);

  const displayItems: ChecklistItem[] =
    normalizedItems.length > 0
      ? normalizedItems
      : [{ num: "01", text: title || "核心要点拆解", highlight: true }];

  const cardSpring = spring({ frame: local, fps, config: { damping: 16, stiffness: 130 } });

  return (
    <div
      style={{
        width: isPortrait ? "100%" : 1020,
        backgroundColor: "#F4F5F7",
        color: "#111827",
        borderRadius: 24,
        padding: isPortrait ? "38px 34px" : "38px 46px",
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
          paddingBottom: 20,
          borderBottom: "2px solid #E5E7EB",
          marginBottom: 24,
        }}
      >
        <div style={{ fontSize: isPortrait ? 40 : 36, fontWeight: 900 }}>{title}</div>
        <div
          style={{
            fontFamily: MONO_STACK,
            fontSize: 14,
            fontWeight: 700,
            padding: "5px 12px",
            borderRadius: 8,
            backgroundColor: "#111827",
            color: theme.accent,
            flexShrink: 0,
          }}
        >
          {badge}
        </div>
      </div>

      <div style={{ display: "flex", flexDirection: "column", gap: 18 }}>
        {displayItems.map((item, idx) => {
          const rowLocal = Math.max(0, local - idx * 5);
          const rowS = spring({ frame: rowLocal, fps, config: { damping: 16, stiffness: 165 } });
          const isHi = Boolean(item.highlight);
          return (
            <div
              key={idx}
              style={{
                display: "flex",
                alignItems: "center",
                gap: 18,
                padding: isHi ? "18px 22px" : "14px 18px",
                borderRadius: 16,
                backgroundColor: isHi ? `${theme.accent}38` : "rgba(17,24,39,0.055)",
                border: isHi ? `2.5px solid ${theme.accent}` : "1px solid rgba(17,24,39,0.09)",
                transform: `translateX(${interpolate(rowS, [0, 1], [24, 0])}px)`,
                opacity: interpolate(rowLocal, [0, 5], [0, 1], { extrapolateRight: "clamp" }),
              }}
            >
              <span
                style={{
                  fontFamily: MONO_STACK,
                  fontSize: isPortrait ? 24 : 20,
                  fontWeight: 800,
                  color: isHi ? "#111827" : "#4B5563",
                  minWidth: 40,
                }}
              >
                {item.num}
              </span>
              <span
                style={{
                  flex: 1,
                  fontSize: isPortrait ? 31 : 27,
                  fontWeight: isHi ? 800 : 700,
                  color: "#111827",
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
