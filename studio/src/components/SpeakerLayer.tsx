import React from "react";
import {
  OffthreadVideo,
  interpolate,
  spring,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";
import { FONT_STACK, MONO_STACK, getColorGradeFilter } from "../theme";
import { SpeakerLayout, ThemeSpec } from "../types";

export const SpeakerLayer: React.FC<{
  src: string;
  layout: SpeakerLayout;
  hasAlpha: boolean;
  theme: ThemeSpec;
  sceneStartFrame: number;
  punchIn?: boolean;
  triggerTime?: number;
}> = ({ src, layout, hasAlpha, theme, sceneStartFrame, punchIn = false, triggerTime }) => {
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
  const isSplit = layout === "split";

  // Dynamic editorial camera craft: subtle drift + 1.12x emphasis jump-cut punch-in on beat / 25s seam cover
  const driftZoom = isFull || isSplit ? interpolate(localFrame, [0, 90], [1.0, 1.035], { extrapolateRight: "clamp" }) : 1.0;
  const triggerFrame = triggerTime && triggerTime > 0 ? Math.round(triggerTime * fps) : sceneStartFrame;
  const afterBeat = frame >= triggerFrame;
  const beatSpring = punchIn && afterBeat
    ? spring({ frame: Math.max(0, frame - triggerFrame), fps, config: { damping: 14, stiffness: 220 } })
    : 0;
  const punchZoom = punchIn ? interpolate(beatSpring, [0, 1], [1.0, 1.11]) : 1.0;
  const effectiveZoom = driftZoom * punchZoom;

  const gradeFilter = getColorGradeFilter(theme.preset_id, "speaker", hasAlpha);
  const speakerFilter = hasAlpha
    ? `${gradeFilter} drop-shadow(0 0 18px ${theme.accent}38) drop-shadow(0 12px 24px rgba(0,0,0,0.45))`
    : gradeFilter;

  // PIP geometry responsive for 16:9 and 9:16 (kept cleanly above 310px portrait subtitle safe zone!)
  const pipW = isPortrait ? 320 : 340;
  const pipH = isPortrait ? 380 : 230;
  const pipLeft = isPortrait ? 40 : 44;
  const pipBottom = isPortrait ? 440 : 54;

  const containerStyle: React.CSSProperties = isFull
    ? {
        position: "absolute",
        inset: 0,
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        overflow: "hidden",
      }
    : isSplit
      ? isPortrait
        ? {
            // 9:16 Vertical 50/50 split: lower 52% immersive talking-head presenter
            position: "absolute",
            top: 930,
            left: 0,
            right: 0,
            bottom: 0,
            overflow: "hidden",
            borderTop: `3px solid ${theme.accent}`,
            boxShadow: `0 -18px 46px rgba(0,0,0,0.65), inset 0 1px 22px ${theme.accent}24`,
            backgroundColor: "#0B0D14",
          }
        : {
            // 16:9 Landscape split: crisp left 40% presenter frame
            position: "absolute",
            top: 96,
            bottom: 120,
            left: 48,
            width: 720,
            borderRadius: 24,
            overflow: "hidden",
            border: `2px solid ${theme.accent}AA`,
            boxShadow: `0 22px 54px rgba(0,0,0,0.72), 0 0 28px ${theme.accent_soft}`,
            backgroundColor: "#0B0D14",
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
        objectPosition: isSplit && isPortrait ? "center 22%" : "center center",
        transform: `scale(${effectiveZoom})`,
        filter: speakerFilter,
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
          width: isFull || isSplit ? 150 : 72,
          height: isFull || isSplit ? 150 : 72,
          borderRadius: "50%",
          background: `${theme.accent}22`,
          border: `2px solid ${theme.accent}88`,
          marginBottom: 14,
        }}
      />
      <span style={{ fontSize: isFull || isSplit ? 22 : 14, letterSpacing: 1 }}>SPEAKER / DIGITAL HUMAN</span>
    </div>
  );

  const hasAuthorTag = Boolean(theme.author_tag && theme.author_tag.trim());

  return (
    <div style={containerStyle}>
      {mediaNode}

      {/* Soft cinematic top vignette on 9:16 split divider for seamless blend */}
      {isSplit && isPortrait && (
        <div
          style={{
            position: "absolute",
            top: 0,
            left: 0,
            right: 0,
            height: 72,
            background: "linear-gradient(180deg, rgba(9,10,16,0.62) 0%, rgba(9,10,16,0) 100%)",
            pointerEvents: "none",
          }}
        />
      )}

      {/* ON AIR indicator badge on PIP (suppressed cleanly in white-label mode when author_tag is empty) */}
      {!isFull && !isSplit && !hasAlpha && hasAuthorTag && (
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
