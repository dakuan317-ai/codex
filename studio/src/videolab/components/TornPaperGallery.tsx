import React from "react";
import { interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import { FONT_STACK, MONO_STACK, SERIF_STACK } from "../../theme";
import { VideoLabTheme } from "../types";

const TORN_BOTTOM_CLIP =
  "polygon(0% 0%, 100% 0%, 100% 93%, 95% 98%, 90% 94%, 84% 99%, 78% 93%, 72% 98%, 65% 94%, 59% 99%, 52% 94%, 46% 99%, 39% 93%, 33% 98%, 26% 94%, 20% 99%, 13% 93%, 7% 98%, 0% 94%)";

export const TornPaperGallery: React.FC<{
  title: string;
  cards?: Array<{ tag?: string; title?: string; note?: string; text?: string } | string>;
  startFrame: number;
  theme: VideoLabTheme;
}> = ({
  title,
  cards = [
    { tag: "01 要点", title: "核心洞察拆解", note: "提炼最关键的结论" },
    { tag: "02 关键", title: "实操验证路径", note: "可直接复用的方法" },
    { tag: "03 结果", title: "最终量化收益", note: "数据与案例双重印证" },
  ],
  startFrame,
  theme,
}) => {
  const frame = useCurrentFrame();
  const { fps, width, height } = useVideoConfig();
  const isPortrait = height > width;
  const local = Math.max(0, frame - startFrame);
  const step = Math.floor(local / Math.max(1, Math.round(fps / 6)));
  const normCards = (Array.isArray(cards) ? cards : [])
    .slice(0, 3)
    .map((raw, i) =>
      typeof raw === "string"
        ? { tag: `0${i + 1} 要点`, title: raw, note: "" }
        : {
            tag: String(raw?.tag || `0${i + 1} 要点`),
            title: String(raw?.title || raw?.text || ""),
            note: String(raw?.note || ""),
          }
    )
    .filter((c) => Boolean(c.title));

  return (
    <div style={{ width: "95%", maxWidth: isPortrait ? 960 : 1260, fontFamily: FONT_STACK }}>
      <div
        style={{
          fontFamily: SERIF_STACK,
          fontSize: isPortrait ? 48 : 50,
          fontWeight: 900,
          color: "#FFFFFF",
          marginBottom: 24,
          letterSpacing: 1.5,
          textShadow: "0 6px 20px rgba(0,0,0,0.65)",
        }}
      >
        {title}
      </div>
      <div style={{ display: "grid", gridTemplateColumns: isPortrait ? "1fr" : "repeat(3, 1fr)", gap: 22 }}>
        {normCards.map((c, i) => {
          const sp = spring({ frame: Math.max(0, local - i * 7), fps, config: { damping: 12, stiffness: 170 } });
          const tilt = (i === 1 ? 2.0 : -2.2) + ((step + i) % 2 ? 0.45 : -0.45);
          return (
            <div
              key={i}
              style={{
                position: "relative",
                filter: "drop-shadow(10px 12px 0px #0F172A) drop-shadow(0 18px 34px rgba(0,0,0,0.45))",
                transform: `translateY(${interpolate(sp, [0, 1], [48, 0])}px) rotate(${tilt}deg)`,
              }}
            >
              {/* Masking tape strip */}
              <div
                style={{
                  position: "absolute",
                  top: -14,
                  left: "50%",
                  transform: "translateX(-50%) rotate(-3deg)",
                  width: 112,
                  height: 26,
                  backgroundColor: "rgba(253,230,138,0.92)",
                  border: "2px solid #0F172A",
                  zIndex: 3,
                }}
              />
              <div
                style={{
                  position: "relative",
                  backgroundColor: i === 1 ? theme.accent : "#FAF7F0",
                  backgroundImage:
                    "radial-gradient(rgba(15,23,42,0.08) 1px, transparent 1px), repeating-linear-gradient(125deg, rgba(15,23,42,0.03) 0px, rgba(15,23,42,0.03) 2px, transparent 2px, transparent 8px)",
                  backgroundSize: "10px 10px, 16px 16px",
                  color: "#0F172A",
                  border: "4px solid #0F172A",
                  borderBottom: "none",
                  borderRadius: "6px 6px 0 0",
                  padding: "30px 26px 34px",
                  clipPath: TORN_BOTTOM_CLIP,
                }}
              >
                <div
                  style={{
                    display: "inline-block",
                    fontFamily: MONO_STACK,
                    fontSize: 16,
                    fontWeight: 900,
                    color: i === 1 ? "#FAF7F0" : theme.danger,
                    backgroundColor: i === 1 ? "#0F172A" : "transparent",
                    padding: i === 1 ? "3px 10px" : 0,
                    borderRadius: i === 1 ? 6 : 0,
                    marginBottom: 8,
                  }}
                >
                  {c.tag}
                </div>
                <div style={{ fontFamily: SERIF_STACK, fontSize: isPortrait ? 36 : 32, fontWeight: 900, lineHeight: 1.2 }}>
                  {c.title}
                </div>
                <div style={{ marginTop: 10, fontSize: isPortrait ? 24 : 21, fontWeight: 700, opacity: 0.82 }}>
                  {c.note}
                </div>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
};
