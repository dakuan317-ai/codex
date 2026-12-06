import React from "react";
import { interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import { FONT_STACK, MONO_STACK, SERIF_STACK } from "../../theme";
import { VideoLabTheme } from "../types";

export const MagazineCollage: React.FC<{
  headline: string;
  body: string;
  stamp?: string;
  issueLabel?: string;
  badgeLabel?: string;
  paperTilt?: number;
  triggerTime?: number;
  startSec: number;
  theme: VideoLabTheme;
}> = ({
  headline,
  body,
  stamp = "核心重点",
  issueLabel = "EDITORIAL // FEATURE",
  badgeLabel = "KEY BEAT",
  paperTilt = -2.2,
  triggerTime,
  startSec,
  theme,
}) => {
  const frame = useCurrentFrame();
  const { fps, width, height } = useVideoConfig();
  const isPortrait = height > width;
  const startFrame = Math.round(startSec * fps);
  const local = Math.max(0, frame - startFrame);

  // Stop-motion stepped jitter (e.g. 6fps hand-crafted collage feel)
  const stepTick = Math.floor(local / Math.max(1, Math.round(fps / 6)));
  const jitterAngle = theme.enable_stop_motion_jitter
    ? paperTilt + ((stepTick % 3) - 1) * 0.75
    : paperTilt;
  const jitterY = theme.enable_stop_motion_jitter ? ((stepTick % 2) * 3 - 1.5) : 0;

  const cardSpring = spring({ frame: local, fps, config: { damping: 14, stiffness: 170 } });

  // Keyword millisecond stamp slam timing
  const triggerFrame =
    triggerTime && triggerTime > startSec
      ? Math.round(triggerTime * fps)
      : startFrame + Math.round(fps * 0.45);
  const stampLocal = Math.max(0, frame - triggerFrame);
  const stampVisible = frame >= triggerFrame;
  const stampSpring = spring({
    frame: stampLocal,
    fps,
    config: { damping: 10, stiffness: 260 },
  });
  const stampScale = interpolate(stampSpring, [0, 1], [2.4, 1.0]);
  const useSerifHeadline = theme.preset_id === "magazine_collage" || theme.preset_id === "cinema_shader";

  return (
    <div
      style={{
        position: "relative",
        width: isPortrait ? "94%" : "92%",
        maxWidth: isPortrait ? 940 : 1180,
        transform: `translateY(${interpolate(cardSpring, [0, 1], [44, 0]) + jitterY}px) rotate(${jitterAngle}deg)`,
        fontFamily: FONT_STACK,
      }}
    >
      {/* Mustard Yellow Newspaper Halftone Paper Card */}
      <div
        style={{
          position: "relative",
          backgroundColor: theme.accent,
          backgroundImage:
            "radial-gradient(rgba(15, 23, 42, 0.2) 1.5px, transparent 1.5px), repeating-linear-gradient(135deg, rgba(255,255,255,0.06) 0px, rgba(255,255,255,0.06) 2px, transparent 2px, transparent 7px)",
          backgroundSize: "12px 12px, 14px 14px",
          color: "#0F172A",
          borderRadius: 10,
          padding: isPortrait ? "36px 34px" : "46px 54px",
          border: "5px solid #0F172A",
          boxShadow: "14px 16px 0px #0F172A, 0 28px 60px rgba(0,0,0,0.65)",
        }}
      >
        {/* Top magazine header strip */}
        <div
          style={{
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            borderBottom: "3px solid #0F172A",
            paddingBottom: 14,
            marginBottom: 20,
            fontFamily: MONO_STACK,
            fontWeight: 800,
            fontSize: isPortrait ? 19 : 18,
            letterSpacing: 2,
          }}
        >
          <span>{issueLabel}</span>
          <span
            style={{
              backgroundColor: "#0F172A",
              color: theme.accent,
              padding: "4px 12px",
              borderRadius: 4,
            }}
          >
            {badgeLabel}
          </span>
        </div>

        {/* Bold editorial headline (Noto Serif CJK SC contrast for magazine/cinema presets) */}
        <div
          style={{
            fontFamily: useSerifHeadline ? SERIF_STACK : FONT_STACK,
            fontSize: isPortrait ? 72 : 80,
            fontWeight: 900,
            lineHeight: 1.12,
            letterSpacing: 1.2,
            color: "#0F172A",
            textWrap: "balance",
          }}
        >
          {headline}
        </div>

        {/* Supporting copy strip */}
        {body && (
          <div
            style={{
              marginTop: 22,
              backgroundColor: "#FAF7F0",
              border: "3px solid #0F172A",
              padding: "18px 24px",
              fontSize: isPortrait ? 32 : 30,
              fontWeight: 700,
              lineHeight: 1.4,
              color: "#0F172A",
              boxShadow: "6px 6px 0px #0F172A",
            }}
          >
            {body}
          </div>
        )}

        {/* Vermilion Red Stamp slamming down on keyword millisecond beat */}
        {stampVisible && stamp && (
          <div
            style={{
              position: "absolute",
              right: isPortrait ? 28 : 44,
              bottom: isPortrait ? -26 : -24,
              transform: `rotate(-8deg) scale(${stampScale})`,
              opacity: interpolate(stampLocal, [0, 3], [0, 1], { extrapolateRight: "clamp" }),
              backgroundColor: theme.danger,
              color: "#FFFFFF",
              border: "5px solid #FFFFFF",
              outline: `4px solid ${theme.danger}`,
              padding: isPortrait ? "14px 28px" : "14px 34px",
              fontSize: isPortrait ? 44 : 46,
              fontWeight: 900,
              letterSpacing: 4,
              borderRadius: 8,
              boxShadow: "0 18px 40px rgba(225, 29, 72, 0.55)",
            }}
          >
            {stamp}
          </div>
        )}
      </div>
    </div>
  );
};
