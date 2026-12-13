import React, { useEffect, useState } from "react";
import {
  Clapperboard,
  Download,
  Eye,
  FileText,
  Film,
  KeyRound,
  ShieldCheck,
  Sparkles,
  Table2,
  Wand2,
} from "lucide-react";
import { Badge } from "./components/ui/badge";
import { Button } from "./components/ui/button";
import { Switch } from "./components/ui/switch";
import { NleWorkspaceView } from "./components/NleWorkspaceView";
import { PlanningView } from "./components/PlanningView";
import { ScriptAvatarView } from "./components/ScriptAvatarView";
import { SettingsModal } from "./components/SettingsModal";
import { VibeMotionView } from "./components/VibeMotionView";
import { VisualQAView } from "./components/VisualQAView";
import type {
  AssetAmmunition,
  BridgedMedia,
  HealthInfo,
  PreflightReport,
  ShotcraftRecipe,
  StylePreset,
  StylePresetId,
  StyleRulePack,
  TimelineProject,
  VideoLabSettingsInfo,
  VisualPlanningTable,
  VisualQAReport,
  WorkbenchMode,
} from "./types";
import { videolabApi } from "./api";

const INITIAL_PLANNING: VisualPlanningTable = {
  title: "AI 导演全自动剪辑工作台",
  fps: 30,
  width: 1920,
  height: 1080,
  duration_sec: 9.0,
  style_preset: "magazine_collage",
  rows: [
    {
      row_id: 1,
      start: 0.0,
      end: 3.0,
      trigger_word: "VS",
      trigger_time: 1.4,
      roll_type: "Split",
      component_type: "vs_split",
      texture: "spring_ui",
      speaker_layout: "pip_bottom_left",
      title: "传统手剪 3 小时 VS AI 19 秒",
      subtitle: "以前手剪一条口播要3小时，VS现在AI只需19秒",
      visual_action: "在 1.40s 关键词「VS」处触发斜切双屏对决",
      sticker_text: "VS",
      sfx: "slam",
      auto_snapped: true,
      data: { left_title: "传统手剪 3 小时", right_title: "AI 导演 19 秒", vs_text: "VS" },
    },
    {
      row_id: 2,
      start: 3.0,
      end: 6.0,
      trigger_word: "割",
      trigger_time: 4.28,
      roll_type: "B-roll",
      component_type: "magazine_collage",
      texture: "spring_ui",
      speaker_layout: "pip_bottom_left",
      title: "拒绝割韭菜 · 直接看对标",
      subtitle: "第一条核心规则就是不要割韭菜，直接喂一条对标视频",
      visual_action: "在 4.28s 关键词「割」处触发红章砸屏",
      sticker_text: "割",
      sfx: "slam",
      auto_snapped: true,
      data: { stamp: "核心痛点", headline: "拒绝割韭菜 · 直接看对标" },
    },
    {
      row_id: 3,
      start: 6.0,
      end: 9.0,
      trigger_word: "20种",
      trigger_time: 7.2,
      roll_type: "A-roll",
      component_type: "kinetic_wall",
      texture: "2d_canvas",
      speaker_layout: "fullscreen",
      title: "20 格 2D 低内存动效墙",
      subtitle: "这20种动效风格全用2D画布画出来，8G内存也不会爆",
      visual_action: "2D 数学画布低内存安全渲染",
      sticker_text: "20种",
      sfx: "chime",
      auto_snapped: true,
      data: { cols: 4, rows: 3, zoom_index: 5, label: "20 STYLES" },
    },
  ],
};

const TABLE_STORAGE_KEY = "videolab_planning_table_v1";

function loadInitialTable(): VisualPlanningTable {
  try {
    const raw = window.localStorage.getItem(TABLE_STORAGE_KEY);
    if (raw) {
      const parsed = JSON.parse(raw) as VisualPlanningTable;
      if (parsed && Array.isArray(parsed.rows) && parsed.rows.length > 0 && parsed.width > 0 && parsed.height > 0) {
        return parsed;
      }
    }
  } catch {
    // ignore corrupt storage
  }
  return INITIAL_PLANNING;
}

