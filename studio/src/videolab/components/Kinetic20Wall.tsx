import React from "react";
import { interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import { FONT_STACK, MONO_STACK } from "../../theme";
import { VideoLabTheme } from "../types";

export const Kinetic20Wall: React.FC<{
  cols?: number;
  rows?: number;
  zoomIndex?: number;
  label?: string;
  startFrame: number;
  theme: VideoLabTheme;
}> = ({ cols = 4, rows = 3, zoomIndex = 4, label = "VIBE MOTION", startFrame, theme }) => {
  const frame = useCurrentFrame();
  const { fps, width, height } = useVideoConfig();
  const isPortrait = height > width;
  const local = Math.max(0, frame - startFrame);
  const t = local / fps;

  const safeCols = Math.max(1, Math.floor(cols));
  const safeRows = Math.max(1, Math.floor(rows));
  const total = safeCols * safeRows;
  const activeIdx = ((Math.floor(zoomIndex) % total) + total) % total;
  const pop = spring({ frame: local, fps, config: { damping: 14, stiffness: 140 } });

  return (
    <div
      style={{
        width: "96%",
        maxWidth: isPortrait ? 940 : 1240,
        fontFamily: FONT_STACK,
        transform: `scale(${interpolate(pop, [0, 1], [0.92, 1])})`,
      }}
    >
      <div
        style={{
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          marginBottom: 16,
          fontFamily: MONO_STACK,
          fontSize: 16,
          color: theme.accent,
        }}
      >
        <span>● 2D MATH ENGINE · LOW-MEM SAFE</span>
        <span>{label}</span>
      </div>
      <div
        style={{
          display: "grid",
          gridTemplateColumns: `repeat(${cols}, 1fr)`,
          gap: 14,
        }}
      >
        {Array.from({ length: total }).map((_, idx) => {
          const isHot = idx === activeIdx;
          const wave = 0.5 + 0.5 * Math.sin(t * 4.2 + idx * 0.7);
          const rot = (t * 48 + idx * 25) % 360;
          return (
            <div
              key={idx}
              style={{
                height: isPortrait ? 150 : 162,
                borderRadius: 14,
                background: isHot
                  ? `linear-gradient(145deg, ${theme.accent}33, #111827)`
                  : "rgba(17, 24, 39, 0.88)",
                border: isHot ? `3px solid ${theme.accent}` : "1px solid rgba(255,255,255,0.14)",
                padding: 14,
                display: "flex",
                flexDirection: "column",
                justifyContent: "space-between",
                overflow: "hidden",
                boxShadow: isHot ? `0 0 28px ${theme.accent_soft}` : "none",
              }}
            >
              <div
                style={{
                  display: "flex",
                  justifyContent: "space-between",
                  fontFamily: MONO_STACK,
                  fontSize: 12,
                  color: isHot ? theme.accent : theme.text_muted,
                }}
              >
                <span>FX#{String(idx + 1).padStart(2, "0")}</span>
                <span>{idx % 2 === 0 ? "2D" : "UI"}</span>
              </div>

              {/* Lightweight SVG math animations (0 WebGL contexts) */}
              <div style={{ display: "flex", alignItems: "center", justifyContent: "center", flex: 1 }}>
                {idx % 3 === 0 ? (
                  <svg width="74" height="74" viewBox="0 0 80 80">
                    <circle cx="40" cy="40" r="28" fill="none" stroke={theme.accent} strokeWidth="2" />
                    <ellipse
                      cx="40"
                      cy="40"
                      rx={Math.max(4, Math.abs(Math.cos(t * 1.6 + idx)) * 28)}
                      ry="28"
                      fill="none"
                      stroke="#FFFFFF"
                      strokeWidth="1.6"
                    />
                  </svg>
                ) : idx % 3 === 1 ? (
                  <div style={{ display: "flex", gap: 5, alignItems: "flex-end", height: 56 }}>
                    {[0, 1, 2, 3, 4].map((b) => (
                      <div
                        key={b}
                        style={{
                          width: 10,
                          height: `${24 + 70 * Math.abs(Math.sin(t * 4.5 + b + idx))}%`,
                          backgroundColor: b % 2 === 0 ? theme.accent : "#FFFFFF",
                          borderRadius: 3,
                        }}
                      />
                    ))}
                  </div>
                ) : (
                  <div
                    style={{
                      width: 48,
                      height: 48,
                      border: `3px solid ${isHot ? theme.danger : theme.accent}`,
                      borderRadius: 8,
                      transform: `rotate(${rot}deg) scale(${0.78 + wave * 0.3})`,
                    }}
                  />
                )}
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
};
