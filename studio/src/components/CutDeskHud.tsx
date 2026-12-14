import React from "react";
import { AbsoluteFill, useCurrentFrame, useVideoConfig } from "remotion";
import { FONT_STACK, MONO_STACK } from "../theme";
import { Chapter, ThemeSpec } from "../types";

const formatTC = (frame: number, fps: number): string => {
  const totalSec = Math.floor(frame / fps);
  const f = frame % fps;
  const hh = String(Math.floor(totalSec / 3600)).padStart(2, "0");
  const mm = String(Math.floor((totalSec % 3600) / 60)).padStart(2, "0");
  const ss = String(totalSec % 60).padStart(2, "0");
  const ff = String(f).padStart(2, "0");
  return `${hh}:${mm}:${ss}:${ff}`;
};

export const CutDeskHud: React.FC<{
  theme: ThemeSpec;
  chapters: Chapter[];
}> = ({ theme, chapters }) => {
  const frame = useCurrentFrame();
  const { fps, width, height } = useVideoConfig();
  const isPortrait = height > width;
  const t = frame / fps;

  if (!theme.show_hud) return null;

  const padX = isPortrait ? 32 : 40;
  const padY = isPortrait ? 36 : 24;

  return (
    <AbsoluteFill style={{ pointerEvents: "none", fontFamily: FONT_STACK }}>
      {/* Corner L-brackets */}
      {[
        { top: padY - 6, left: padX - 10, bt: 2, bl: 2 },
        { top: padY - 6, right: padX - 10, bt: 2, br: 2 },
        { bottom: padY - 6, left: padX - 10, bb: 2, bl: 2 },
        { bottom: padY - 6, right: padX - 10, bb: 2, br: 2 },
      ].map((c, idx) => (
        <div
          key={idx}
          style={{
            position: "absolute",
            width: 18,
            height: 18,
            top: c.top,
            bottom: c.bottom,
            left: c.left,
            right: c.right,
            borderTop: c.bt ? `${c.bt}px solid ${theme.accent}66` : undefined,
            borderBottom: c.bb ? `${c.bb}px solid ${theme.accent}66` : undefined,
            borderLeft: c.bl ? `${c.bl}px solid ${theme.accent}66` : undefined,
            borderRight: c.br ? `${c.br}px solid ${theme.accent}66` : undefined,
          }}
        />
      ))}

      {/* Top row: Author tag (left), Chapter Bar (center), Timecode (right) */}
      <div
        style={{
          position: "absolute",
          top: padY,
          left: padX,
          right: padX,
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
          gap: isPortrait ? 10 : 16,
        }}
      >
        {/* Top-left tag (hidden in white-label mode when author_tag is empty) */}
        <div
          style={{
            display: "flex",
            alignItems: "center",
            gap: 8,
            flexShrink: 0,
            minWidth: isPortrait ? 84 : 140,
            maxWidth: isPortrait ? 185 : 260,
            overflow: "hidden",
            whiteSpace: "nowrap",
            fontFamily: MONO_STACK,
            fontSize: isPortrait ? 16 : 14,
            letterSpacing: 1.2,
            color: theme.text_muted,
          }}
        >
          {Boolean(theme.author_tag && theme.author_tag.trim()) && (
            <>
              <span
                style={{
                  width: 8,
                  height: 8,
                  borderRadius: 2,
                  backgroundColor: theme.accent,
                  display: "inline-block",
                  flexShrink: 0,
                }}
              />
              <span style={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                {theme.author_tag}
              </span>
            </>
          )}
        </div>

        {/* Center chapter bar (strictly bounded so timecode is never pushed off-screen) */}
        {theme.show_chapter_bar && chapters.length > 0 && (
          <div
            style={{
              display: "flex",
              alignItems: "center",
              gap: isPortrait ? 6 : 10,
              flex: "0 1 auto",
              minWidth: 0,
              maxWidth: isPortrait ? 560 : 1140,
              overflow: "hidden",
              backgroundColor: "rgba(15, 17, 23, 0.78)",
              border: "1px solid rgba(255,255,255,0.1)",
              borderRadius: 999,
              padding: isPortrait ? "6px 12px" : "6px 16px",
              backdropFilter: "blur(8px)",
            }}
          >
            {chapters.map((ch) => {
              const active = t >= ch.start && t < ch.end;
              const done = t >= ch.end;
              const prog = active
                ? Math.min(1, Math.max(0, (t - ch.start) / Math.max(0.1, ch.end - ch.start)))
                : done
                  ? 1
                  : 0;
              const maxTitleW = isPortrait
                ? Math.max(46, Math.floor(420 / Math.max(1, chapters.length)))
                : 150;
              return (
                <div
                  key={ch.id}
                  style={{
                    display: "flex",
                    flexDirection: "column",
                    gap: 3,
                    flex: "0 1 auto",
                    minWidth: isPortrait ? 56 : 104,
                  }}
                >
                  <div
                    style={{
                      display: "flex",
                      alignItems: "center",
                      justifyContent: "center",
                      gap: 4,
                      fontSize: isPortrait ? 13 : 13,
                      fontWeight: active ? 700 : 500,
                      color: active ? theme.accent : done ? theme.text_primary : theme.text_muted,
                      whiteSpace: "nowrap",
                      minWidth: 0,
                    }}
                  >
                    <span style={{ opacity: 0.7, fontFamily: MONO_STACK, flexShrink: 0 }}>{ch.id}</span>
                    <span
                      style={{
                        overflow: "hidden",
                        textOverflow: "ellipsis",
                        whiteSpace: "nowrap",
                        maxWidth: maxTitleW,
                      }}
                    >
                      {ch.title}
                    </span>
                    {done && <span style={{ color: theme.accent, fontSize: 11, flexShrink: 0 }}>✓</span>}
                  </div>
                  <div
                    style={{
                      height: 3,
                      width: "100%",
                      borderRadius: 2,
                      backgroundColor: "rgba(255,255,255,0.12)",
                      overflow: "hidden",
                    }}
                  >
                    <div
                      style={{
                        height: "100%",
                        width: `${prog * 100}%`,
                        backgroundColor: theme.accent,
                      }}
                    />
                  </div>
                </div>
              );
            })}
          </div>
        )}

        {/* Top-right timecode */}
        <div
          style={{
            flexShrink: 0,
            minWidth: isPortrait ? 142 : 150,
            textAlign: "right",
            fontFamily: MONO_STACK,
            fontSize: isPortrait ? 16 : 14,
            color: theme.text_muted,
            letterSpacing: 1.0,
            whiteSpace: "nowrap",
            fontVariantNumeric: "tabular-nums",
          }}
        >
          ● {formatTC(frame, fps)}
        </div>
      </div>

      {/* Bottom-left subtle disclaimer (hidden in white-label mode when empty) */}
      {Boolean(theme.disclaimer && theme.disclaimer.trim()) && (
        <div
          style={{
            position: "absolute",
            bottom: isPortrait ? 18 : 14,
            left: padX,
            fontSize: isPortrait ? 14 : 12,
            color: "rgba(255,255,255,0.34)",
            letterSpacing: 0.6,
          }}
        >
          {theme.disclaimer}
        </div>
      )}
    </AbsoluteFill>
  );
};
