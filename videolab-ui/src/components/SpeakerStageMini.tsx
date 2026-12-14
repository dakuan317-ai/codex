import React, { useRef } from "react";
import { PlanningRow } from "../types";

interface Props {
  row: PlanningRow;
  isPortrait: boolean;
  hasAlpha: boolean;
  onChange: (patch: Partial<PlanningRow>) => void;
}

/**
 * Interactive 9:16 / 16:9 Mini Stage Canvas for drag-and-zoom free speaker camera control.
 * Lets users drag speaker position (X/Y), adjust scale (35%-150%), switch presenter shape
 * (full / rounded / circle / transparent cutout / hidden), and toggle accent rim outline.
 */
export const SpeakerStageMini: React.FC<Props> = ({ row, isPortrait, hasAlpha, onChange }) => {
  const boxRef = useRef<HTMLDivElement | null>(null);
  const draggingRef = useRef(false);

  const layout = row.speaker_layout || "fullscreen";
  const isHidden = layout === "hidden";
  const shape = row.speaker_shape || (hasAlpha && layout !== "split" ? "cutout" : layout === "fullscreen" ? "full" : "rounded");
  const rawX = typeof row.speaker_x === "number" ? row.speaker_x : 50;
  const rawY = typeof row.speaker_y === "number" ? row.speaker_y : 50;
  const rawScale = typeof row.speaker_scale === "number" ? row.speaker_scale : layout === "fullscreen" ? 1.0 : 0.4;
  const isDefaultCoords = rawX === 50 && rawY === 50 && Math.abs(rawScale - 1.0) < 0.01;
  const spkX =
    isDefaultCoords && layout === "pip_bottom_left"
      ? 24
      : isDefaultCoords && layout === "pip_bottom_right"
        ? 77
        : rawX;
  const spkY =
    isDefaultCoords && (layout === "pip_bottom_left" || layout === "pip_bottom_right")
      ? 68
      : isDefaultCoords && layout === "split"
        ? 74
        : rawY;
  const spkScale =
    isDefaultCoords && (layout === "pip_bottom_left" || layout === "pip_bottom_right")
      ? 0.36
      : isDefaultCoords && layout === "split"
        ? 0.55
        : rawScale;
  const spkOutline = Boolean(row.speaker_outline);

  const updatePosFromEvent = (clientX: number, clientY: number) => {
    const el = boxRef.current;
    if (!el) return;
    const rect = el.getBoundingClientRect();
    if (rect.width <= 0 || rect.height <= 0) return;
    const nx = Math.round(Math.max(8, Math.min(92, ((clientX - rect.left) / rect.width) * 100)));
    const ny = Math.round(Math.max(10, Math.min(90, ((clientY - rect.top) / rect.height) * 100)));
    if (!Number.isFinite(nx) || !Number.isFinite(ny)) return;
    onChange({
      speaker_layout: shape === "full" && layout === "fullscreen" ? "fullscreen" : "custom",
      speaker_x: nx,
      speaker_y: ny,
    });
  };

  const handlePointerDown = (e: React.PointerEvent<HTMLDivElement>) => {
    if (isHidden) return;
    draggingRef.current = true;
    try {
      e.currentTarget.setPointerCapture(e.pointerId);
    } catch {
      // ignore if capture not supported
    }
    updatePosFromEvent(e.clientX, e.clientY);
  };

  const handlePointerMove = (e: React.PointerEvent<HTMLDivElement>) => {
    if (!draggingRef.current) return;
    updatePosFromEvent(e.clientX, e.clientY);
  };

  const handlePointerUp = (e: React.PointerEvent<HTMLDivElement>) => {
    if (draggingRef.current) {
      draggingRef.current = false;
      try {
        if (e.currentTarget.hasPointerCapture?.(e.pointerId)) {
          e.currentTarget.releasePointerCapture(e.pointerId);
        }
      } catch {
        // ignore release error
      }
    }
  };

  const canvasW = isPortrait ? 126 : 196;
  const canvasH = isPortrait ? 224 : 110;

  const isCircle = shape === "circle";
  const isCutout = shape === "cutout";
  const isFull = shape === "full" && layout === "fullscreen";
  const spkW = isFull
    ? Math.round(canvasW * Math.max(0.5, Math.min(1.5, spkScale)))
    : isCircle
      ? Math.round(Math.min(canvasW, canvasH) * 0.85 * spkScale)
      : Math.round(canvasW * (isCutout ? 0.85 : 0.78) * spkScale);
  const spkH = isFull
    ? Math.round(canvasH * Math.max(0.5, Math.min(1.5, spkScale)))
    : isCircle
      ? spkW
      : Math.round(canvasH * (isCutout ? 0.75 : 0.54) * spkScale);

  const presets: Array<{ label: string; patch: Partial<PlanningRow> }> = [
    { label: "居中全屏", patch: { speaker_layout: "fullscreen", speaker_x: 50, speaker_y: 50, speaker_scale: 1.0, speaker_shape: "full" } },
    { label: "特写 1.12x", patch: { speaker_layout: "fullscreen", speaker_x: 50, speaker_y: 46, speaker_scale: 1.12, speaker_shape: "full" } },
    { label: "右下气泡", patch: { speaker_layout: "custom", speaker_x: 77, speaker_y: 64, speaker_scale: 0.36, speaker_shape: "circle" } },
    { label: "左下浮窗", patch: { speaker_layout: "custom", speaker_x: 24, speaker_y: 64, speaker_scale: 0.38, speaker_shape: "rounded" } },
    { label: "抠像前景", patch: { speaker_layout: "custom", speaker_x: 50, speaker_y: 62, speaker_scale: 0.82, speaker_shape: "cutout", speaker_outline: true } },
    { label: "隐藏人物", patch: { speaker_layout: "hidden" } },
  ];

  return (
    <div className="flex flex-wrap items-start gap-3 rounded-lg border border-border bg-bg-1/80 p-2.5">
      {/* Interactive Drag Canvas */}
      <div className="flex flex-col items-center gap-1 shrink-0">
        <div
          ref={boxRef}
          onPointerDown={handlePointerDown}
          onPointerMove={handlePointerMove}
          onPointerUp={handlePointerUp}
          onPointerCancel={handlePointerUp}
          style={{ width: canvasW, height: canvasH }}
          className="relative rounded-md border border-border bg-gradient-to-b from-slate-900 to-slate-950 overflow-hidden cursor-crosshair select-none touch-none"
          title="在画布内直接鼠标拖动调整口播人物位置"
        >
          {/* Visual Card / B-roll Zone hint */}
          {row.component_type !== "clean_talk" && (
            <div className="absolute inset-x-2 top-4 h-[44%] rounded border border-dashed border-sky-400/35 bg-sky-400/5 flex items-center justify-center text-[9px] text-sky-300/70 pointer-events-none">
              动效/空镜区
            </div>
          )}

          {/* Speaker Preview Box */}
          {!isHidden && (
            <>
              <div
                style={{
                  left: `${spkX}%`,
                  top: `${spkY}%`,
                  width: spkW,
                  height: spkH,
                  transform: "translate(-50%, -50%)",
                  borderRadius: isCircle ? "9999px" : isFull ? 0 : 8,
                }}
                className={`absolute flex flex-col items-center justify-center pointer-events-none transition-all duration-75 ${
                  isCutout
                    ? "bg-emerald-500/20 border-2 border-dashed border-emerald-400 text-emerald-200"
                    : isFull
                      ? "bg-amber-400/15 border border-amber-400/60 text-amber-200"
                      : "bg-amber-400/25 border-2 border-amber-400 text-amber-100 shadow-lg"
                }`}
              >
                <span className="text-[10px] font-bold leading-none">
                  {isCutout ? "抠像人像" : isCircle ? "气泡" : isFull ? "全屏人像" : "浮窗"}
                </span>
                <span className="text-[9px] font-mono opacity-80">{Math.round(spkScale * 100)}%</span>
                {isFull && (
                  <span className="text-[8px] font-mono text-amber-300/90 mt-0.5">
                    焦点 {Math.round(spkX)}%,{Math.round(spkY)}%
                  </span>
                )}
              </div>
              {isFull && (
                <div
                  style={{ left: `${spkX}%`, top: `${spkY}%`, transform: "translate(-50%, -50%)" }}
                  className="absolute h-2.5 w-2.5 rounded-full border border-amber-300 bg-amber-400/70 pointer-events-none shadow"
                />
              )}
            </>
          )}

          {/* Subtitle Safe Zone Guide */}
          <div
            className="absolute inset-x-1.5 rounded border border-dashed border-amber-300/35 bg-amber-300/5 text-center text-[8px] text-amber-200/70 pointer-events-none"
            style={{ bottom: isPortrait ? "14%" : "6%", height: 14, lineHeight: "14px" }}
          >
            字幕安全区
          </div>
        </div>
        <span className="text-[10px] text-fg-3">
          {isFull ? "拖动调整全屏构图焦点" : "鼠标拖动人像位置"}
        </span>
      </div>

      {/* Controls: Presets + Sliders + Shape + Outline */}
      <div className="flex-1 min-w-[230px] flex flex-col gap-2 text-[11px]">
        <div className="flex flex-wrap items-center gap-1">
          {presets.map((p) => (
            <button
              key={p.label}
              type="button"
              onClick={() => onChange(p.patch)}
              className="rounded border border-border bg-bg-2 hover:border-accent hover:text-accent px-2 py-0.5 text-[10px] text-fg-2 transition-colors"
            >
              {p.label}
            </button>
          ))}
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
          <label className="flex flex-col gap-0.5">
            <span className="text-[10px] text-fg-3 font-mono">缩放 Scale: {Math.round(spkScale * 100)}%</span>
            <input
              type="range"
              min={30}
              max={150}
              step={2}
              disabled={isHidden}
              value={Math.round(spkScale * 100)}
              onChange={(e) => onChange({ speaker_scale: Number(e.target.value) / 100 })}
              className="accent-amber-400 h-4"
            />
          </label>
          <label className="flex flex-col gap-0.5">
            <span className="text-[10px] text-fg-3 font-mono">水平 X: {Math.round(spkX)}%</span>
            <input
              type="range"
              min={8}
              max={92}
              step={1}
              disabled={isHidden}
              value={Math.round(spkX)}
              onChange={(e) =>
                onChange({
                  speaker_layout: shape === "full" && layout === "fullscreen" ? "fullscreen" : "custom",
                  speaker_x: Number(e.target.value),
                })
              }
              className="accent-amber-400 h-4"
            />
          </label>
          <label className="flex flex-col gap-0.5">
            <span className="text-[10px] text-fg-3 font-mono">垂直 Y: {Math.round(spkY)}%</span>
            <input
              type="range"
              min={10}
              max={90}
              step={1}
              disabled={isHidden}
              value={Math.round(spkY)}
              onChange={(e) =>
                onChange({
                  speaker_layout: shape === "full" && layout === "fullscreen" ? "fullscreen" : "custom",
                  speaker_y: Number(e.target.value),
                })
              }
              className="accent-amber-400 h-4"
            />
          </label>
        </div>

        <div className="flex flex-wrap items-center gap-2 pt-0.5">
          <span className="text-[10px] text-fg-3">人像形态：</span>
          {(
            [
              ["full", "全屏"],
              ["rounded", "圆角浮窗"],
              ["circle", "圆形气泡"],
              ["cutout", "透明抠像"],
            ] as const
          ).map(([val, lbl]) => (
            <button
              key={val}
              type="button"
              onClick={() =>
                onChange({
                  speaker_layout: val === "full" ? "fullscreen" : "custom",
                  speaker_shape: val,
                  speaker_scale: val === "full" ? 1.0 : val === "cutout" ? Math.max(0.65, spkScale) : Math.min(0.55, spkScale),
                })
              }
              className={`rounded px-2 py-0.5 text-[10px] border transition-colors ${
                !isHidden && shape === val
                  ? "border-accent bg-accent/20 text-accent font-semibold"
                  : "border-border bg-bg-2 text-fg-2 hover:border-fg-3"
              }`}
            >
              {lbl}
            </button>
          ))}
          <label className="flex items-center gap-1 text-[10px] text-emerald-300 cursor-pointer ml-auto">
            <input
              type="checkbox"
              checked={spkOutline}
              onChange={(e) => onChange({ speaker_outline: e.target.checked })}
              className="accent-emerald-400"
            />
            <span>人物亮色描边 (小Lin说风)</span>
          </label>
        </div>
      </div>
    </div>
  );
};
