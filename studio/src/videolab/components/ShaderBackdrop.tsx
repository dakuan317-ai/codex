import React from "react";
import { AbsoluteFill, staticFile, useCurrentFrame, useVideoConfig } from "remotion";
import { VideoLabTheme } from "../types";

export const ShaderBackdrop: React.FC<{ theme: VideoLabTheme }> = ({ theme }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const t = frame / fps;

  const driftX = Math.sin(t * 0.7) * 6;
  const driftY = Math.cos(t * 0.5) * 5;
  // 4fps pseudo-random tile offset over pre-baked 256x256 35mm Gaussian grain PNG (zero SVG filter cost!)
  const grainStep = Math.floor(frame / Math.max(1, Math.round(fps / 4)));
  const grainOffsetX = (grainStep * 73) % 256;
  const grainOffsetY = (grainStep * 137) % 256;
  const grainOpacity = theme.enable_film_grain ? 0.14 : 0.055;

  return (
    <AbsoluteFill style={{ overflow: "hidden", backgroundColor: theme.bg_primary }}>
      {/* Soft aurora glow */}
      <div
        style={{
          position: "absolute",
          inset: "-15%",
          background: `radial-gradient(circle at ${55 + driftX}% ${42 + driftY}%, ${theme.accent}24 0%, transparent 52%),
                       radial-gradient(circle at ${22 - driftX}% ${75 - driftY}%, ${theme.danger}1C 0%, transparent 48%)`,
        }}
      />

      {/* Newspaper Halftone Dot Overlay for magazine_collage */}
      {theme.enable_halftone && (
        <div
          style={{
            position: "absolute",
            inset: 0,
            opacity: 0.2,
            backgroundImage: `radial-gradient(${theme.accent}44 1.5px, transparent 1.5px)`,
            backgroundSize: "18px 18px",
          }}
        />
      )}

      {/* Subtle architectural grid */}
      <div
        style={{
          position: "absolute",
          inset: 0,
          opacity: 0.12,
          backgroundImage:
            "linear-gradient(to right, rgba(255,255,255,0.08) 1px, transparent 1px), linear-gradient(to bottom, rgba(255,255,255,0.08) 1px, transparent 1px)",
          backgroundSize: "64px 64px",
        }}
      />

      {/* Pre-baked 256x256 35mm Gaussian film grain PNG shifted at 4fps (zero runtime filter rasterization) */}
      <div
        style={{
          position: "absolute",
          inset: 0,
          opacity: grainOpacity,
          backgroundImage: `url("${staticFile("grain_256.png")}")`,
          backgroundRepeat: "repeat",
          backgroundSize: "256px 256px",
          backgroundPosition: `${grainOffsetX}px ${grainOffsetY}px`,
          mixBlendMode: "overlay",
          pointerEvents: "none",
        }}
      />

      {/* Cinematic soft radial vignette to lock visual focus on center stage */}
      <div
        style={{
          position: "absolute",
          inset: 0,
          background:
            "radial-gradient(ellipse at 50% 48%, rgba(0,0,0,0) 54%, rgba(3,5,10,0.48) 100%)",
          pointerEvents: "none",
        }}
      />
    </AbsoluteFill>
  );
};
