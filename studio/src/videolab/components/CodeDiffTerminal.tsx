import React from "react";
import { interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import { FONT_STACK, MONO_STACK } from "../../theme";
import { VideoLabTheme } from "../types";

export const CodeDiffTerminal: React.FC<{
  title: string;
  filename?: string;
  before?: string;
  after?: string;
  status?: string;
  startFrame: number;
  theme: VideoLabTheme;
}> = ({
  title,
  filename = "config.diff",
  before = "# 旧方案：手动重复操作，耗时长且易出错",
  after = "run --pipeline auto --optimize high",
  status = "VERIFIED",
  startFrame,
  theme,
}) => {
  const frame = useCurrentFrame();
  const { fps, width, height } = useVideoConfig();
  const isPortrait = height > width;
  const local = Math.max(0, frame - startFrame);
  const pop = spring({ frame: local, fps, config: { damping: 16, stiffness: 160 } });
  const cleanBefore = (before || "").replace(/^\s*-\s*/, "");
  const cleanAfter = (after || "").replace(/^\s*\+\s*/, "");
  const typedLen = Math.floor(interpolate(local, [10, 48], [0, cleanAfter.length], { extrapolateLeft: "clamp", extrapolateRight: "clamp" }));

  return (
    <div
      style={{
        width: "94%",
        maxWidth: isPortrait ? 940 : 1220,
        borderRadius: 18,
        overflow: "hidden",
        backgroundColor: "#0B0F19",
        border: `2px solid ${theme.accent}AA`,
        boxShadow: "0 28px 64px rgba(0,0,0,0.75)",
        fontFamily: FONT_STACK,
        transform: `translateY(${interpolate(pop, [0, 1], [34, 0])}px)`,
      }}
    >
      <div
        style={{
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          padding: "14px 22px",
          backgroundColor: "#141A29",
          borderBottom: "1px solid rgba(255,255,255,0.1)",
        }}
      >
        <div style={{ display: "flex", gap: 9, alignItems: "center" }}>
          <span style={{ width: 13, height: 13, borderRadius: "50%", background: "#EF4444" }} />
          <span style={{ width: 13, height: 13, borderRadius: "50%", background: "#F5C518" }} />
          <span style={{ width: 13, height: 13, borderRadius: "50%", background: "#10B981" }} />
          <span style={{ marginLeft: 12, fontFamily: MONO_STACK, fontSize: 17, color: "#94A3B8" }}>{filename}</span>
        </div>
        <span style={{ fontFamily: MONO_STACK, fontSize: 15, color: theme.accent, fontWeight: 800 }}>{title}</span>
      </div>

      <div style={{ padding: isPortrait ? "28px 24px" : "34px 36px", fontFamily: MONO_STACK, display: "flex", flexDirection: "column", gap: 18 }}>
        <div
          style={{
            backgroundColor: "rgba(239,68,68,0.14)",
            borderLeft: "5px solid #EF4444",
            padding: "16px 20px",
            borderRadius: 8,
            fontSize: isPortrait ? 24 : 23,
            color: "#FCA5A5",
            textDecoration: "line-through",
          }}
        >
          - {cleanBefore}
        </div>
        <div
          style={{
            backgroundColor: "rgba(16,185,129,0.16)",
            borderLeft: "5px solid #10B981",
            padding: "20px 20px",
            borderRadius: 8,
            fontSize: isPortrait ? 26 : 26,
            fontWeight: 700,
            color: "#6EE7B7",
            wordBreak: "break-all",
          }}
        >
          + {cleanAfter.slice(0, typedLen)}
          <span style={{ opacity: Math.floor(local / 8) % 2 === 0 ? 1 : 0 }}>█</span>
        </div>
        <div style={{ display: "flex", justifyContent: "flex-end" }}>
          <span
            style={{
              backgroundColor: "#10B981",
              color: "#052E16",
              fontWeight: 900,
              fontSize: 18,
              padding: "8px 18px",
              borderRadius: 8,
            }}
          >
            ✓ {status}
          </span>
        </div>
      </div>
    </div>
  );
};