export const App: React.FC = () => {
  const [mode, setMode] = useState<WorkbenchMode>("nle");
  const [health, setHealth] = useState<HealthInfo | null>(null);
  const [presets, setPresets] = useState<StylePreset[]>([]);
  const [recipes, setRecipes] = useState<ShotcraftRecipe[]>([]);
  const [assets, setAssets] = useState<AssetAmmunition | null>(null);
  const [stylePreset, setStylePreset] = useState<StylePresetId>("magazine_collage");
  const [lowMem2d, setLowMem2d] = useState(true);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [settingsInfo, setSettingsInfo] = useState<VideoLabSettingsInfo | null>(null);

  const [project, setProject] = useState<TimelineProject | null>(null);
  const [table, setTable] = useState<VisualPlanningTable>(() => loadInitialTable());
  const [styleRules, setStyleRules] = useState<StyleRulePack | null>(null);
  const [preflight, setPreflight] = useState<PreflightReport | null>(null);
  const [preflightBusy, setPreflightBusy] = useState(false);
  const [preflightUpdatedAt, setPreflightUpdatedAt] = useState("");
  const [renderRequestSeq, setRenderRequestSeq] = useState(0);
  const [qaReport, setQaReport] = useState<VisualQAReport | null>(null);

  const [demoMedia, setDemoMedia] = useState<{
    before_video: string;
    after_video: string;
    before_url: string;
    after_url: string;
  } | null>(null);
  const [lastOutputUrl, setLastOutputUrl] = useState("");
  const [lastOutputPath, setLastOutputPath] = useState("");
  const [bridgedMedia, setBridgedMedia] = useState<BridgedMedia | null>(null);
  const [globalBgJob, setGlobalBgJob] = useState<{
    jobId: string;
    kind: string;
    progress: number;
    step: string;
  } | null>(null);
  const [toast, setToast] = useState("VideoLab Pro v1.3.0 已就绪（全仓安全加固 · 监视器横竖屏一键切换 · 零遮挡成片）");

  useEffect(() => {
    try {
      window.localStorage.setItem(TABLE_STORAGE_KEY, JSON.stringify(table));
    } catch {
      // ignore quota errors
    }
  }, [table]);

  useEffect(() => {
    void (async () => {
      try {
        const [h, cat, amm, cfg] = await Promise.all([
          videolabApi.health(),
          videolabApi.catalog(),
          videolabApi.assetsCatalog(),
          videolabApi.getSettings().catch(() => null),
        ]);
        setHealth(h);
        setPresets(cat.style_presets);
        setRecipes(cat.shotcraft_recipes);
        setAssets(amm);
        if (cfg) setSettingsInfo(cfg);
      } catch (e) {
        setToast(`后端连接异常：${String(e)}`);
      }
    })();
  }, []);

  const hasAnyKeyConfigured = Boolean(
    settingsInfo?.pexels_configured ||
      settingsInfo?.pixabay_configured ||
      settingsInfo?.openai_configured ||
      settingsInfo?.fal_configured ||
      settingsInfo?.replicate_configured ||
      settingsInfo?.minimax_configured ||
      settingsInfo?.elevenlabs_configured ||
      settingsInfo?.heygen_configured ||
      settingsInfo?.providers_status?.custom_matting?.available
  );

  const handleSeedDemo = async () => {
    try {
      const res = await videolabApi.seedDemo();
      setDemoMedia(res);
      setToast("已生成本地演示素材（Before/After 3秒测试视频），可直接体验全流程");
      return res;
    } catch (e) {
      setToast(`演示素材生成失败：${String(e)}`);
      return null;
    }
  };

  const recordPreflight = (rep: PreflightReport) => {
    setPreflight(rep);
    setPreflightUpdatedAt(new Date().toLocaleTimeString("zh-CN", { hour12: false }));
  };

  const handleGlobalPreflight = async () => {
    if (preflightBusy) return;
    setPreflightBusy(true);
    try {
      const res = await videolabApi.preflightPlanning(table, true);
      setTable(res.planning_table);
      recordPreflight(res.preflight);
      const fixedMsgs = res.preflight.issues
        .filter((x) => x.fixed)
        .slice(0, 2)
        .map((x) => x.rule_id)
        .join("/");
      const remain = res.preflight.issues.filter((x) => !x.fixed).length;
      if (res.preflight.fixed_count > 0) {
        setToast(
          `去坑体检完成：${res.preflight.score}/100（已自动修复 ${res.preflight.fixed_count} 项：${fixedMsgs}，剩余 ${remain} 项提醒）`
        );
      } else if (remain === 0) {
        setToast(`去坑体检通过：${res.preflight.score}/100（已扫描 ${res.planning_table.rows.length} 个镜头，全部正常，无需修复）`);
      } else {
        setToast(`去坑体检：${res.preflight.score}/100（剩余 ${remain} 项需关注，请查看视觉 QA 或修复明细）`);
      }
    } catch (e) {
      setToast(`体检失败：${String(e)}`);
    } finally {
      setPreflightBusy(false);
    }
  };

  const handleTopRenderExport = () => {
    if (mode === "planning") {
      setRenderRequestSeq((n) => n + 1);
    } else {
      setMode("planning");
      setToast("已切换到「对标编排表」，再次点击「渲染导出」或下方绿色渲染按钮即可启动 Remotion 商业终渲");
    }
  };

  const handleRendered = (url: string, path: string, qa?: VisualQAReport) => {
    setLastOutputUrl(url);
    setLastOutputPath(path);
    if (qa) setQaReport(qa);
  };

  const navItems: Array<{ id: WorkbenchMode; label: string; icon: React.ComponentType<{ className?: string }> }> = [
    { id: "script", label: "创意与数字人", icon: FileText },
    { id: "nle", label: "多轨剪辑", icon: Clapperboard },
    { id: "motion", label: "24特效", icon: Sparkles },
    { id: "planning", label: "对标编排表", icon: Table2 },
    { id: "qa", label: "视觉 QA", icon: Eye },
  ];

  return (
    <div className="editor-shell h-screen w-screen bg-bg text-fg flex flex-col overflow-hidden select-none">
      {/* OpenReel Studio Top Bar */}
      <header className="h-11 shrink-0 border-b border-border bg-bg-1 px-2.5 flex items-center justify-between gap-2 overflow-x-auto">
        {/* Left: Brand + 5-Mode Segmented Switcher */}
        <div className="flex items-center gap-2 min-w-0 shrink-0">
          <div className="flex items-center gap-1.5 shrink-0">
            <div className="h-7 w-7 rounded-md bg-accent/15 border border-accent/40 flex items-center justify-center">
              <Film className="h-4 w-4 text-accent" />
            </div>
            <span className="text-sm font-bold tracking-tight text-fg">VideoLab</span>
          </div>

          <div className="flex items-center rounded-lg border border-border bg-bg-2 p-0.5 gap-0.5">
            {navItems.map((item) => {
              const Icon = item.icon;
              const active = mode === item.id;
              return (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => setMode(item.id)}
                  className={`flex items-center gap-1 rounded-md px-2 py-1 text-xs font-medium whitespace-nowrap transition-colors ${
                    active
                      ? "bg-bg-1 text-accent shadow-sm border border-border"
                      : "text-fg-2 hover:text-fg hover:bg-bg-3/60"
                  }`}
                >
                  <Icon className="h-3.5 w-3.5 shrink-0" />
                  <span>{item.label}</span>
                </button>
              );
            })}
          </div>
        </div>

        {/* Right: Preflight Pill, Low-Memory Toggle, Key/Model Center, Demo Seed & Download */}
        <div className="flex items-center gap-1.5 shrink-0">
          <button
            type="button"
            disabled={preflightBusy}
            onClick={() => void handleGlobalPreflight()}
            className={`flex items-center gap-1 rounded-full border px-2 py-1 text-[11px] font-mono whitespace-nowrap transition-colors ${
              !preflight
                ? "border-border bg-bg-2 text-fg-2 hover:bg-bg-3"
                : preflight.score >= 90
                  ? "border-emerald-500/40 bg-emerald-500/10 text-emerald-400 hover:bg-emerald-500/20"
                  : "border-amber-500/50 bg-amber-500/10 text-amber-300 hover:bg-amber-500/20"
            }`}
            title="点击立即执行 9 条去坑体检与自动修复"
          >
            <ShieldCheck className="h-3.5 w-3.5 shrink-0" />
            <span>
              {preflightBusy ? "体检中..." : preflight ? `体检 ${preflight.score}/100` : "体检 待检"}
            </span>
          </button>

          <label className="hidden xl:flex items-center gap-1.5 text-[11px] text-fg-2 cursor-pointer whitespace-nowrap">
            <span>2D 低内存保护</span>
            <Switch checked={lowMem2d} onCheckedChange={setLowMem2d} />
          </label>

          <Button
            size="sm"
            variant="outline"
            className="h-7 px-2 text-xs relative whitespace-nowrap"
            onClick={() => setSettingsOpen(true)}
            title="配置 Pexels / Pixabay 实拍空镜 Key 及 5 环节大模型导演"
          >
            <KeyRound className="h-3.5 w-3.5 text-accent" />
            <span>Key / 模型</span>
            <span
              className={`h-1.5 w-1.5 rounded-full ${
                hasAnyKeyConfigured ? "bg-emerald-400" : "bg-amber-400/70"
              }`}
            />
          </Button>

          <Button size="sm" variant="outline" className="h-7 px-2 text-xs whitespace-nowrap" onClick={() => void handleSeedDemo()}>
            <Wand2 className="h-3.5 w-3.5" /> 演示素材
          </Button>

          {lastOutputUrl && (
            <Button size="sm" variant="outline" className="h-7 px-2 text-xs whitespace-nowrap border-emerald-500/50 text-emerald-300" asChild>
              <a href={lastOutputUrl} download>
                <Download className="h-3.5 w-3.5" /> 下载 MP4
              </a>
            </Button>
          )}
          <Button
            size="sm"
            className="h-7 px-2.5 text-xs whitespace-nowrap"
            onClick={handleTopRenderExport}
            title={mode === "planning" ? "立即启动 Remotion 商业成片渲染" : "切换到对标编排表进行渲染导出"}
          >
            <Film className="h-3.5 w-3.5" /> 渲染导出
          </Button>
        </div>
      </header>

      {/* Persistent Global Background Job Strip — stays live even when switching tabs */}
      {globalBgJob && (
        <div className="shrink-0 border-b border-cyan-500/40 bg-cyan-950/50 px-3 py-1.5 flex items-center gap-3 text-xs">
          <span className="h-2 w-2 rounded-full bg-cyan-400 animate-pulse shrink-0" />
          <span className="font-mono text-cyan-200 shrink-0">{globalBgJob.progress}%</span>
          <div className="w-32 h-1.5 rounded-full bg-bg-1 overflow-hidden shrink-0">
            <div
              className="h-full bg-gradient-to-r from-cyan-400 to-emerald-400 transition-all duration-300"
              style={{ width: `${Math.min(100, Math.max(4, globalBgJob.progress))}%` }}
            />
          </div>
          <span className="text-cyan-100 truncate flex-1">{globalBgJob.step}</span>
          {mode !== "planning" && (
            <button
              type="button"
              onClick={() => setMode("planning")}
              className="rounded border border-cyan-400/50 bg-cyan-500/15 px-2 py-0.5 text-[11px] text-cyan-200 hover:bg-cyan-500/25 shrink-0"
            >
              回到编排表
            </button>
          )}
          {globalBgJob.jobId && (
            <button
              type="button"
              onClick={() => {
                void videolabApi.cancelBackgroundJob(globalBgJob.jobId).then(() => {
                  setToast("已发送取消指令，正在停止后台任务...");
                });
              }}
              className="rounded border border-rose-500/50 bg-rose-500/15 px-2 py-0.5 text-[11px] text-rose-200 hover:bg-rose-500/25 shrink-0"
            >
              取消任务
            </button>
          )}
        </div>
      )}

      {/* Main Content Area — keep all 5 views mounted via CSS so tab switching NEVER drops render/edit state */}
      <main className="flex-1 min-h-0 overflow-hidden relative">
        <div className={mode === "script" ? "h-full" : "hidden"}>
          <ScriptAvatarView
            stylePreset={stylePreset}
            settingsInfo={settingsInfo}
            onOpenSettings={() => setSettingsOpen(true)}
            onImportedToNle={(proj, tbl, media) => {
              setProject(proj);
              setTable(tbl);
              if (tbl.style_preset) setStylePreset(tbl.style_preset);
              setBridgedMedia(media || null);
              setMode("nle");
            }}
            onToast={setToast}
          />
        </div>

        <div className={mode === "nle" ? "h-full" : "hidden"}>
          <NleWorkspaceView
            isActive={mode === "nle" && !settingsOpen}
            project={project}
            onProjectChange={(p) => {
              if (p && project && p.project_id !== project.project_id) {
                setBridgedMedia(null);
              }
              setProject(p);
            }}
            onCanvasSizeChange={(w, h) => {
              setTable((prev) => ({ ...prev, width: w, height: h }));
            }}
            recipes={recipes}
            presets={presets}
            assets={assets}
            stylePreset={stylePreset}
            onPresetChange={(p) => {
              setStylePreset(p);
              setTable((prev) => ({ ...prev, style_preset: p }));
            }}
            styleRules={styleRules}
            table={table}
            preflight={preflight}
            onPreflightChange={recordPreflight}
            demoMedia={demoMedia}
            bridgedMedia={bridgedMedia}
            onSeedDemo={handleSeedDemo}
            onRenderedOutput={(u, p) => handleRendered(u, p)}
            onSyncedToPlanning={(tbl, rep, mediaPatch) => {
              setTable(tbl);
              if (tbl.style_preset) setStylePreset(tbl.style_preset);
              recordPreflight(rep);
              if (mediaPatch) {
                setBridgedMedia({
                  draft_id: "nle_synced_" + Date.now(),
                  avatar_url: mediaPatch.speaker_src ? videolabApi.mediaStreamUrl(mediaPatch.speaker_src) : "",
                  audio_url: mediaPatch.audio_src ? videolabApi.mediaStreamUrl(mediaPatch.audio_src) : "",
                  bgm_url: tbl.bgm_path ? videolabApi.mediaStreamUrl(tbl.bgm_path) : "",
                  avatar_video_path: mediaPatch.speaker_src || "",
                  alpha_video_path: mediaPatch.speaker_has_alpha ? mediaPatch.speaker_src : undefined,
                  has_real_alpha: Boolean(mediaPatch.speaker_has_alpha),
                  needs_cloud_matting: !mediaPatch.speaker_has_alpha,
                  audio_path: mediaPatch.audio_src || "",
                  green_screen: Boolean(mediaPatch.speaker_has_alpha),
                  waveform: [],
                });
              }
              setMode("planning");
            }}
            onJumpMode={(m) => setMode(m)}
            onOpenSettings={() => setSettingsOpen(true)}
            onToast={setToast}
          />
        </div>

        <div className={mode === "motion" ? "h-full" : "hidden"}>
          <VibeMotionView
            isActive={mode === "motion"}
            recipes={recipes}
            presets={presets}
            stylePreset={stylePreset}
            lowMem2d={lowMem2d}
            onRenderedOutput={(u, p) => handleRendered(u, p)}
            onToast={setToast}
          />
        </div>

        <div className={mode === "planning" ? "h-full" : "hidden"}>
          <PlanningView
            stylePreset={stylePreset}
            presets={presets}
            assets={assets}
            settingsInfo={settingsInfo}
            onPresetChange={(p) => {
              setStylePreset(p);
              setTable((prev) => ({ ...prev, style_preset: p }));
            }}
            table={table}
            onTableChange={setTable}
            preflight={preflight}
            onPreflightChange={recordPreflight}
            styleRules={styleRules}
            onStyleRulesChange={setStyleRules}
            demoMedia={demoMedia}
            bridgedMedia={bridgedMedia}
            renderRequestSeq={renderRequestSeq}
            onBackgroundJobChange={setGlobalBgJob}
            onImportedToNle={(proj, rep, mediaPatch) => {
              setProject(proj);
              recordPreflight(rep);
              if (mediaPatch) {
                const spkUrl = mediaPatch.speaker_url || videolabApi.mediaStreamUrl(mediaPatch.speaker_src);
                const audUrl = mediaPatch.audio_url || videolabApi.mediaStreamUrl(mediaPatch.audio_src);
                const bgmUrl = mediaPatch.bgm_url || videolabApi.mediaStreamUrl(mediaPatch.bgm_path);
                setBridgedMedia({
                  draft_id: "planning_to_nle_" + Date.now(),
                  avatar_url: spkUrl || "",
                  audio_url: audUrl || "",
                  bgm_url: bgmUrl || "",
                  avatar_video_path: mediaPatch.speaker_src || "",
                  alpha_video_path: mediaPatch.speaker_has_alpha ? mediaPatch.speaker_src : undefined,
                  has_real_alpha: Boolean(mediaPatch.speaker_has_alpha),
                  needs_cloud_matting: !mediaPatch.speaker_has_alpha,
                  audio_path: mediaPatch.audio_src || "",
                  green_screen: Boolean(mediaPatch.speaker_has_alpha),
                  waveform: [],
                });
              } else {
                setBridgedMedia(null);
              }
              setMode("nle");
            }}
            onRenderedOutput={handleRendered}
            onOpenSettings={() => setSettingsOpen(true)}
            onToast={setToast}
          />
        </div>

        <div className={mode === "qa" ? "h-full" : "hidden"}>
          <VisualQAView
            preflight={preflight}
            preflightBusy={preflightBusy}
            preflightUpdatedAt={preflightUpdatedAt}
            scannedRowCount={table.rows.length}
            qaReport={qaReport}
            onQaReportChange={setQaReport}
            onRunPreflight={handleGlobalPreflight}
            lastRenderedPath={lastOutputPath}
            health={health}
            onToast={setToast}
          />
        </div>
      </main>

      {/* OpenReel Bottom Status Bar */}
      <footer className="h-7 shrink-0 border-t border-border bg-bg-1 px-3 flex items-center justify-between text-[11px] text-fg-3">
        <div className="flex items-center gap-2 truncate">
          <span className="h-2 w-2 rounded-full bg-accent shrink-0" />
          <span className="truncate text-fg-2">{toast}</span>
        </div>
        <div className="flex items-center gap-3 font-mono shrink-0">
          <Badge variant="outline" className="h-4 px-1.5 text-[10px]">
            FFmpeg {health?.ffmpeg ? "OK" : "--"}
          </Badge>
          <span>MCP: videolab-mcp</span>
          <span>OpenReel + Shadcn Admin</span>
        </div>
      </footer>

      <SettingsModal
        open={settingsOpen}
        onClose={() => setSettingsOpen(false)}
        onToast={setToast}
        onSaved={(cfg) => setSettingsInfo(cfg)}
      />
    </div>
  );
};
