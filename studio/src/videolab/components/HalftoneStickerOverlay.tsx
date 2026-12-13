import React from "react";
import { AbsoluteFill, Img, interpolate, spring, staticFile, useCurrentFrame, useVideoConfig } from "remotion";
import { FONT_STACK } from "../../theme";
import { VideoLabTheme } from "../types";

export const HalftoneStickerOverlay: React.FC<{
  stickerSrc?: string;
  label: string;
  callout?: string;
  anchor?: string;
  startFrame: number;
  theme: VideoLabTheme;
}> = ({ stickerSrc, label, callout, anchor = "chest_right", startFrame, theme }) => {
  const frame = useCurrentFrame();
  const { fps, width, height } = useVideoConfig();
  const isPortrait = height > width;
  const local = Math.max(0, frame - startFrame);

  const pop = spring({ frame: local, fps, config: { damping: 11, stiffness: 220 } });
  const scale = interpolate(pop, [0, 1], [0.2, 1.0]);

  // Strict chest/corner safe zone — safely ABOVE bottom subtitles (bottom: 240-360) and below speaker face!
  const posStyle: React.CSSProperties =
    anchor === "chest_left"
      ? { left: isPortrait ? 44 : 76, bottom: isPortrait ? 420 : 150 }
      : { right: isPortrait ? 44 : 88, bottom: isPortrait ? 420 : 150 };
  const resolvedSticker = stickerSrc
    ? /^https?:\/\//i.test(stickerSrc)
      ? stickerSrc
      : staticFile(stickerSrc)
    : "";

  return (
    <AbsoluteFill style={{ pointerEvents: "none", fontFamily: FONT_STACK }}>
      <div
        style={{
          position: "absolute",
          ...posStyle,
          transform: `scale(${scale}) rotate(-4deg)`,
          display: "flex",
          flexDirection: "column",
          alignItems: "center",
          gap: 12,
        }}
      >
        {resolvedSticker ? (
          <Img
            src={resolvedSticker}
            style={{
              width: isPortrait ? 240 : 230,
              height: "auto",
              filter: "drop-shadow(0 16px 28px rgba(0,0,0,0.7))",
            }}
          />
        ) : (
          <div
            style={{
              backgroundColor: theme.accent,
              color: "#0F172A",
              border: "4px solid #FFFFFF",
              outline: "4px solid #0F172A",
              borderRadius: 16,
              padding: "16px 28px",
              fontSize: isPortrait ? 42 : 40,
              fontWeight: 900,
              boxShadow: "0 16px 36px rgba(0,0,0,0.65)",
            }}
          >
            {label}
          </div>
        )}
        {callout && (
          <div
            style={{
              backgroundColor: "#0F172A",
              color: "#FAF7F0",
              border: `2px solid ${theme.accent}`,
              borderRadius: 10,
              padding: "8px 18px",
              fontSize: isPortrait ? 26 : 22,
              fontWeight: 800,
              maxWidth: 360,
              textAlign: "center",
            }}
          >
            {callout}
          </div>
        )}
      </div>
    </AbsoluteFill>
  );
};
