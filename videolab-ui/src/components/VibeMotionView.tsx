import React, { useEffect, useRef, useState } from "react";
import {
  Code2,
  Cpu,
  Download,
  Film,
  Pause,
  Play,
  RefreshCw,
  Sparkles,
  Volume2,
} from "lucide-react";
import { Badge } from "./ui/badge";
import { Button } from "./ui/button";
import { Input } from "./ui/input";
import { Label } from "./ui/label";
import { Slider } from "./ui/slider";
import { Switch } from "./ui/switch";
import { Textarea } from "./ui/textarea";
import type { MotionTexture, ShotcraftRecipe, StylePreset, StylePresetId } from "../types";
import { videolabApi } from "../api";

interface Props {
  isActive?: boolean;
  recipes: ShotcraftRecipe[];
  presets: StylePreset[];
  stylePreset: StylePresetId;
  lowMem2d: boolean;
  onRenderedOutput: (url: string, path: string) => void;
  onToast: (msg: string) => void;
}

const TEXTURE_TABS: Array<{ id: "all" | MotionTexture; label: string }> = [
  { id: "all", label: "全部 12 配方" },
  { id: "2d_canvas", label: "2D 画布" },
  { id: "spring_ui", label: "Spring UI" },
  { id: "camera_3d", label: "3D 运镜" },
  { id: "shader_fx", label: "Shader 特效" },
];

