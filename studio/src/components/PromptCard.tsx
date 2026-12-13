import React from "react";
import { interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import { FONT_STACK, MONO_STACK } from "../theme";
import { ThemeSpec } from "../types";

export const PromptCard: React.FC<{
  header?: string;
  prompt?: string;
  theme: ThemeSpec;
  startFrame: number;
}> = ({ header, prompt, theme, startFrame }) => {
  const frame = useCurrentFrame();
  const { fps, width, height } = useVideoConfig();
  const isPortrait = height > width;
  const local = Math.max(0, frame - startFrame);

  const safePrompt = String(prompt ?? "");
  const safeHeader = String(header ?? "").trim() || "AI 执行指令";

  const cardSpring = spring({ frame: local, fps, config: { damping: 16, stiffness: 130 } });
  const charCount = Math.floor(
    interpolate(local, [8, 68], [0, safePrompt.length], { extrapolateLeft: "clamp", extrapolateRight: "clamp" })
  );
  const shown = safePrompt.slice(0, charCount);
  const cursorOn = Math.floor(local / 10) % 2 === 0;

  return (
    <div
      style={{
        width: isPortrait ? "100%" : 1000,
        backgroundColor: "#F9FAFB",
        color: "#111827",
        borderRadius: 24,
        boxShadow: "0 30px 80px rgba(0,0,0,0.68)",
        overflow: "hidden",
        fontFamily: FONT_STACK,
        transform: `translateY(${interpolate(cardSpring, [0, 1], [28, 0])}px)`,
      }}
    >
      {/* Window bar */}
      <div
        style={{
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
          padding: "16px 24px",
          backgroundColor: "#F3F4F6",
          borderBottom: "1px solid #E5E7EB",
        }}
      >
        <div style={{ display: "flex", gap: 8 }}>
          <span style={{ width: 12, height: 12, borderRadius: "50%", backgroundColor: "#EF4444" }} />
          <span style={{ width: 12, height: 12, borderRadius: "50%", backgroundColor: "#F59E0B" }} />
          <span style={{ width: 12, height: 12, borderRadius: "50%", backgroundColor: "#10B981" }} />
        </div>
        <div style={{ fontSize: 16, fontWeight: 700, color: "#4B5563" }}>{safeHeader}</div>
        <div
          style={{
            fontFamily: MONO_STACK,
            fontSize: 13,
            fontWeight: 700,
            padding: "4px 10px",
            borderRadius: 999,
            backgroundColor: theme.accent,
            color: "#111827",
          }}
        >
          PROMPT
        </div>
      </div>

      {/* Prompt body */}
      <div style={{ padding: isPortrait ? "34px 30px" : "38px 44px", minHeight: 240, position: "relative" }}>
        <div
          style={{
            fontSize: isPortrait ? 32 : 34,
            fontWeight: 700,
            lineHeight: 1.55,
            color: "#111827",
            whiteSpace: "pre-wrap",
          }}
        >
          {shown}
          <span
            style={{
              display: "inline-block",
              width: 4,
              height: "0.9em",
              marginLeft: 4,
              verticalAlign: "middle",
              backgroundColor: theme.accent,
              opacity: cursorOn ? 1 : 0,
            }}
          />
        </div>

        {/* Send icon */}
        <div
          style={{
            marginTop: 28,
            display: "flex",
            justifyContent: "flex-end",
          }}
        >
          <div
            style={{
              width: 48,
              height: 48,
              borderRadius: "50%",
              backgroundColor: charCount >= safePrompt.length ? theme.accent : "#111827",
              color: charCount >= safePrompt.length ? "#111827" : "#FFFFFF",
              display: "flex",
              alignItems: "center",
              justifyContent: "center",
              fontSize: 22,
              fontWeight: 900,
            }}
          >
            ↑
          </div>
        </div>
      </div>
    </div>
  );
};
