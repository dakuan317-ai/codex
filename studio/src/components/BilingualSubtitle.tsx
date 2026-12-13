import React from "react";
import { AbsoluteFill, interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import { FONT_STACK } from "../theme";
import { SubtitleCue, SubtitleWord, ThemeSpec } from "../types";

/** Group single-char Whisper Chinese tokens into natural 2-4 char reading phrases (eliminates letter-by-letter jitter). */
const synthesizeWordTokens = (cue: SubtitleCue): SubtitleWord[] => {
  const normZh = (cue.zh || "").replace(/[\s，。！？、；：,.!?;:·"'“”‘’]+/g, "").toLowerCase();
  const normWords = (cue.words || []).map((w) => w.word || "").join("").replace(/[\s，。！？、；：,.!?;:·"'“”‘’]+/g, "").toLowerCase();
  if (cue.words && cue.words.length > 0 && (!normZh || normWords === normZh)) {
    const grouped: SubtitleWord[] = [];
    for (const raw of cue.words) {
      const w = (raw.word || "").trim();
      if (!w) continue;
      const isPunct = /^[，。！？、；：,.!?;:·]$/.test(w);
      const isSingleZh = w.length === 1 && /[\u4e00-\u9fff]/.test(w);
      const prev = grouped[grouped.length - 1];
      if (prev && isPunct) {
        prev.word += w;
        prev.end = Math.max(prev.end, raw.end);
      } else if (
        prev &&
        isSingleZh &&
        /^[\u4e00-\u9fff]+$/.test(prev.word) &&
        prev.word.length < 3 &&
        raw.start - prev.end < 0.22
      ) {
        prev.word += w;
        prev.end = Math.max(prev.end, raw.end);
      } else {
        grouped.push({ word: w, start: raw.start, end: raw.end });
      }
    }
    if (grouped.length > 0) return grouped;
  }
  const text = (cue.zh || "").trim();
  if (!text) return [];
  const rawTokens = text.match(/[A-Za-z0-9]+(?:[.%+-][A-Za-z0-9]+)*|[\u4e00-\u9fff]{1,3}|[^\s]/g) || [text];
  const merged: string[] = [];
  for (const tk of rawTokens) {
    if (merged.length > 0 && /^[，。！？、；：,.!?;:·]$/.test(tk)) {
      merged[merged.length - 1] += tk;
    } else {
      merged.push(tk);
    }
  }
  const totalChars = merged.reduce((acc, s) => acc + Math.max(1, s.length), 0) || 1;
  const dur = Math.max(0.25, cue.end - cue.start);
  let cur = cue.start;
  return merged.map((word) => {
    const wDur = dur * (Math.max(1, word.length) / totalChars);
    const out = { word, start: cur, end: cur + wDur };
    cur += wDur;
    return out;
  });
};

export const BilingualSubtitle: React.FC<{
  subtitles: SubtitleCue[];
  theme: ThemeSpec;
}> = ({ subtitles, theme }) => {
  const frame = useCurrentFrame();
  const { fps, width, height } = useVideoConfig();
  const isPortrait = height > width;
  const t = frame / fps;

  const cue = subtitles.find((s) => t >= s.start && t <= s.end);
  if (!cue) return null;

  const localFrames = Math.max(0, (t - cue.start) * fps);
  const opacity = interpolate(localFrames, [0, 4], [0, 1], { extrapolateRight: "clamp" });
  const enterY = interpolate(localFrames, [0, 5], [14, 0], { extrapolateRight: "clamp" });
  const tokens = synthesizeWordTokens(cue);
  const highlights = (cue.highlights || []).filter(Boolean).map((h) => h.toLowerCase());

  const pos = theme.subtitle_position || "standard";
  const sz = theme.subtitle_size || "md";
  const subStyle = theme.subtitle_style || "stroke";
  const bottomPad = isPortrait
    ? pos === "low"
      ? 240
      : pos === "high"
        ? 390
        : 310
    : pos === "low"
      ? 32
      : pos === "high"
        ? 84
        : 48;
  const zhFontSize = isPortrait
    ? sz === "sm"
      ? 42
      : sz === "lg"
        ? 58
        : 50
    : sz === "sm"
      ? 34
      : sz === "lg"
        ? 46
        : 40;

  const containerBoxStyle: React.CSSProperties =
    subStyle === "pill"
      ? {
          textAlign: "center",
          opacity,
          transform: `translateY(${enterY}px)`,
          maxWidth: isPortrait ? 940 : 1260,
          backgroundColor: "rgba(9, 10, 16, 0.56)",
          backdropFilter: "blur(8px)",
          borderRadius: 18,
          padding: isPortrait ? "14px 24px" : "10px 22px",
          border: "1px solid rgba(255, 255, 255, 0.14)",
          boxShadow: "0 14px 36px rgba(0, 0, 0, 0.55)",
        }
      : subStyle === "magazine"
        ? {
            textAlign: "center",
            opacity,
            transform: `translateY(${enterY}px)`,
            maxWidth: isPortrait ? 940 : 1260,
            backgroundColor: "#0B0F1A",
            borderRadius: 8,
            padding: isPortrait ? "14px 26px" : "10px 24px",
            border: `3px solid ${theme.accent}`,
            boxShadow: `8px 8px 0px ${theme.accent}CC, 0 18px 40px rgba(0,0,0,0.68)`,
          }
        : {
            // "stroke": Clean Douyin/XHS top-creator frameless double-outline style (zero box blocking presenter!)
            textAlign: "center",
            opacity,
            transform: `translateY(${enterY}px)`,
            maxWidth: isPortrait ? 960 : 1280,
            padding: isPortrait ? "6px 14px" : "4px 12px",
          };

  const textStrokeStyle: React.CSSProperties =
    subStyle === "stroke"
      ? {
          WebkitTextStroke: isPortrait ? "5px rgba(8, 10, 16, 0.96)" : "4px rgba(8, 10, 16, 0.96)",
          paintOrder: "stroke fill",
          textShadow:
            "0 5px 14px rgba(0,0,0,0.95), 0 0 6px rgba(0,0,0,0.9), 0 2px 2px rgba(0,0,0,0.95)",
        }
      : {
          textShadow:
            "0 3px 10px rgba(0,0,0,0.95), 0 0 4px rgba(0,0,0,0.9), 2px 2px 0 rgba(0,0,0,0.85)",
        };

  return (
    <AbsoluteFill
      style={{
        justifyContent: "flex-end",
        alignItems: "center",
        // 9:16 portrait sits in configurable safe-zone above Douyin/Xiaohongshu/WeChat Channels UI chrome
        paddingBottom: bottomPad,
        paddingLeft: isPortrait ? 48 : 120,
        paddingRight: isPortrait ? 48 : 120,
        pointerEvents: "none",
        fontFamily: FONT_STACK,
      }}
    >
      <div style={containerBoxStyle}>
        <div
          style={{
            display: "flex",
            flexWrap: "wrap",
            justifyContent: "center",
            alignItems: "baseline",
            rowGap: 6,
            columnGap: 2,
            fontSize: zhFontSize,
            fontWeight: 900,
            color: "#FFFFFF",
            lineHeight: 1.32,
            letterSpacing: 1.2,
            textWrap: "balance",
            ...textStrokeStyle,
          }}
        >
          {tokens.map((tk, i) => {
            const isActive = t >= tk.start && t <= tk.end + 0.08;
            const isPast = t > tk.end + 0.08;
            const isLatinOrNum = /^[A-Za-z0-9]/.test(tk.word);
            const strippedWord = tk.word
              .toLowerCase()
              .replace(/[\s，。！？、；：,.!?;:·"'“”‘’()（）【】《》\-—…]+/g, "");
            const FILLER_1CHAR = new Set([
              "的", "了", "呢", "吗", "吧", "啊", "哦", "嗯", "呀", "嘛",
              "就", "都", "也", "和", "与", "在", "是", "有", "我", "你",
              "他", "它", "这", "那", "一", "个", "a", "i",
            ]);
            const isKeyword =
              strippedWord.length >= 2
                ? highlights.some((h) => {
                    const cleanH = h.replace(/[\s，。！？、；：,.!?;:·"'“”‘’]+/g, "");
                    if (!cleanH) return false;
                    return strippedWord.includes(cleanH) || cleanH.includes(strippedWord);
                  })
                : strippedWord.length === 1 && !FILLER_1CHAR.has(strippedWord)
                  ? highlights.some(
                      (h) => h.replace(/[\s，。！？、；：,.!?;:·"'“”‘’]+/g, "") === strippedWord
                    )
                  : false;
            const popFrames = Math.max(0, (t - tk.start) * fps);
            const popSpring = isActive
              ? spring({ frame: popFrames, fps, config: { damping: 12, stiffness: 280 } })
              : 0;
            const scale = isActive ? interpolate(popSpring, [0, 1], [1.14, 1.06]) : 1.0;
            const activeBg = theme.accent_soft || `${theme.accent}29`;

            return (
              <span
                key={i}
                style={{
                  display: "inline-block",
                  marginLeft: isLatinOrNum ? 4 : 0,
                  marginRight: isLatinOrNum ? 4 : 0,
                  padding: isActive ? "0 4px" : "0 1px",
                  borderRadius: 8,
                  color: isActive ? theme.accent : isKeyword ? theme.accent : isPast ? "#FFFFFF" : "rgba(255,255,255,0.92)",
                  backgroundColor: isActive && subStyle !== "stroke" ? activeBg : "transparent",
                  transform: `scale(${scale})`,
                  fontWeight: isActive || isKeyword ? 900 : 800,
                }}
              >
                {tk.word}
              </span>
            );
          })}
        </div>
        {cue.en && (
          <div
            style={{
              marginTop: 6,
              fontSize: isPortrait ? 24 : 21,
              fontWeight: 600,
              color: "rgba(229, 231, 235, 0.92)",
              textShadow: "0 2px 8px rgba(0,0,0,0.98)",
              letterSpacing: 0.5,
            }}
          >
            {cue.en}
          </div>
        )}
      </div>
    </AbsoluteFill>
  );
};
