import React from "react";
import { interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";

export const TransitionWrapper: React.FC<{
  kind?: string;
  startFrame: number;
  durationFrames?: number;
  children: React.ReactNode;
}> = ({ kind = "zoom_punch", startFrame, durationFrames, children }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const local = Math.max(0, frame - startFrame);

  if (kind === "cut") return <>{children}</>;

  const s = spring({ frame: local, fps, config: { damping: 14, stiffness: 200 } });
  const exitFrames = 4;
  const exitOpacity =
    durationFrames && durationFrames > 14
      ? interpolate(local, [durationFrames - exitFrames, durationFrames], [1, 0.88], {
          extrapolateLeft: "clamp",
          extrapolateRight: "clamp",
        })
      : 1;
  const exitScale =
    durationFrames && durationFrames > 14
      ? interpolate(local, [durationFrames - exitFrames, durationFrames], [1, 0.985], {
          extrapolateLeft: "clamp",
          extrapolateRight: "clamp",
        })
      : 1;

  let style: React.CSSProperties = {
    width: "100%",
    height: "100%",
    display: "flex",
    alignItems: "center",
    justifyContent: "center",
  };

  if (kind === "crossfade") {
    const enterOp = interpolate(local, [0, 8], [0, 1], { extrapolateRight: "clamp" });
    style = { ...style, opacity: enterOp * exitOpacity };
  } else if (kind === "wipe_left") {
    const enterOp = interpolate(local, [0, 6], [0, 1], { extrapolateRight: "clamp" });
    style = {
      ...style,
      transform: `translateX(${interpolate(s, [0, 1], [120, 0])}px) scale(${exitScale})`,
      opacity: enterOp * exitOpacity,
    };
  } else if (kind === "slam") {
    const enterOp = interpolate(local, [0, 4], [0, 1], { extrapolateRight: "clamp" });
    style = {
      ...style,
      transform: `scale(${interpolate(s, [0, 1], [1.22, 1.0]) * exitScale})`,
      opacity: enterOp * exitOpacity,
    };
  } else if (kind === "glitch") {
    const gx = local < 5 ? (local % 2 === 0 ? 14 : -14) : 0;
    style = {
      ...style,
      transform: `translateX(${gx}px) scale(${exitScale})`,
      opacity: exitOpacity,
      filter: local < 4 ? "hue-rotate(35deg) contrast(1.25)" : "none",
    };
  } else {
    // zoom_punch
    const enterOp = interpolate(local, [0, 5], [0, 1], { extrapolateRight: "clamp" });
    style = {
      ...style,
      transform: `scale(${interpolate(s, [0, 1], [0.92, 1.0]) * exitScale})`,
      opacity: enterOp * exitOpacity,
    };
  }

  return <div style={style}>{children}</div>;
};
