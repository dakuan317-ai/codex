import React from "react";
import {
  OffthreadVideo,
  interpolate,
  spring,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";
import { FONT_STACK, MONO_STACK } from "../theme";
import { SpeakerLayout, ThemeSpec } from "../types";

export const SpeakerLayer: React.FC<{
  src: string;
  layout: SpeakerLayout;
  hasAlpha: boolean;
  theme: ThemeSpec;
  sceneStartFrame: number;
}> = ({ src, layout, hasAlpha, theme, sceneStartFrame }) => {
  const frame = useCurrentFrame();
  const { fps, width, height } = useVideoConfig();
  const isPortrait = height > width;

  if (layout === "hidden") return null;

  const localFrame = Math.max(0, frame - sceneStartFrame);
  const pop = spring({
    frame: localFrame,
    fps,
    config: { damping: 18, stiffness: 140 },
  });

  const isFull = layout === "fullscreen";
  const subtleZoom = isFull ? interpolate(localFrame, [0, 90], [1.0, 1.04], { extrapolateRight: "clamp" }) : 1.0;

  // PIP geometry responsive for 16:9 and 9:16
  const pipW = isPortrait ? 310 : 340;
  const pipH = isPortrait ? 310 : 230;
  const pipLeft = isPortrait ? 40 : 44;
  const pipBottom = isPortrait ? 270 : 54;

  const containerStyle: React.CSSProperties = isFull
    ? {
        position: "absolute",
        inset: 0,
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        overflow: "hidden",
      }
    : {
        position: "absolute",
        left: pipLeft,
        bottom: pipBottom,
        width: pipW,
        height: pipH,
        borderRadius: 18,
        overflow: "hidden",
        border: `2px solid ${theme.accent}AA`,
        boxShadow: `0 18px 46px rgba(0,0,0,0.72), 0 0 24px ${theme.accent_soft}`,
        backgroundColor: "#111319",
        transform: `scale(${interpolate(pop, [0, 1], [0.92, 1])})`,
      };

  const mediaNode = src ? (
    <OffthreadVideo
      src={staticFile(src)}
      muted
      style={{
        width: "100%",
        height: "100%",
        objectFit: "cover",
        transform: `scale(${subtleZoom})`,
      }}
    />
  ) : (
    /* Clean digital avatar silhouette placeholder when no video is provided */
    <div
      style={{
        width: "100%",
        height: "100%",
        display: "flex",
        flexDirection: "column",
        alignItems: "center",
        justifyContent: "center",
        background: "radial-gradient(circle at 50% 38%, #252A38 0%, #101218 75%)",
        color: theme.text_muted,
        fontFamily: FONT_STACK,
      }}
    >
      <div
        style={{
          width: isFull ? 160 : 72,
          height: isFull ? 160 : 72,
          borderRadius: "50%",
          background: `${theme.accent}22`,
          border: `2px solid ${theme.accent}88`,
          marginBottom: 14,
        }}
      />
      <span style={{ fontSize: isFull ? 24 : 14, letterSpacing: 1 }}>SPEAKER / DIGITAL HUMAN</span>
    </div>
  );

  return (
    <div style={containerStyle}>
      {mediaNode}

      {/* ON AIR indicator badge on PIP */}
      {!isFull && !hasAlpha && (
        <div
          style={{
            position: "absolute",
            top: 10,
            left: 12,
            right: 12,
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            fontFamily: MONO_STACK,
            fontSize: 12,
            color: theme.text_primary,
          }}
        >
          <span
            style={{
              backgroundColor: "rgba(9,10,13,0.75)",
              padding: "3px 8px",
              borderRadius: 6,
              display: "inline-flex",
              alignItems: "center",
              gap: 6,
            }}
          >
            <span
              style={{
                width: 7,
                height: 7,
                borderRadius: "50%",
                backgroundColor: theme.accent,
              }}
            />
            {theme.author_tag}
          </span>
          <span
            style={{
              color: theme.accent,
              fontWeight: 700,
              fontSize: 11,
              backgroundColor: "rgba(9,10,13,0.75)",
              padding: "3px 7px",
              borderRadius: 6,
            }}
          >
            ON AIR
          </span>
        </div>
      )}
    </div>
  );
};
