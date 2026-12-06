import React from "react";
import { Img, Loop, OffthreadVideo, Sequence, interpolate, spring, staticFile, useCurrentFrame, useVideoConfig } from "remotion";
import { FONT_STACK, MONO_STACK, getColorGradeFilter } from "../theme";
import { ThemeSpec } from "../types";

export const BrollStage: React.FC<{
  mediaSrc?: string;
  mediaDurationSec?: number;
  caption: string;
  query?: string;
  theme: ThemeSpec;
  startFrame: number;
}> = ({ mediaSrc, mediaDurationSec, caption, query = "VISUAL B-ROLL", theme, startFrame }) => {
  const frame = useCurrentFrame();
  const { fps, width, height } = useVideoConfig();
  const isPortrait = height > width;
  const local = Math.max(0, frame - startFrame);

  const s = spring({ frame: local, fps, config: { damping: 16, stiffness: 130 } });
  const zoom = interpolate(local, [0, 120], [1.02, 1.09], { extrapolateRight: "clamp" });
  const panX = interpolate(local, [0, 120], [-8, 8], { extrapolateRight: "clamp" });
  const brollGrade = getColorGradeFilter(theme.preset_id, "broll");

  const isImage = mediaSrc && /\.(jpg|jpeg|png|webp)$/i.test(mediaSrc);
  const loopFrames = Math.max(15, Math.floor((mediaDurationSec && mediaDurationSec > 0.5 ? mediaDurationSec : 4.0) * fps));

  return (
    <div
      style={{
        width: isPortrait ? "100%" : 1040,
        height: isPortrait ? 640 : 560,
        borderRadius: 22,
        overflow: "hidden",
        position: "relative",
        border: `2px solid ${theme.accent}77`,
        boxShadow: "0 28px 70px rgba(0,0,0,0.7)",
        backgroundColor: "#111319",
        fontFamily: FONT_STACK,
        transform: `scale(${interpolate(s, [0, 1], [0.95, 1])})`,
      }}
    >
      {mediaSrc ? (
        isImage ? (
          <Img
            src={staticFile(mediaSrc)}
            style={{
              width: "100%",
              height: "100%",
              objectFit: "cover",
              transform: `scale(${zoom}) translateX(${panX}px)`,
              filter: brollGrade,
            }}
          />
        ) : (
          <Sequence from={startFrame} layout="none">
            <Loop durationInFrames={loopFrames} layout="none">
              <OffthreadVideo
                src={staticFile(mediaSrc)}
                muted
                style={{
                  width: "100%",
                  height: "100%",
                  objectFit: "cover",
                  transform: `scale(${zoom}) translateX(${panX}px)`,
                  filter: brollGrade,
                }}
              />
            </Loop>
          </Sequence>
        )
      ) : (
        <div
          style={{
            width: "100%",
            height: "100%",
            background: `radial-gradient(circle at 30% 30%, ${theme.accent}33, #111319 70%)`,
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
            color: theme.text_muted,
            fontFamily: MONO_STACK,
            fontSize: 22,
          }}
        >
          B-ROLL · {query.toUpperCase()}
        </div>
      )}

      <div
        style={{
          position: "absolute",
          inset: 0,
          background:
            "radial-gradient(ellipse at 50% 45%, rgba(0,0,0,0) 52%, rgba(0,0,0,0.38) 100%), linear-gradient(180deg, rgba(0,0,0,0.12) 52%, rgba(0,0,0,0.84) 100%)",
        }}
      />
      <div
        style={{
          position: "absolute",
          bottom: 24,
          left: 28,
          right: 28,
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
        }}
      >
        <div style={{ fontSize: isPortrait ? 30 : 28, fontWeight: 800, color: "#FFFFFF" }}>{caption}</div>
        <div
          style={{
            fontFamily: MONO_STACK,
            fontSize: 13,
            color: "#090A0D",
            backgroundColor: theme.accent,
            fontWeight: 800,
            padding: "4px 10px",
            borderRadius: 6,
          }}
        >
          B-ROLL
        </div>
      </div>
    </div>
  );
};
