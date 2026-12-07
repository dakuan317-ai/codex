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
import { SpeakerLayout, SpeakerShape, ThemeSpec } from "../types";

export interface SpeakerCamera {
  x: number;
  y: number;
  scale: number;
  shape: SpeakerShape;
  layout: SpeakerLayout;
}

export const SpeakerLayer: React.FC<{
  src: string;
  layout: SpeakerLayout;
  hasAlpha: boolean;
  theme: ThemeSpec;
  sceneStartFrame: number;
  punchIn?: boolean;
  triggerTime?: number;
  speakerX?: number;
  speakerY?: number;
  speakerScale?: number;
  speakerShape?: SpeakerShape;
  speakerOutline?: boolean;
  prevCamera?: SpeakerCamera | null;
}> = ({
  src,
  layout,
  hasAlpha,
  theme,
  sceneStartFrame,
  punchIn = false,
  triggerTime,
  speakerX,
  speakerY,
  speakerScale,
  speakerShape,
  speakerOutline = false,
  prevCamera,
}) => {
  const frame = useCurrentFrame();
  const { fps, width, height } = useVideoConfig();
  const isPortrait = height > width;

  if (layout === "hidden") return null;

  const localFrame = Math.max(0, frame - sceneStartFrame);
  const glide = spring({
    frame: localFrame,
    fps,
    config: { damping: 18, stiffness: 150, mass: 0.85 },
  });

  // Resolve target camera: when real alpha matte exists, NEVER trap the transparent portrait inside an opaque black rounded box!
  const promotedShape: SpeakerShape | undefined =
    hasAlpha && speakerShape === "rounded" && layout !== "split" ? "cutout" : speakerShape;
  const resolvedShape: SpeakerShape =
    promotedShape ||
    (hasAlpha && layout !== "split"
      ? "cutout"
      : layout === "fullscreen"
        ? "full"
        : layout === "pip_bottom_left" || layout === "pip_bottom_center"
          ? "rounded"
          : "full");

  const isLegacySplit = layout === "split" && resolvedShape !== "circle" && resolvedShape !== "rounded" && resolvedShape !== "cutout";
  const isFullCanvas = (layout === "fullscreen" || resolvedShape === "full") && !isLegacySplit && layout !== "custom";
  const autoPromotedCutout = hasAlpha && speakerShape === "rounded" && resolvedShape === "cutout";

  const targetX =
    typeof speakerX === "number"
      ? autoPromotedCutout && isPortrait && speakerX < 38
        ? 50
        : speakerX
      : layout === "pip_bottom_left"
        ? isPortrait
          ? hasAlpha
            ? 50
            : 26
          : 15
        : layout === "pip_bottom_center"
          ? 50
          : 50;
  const targetY =
    typeof speakerY === "number"
      ? autoPromotedCutout && isPortrait
        ? Math.max(66, speakerY)
        : speakerY
      : layout === "pip_bottom_left" || layout === "pip_bottom_center"
        ? isPortrait
          ? hasAlpha
            ? 68
            : 66
          : 78
        : 50;
  const targetScale =
    typeof speakerScale === "number"
      ? Math.max(0.28, Math.min(1.65, autoPromotedCutout && isPortrait ? Math.max(0.68, speakerScale) : speakerScale))
      : layout === "pip_bottom_left" || layout === "pip_bottom_center"
        ? hasAlpha && isPortrait
          ? 0.68
          : 0.36
        : 1.0;

  // Smooth spring glide from previous shot's camera transform when both are visible
  const canGlide =
    Boolean(prevCamera) &&
    prevCamera!.layout !== "hidden" &&
    !isLegacySplit &&
    prevCamera!.layout !== "split";

  const curX = canGlide ? interpolate(glide, [0, 1], [prevCamera!.x, targetX]) : targetX;
  const curY = canGlide ? interpolate(glide, [0, 1], [prevCamera!.y, targetY]) : targetY;
  const curScale = canGlide ? interpolate(glide, [0, 1], [prevCamera!.scale, targetScale]) : targetScale;

  // Subtle editorial breathing drift + beat punch-in
  const driftZoom = isFullCanvas || isLegacySplit
    ? interpolate(localFrame, [0, 110], [1.0, 1.04], { extrapolateRight: "clamp" })
    : 1.0;
  const triggerFrame = triggerTime && triggerTime > 0 ? Math.round(triggerTime * fps) : sceneStartFrame;
  const afterBeat = frame >= triggerFrame;
  const beatSpring =
    punchIn && afterBeat
      ? spring({ frame: Math.max(0, frame - triggerFrame), fps, config: { damping: 14, stiffness: 220 } })
      : 0;
  const punchZoom = punchIn ? interpolate(beatSpring, [0, 1], [1.0, 1.1]) : 1.0;

  const isCutout = resolvedShape === "cutout" || hasAlpha;
  const gradeFilter = getColorGradeFilter(theme.preset_id, "speaker", isCutout);
  const outlineGlow = speakerOutline
    ? `drop-shadow(0 0 3px ${theme.accent}) drop-shadow(0 0 8px ${theme.accent}AA)`
    : "";
  const speakerFilter = isCutout
    ? `${gradeFilter} ${outlineGlow} drop-shadow(0 14px 28px rgba(0,0,0,0.52))`.trim()
    : gradeFilter;

  let containerStyle: React.CSSProperties;
  let innerZoom = driftZoom * punchZoom;
  let objectPos = "center 22%";

  if (isLegacySplit) {
    containerStyle = isPortrait
      ? {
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
        };
  } else if (resolvedShape === "cutout") {
    // Transparent cutout portrait: free x/y/scale anywhere on canvas, zero box borders!
    const boxW = Math.round(width * curScale);
    const boxH = Math.round(height * curScale);
    const cx = (curX / 100) * width;
    const cy = (curY / 100) * height;
    containerStyle = {
      position: "absolute",
      left: cx - boxW / 2,
      top: cy - boxH / 2,
      width: boxW,
      height: boxH,
      overflow: "visible",
      pointerEvents: "none",
    };
    innerZoom = driftZoom * punchZoom;
    objectPos = "center bottom";
  } else if (isFullCanvas) {
    // Fullscreen editorial camera (supports speakerScale zoom & subtle pan offset!)
    const panX = (curX - 50) * 0.45;
    const panY = (curY - 50) * 0.45;
    containerStyle = {
      position: "absolute",
      inset: 0,
      overflow: "hidden",
    };
    innerZoom = curScale * driftZoom * punchZoom;
    objectPos = `${50 - panX}% ${44 - panY}%`;
  } else {
    // Floating free-position presenter card ("rounded" or "circle")
    const isCircle = resolvedShape === "circle";
    const baseSide = isPortrait ? width * 0.88 : height * 0.84;
    const boxW = isCircle ? Math.round(baseSide * curScale) : Math.round((isPortrait ? width * 0.82 : width * 0.56) * curScale);
    const boxH = isCircle ? boxW : Math.round((isPortrait ? height * 0.56 : height * 0.68) * curScale);
    const cx = (curX / 100) * width;
    const cy = (curY / 100) * height;
    const popScale = canGlide ? 1.0 : interpolate(glide, [0, 1], [0.88, 1.0]);
    containerStyle = {
      position: "absolute",
      left: Math.round(cx - boxW / 2),
      top: Math.round(cy - boxH / 2),
      width: boxW,
      height: boxH,
      borderRadius: isCircle ? "50%" : 26,
      overflow: "hidden",
      border: speakerOutline ? `4px solid ${theme.accent}` : `2.5px solid ${theme.accent}BB`,
      boxShadow: `0 20px 52px rgba(0,0,0,0.72), 0 0 26px ${theme.accent_soft}`,
      backgroundColor: "#0E1017",
      transform: `scale(${popScale})`,
    };
    innerZoom = driftZoom * punchZoom;
    objectPos = "center 20%";
  }

  const mediaNode = src ? (
    <OffthreadVideo
      src={staticFile(src)}
      muted
      transparent={isCutout}
      style={{
        width: "100%",
        height: "100%",
        objectFit: resolvedShape === "cutout" ? "contain" : "cover",
        objectPosition: objectPos,
        transform: `scale(${innerZoom})`,
        filter: speakerFilter,
      }}
    />
  ) : (
    <div
      style={{
        width: "100%",
        height: "100%",
        display: "flex",
        flexDirection: "column",
        alignItems: "center",
        justifyContent: "center",
        background: resolvedShape === "cutout"
          ? "transparent"
          : "radial-gradient(circle at 50% 38%, #252A38 0%, #101218 75%)",
        color: theme.text_muted,
        fontFamily: FONT_STACK,
      }}
    >
      <div
        style={{
          width: isFullCanvas || isLegacySplit ? 150 : 72,
          height: isFullCanvas || isLegacySplit ? 150 : 72,
          borderRadius: "50%",
          background: `${theme.accent}22`,
          border: `2px solid ${theme.accent}88`,
          marginBottom: 14,
        }}
      />
      <span style={{ fontSize: isFullCanvas || isLegacySplit ? 22 : 14, letterSpacing: 1 }}>SPEAKER</span>
    </div>
  );

  const hasAuthorTag = Boolean(theme.author_tag && theme.author_tag.trim());

  return (
    <div style={containerStyle}>
      {mediaNode}

      {isLegacySplit && isPortrait && (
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

      {!isFullCanvas && !isLegacySplit && !isCutout && resolvedShape !== "circle" && hasAuthorTag && (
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
            <span style={{ width: 7, height: 7, borderRadius: "50%", backgroundColor: theme.accent }} />
            {theme.author_tag}
          </span>
        </div>
      )}
    </div>
  );
};
