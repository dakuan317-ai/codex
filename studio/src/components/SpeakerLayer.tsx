import React from "react";
import {
  OffthreadVideo,
  interpolate,
  spring,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";
import { FONT_STACK, MONO_STACK, getColorGradeFilter } from "../theme";
import { SpeakerLayout, SpeakerShape, ThemeSpec } from "../types";
import { normalizeSpeakerShape, resolveMediaSrc } from "../utils/media";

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
  speakerWidth?: number;
  speakerHeight?: number;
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
  speakerWidth,
  speakerHeight,
  prevCamera,
}) => {
  const frame = useCurrentFrame();
  const { fps, width, height } = useVideoConfig();
  const isPortrait = height > width;
  const realAlpha = Boolean(hasAlpha);
  const speakerIsPortrait = Boolean(
    speakerWidth && speakerHeight && speakerHeight > speakerWidth * 1.05
  );

  if (layout === "hidden") return null;

  const localFrame = Math.max(0, frame - sceneStartFrame);
  const glide = spring({
    frame: localFrame,
    fps,
    config: { damping: 18, stiffness: 150, mass: 0.85 },
  });

  // P0-4 & P0-5: PiP layouts never become full-canvas, and "cutout" requires real alpha channel.
  const isPipLayout = layout === "pip_bottom_left" || layout === "pip_bottom_center";
  const resolvedShape: SpeakerShape = normalizeSpeakerShape(layout, speakerShape, realAlpha);

  const isLegacySplit =
    layout === "split" &&
    resolvedShape !== "circle" &&
    resolvedShape !== "rounded" &&
    resolvedShape !== "cutout";
  const isFullCanvas =
    !isPipLayout &&
    (layout === "fullscreen" || resolvedShape === "full") &&
    !isLegacySplit &&
    layout !== "custom" &&
    resolvedShape !== "cutout";
  const autoPromotedCutout = realAlpha && speakerShape === "rounded" && resolvedShape === "cutout";

  const hasUncustomizedFullscreenDefaults =
    isPipLayout &&
    speakerX === 50 &&
    speakerY === 50 &&
    (speakerScale === undefined || speakerScale >= 0.85);

  const targetX =
    typeof speakerX === "number" && !hasUncustomizedFullscreenDefaults
      ? autoPromotedCutout && isPortrait && speakerX < 38
        ? 50
        : speakerX
      : layout === "pip_bottom_left"
        ? isPortrait
          ? realAlpha
            ? 50
            : 24
          : 15
        : layout === "pip_bottom_center"
          ? 50
          : 50;
  const targetY =
    typeof speakerY === "number" && !hasUncustomizedFullscreenDefaults
      ? autoPromotedCutout && isPortrait
        ? Math.max(66, speakerY)
        : speakerY
      : isPipLayout
        ? isPortrait
          ? realAlpha
            ? 68
            : 68
          : 76
        : 50;
  const rawTargetScale =
    typeof speakerScale === "number" && !hasUncustomizedFullscreenDefaults
      ? Math.max(
          0.28,
          Math.min(1.65, autoPromotedCutout && isPortrait ? Math.max(0.68, speakerScale) : speakerScale)
        )
      : isPipLayout
        ? realAlpha && isPortrait
          ? 0.62
          : 0.34
        : 1.0;
  const targetScale =
    isPipLayout && !(realAlpha && resolvedShape === "cutout")
      ? Math.min(0.46, rawTargetScale)
      : rawTargetScale;

  // P1-23: Only glide between matching camera/shape families so switching PiP -> fullscreen never shrinks fullscreen talk to 36%.
  const prevResolvedShape = prevCamera
    ? normalizeSpeakerShape(prevCamera.layout, prevCamera.shape, realAlpha)
    : null;
  const prevIsPip = prevCamera
    ? prevCamera.layout === "pip_bottom_left" || prevCamera.layout === "pip_bottom_center"
    : false;
  const prevIsFullCanvas =
    Boolean(prevCamera) &&
    !prevIsPip &&
    (prevCamera!.layout === "fullscreen" || prevResolvedShape === "full") &&
    prevCamera!.layout !== "split" &&
    prevCamera!.layout !== "custom" &&
    prevResolvedShape !== "cutout";
  const canGlide =
    Boolean(prevCamera) &&
    prevCamera!.layout !== "hidden" &&
    !isLegacySplit &&
    prevCamera!.layout !== "split" &&
    prevResolvedShape === resolvedShape &&
    prevIsFullCanvas === isFullCanvas;

  const curX = canGlide ? interpolate(glide, [0, 1], [prevCamera!.x, targetX]) : targetX;
  const curY = canGlide ? interpolate(glide, [0, 1], [prevCamera!.y, targetY]) : targetY;
  const curScale = canGlide ? interpolate(glide, [0, 1], [prevCamera!.scale, targetScale]) : targetScale;

  // Subtle editorial breathing drift + beat punch-in
  const driftZoom =
    isFullCanvas || isLegacySplit
      ? interpolate(localFrame, [0, 110], [1.0, 1.04], { extrapolateRight: "clamp" })
      : 1.0;
  const triggerFrame = triggerTime && triggerTime > 0 ? Math.round(triggerTime * fps) : sceneStartFrame;
  const afterBeat = frame >= triggerFrame;
  const beatSpring =
    punchIn && afterBeat
      ? spring({ frame: Math.max(0, frame - triggerFrame), fps, config: { damping: 14, stiffness: 220 } })
      : 0;
  const punchZoom = punchIn ? interpolate(beatSpring, [0, 1], [1.0, 1.1]) : 1.0;

  const isCutout = realAlpha && resolvedShape === "cutout";
  const useAmbientPortraitStage = isFullCanvas && !isCutout && speakerIsPortrait && !isPortrait;
  const gradeFilter = getColorGradeFilter(theme.preset_id, "speaker", isCutout);
  const outlineGlow = speakerOutline
    ? `drop-shadow(0 0 3px ${theme.accent}) drop-shadow(0 0 8px ${theme.accent}AA)`
    : "";
  const speakerFilter = isCutout
    ? `${gradeFilter} ${outlineGlow} drop-shadow(0 14px 28px rgba(0,0,0,0.52))`.trim()
    : gradeFilter;

  // Subtitle safe ceiling in portrait mode (mirrors BilingualSubtitle.tsx paddingBottom + cue height)
  const portraitSubBottom =
    theme.subtitle_position === "low"
      ? 240
      : theme.subtitle_position === "high"
        ? 390
        : 310;
  const portraitSubtitleTop = height - portraitSubBottom - 165;

  let containerStyle: React.CSSProperties;
  let innerZoom = driftZoom * punchZoom;
  let objectPos = speakerIsPortrait ? "center 34%" : "center 22%";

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
  } else if (isCutout) {
    // Transparent cutout portrait: natural contain framing anchored cleanly inside canvas
    const clampedScale = Math.min(1.0, Math.max(0.28, curScale));
    const overScale = curScale > 1.0 ? curScale : 1.0;
    const boxW = Math.min(width, Math.round(width * clampedScale));
    const boxH = Math.min(height, Math.round(height * clampedScale));
    const cx = (curX / 100) * width;
    const cy = (curY / 100) * height;
    const safeMarginX = clampedScale < 0.96 ? 16 : 0;
    const safeMarginY = clampedScale < 0.96 ? 16 : 0;
    const clampedLeft = Math.round(
      Math.max(safeMarginX, Math.min(width - boxW - safeMarginX, cx - boxW / 2))
    );
    const maxCutoutBottom =
      isPortrait && (isPipLayout || clampedScale <= 0.55)
        ? Math.max(safeMarginY + boxH, portraitSubtitleTop - 16)
        : height - safeMarginY;
    const maxTop = Math.max(safeMarginY, Math.min(height - boxH - safeMarginY, maxCutoutBottom - boxH));
    const clampedTop = Math.round(Math.max(safeMarginY, Math.min(maxTop, cy - boxH / 2)));

    containerStyle = {
      position: "absolute",
      left: clampedLeft,
      top: clampedTop,
      width: boxW,
      height: boxH,
      overflow: "visible",
      pointerEvents: "none",
    };
    innerZoom = overScale * driftZoom * punchZoom;
    objectPos = "center bottom";
  } else if (isFullCanvas) {
    // Fullscreen editorial camera:
    // If portrait raw video on 16:9 widescreen, use blurred studio ambient fill + natural contain subject framing
    // so head/shoulders stay naturally proportioned instead of zooming 3x into a giant cropped face!
    const panX = (curX - 50) * 0.45;
    const panY = (curY - 50) * 0.45;
    containerStyle = {
      position: "absolute",
      inset: 0,
      overflow: "hidden",
    };
    innerZoom = useAmbientPortraitStage
      ? Math.min(1.12, Math.max(1.0, curScale)) * driftZoom * punchZoom
      : Math.max(1.0, curScale) * driftZoom * punchZoom;
    objectPos = useAmbientPortraitStage ? "center bottom" : `${50 - panX}% ${44 - panY}%`;
  } else {
    // Floating free-position presenter card ("rounded" or "circle"), strictly inside canvas & above portrait subtitles
    const isCircle = resolvedShape === "circle";
    const baseSide = isPortrait ? width * 0.88 : height * 0.84;
    // Use portrait 3:4 aspect box when raw speaker video is vertical so eyes + nose + mouth + chin are NEVER sliced off!
    const rawBoxW = isCircle
      ? Math.round(baseSide * curScale)
      : speakerIsPortrait && !isPortrait
        ? Math.round(height * 0.64 * curScale)
        : Math.round((isPortrait ? width * 0.72 : width * 0.56) * curScale);
    const rawBoxH = isCircle
      ? rawBoxW
      : speakerIsPortrait && !isPortrait
        ? Math.round(height * 0.86 * curScale)
        : Math.round((isPortrait ? height * 0.56 : height * 0.68) * curScale);
    const marginX = isPortrait ? 24 : 28;
    const marginTop = isPortrait ? 96 : 64;
    const boxW = Math.min(width - marginX * 2, Math.max(120, rawBoxW));
    const boxH = isCircle ? boxW : Math.min(height - marginTop - 40, Math.max(120, rawBoxH));
    const cx = (curX / 100) * width;
    const cy = (curY / 100) * height;
    const clampedLeft = Math.round(
      Math.max(marginX, Math.min(width - boxW - marginX, cx - boxW / 2))
    );
    const maxBottomY = isPortrait
      ? Math.max(marginTop + boxH, portraitSubtitleTop - 16)
      : height - 24;
    const maxTop = Math.max(marginTop, Math.min(height - boxH - 24, maxBottomY - boxH));
    const clampedTop = Math.round(Math.max(marginTop, Math.min(maxTop, cy - boxH / 2)));
    const popScale = canGlide ? 1.0 : interpolate(glide, [0, 1], [0.88, 1.0]);

    containerStyle = {
      position: "absolute",
      left: clampedLeft,
      top: clampedTop,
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
    objectPos = speakerIsPortrait ? "center 34%" : "center 24%";
  }

  const mediaUrl = resolveMediaSrc(src);
  const mediaNode = mediaUrl ? (
    useAmbientPortraitStage ? (
      <div style={{ position: "relative", width: "100%", height: "100%", overflow: "hidden" }}>
        <OffthreadVideo
          src={mediaUrl}
          muted
          style={{
            position: "absolute",
            inset: -32,
            width: "calc(100% + 64px)",
            height: "calc(100% + 64px)",
            objectFit: "cover",
            objectPosition: "center 30%",
            filter: "blur(32px) brightness(0.42) saturate(1.12)",
            transform: "scale(1.12)",
            pointerEvents: "none",
          }}
        />
        <div
          style={{
            position: "absolute",
            inset: 0,
            background: `radial-gradient(ellipse at 50% 48%, transparent 32%, rgba(9,10,16,0.72) 100%)`,
            pointerEvents: "none",
          }}
        />
        <OffthreadVideo
          src={mediaUrl}
          muted
          style={{
            position: "relative",
            width: "100%",
            height: "100%",
            objectFit: "contain",
            objectPosition: objectPos,
            transform: `scale(${innerZoom})`,
            transformOrigin: "center bottom",
            filter: `${speakerFilter} drop-shadow(0 24px 48px rgba(0,0,0,0.68))`.trim(),
          }}
        />
      </div>
    ) : (
      <OffthreadVideo
        src={mediaUrl}
        muted
        transparent={realAlpha}
        style={{
          width: "100%",
          height: "100%",
          objectFit: isCutout ? "contain" : "cover",
          objectPosition: objectPos,
          transform: `scale(${innerZoom})`,
          filter: speakerFilter,
        }}
      />
    )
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