export const VibeMotionView: React.FC<Props> = ({
  isActive = true,
  recipes,
  presets,
  stylePreset,
  lowMem2d,
  onRenderedOutput,
  onToast,
}) => {
  const [filterTex, setFilterTex] = useState<"all" | MotionTexture>("all");
  const [selected, setSelected] = useState<ShotcraftRecipe | null>(recipes[0] || null);
  const [title, setTitle] = useState("20 格动效墙 · 2D 数学引擎");
  const [subtitle, setSubtitle] = useState("8GB 内存友好 · 60fps 无损逐帧渲染");
  const [fps, setFps] = useState(60);
  const [duration, setDuration] = useState(3.0);
  const [withSfx, setWithSfx] = useState(true);
  const [customHtml, setCustomHtml] = useState("");
  const [showCode, setShowCode] = useState(false);

  const [previewHtml, setPreviewHtml] = useState("");
  const [frameIdx, setFrameIdx] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [rendering, setRendering] = useState(false);
  const [renderedUrl, setRenderedUrl] = useState("");

  const iframeRef = useRef<HTMLIFrameElement | null>(null);
  const renderedVideoRef = useRef<HTMLVideoElement | null>(null);
  const stageBoxRef = useRef<HTMLDivElement | null>(null);
  const previewSeqRef = useRef(0);
  const frameFloatRef = useRef(0);
  const [stageScale, setStageScale] = useState(0.62);
  const totalFrames = Math.max(1, Math.round(duration * fps));

  useEffect(() => {
    if (!isActive) {
      setPlaying(false);
      try {
        renderedVideoRef.current?.pause();
      } catch {
        // ignore
      }
    }
  }, [isActive]);

  useEffect(() => {
    const el = stageBoxRef.current;
    if (!el) return;
    const update = () => {
      if (el.clientWidth > 0) setStageScale(el.clientWidth / 1280);
    };
    update();
    const ro = new ResizeObserver(update);
    ro.observe(el);
    return () => ro.disconnect();
  }, [showCode, renderedUrl]);

  useEffect(() => {
    if (!selected && recipes.length > 0) setSelected(recipes[0]);
  }, [recipes, selected]);

  const loadPreview = async (recipeObj?: ShotcraftRecipe | null, override?: { title?: string; duration?: number; fps?: number }) => {
    const r = recipeObj || selected;
    if (!r) return;
    const seq = ++previewSeqRef.current;
    try {
      const html = await videolabApi.previewMotionHtml({
        recipe_id: r.id,
        texture: r.texture,
        title: override?.title ?? title,
        subtitle,
        duration_sec: override?.duration ?? duration,
        fps: override?.fps ?? fps,
        width: 1280,
        height: 720,
        style_preset: stylePreset,
        low_memory_2d: lowMem2d,
        custom_html: customHtml,
      });
      if (seq !== previewSeqRef.current) return;
      setPreviewHtml(html);
      frameFloatRef.current = 0;
      setFrameIdx(0);
    } catch (e) {
      if (seq !== previewSeqRef.current) return;
      onToast(`预览加载失败：${String(e)}`);
    }
  };

  useEffect(() => {
    if (selected) void loadPreview(selected);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selected?.id, stylePreset, lowMem2d]);

  const seekIframe = (f: number) => {
    const clamped = Math.max(0, Math.min(totalFrames - 1, Math.floor(f)));
    frameFloatRef.current = clamped;
    setFrameIdx(clamped);
    try {
      const win = iframeRef.current?.contentWindow as unknown as {
        __VIDEOLAB_SEEK__?: (frame: number, fps: number, total: number) => void;
      };
      win?.__VIDEOLAB_SEEK__?.(clamped, fps, totalFrames);
    } catch {
      // ignore cross-tick iframe mount race
    }
  };

  // True wall-clock RAF driver: plays 30fps and 60fps recipes at exact 1.0x real-time speed & stops when hidden
  useEffect(() => {
    if (!playing || !isActive) return;
    let rafId = 0;
    let lastTs = performance.now();
    const tick = (now: number) => {
      const dt = Math.min(0.1, Math.max(0, (now - lastTs) / 1000));
      lastTs = now;
      frameFloatRef.current = (frameFloatRef.current + dt * fps) % totalFrames;
      const nxt = Math.floor(frameFloatRef.current);
      setFrameIdx((prev) => (prev === nxt ? prev : nxt));
      try {
        const win = iframeRef.current?.contentWindow as unknown as {
          __VIDEOLAB_SEEK__?: (frame: number, fps: number, total: number) => void;
        };
        win?.__VIDEOLAB_SEEK__?.(nxt, fps, totalFrames);
      } catch {
        // ignore
      }
      rafId = window.requestAnimationFrame(tick);
    };
    rafId = window.requestAnimationFrame(tick);
    return () => window.cancelAnimationFrame(rafId);
  }, [playing, isActive, fps, totalFrames]);

  const handleRenderMp4 = async () => {
    if (!selected) return;
    setRendering(true);
    try {
      const res = await videolabApi.renderMotion({
        recipe_id: selected.id,
        texture: selected.texture,
        title,
        subtitle,
        duration_sec: Math.max(1, Math.min(15, duration)),
        fps,
        width: 1280,
        height: 720,
        style_preset: stylePreset,
        low_memory_2d: lowMem2d,
        with_sfx: withSfx,
        custom_html: customHtml,
      });
      setRenderedUrl(res.download_url);
      onRenderedOutput(res.download_url, res.out_mp4);
      onToast(`Vibe Motion ${res.fps}fps MP4 渲染完成 (${res.total_frames} 帧)`);
    } catch (e) {
      onToast(`渲染失败：${String(e)}`);
    } finally {
      setRendering(false);
    }
  };

  const filtered = filterTex === "all" ? recipes : recipes.filter((r) => r.texture === filterTex);
  const activePreset = presets.find((p) => p.id === stylePreset);

  return (
    <div className="flex h-full min-h-0 bg-bg">
      {/* Left Panel — OpenReel Asset/Recipe Library (296px) */}
      <div className="w-[296px] shrink-0 border-r border-border bg-bg-1 flex flex-col min-h-0">
        <div className="p-3 border-b border-border space-y-2">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold text-fg">Shotcraft 动效配方库</span>
            <Badge variant="outline" className="font-mono text-[10px]">
              {filtered.length} / {recipes.length}
            </Badge>
          </div>
          <div className="flex flex-wrap gap-1">
            {TEXTURE_TABS.map((t) => (
              <button
                key={t.id}
                type="button"
                onClick={() => setFilterTex(t.id)}
                className={`rounded px-2 py-1 text-[11px] font-medium transition-colors ${
                  filterTex === t.id
                    ? "bg-accent text-accent-fg"
                    : "bg-bg-2 text-fg-2 hover:bg-bg-3"
                }`}
              >
                {t.label}
              </button>
            ))}
          </div>
        </div>

        <div className="flex-1 overflow-y-auto p-2.5 space-y-2">
          {filtered.map((r) => {
            const active = selected?.id === r.id;
            return (
              <button
                key={r.id}
                type="button"
                onClick={() => {
                  setSelected(r);
                  setTitle(r.name);
                  setDuration(r.default_duration_sec);
                  setFps(r.recommended_fps);
                  setRenderedUrl("");
                }}
                className={`w-full text-left rounded-lg border p-2.5 transition-colors ${
                  active
                    ? "border-accent bg-selected/60"
                    : "border-border bg-bg-2/70 hover:bg-bg-2"
                }`}
              >
                <div className="flex items-center justify-between gap-1 mb-1">
                  <span className="text-xs font-semibold text-fg truncate">{r.name}</span>
                  <Badge variant="secondary" className="text-[10px] font-mono shrink-0">
                    {r.texture}
                  </Badge>
                </div>
                <p className="text-[11px] text-fg-3 line-clamp-2 leading-relaxed">{r.description}</p>
                <div className="mt-1.5 flex items-center justify-between text-[10px] font-mono text-fg-muted">
                  <span>{r.category}</span>
                  <span>{r.recommended_fps}fps · {r.default_duration_sec}s</span>
                </div>
              </button>
            );
          })}
        </div>
      </div>

      {/* Center Stage — OpenReel Dark Monitor */}
      <div className="flex-1 min-w-0 bg-stage-bg flex flex-col">
        <div className="h-9 border-b border-border bg-bg-1 px-3 flex items-center justify-between">
          <div className="flex items-center gap-2 text-xs text-fg-2">
            <Sparkles className="h-3.5 w-3.5 text-accent" />
            <span className="font-medium">{selected?.name || "Vibe Motion"}</span>
            <Badge variant="outline" className="text-[10px] font-mono">
              {lowMem2d ? "2D 低内存保护 ON" : "标准模式"}
            </Badge>
          </div>
          <div className="flex items-center gap-1.5">
            <Button size="sm" variant="ghost" className="h-7 px-2 text-xs" onClick={() => setShowCode(!showCode)}>
              <Code2 className="h-3.5 w-3.5" />
              {showCode ? "返回画布" : "自定义 HTML/Canvas 代码"}
            </Button>
            <Button size="sm" variant="ghost" className="h-7 px-2 text-xs" onClick={() => void loadPreview()}>
              <RefreshCw className="h-3.5 w-3.5" /> 刷新预览
            </Button>
          </div>
        </div>

        <div className="flex-1 min-h-0 flex items-center justify-center p-4 overflow-hidden">
          {showCode ? (
            <div className="w-full h-full flex flex-col gap-2">
              <div className="text-xs text-fg-3">
                粘贴任意 HTML5 / Canvas / SVG / Shader 代码（可定义{" "}
                <code className="text-accent">window.__VIDEOLAB_SEEK__(frame, fps, total)</code> 实现 60fps 帧驱动渲染）：
              </div>
              <Textarea
                value={customHtml}
                onChange={(e) => setCustomHtml(e.target.value)}
                placeholder="留空则使用当前选中的 Shotcraft 配方..."
                className="flex-1 font-mono text-xs bg-bg-1 border-border text-fg"
              />
            </div>
          ) : renderedUrl ? (
            <div className="w-full max-w-[920px] space-y-2">
              <div className="flex items-center justify-between text-xs text-fg-2">
                <span className="font-medium text-accent">已渲染成片预览 (MP4 + Sound Skill)</span>
                <div className="flex gap-2">
                  <Button size="sm" variant="outline" className="h-7 text-xs" onClick={() => setRenderedUrl("")}>
                    切回实时画布
                  </Button>
                  <Button size="sm" className="h-7 text-xs" asChild>
                    <a href={renderedUrl} download>
                      <Download className="h-3.5 w-3.5" /> 下载 MP4
                    </a>
                  </Button>
                </div>
              </div>
              <video
                ref={renderedVideoRef}
                src={renderedUrl}
                controls
                autoPlay
                loop
                className="w-full aspect-video rounded-lg border border-border bg-black shadow-lg"
              />
            </div>
          ) : (
            <div
              ref={stageBoxRef}
              className="relative w-full max-w-[920px] aspect-video rounded-lg overflow-hidden border border-border bg-black shadow-lg"
            >
              <iframe
                ref={iframeRef}
                title="Vibe Motion Live Preview"
                srcDoc={previewHtml}
                className="border-0 origin-top-left"
                style={{
                  width: 1280,
                  height: 720,
                  transform: `scale(${stageScale})`,
                }}
                onLoad={() => seekIframe(frameIdx)}
              />
            </div>
          )}
        </div>

        {/* Transport & Frame Scrubber Bar */}
        <div className="h-12 border-t border-border bg-bg-1 px-4 flex items-center gap-3">
          <Button
            size="icon-sm"
            variant="secondary"
            onClick={() => setPlaying((p) => !p)}
            title="播放 / 暂停帧预览"
          >
            {playing ? <Pause className="h-3.5 w-3.5" /> : <Play className="h-3.5 w-3.5" />}
          </Button>
          <span className="font-mono text-xs text-fg-2 w-28 shrink-0">
            {(frameIdx / Math.max(1, fps)).toFixed(2)}s / {duration.toFixed(1)}s
          </span>
          <Slider
            value={[frameIdx]}
            min={0}
            max={Math.max(1, totalFrames - 1)}
            step={1}
            onValueChange={([v]) => {
              setPlaying(false);
              seekIframe(v);
            }}
            className="flex-1"
          />
          <span className="font-mono text-[11px] text-fg-3 w-20 text-right shrink-0">
            F{String(frameIdx).padStart(3, "0")} · {fps}fps
          </span>
        </div>
      </div>

      {/* Right Inspector — OpenReel Parameter Panel (290px) */}
      <div className="w-[290px] shrink-0 border-l border-border bg-bg-1 p-3.5 flex flex-col gap-3.5 overflow-y-auto">
        <div className="text-xs font-semibold text-fg flex items-center gap-1.5">
          <Cpu className="h-3.5 w-3.5 text-accent" />
          动效参数与 60fps 渲染
        </div>

        <div className="space-y-1.5">
          <Label className="text-[11px] text-fg-3">主标题</Label>
          <Input value={title} onChange={(e) => setTitle(e.target.value)} className="h-8 bg-bg-2 border-border text-xs" />
        </div>

        <div className="space-y-1.5">
          <Label className="text-[11px] text-fg-3">副标题 / 标签</Label>
          <Input value={subtitle} onChange={(e) => setSubtitle(e.target.value)} className="h-8 bg-bg-2 border-border text-xs" />
        </div>

        <div className="grid grid-cols-2 gap-2">
          <div className="space-y-1">
            <Label className="text-[11px] text-fg-3">帧率 (FPS)</Label>
            <select
              value={fps}
              onChange={(e) => setFps(Number(e.target.value))}
              className="h-8 w-full rounded-md border border-border bg-bg-2 px-2 text-xs text-fg"
            >
              <option value={30}>30 fps</option>
              <option value={60}>60 fps (丝滑)</option>
            </select>
          </div>
          <div className="space-y-1">
            <Label className="text-[11px] text-fg-3">时长 (秒)</Label>
            <Input
              type="number"
              step={0.5}
              min={1}
              max={15}
              value={duration}
              onChange={(e) => setDuration(Math.min(15, Math.max(1, Number(e.target.value) || 3)))}
              className="h-8 bg-bg-2 border-border text-xs font-mono"
            />
          </div>
        </div>

        <div className="rounded-lg border border-border bg-bg-2 p-2.5 space-y-2">
          <div className="flex items-center justify-between">
            <span className="text-xs text-fg-2 flex items-center gap-1.5">
              <Volume2 className="h-3.5 w-3.5 text-accent" />
              Sound Skill 自动配音效
            </span>
            <Switch checked={withSfx} onCheckedChange={setWithSfx} />
          </div>
          <div className="text-[11px] text-fg-3">
            当前色板：{activePreset?.name || stylePreset}
          </div>
          {activePreset && (
            <div className="flex gap-1.5">
              {[activePreset.palette.bg_primary, activePreset.palette.accent, activePreset.palette.danger].map(
                (hex, i) => (
                  <span
                    key={i}
                    className="h-4 flex-1 rounded border border-white/15"
                    style={{ background: hex }}
                    title={hex}
                  />
                )
              )}
            </div>
          )}
        </div>

        <Button size="sm" variant="outline" onClick={() => void loadPreview()}>
          <RefreshCw className="h-3.5 w-3.5" /> 应用参数到画布
        </Button>

        <Button onClick={handleRenderMp4} disabled={rendering} className="w-full">
          <Film className="h-4 w-4" />
          {rendering ? "逐帧渲染中..." : `渲染 ${fps}fps MP4 成片`}
        </Button>
      </div>
    </div>
  );
};
