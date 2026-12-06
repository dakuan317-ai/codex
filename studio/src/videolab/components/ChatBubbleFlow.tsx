import React from "react";
import { interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import { FONT_STACK } from "../../theme";
import { VideoLabTheme } from "../types";

export const ChatBubbleFlow: React.FC<{
  title: string;
  messages?: Array<{ user?: string; sender?: string; text: string; side?: "left" | "right" }>;
  startFrame: number;
  theme: VideoLabTheme;
}> = ({
  title,
  messages = [
    { user: "观众提问", text: "这套方法具体应该怎么落地？", side: "left" },
    { user: "核心拆解", text: "拆解成三个关键动作，直接照做即可。", side: "right" },
  ],
  startFrame,
  theme,
}) => {
  const frame = useCurrentFrame();
  const { fps, width, height } = useVideoConfig();
  const isPortrait = height > width;
  const local = Math.max(0, frame - startFrame);

  return (
    <div style={{ width: "92%", maxWidth: isPortrait ? 920 : 1140, fontFamily: FONT_STACK, display: "flex", flexDirection: "column", gap: 20 }}>
      <div style={{ fontSize: isPortrait ? 42 : 44, fontWeight: 900, color: theme.accent, marginBottom: 6 }}>
        💬 {title}
      </div>
      {messages.slice(0, 4).map((m, i) => {
        const sp = spring({ frame: Math.max(0, local - i * 10), fps, config: { damping: 13, stiffness: 180 } });
        const isRight = m.side === "right";
        const speakerName = m.user || m.sender || (isRight ? "核心观点" : "提问");
        return (
          <div
            key={i}
            style={{
              alignSelf: isRight ? "flex-end" : "flex-start",
              maxWidth: "84%",
              opacity: sp,
              transform: `translateY(${interpolate(sp, [0, 1], [28, 0])}px) scale(${interpolate(sp, [0, 1], [0.92, 1])})`,
              backgroundColor: isRight ? theme.accent : "#1E293B",
              color: isRight ? "#0F172A" : "#F8FAFC",
              border: isRight ? "3px solid #FFFFFF" : "2px solid rgba(255,255,255,0.16)",
              borderRadius: isRight ? "22px 22px 6px 22px" : "22px 22px 22px 6px",
              padding: "20px 28px",
              boxShadow: "0 18px 40px rgba(0,0,0,0.55)",
            }}
          >
            <div style={{ fontSize: 18, fontWeight: 800, opacity: 0.72, marginBottom: 6 }}>{speakerName}</div>
            <div style={{ fontSize: isPortrait ? 32 : 30, fontWeight: 800, lineHeight: 1.35 }}>{m.text}</div>
          </div>
        );
      })}
    </div>
  );
};
