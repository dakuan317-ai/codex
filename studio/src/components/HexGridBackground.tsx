import React from "react";
import { AbsoluteFill, interpolate, useCurrentFrame, useVideoConfig } from "remotion";
import { ThemeSpec } from "../types";

export const HexGridBackground: React.FC<{ theme: ThemeSpec }> = ({ theme }) => {
  const frame = useCurrentFrame();
  const { width, height } = useVideoConfig();

  const driftX = interpolate(frame % 600, [0, 300, 600], [-30, 30, -30]);
  const glowY = interpolate(frame % 480, [0, 240, 480], [20, 65, 20]);

  return (
    <AbsoluteFill style={{ backgroundColor: theme.bg_primary, overflow: "hidden" }}>
      {/* Ambient radial gold spotlight */}
      <div
        style={{
          position: "absolute",
          inset: 0,
          background: `radial-gradient(ellipse 65% 50% at 52% ${glowY}%, ${theme.accent_soft} 0%, transparent 72%)`,
        }}
      />

      {/* Hexagonal honeycomb SVG pattern */}
      {theme.show_hex_grid && (
        <svg
          width={width + 120}
          height={height + 120}
          style={{
            position: "absolute",
            left: -60 + driftX,
            top: -60,
            opacity: 0.48,
          }}
        >
          <defs>
            <pattern id="hexGrid" width="84" height="72.74" patternUnits="userSpaceOnUse">
              <polygon
                points="42,2 80,20 80,54 42,72 4,54 4,20"
                fill="none"
                stroke={theme.accent}
                strokeOpacity="0.52"
                strokeWidth="1.4"
              />
              <polygon
                points="0,38.37 4,20 4,54"
                fill="none"
                stroke={theme.accent}
                strokeOpacity="0.22"
                strokeWidth="1"
              />
            </pattern>
            <radialGradient id="hexMaskGrad" cx="50%" cy="48%" r="55%">
              <stop offset="0%" stopColor="white" stopOpacity="0.95" />
              <stop offset="70%" stopColor="white" stopOpacity="0.45" />
              <stop offset="100%" stopColor="white" stopOpacity="0.12" />
            </radialGradient>
            <mask id="hexMask">
              <rect width="100%" height="100%" fill="url(#hexMaskGrad)" />
            </mask>
          </defs>
          <rect width="100%" height="100%" fill="url(#hexGrid)" mask="url(#hexMask)" />
        </svg>
      )}

      {/* Subtle vignette */}
      <div
        style={{
          position: "absolute",
          inset: 0,
          background:
            "radial-gradient(circle at center, transparent 58%, rgba(0,0,0,0.68) 100%)",
          pointerEvents: "none",
        }}
      />
    </AbsoluteFill>
  );
};
