import React from "react";
import { interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import { FONT_STACK, MONO_STACK } from "../theme";
import { ThemeSpec } from "../types";

export interface TrackItem {
  label: string;
  bar_start: number;
  bar_end: number;
  tag: string;
  alert?: boolean;
}

export const TimelineCard: React.FC<{
  title: string;
  tracks: TrackItem[];
  callout?: string;
  theme: ThemeSpec;
  startFrame: number;
}> = ({ title, tracks, callout, theme, startFrame }) => {
  const frame = useCurrentFrame();
  const { fps, width, height } = useVideoConfig();
  const isPortrait = height > width;
  const local = Math.max(0, frame - startFrame);

  const cardSpring = spring({ frame: local, fps, config: { damping: 16, stiffness: 130 } });
  const barGrow = interpolate(local, [8, 36], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });

  return (
    <div
      style={{
        width: isPortrait ? "100%" : 1040,
        backgroundColor: theme.bg_card,
        border: "1px solid rgba(255,255,255,0.14)",
        borderRadius: 22,
        padding: isPortrait ? "32px 28px" : "36px 42px",
        boxShadow: "0 28px 70px rgba(0,0,0,0.7)",
        fontFamily: FONT_STACK,
        color: theme.text_primary,
        transform: `scale(${interpolate(cardSpring, [0, 1], [0.95, 1])})`,
      }}
    >
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 24 }}>
        <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
          <span style={{ width: 10, height: 10, borderRadius: 2, backgroundColor: theme.accent }} />
          <span style={{ fontFamily: MONO_STACK, fontSize: 18, color: theme.accent, letterSpacing: 1.5 }}>
            TIMELINE · {title}
          </span>
        </div>
        {callout && (
          <div
            style={{
              backgroundColor: theme.accent,
              color: "#090A0D",
              fontWeight: 900,
              fontSize: 18,
              padding: "6px 14px",
              borderRadius: 8,
            }}
          >
            {callout}
          </div>
        )}
      </div>

      {/* Ruler ticks */}
      <div
        style={{
          display: "flex",
          justifyContent: "space-between",
          fontFamily: MONO_STACK,
          fontSize: 13,
          color: theme.text_muted,
          borderBottom: "1px solid rgba(255,255,255,0.12)",
          paddingBottom: 8,
          marginBottom: 20,
          paddingLeft: 140,
        }}
      >
        <span>0s</span>
        <span>0.6s</span>
        <span>1.5s</span>
        <span>3.0s</span>
        <span>5.0s</span>
      </div>

      <div style={{ display: "flex", flexDirection: "column", gap: 18 }}>
        {tracks.map((tr, idx) => {
          const leftPct = Math.max(0, Math.min(85, tr.bar_start * 100));
          const widthPct = Math.max(12, Math.min(100 - leftPct, (tr.bar_end - tr.bar_start) * 100)) * barGrow;
          const color = tr.alert ? theme.danger : theme.accent;
          return (
            <div key={idx} style={{ display: "flex", alignItems: "center", gap: 16 }}>
              <div
                style={{
                  width: 124,
                  fontSize: isPortrait ? 21 : 19,
                  fontWeight: 700,
                  color: theme.text_muted,
                  textAlign: "right",
                }}
              >
                {tr.label}
              </div>
              <div
                style={{
                  flex: 1,
                  height: 46,
                  backgroundColor: "rgba(255,255,255,0.04)",
                  borderRadius: 10,
                  position: "relative",
                  overflow: "hidden",
                }}
              >
                <div
                  style={{
                    position: "absolute",
                    left: `${leftPct}%`,
                    width: `${widthPct}%`,
                    top: 6,
                    bottom: 6,
                    borderRadius: 8,
                    backgroundColor: tr.alert ? "rgba(239,68,68,0.22)" : `${theme.accent}33`,
                    border: `2px solid ${color}`,
                    display: "flex",
                    alignItems: "center",
                    paddingLeft: 12,
                    fontSize: 16,
                    fontWeight: 800,
                    color: tr.alert ? "#FCA5A5" : theme.accent,
                    whiteSpace: "nowrap",
                    overflow: "hidden",
                  }}
                >
                  {tr.tag}
                </div>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
};
