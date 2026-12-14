import React from "react";
import { Img, Loop, OffthreadVideo, Sequence, interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import { FONT_STACK, MONO_STACK, getColorGradeFilter } from "../theme";
import { ThemeSpec } from "../types";
import { resolveMediaSrc } from "../utils/media";

export type BrollDisplayStyle = "fullscreen" | "tech_window" | "tilt_3d" | "spotlight_zoom" | "gallery_cards";

export const BrollStage: React.FC<{
  mediaSrc?: string;
  mediaDurationSec?: number;
  caption: string;
  query?: string;
  displayStyle?: BrollDisplayStyle;
  badgeText?: string;
  focusX?: number;
  focusY?: number;
  theme: ThemeSpec;
  startFrame: number;
}> = ({
  mediaSrc,
  mediaDurationSec,
  caption,
  query = "VISUAL B-ROLL",
  displayStyle = "tech_window",
  badgeText,
  focusX = 50,
  focusY = 45,
  theme,
  startFrame,
}) => {
  const frame = useCurrentFrame();
  const { fps, width, height } = useVideoConfig();
  const isPortrait = height > width;
  const local = Math.max(0, frame - startFrame);

  const s = spring({ frame: local, fps, config: { damping: 16, stiffness: 135 } });
  const resolvedUrl = resolveMediaSrc(mediaSrc);
  const rawMediaSrc = (mediaSrc || "").trim();
  let inspectPath = rawMediaSrc.split(/[?#]/)[0];
  const queryIdx = rawMediaSrc.indexOf("?");
  if (queryIdx >= 0) {
    try {
      const qs = new URLSearchParams(rawMediaSrc.slice(queryIdx + 1));
      const innerPath = qs.get("path");
      if (innerPath) inspectPath = innerPath;
    } catch {
      // keep pathname fallback
    }
  }
  const isImage = Boolean(
    inspectPath && /\.(jpg|jpeg|png|webp|gif|bmp|avif|svg)$/i.test(inspectPath)
  );
  const loopFrames = Math.max(
    15,
    Math.floor((mediaDurationSec && mediaDurationSec > 0.5 ? mediaDurationSec : 4.0) * fps)
  );
  const brollGrade = getColorGradeFilter(theme.preset_id, "broll");

  const styleKind: BrollDisplayStyle = displayStyle || "tech_window";
  const isUiFrame = styleKind === "tech_window" || styleKind === "tilt_3d" || styleKind === "gallery_cards";
  // P2-14: Use contain in 9:16 portrait (except spotlight_zoom) so 16:9 screen recordings never crop left/right UI edges.
  const useContain = (isPortrait && styleKind !== "spotlight_zoom") || (isUiFrame && isImage);

  // Dynamic motion curves tailored to display style
  const zoom =
    styleKind === "spotlight_zoom"
      ? interpolate(local, [0, 75], [1.04, 1.32], { extrapolateRight: "clamp" })
      : useContain
        ? interpolate(local, [0, 120], [1.0, 1.03], { extrapolateRight: "clamp" })
        : styleKind === "tilt_3d"
          ? interpolate(local, [0, 90], [1.0, 1.06], { extrapolateRight: "clamp" })
          : interpolate(local, [0, 120], [1.01, 1.08], { extrapolateRight: "clamp" });

  const panX =
    styleKind === "spotlight_zoom" || useContain
      ? 0
      : interpolate(local, [0, 120], [-6, 6], { extrapolateRight: "clamp" });

  const floatY = Math.sin(local / Math.max(1, fps * 0.65)) * (styleKind === "tilt_3d" ? 7 : 3);
  const tiltY = styleKind === "tilt_3d" ? interpolate(local, [0, 110], [-7, 5], { extrapolateRight: "clamp" }) : 0;
  const tiltX = styleKind === "tilt_3d" ? interpolate(s, [0, 1], [10, 4]) : 0;
  const sheenX = interpolate(local, [8, 46], [-120, 220], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });

  const mediaStyle: React.CSSProperties = {
    width: "100%",
    height: "100%",
    objectFit: useContain ? "contain" : "cover",
    objectPosition: `${focusX}% ${focusY}%`,
    transformOrigin: `${focusX}% ${focusY}%`,
    transform: `scale(${zoom}) translateX(${panX}px)`,
    filter: brollGrade,
    backgroundColor: useContain ? "transparent" : "#0B0E16",
    position: "relative",
    zIndex: 1,
  };

  const renderMedia = () =>
    resolvedUrl ? (
      isImage ? (
        <>
          {useContain && (
            <Img
              src={resolvedUrl}
              style={{
                position: "absolute",
                inset: -24,
                width: "calc(100% + 48px)",
                height: "calc(100% + 48px)",
                objectFit: "cover",
                filter: "blur(26px) brightness(0.45) saturate(1.1)",
                pointerEvents: "none",
              }}
            />
          )}
          <Img src={resolvedUrl} style={mediaStyle} />
        </>
      ) : (
        <div
          style={{
            width: "100%",
            height: "100%",
            position: "relative",
            background: useContain
              ? `radial-gradient(ellipse at 50% 50%, ${theme.accent}20 0%, #0D111C 60%, #07090F 100%)`
              : "#0B0E16",
          }}
        >
          <Sequence from={startFrame} layout="none">
            <Loop
              durationInFrames={
                mediaDurationSec && mediaDurationSec >= 3.0
                  ? Math.max(15, loopFrames - Math.min(12, Math.floor(fps * 0.35)))
                  : loopFrames
              }
              layout="none"
            >
              <OffthreadVideo
                src={resolvedUrl}
                startFrom={mediaDurationSec && mediaDurationSec >= 3.0 ? Math.min(12, Math.floor(fps * 0.35)) : 0}
                muted
                style={mediaStyle}
              />
            </Loop>
          </Sequence>
        </div>
      )
    ) : (
      <div
        style={{
          width: "100%",
          height: "100%",
          background: `radial-gradient(circle at 30% 30%, ${theme.accent}33, #111319 72%)`,
          display: "flex",
          flexDirection: "column",
          alignItems: "center",
          justifyContent: "center",
          gap: 10,
          color: theme.text_muted,
          fontFamily: MONO_STACK,
          fontSize: 22,
        }}
      >
        <span style={{ color: theme.accent, fontWeight: 800, fontSize: 16 }}>LIVE STAGE</span>
        <span>{String(query || "VISUAL B-ROLL").toUpperCase()}</span>
      </div>
    );

  const stageW = isPortrait ? 1018 : 1080;
  const stageH = isPortrait ? (styleKind === "tech_window" || styleKind === "tilt_3d" ? 760 : 810) : 580;

  return (
    <div
      style={{
        position: "relative",
        width: stageW,
        maxWidth: "98%",
        height: stageH,
        perspective: 1400,
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        fontFamily: FONT_STACK,
      }}
    >
      {/* Ambient accent studio glow behind showcase */}
      <div
        style={{
          position: "absolute",
          inset: -24,
          borderRadius: 36,
          background: `radial-gradient(ellipse at 50% 45%, ${theme.accent}26 0%, transparent 68%)`,
          pointerEvents: "none",
        }}
      />

      {/* Secondary offset backdrop card for gallery_cards style */}
      {styleKind === "gallery_cards" && (
        <div
          style={{
            position: "absolute",
            inset: 10,
            borderRadius: 22,
            border: `2px solid ${theme.accent}66`,
            background: "rgba(250, 247, 240, 0.08)",
            transform: `rotate(-3.2deg) translate(-10px, 12px) scale(${interpolate(s, [0, 1], [0.92, 1])})`,
            pointerEvents: "none",
          }}
        />
      )}

      {/* Main Showcase Container */}
      <div
        style={{
          width: "100%",
          height: "100%",
          borderRadius: styleKind === "fullscreen" ? 18 : 22,
          overflow: "hidden",
          position: "relative",
          display: "flex",
          flexDirection: "column",
          border:
            styleKind === "gallery_cards"
              ? `4px solid ${theme.accent}`
              : `2px solid ${theme.accent}88`,
          boxShadow: `0 32px 84px rgba(0,0,0,0.78), 0 0 36px ${theme.accent}24`,
          backgroundColor: "#0B0E16",
          transform:
            styleKind === "tilt_3d"
              ? `translateY(${floatY}px) rotateX(${tiltX}deg) rotateY(${tiltY}deg) scale(${interpolate(s, [0, 1], [0.92, 1])})`
              : styleKind === "gallery_cards"
                ? `translateY(${floatY}px) rotate(1.4deg) scale(${interpolate(s, [0, 1], [0.93, 1])})`
                : `translateY(${interpolate(s, [0, 1], [22, 0])}px) scale(${interpolate(s, [0, 1], [0.95, 1])})`,
        }}
      >
        {/* Mac / Pro Tech Window Title Bar for tech_window & tilt_3d */}
        {(styleKind === "tech_window" || styleKind === "tilt_3d") && (
          <div
            style={{
              height: 44,
              flexShrink: 0,
              background: "linear-gradient(180deg, #181D2B 0%, #101420 100%)",
              borderBottom: "1px solid rgba(255,255,255,0.1)",
              padding: "0 18px",
              display: "flex",
              alignItems: "center",
              justifyContent: "space-between",
            }}
          >
            <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
              <span style={{ width: 11, height: 11, borderRadius: "50%", backgroundColor: "#FB7185" }} />
              <span style={{ width: 11, height: 11, borderRadius: "50%", backgroundColor: "#FBBF24" }} />
              <span style={{ width: 11, height: 11, borderRadius: "50%", backgroundColor: "#34D399" }} />
              <span
                style={{
                  marginLeft: 12,
                  fontFamily: MONO_STACK,
                  fontSize: 13,
                  color: "#94A3B8",
                  letterSpacing: 0.6,
                }}
              >
                {badgeText || "LIVE DEMO // WORKBENCH"}
              </span>
            </div>
            <span
              style={{
                fontFamily: MONO_STACK,
                fontSize: 12,
                color: theme.accent,
                fontWeight: 700,
              }}
            >
              ● HD
            </span>
          </div>
        )}

        {/* Media Viewport */}
        <div style={{ position: "relative", flex: 1, overflow: "hidden" }}>
          {renderMedia()}

          {/* Spotlight radial vignette for spotlight_zoom */}
          {styleKind === "spotlight_zoom" ? (
            <div
              style={{
                position: "absolute",
                inset: 0,
                background: `radial-gradient(circle at ${focusX}% ${focusY}%, rgba(0,0,0,0) 28%, rgba(5,7,12,0.72) 85%)`,
                pointerEvents: "none",
              }}
            />
          ) : (
            <div
              style={{
                position: "absolute",
                inset: 0,
                background:
                  "linear-gradient(180deg, rgba(0,0,0,0.04) 58%, rgba(5,7,12,0.86) 100%)",
                pointerEvents: "none",
              }}
            />
          )}

          {/* Diagonal light sheen sweep on tilt_3d entrance */}
          {styleKind === "tilt_3d" && (
            <div
              style={{
                position: "absolute",
                top: -40,
                bottom: -40,
                width: 140,
                left: `${sheenX}%`,
                background: "linear-gradient(90deg, transparent, rgba(255,255,255,0.16), transparent)",
                transform: "skewX(-22deg)",
                pointerEvents: "none",
              }}
            />
          )}

          {/* Caption & Accent Tag Footer */}
          {caption && (
            <div
              style={{
                position: "absolute",
                bottom: 20,
                left: 24,
                right: 24,
                display: "flex",
                justifyContent: "space-between",
                alignItems: "center",
                gap: 12,
              }}
            >
              <div
                style={{
                  fontSize: isPortrait ? 30 : 26,
                  fontWeight: 900,
                  color: "#FFFFFF",
                  textShadow: "0 4px 16px rgba(0,0,0,0.85)",
                }}
              >
                {caption}
              </div>
              <div
                style={{
                  fontFamily: MONO_STACK,
                  fontSize: 13,
                  color: "#090A0D",
                  backgroundColor: theme.accent,
                  fontWeight: 900,
                  padding: "5px 12px",
                  borderRadius: 6,
                  flexShrink: 0,
                }}
              >
                {badgeText || (styleKind === "tilt_3d" ? "3D SHOWCASE" : styleKind === "spotlight_zoom" ? "FOCUS" : "DEMO")}
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
