import React from "react";
import { interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import { FONT_STACK, MONO_STACK } from "../theme";
import { ThemeSpec } from "../types";

export const DiagramFlow: React.FC<{
  title: string;
  nodes: string[];
  center?: string;
  theme: ThemeSpec;
  startFrame: number;
}> = ({ title, nodes, center = "CORE ENGINE", theme, startFrame }) => {
  const frame = useCurrentFrame();
  const { fps, width, height } = useVideoConfig();
  const isPortrait = height > width;
  const local = Math.max(0, frame - startFrame);

  const list = nodes.length >= 2 ? nodes : ["输入素材", "智能粗剪", "AI 导演", "Remotion 出片"];

  return (
    <div
      style={{
        width: isPortrait ? "100%" : 1080,
        backgroundColor: "rgba(20, 22, 29, 0.9)",
        border: "1px solid rgba(255,255,255,0.12)",
        borderRadius: 24,
        padding: isPortrait ? "34px 28px" : "40px 44px",
        boxShadow: "0 28px 70px rgba(0,0,0,0.68)",
        fontFamily: FONT_STACK,
      }}
    >
      <div
        style={{
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          marginBottom: 28,
        }}
      >
        <div style={{ fontSize: isPortrait ? 34 : 32, fontWeight: 900, color: theme.text_primary }}>
          {title}
        </div>
        <div
          style={{
            fontFamily: MONO_STACK,
            fontSize: 14,
            color: theme.accent,
            border: `1px solid ${theme.accent}66`,
            padding: "5px 12px",
            borderRadius: 999,
          }}
        >
          {center}
        </div>
      </div>

      <div
        style={{
          display: "flex",
          flexDirection: isPortrait ? "column" : "row",
          alignItems: "center",
          justifyContent: "space-between",
          gap: isPortrait ? 8 : 16,
        }}
      >
        {list.map((label, idx) => {
          const itemLocal = Math.max(0, local - idx * 4);
          const s = spring({ frame: itemLocal, fps, config: { damping: 14, stiffness: 150 } });
          const active = Math.floor(local / 22) % list.length === idx;
          return (
            <React.Fragment key={idx}>
              <div
                style={{
                  flex: isPortrait ? undefined : 1,
                  width: isPortrait ? "100%" : undefined,
                  padding: isPortrait ? "14px 18px" : "22px 18px",
                  borderRadius: 16,
                  backgroundColor: active ? theme.accent_soft : "rgba(255,255,255,0.04)",
                  border: `2px solid ${active ? theme.accent : "rgba(255,255,255,0.12)"}`,
                  textAlign: "center",
                  transform: `scale(${interpolate(s, [0, 1], [0.9, 1])})`,
                  opacity: interpolate(itemLocal, [0, 6], [0, 1], { extrapolateRight: "clamp" }),
                }}
              >
                <div
                  style={{
                    fontFamily: MONO_STACK,
                    fontSize: 13,
                    color: theme.accent,
                    marginBottom: isPortrait ? 4 : 8,
                  }}
                >
                  STEP 0{idx + 1}
                </div>
                <div
                  style={{
                    fontSize: isPortrait ? 23 : 24,
                    fontWeight: 800,
                    color: theme.text_primary,
                    lineHeight: 1.25,
                  }}
                >
                  {label}
                </div>
              </div>
              {idx < list.length - 1 && (
                <div
                  style={{
                    fontSize: isPortrait ? 20 : 26,
                    fontWeight: 900,
                    lineHeight: 1,
                    color: theme.accent,
                    transform: isPortrait ? "rotate(90deg)" : undefined,
                  }}
                >
                  →
                </div>
              )}
            </React.Fragment>
          );
        })}
      </div>
    </div>
  );
};
