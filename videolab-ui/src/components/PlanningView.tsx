import React, { useEffect, useState } from "react";
import {
  CheckCircle2,
  Clapperboard,
  Download,
  Eye,
  FileText,
  Film,
  FolderPlus,
  Image as ImageIcon,
  KeyRound,
  Layers,
  Music,
  Palette,
  Pencil,
  Play,
  RotateCcw,
  ShieldCheck,
  Sparkles,
  Sticker,
  Trash2,
  Upload,
  Wand2,
  X,
} from "lucide-react";
import { Badge } from "./ui/badge";
import { Button } from "./ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "./ui/card";
import { Input } from "./ui/input";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "./ui/table";
import { Textarea } from "./ui/textarea";
import type {
  AssetAmmunition,
  BridgedMedia,
  MotionTexture,
  PackagingResult,
  PlanningRow,
  PreflightReport,
  StylePreset,
  StylePresetId,
  StyleRulePack,
  TimelineProject,
  UserMediaAsset,
  VideoLabSettingsInfo,
  VisualPlanningTable,
  VisualQAReport,
} from "../types";
import { videolabApi } from "../api";
import { SpeakerStageMini } from "./SpeakerStageMini";

const COMPONENT_TYPES = [
  "clean_talk",
  "typewriter_board",
  "behind_head",
  "broll_stage",
  "vs_split",
  "chart_reveal",
  "stat_counter",
  "diagram_flow",
  "torn_paper_gallery",
  "chat_bubble_flow",
  "code_diff_terminal",
  "chapter_impact",
  "checklist",
  "spotlight_focus",
  "magazine_collage",
  "halftone_sticker",
  "kinetic_wall",
  "opener_wall",
  "timeline",
  "prompt_box",
  "notify_stack",
  "outro_cta",
];

const COMPONENT_LABELS: Record<string, string> = {
  clean_talk: "纯净口播 · 轻量弹词",
  typewriter_board: "打字机板书 B-roll",
  behind_head: "大字在人后 (景深)",
  broll_stage: "全屏实拍/录屏空镜",
  vs_split: "红蓝 VS 对比卡",
  chart_reveal: "动态数据柱状图",
  stat_counter: "核心数字翻牌",
  diagram_flow: "流程节点图",
  torn_paper_gallery: "撕纸拼贴画廊",
  chat_bubble_flow: "评论/气泡对话流",
  code_diff_terminal: "代码/终端演示",
  chapter_impact: "全屏大字章节砸屏",
  checklist: "要点清单卡片",
  spotlight_focus: "聚光灯高亮聚焦",
  magazine_collage: "杂志红章砸屏 (慎用)",
  halftone_sticker: "网点抠图贴纸",
  kinetic_wall: "20格动效墙",
  opener_wall: "开场多卡墙",
  timeline: "时间轴推进卡",
  prompt_box: "AI 提示词框",
  notify_stack: "弹窗通知堆叠",
  outro_cta: "结尾关注引导",
};

const DISPLAY_STYLE_OPTIONS: Array<{ value: NonNullable<UserMediaAsset["recommended_style"]>; label: string }> = [
  { value: "tech_window", label: "科技悬浮窗 (Tech Window)" },
  { value: "tilt_3d", label: "3D 透视浮屏 + 扫光" },
  { value: "spotlight_zoom", label: "聚光放大聚焦" },
  { value: "gallery_cards", label: "撕纸杂志画廊框" },
  { value: "fullscreen", label: "全屏高清演示" },
];

const TEXTURES: MotionTexture[] = ["2d_canvas", "spring_ui", "camera_3d", "shader_fx"];
const SFX_LIST = [
  "none", "pop", "whoosh", "swoosh_deep", "tick", "chime", "slam", "stamp_thud",
  "paper_rip", "glitch", "riser", "shutter", "keyboard", "notification", "sparkle",
  "error_buzz", "countdown_beep",
];
const TRANSITIONS = ["zoom_punch", "slam", "wipe_left", "glitch", "crossfade", "cut"];

const SEGMENTS_STORAGE_KEY = "videolab_planning_segments_v1";
const AUDIO_PREFS_KEY = "videolab_audio_prefs_v1";
const DEFAULT_BGM_VOLUME = 0.06; // ≈ -24 dB under voice
const DEFAULT_SFX_VOLUME = 0.9;

type AudioPrefs = { bgm_path?: string; bgm_volume?: number; sfx_volume?: number };

function loadAudioPrefs(): AudioPrefs {
  try {
    const raw = window.localStorage.getItem(AUDIO_PREFS_KEY);
    const parsed = raw ? (JSON.parse(raw) as AudioPrefs) : {};
    return parsed && typeof parsed === "object" ? parsed : {};
  } catch {
    return {};
  }
}

function saveAudioPrefs(p: AudioPrefs) {
  try {
    window.localStorage.setItem(AUDIO_PREFS_KEY, JSON.stringify(p));
  } catch {
    // ignore storage failures
  }
}

interface Props {
  stylePreset: StylePresetId;
  presets: StylePreset[];
  assets: AssetAmmunition | null;
  settingsInfo?: VideoLabSettingsInfo | null;
  onPresetChange: (id: StylePresetId) => void;
  table: VisualPlanningTable;
  onTableChange: (t: VisualPlanningTable) => void;
  preflight: PreflightReport | null;
  onPreflightChange: (r: PreflightReport) => void;
  styleRules: StyleRulePack | null;
  onStyleRulesChange: (r: StyleRulePack) => void;
  demoMedia: { before_video: string; after_video: string } | null;
  bridgedMedia?: BridgedMedia | null;
  renderRequestSeq?: number;
  onBackgroundJobChange?: (
    job: { jobId: string; kind: string; progress: number; step: string } | null
  ) => void;
  onImportedToNle?: (
    proj: TimelineProject,
    rep: PreflightReport,
    mediaPatch?: {
      speaker_src?: string;
      audio_src?: string;
      bgm_path?: string;
      speaker_url?: string;
      audio_url?: string;
      bgm_url?: string;
      speaker_has_alpha?: boolean;
    }
  ) => void;
  onRenderedOutput: (url: string, path: string, qa?: VisualQAReport) => void;
  onOpenSettings?: () => void;
  onToast: (msg: string) => void;
}

export const PlanningView: React.FC<Props> = ({
  stylePreset,
  presets,
  assets,
  settingsInfo,
  onPresetChange,
  table,
  onTableChange,
  preflight,
  onPreflightChange,
  styleRules,
  onStyleRulesChange,
  demoMedia,
  bridgedMedia,
  renderRequestSeq = 0,
  onBackgroundJobChange,
  onImportedToNle,
  onRenderedOutput,
  onOpenSettings,
  onToast,
}) => {
  const [scriptInput, setScriptInput] = useState(
    "以前手剪一条口播要3小时，VS现在AI只需19秒。\n第一条核心规则就是不要割韭菜，直接喂一条对标视频。\n这20种动效风格全用2D画布画出来，8G内存也不会爆。"
  );
  const [ingestedSegments, setIngestedSegments] = useState<Array<Record<string, unknown>>>(() => {
    try {
      const raw = window.sessionStorage.getItem(SEGMENTS_STORAGE_KEY);
      const parsed = raw ? JSON.parse(raw) : [];
      return Array.isArray(parsed) ? parsed : [];
    } catch {
      return [];
    }
  });
  const [userAssets, setUserAssets] = useState<UserMediaAsset[]>(() => table.user_assets || []);
  const [directorInstruction, setDirectorInstruction] = useState("");
  const [previousTable, setPreviousTable] = useState<VisualPlanningTable | null>(null);
  const [changedRowIds, setChangedRowIds] = useState<number[]>([]);
  const [showPreflightDetail, setShowPreflightDetail] = useState(false);
  const [confirmDeleteBgmId, setConfirmDeleteBgmId] = useState<string>("");
  const [refVideoPath, setRefVideoPath] = useState(demoMedia?.after_video || "");
  const [aspect, setAspect] = useState<"16:9" | "9:16">(table.height > table.width ? "9:16" : "16:9");
  const [stickerPreview, setStickerPreview] = useState("");
  const [stickerPath, setStickerPath] = useState("");
  // v1.2.1: speaker/voice paths are hydrated from the planning table (which lives in App.tsx),
  // so switching tabs never drops them and renders never fall back to a voiceless black placeholder.
  const [ingestedSpeaker, setIngestedSpeaker] = useState(
    table.speaker_src || bridgedMedia?.alpha_video_path || bridgedMedia?.avatar_video_path || ""
  );
  const [rawCleanSpeaker, setRawCleanSpeaker] = useState(table.raw_speaker_src || bridgedMedia?.avatar_video_path || "");
  const [ingestedAudio, setIngestedAudio] = useState(table.audio_src || bridgedMedia?.audio_path || "");
  const [alphaVideoPath, setAlphaVideoPath] = useState(
    bridgedMedia?.alpha_video_path ||
      (table.speaker_has_alpha && table.speaker_src ? table.speaker_src : "")
  );
  const [alphaPreviewUrl, setAlphaPreviewUrl] = useState("");
  const [speakerHasAlpha, setSpeakerHasAlpha] = useState(
    Boolean(
      (bridgedMedia?.has_real_alpha && bridgedMedia?.alpha_video_path) ||
        (table.speaker_has_alpha && table.speaker_src)
    )
  );
  const [autoFetchStockBroll, setAutoFetchStockBroll] = useState<boolean>(
    () => (table.user_assets || []).length === 0
  );
  const [mattingQuality, setMattingQuality] = useState<"fast" | "high">("fast");
  const [mattingProvider, setMattingProvider] = useState<"auto" | "fal_bria" | "replicate_rvm" | "custom_http" | "local">("auto");
  const [mattingSegmentsOnly, setMattingSegmentsOnly] = useState(false);
  const [enhanceVoiceOn, setEnhanceVoiceOn] = useState(true);
  const [qualityPreset, setQualityPreset] = useState<"commercial" | "preview">("commercial");
  const [customBgmList, setCustomBgmList] = useState<Array<{ id: string; name: string; path: string; url: string; size_kb: number }>>([]);
  const [selectedBgmPath, setSelectedBgmPath] = useState<string>(() => table.bgm_path ?? loadAudioPrefs().bgm_path ?? "");
  const [bgmVolume, setBgmVolume] = useState<number>(() => {
    const prefs = loadAudioPrefs();
    return typeof prefs.bgm_volume === "number" ? prefs.bgm_volume : typeof table.bgm_volume === "number" ? table.bgm_volume : DEFAULT_BGM_VOLUME;
  });
  const [sfxVolume, setSfxVolume] = useState<number>(() => {
    const prefs = loadAudioPrefs();
    return typeof prefs.sfx_volume === "number" ? prefs.sfx_volume : typeof table.sfx_volume === "number" ? table.sfx_volume : DEFAULT_SFX_VOLUME;
  });
  const [lastBgmVolume, setLastBgmVolume] = useState<number>(DEFAULT_BGM_VOLUME);
  const [singleOutput, setSingleOutput] = useState<{ url: string; path: string } | null>(null);
  const [dualOutputs, setDualOutputs] = useState<{ portraitUrl?: string; landscapeUrl?: string } | null>(null);
  const [expandedRowId, setExpandedRowId] = useState<number | null>(null);
  const [stillPreview, setStillPreview] = useState<{ rowId: number; url: string; timestamp: number; comp: string } | null>(null);
  const [coverAspect, setCoverAspect] = useState<"9:16" | "3:4" | "16:9">("9:16");
  const [coverMode, setCoverMode] = useState<"auto" | "ai_bg_composite" | "ai_direct" | "local_editorial">("auto");
  const [coverAiPrompt, setCoverAiPrompt] = useState<string>("");
  const [coverResult, setCoverResult] = useState<{
    cover_png?: string;
    preview_url: string;
    download_url: string;
    aspect: string;
    width: number;
    height: number;
    engine?: string;
    ai_note?: string;
  } | null>(null);
  const [packaging, setPackaging] = useState<PackagingResult | null>(null);
  const [busy, setBusy] = useState<string>("");
  const [activeJobId, setActiveJobId] = useState<string>("");
  const [jobError, setJobError] = useState<string>("");
  const [loadedSourceLabel, setLoadedSourceLabel] = useState<string>("");
  const [recoverableIngest, setRecoverableIngest] = useState<{
    jobId: string;
    targetName: string;
    rowCount: number;
    result: Record<string, unknown>;
  } | null>(null);
  const unmountedRef = React.useRef(false);
  const tableRef = React.useRef(table);
  tableRef.current = table;
  const userAssetInputRef = React.useRef<HTMLInputElement | null>(null);
  const lastRenderSeqRef = React.useRef(renderRequestSeq);

  useEffect(() => {
    unmountedRef.current = false;
    return () => {
      unmountedRef.current = true;
    };
  }, []);

  // Sync aspect dropdown whenever table width/height changes externally (e.g. from NLE Monitor 16:9 <-> 9:16 toggle!)
  useEffect(() => {
    const nextAspect: "16:9" | "9:16" = table.height > table.width ? "9:16" : "16:9";
    setAspect((cur) => (cur === nextAspect ? cur : nextAspect));
  }, [table.width, table.height]);

  // Honor saved matting & render quality settings from SettingsModal
  useEffect(() => {
    if (!settingsInfo) return;
    if (settingsInfo.matting_provider) setMattingProvider(settingsInfo.matting_provider);
    if (typeof settingsInfo.matting_segments_only === "boolean") {
      setMattingSegmentsOnly(settingsInfo.matting_segments_only);
    }
    if (settingsInfo.render_quality_preset === "preview" || settingsInfo.render_quality_preset === "commercial") {
      setQualityPreset(settingsInfo.render_quality_preset);
    }
  }, [settingsInfo]);

  useEffect(() => {
    if (Array.isArray(table.user_assets) && table.user_assets.length > 0 && userAssets.length === 0) {
      setUserAssets(table.user_assets);
    }
  }, [table.user_assets, userAssets.length]);

  // Persist ASR segments across tab switches (PlanningView is unmounted when leaving the tab)
  useEffect(() => {
    try {
      window.sessionStorage.setItem(SEGMENTS_STORAGE_KEY, JSON.stringify(ingestedSegments || []));
    } catch {
      // ignore quota errors
    }
  }, [ingestedSegments]);

  // v1.2.3: Accept external table media updates (e.g. NLE sync-back producing speaker_edited_xxx.mp4)
  // without clobbering them back to stale local state!
  const lastTableMediaRef = React.useRef({
    speaker: table.speaker_src || "",
    raw: table.raw_speaker_src || "",
    audio: table.audio_src || "",
  });

  useEffect(() => {
    const extSpk = table.speaker_src || "";
    const extRaw = table.raw_speaker_src || "";
    const extAud = table.audio_src || "";
    if (extSpk && extSpk !== lastTableMediaRef.current.speaker) {
      lastTableMediaRef.current.speaker = extSpk;
      setIngestedSpeaker(extSpk);
      if (table.speaker_has_alpha) {
        setAlphaVideoPath(extSpk);
        setSpeakerHasAlpha(true);
      } else if (!table.speaker_has_alpha && extSpk !== alphaVideoPath) {
        setSpeakerHasAlpha(false);
      }
    } else if (table.speaker_has_alpha && extSpk && (!alphaVideoPath || !speakerHasAlpha)) {
      setAlphaVideoPath(extSpk);
      setSpeakerHasAlpha(true);
    }
    if (extRaw && extRaw !== lastTableMediaRef.current.raw) {
      lastTableMediaRef.current.raw = extRaw;
      setRawCleanSpeaker(extRaw);
    }
    if (extAud && extAud !== lastTableMediaRef.current.audio) {
      lastTableMediaRef.current.audio = extAud;
      setIngestedAudio(extAud);
    }
    const nextAsp: "16:9" | "9:16" = table.height > table.width ? "9:16" : "16:9";
    setAspect(nextAsp);
  }, [table.speaker_src, table.raw_speaker_src, table.audio_src, table.speaker_has_alpha, table.width, table.height, alphaVideoPath, speakerHasAlpha]);

  // Persist user audio mix controls (BGM track / volume / SFX volume) to table & localStorage
  useEffect(() => {
    const patch: Partial<VisualPlanningTable> = {};
    if ((table.bgm_path || "") !== selectedBgmPath) patch.bgm_path = selectedBgmPath;
    if (table.bgm_volume !== bgmVolume) patch.bgm_volume = bgmVolume;
    if (table.sfx_volume !== sfxVolume) patch.sfx_volume = sfxVolume;
    if (Object.keys(patch).length > 0) onTableChange({ ...table, ...patch });
    saveAudioPrefs({ bgm_path: selectedBgmPath, bgm_volume: bgmVolume, sfx_volume: sfxVolume });
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selectedBgmPath, bgmVolume, sfxVolume]);

  const applyIngestResult = React.useCallback(
    (rawRes: Record<string, unknown>, sourceName = "") => {
      const res = rawRes as {
        clean_video?: string;
        raw_clean_video?: string;
        alpha_video?: string;
        clean_audio?: string;
        asr_mode?: string;
        segments?: Array<Record<string, unknown>>;
        planning_table?: VisualPlanningTable;
        preflight?: PreflightReport;
      };
      if (!res?.planning_table || !Array.isArray(res.planning_table.rows)) {
        throw new Error("后台返回的结果中缺少有效的《视觉编排表》数据");
      }
      if (res.raw_clean_video) setRawCleanSpeaker(res.raw_clean_video);
      else if (res.clean_video && !res.alpha_video) setRawCleanSpeaker(res.clean_video);
      if (res.clean_video) {
        setIngestedSpeaker(res.clean_video);
        lastTableMediaRef.current.speaker = res.clean_video;
      }
      if (res.raw_clean_video) lastTableMediaRef.current.raw = res.raw_clean_video;
      if (res.clean_audio) {
        setIngestedAudio(res.clean_audio);
        lastTableMediaRef.current.audio = res.clean_audio;
      }
      // Reset any previous video's transparent matte so Video B never accidentally renders Video A's cutout!
      const newAlpha = res.alpha_video || "";
      setAlphaVideoPath(newAlpha);
      setAlphaPreviewUrl("");
      const hasAlpha = Boolean(newAlpha);
      setSpeakerHasAlpha(hasAlpha);

      const rawSegs = Array.isArray(res.segments) ? res.segments : [];
      setIngestedSegments(rawSegs);
      const segTexts = rawSegs
        .map((s) => String(s?.text || "").trim())
        .filter(Boolean);
      if (segTexts.length > 0) {
        setScriptInput(segTexts.join("\n"));
      } else {
        const rowSubs = res.planning_table.rows.map((r) => r.subtitle).filter(Boolean);
        if (rowSubs.length > 0) setScriptInput(rowSubs.join("\n"));
      }

      const nextAspect: "16:9" | "9:16" =
        res.planning_table.height > res.planning_table.width ? "9:16" : "16:9";
      setAspect(nextAspect);

      const latestTbl = tableRef.current;
      onTableChange({
        ...res.planning_table,
        speaker_has_alpha: hasAlpha,
        speaker_src: res.clean_video || res.planning_table.speaker_src || "",
        raw_speaker_src: res.raw_clean_video || res.planning_table.raw_speaker_src || res.clean_video || "",
        audio_src: res.clean_audio || res.planning_table.audio_src || "",
        bgm_path: selectedBgmPath,
        bgm_volume: bgmVolume,
        sfx_volume: sfxVolume,
        user_assets: userAssets.length > 0 ? userAssets : res.planning_table.user_assets || [],
        subtitle_position: latestTbl.subtitle_position || "standard",
        subtitle_size: latestTbl.subtitle_size || "md",
        subtitle_style: latestTbl.subtitle_style || "stroke",
      });
      if (res.preflight) onPreflightChange(res.preflight);
      const rowCount = res.planning_table.rows.length;
      const label = sourceName || res.planning_table.title || "已导入视频";
      setLoadedSourceLabel(`${label} · ${rowCount} 镜头`);
      setChangedRowIds([]);
      setRecoverableIngest(null);
      setJobError("");
      setRenderProg({
        running: false,
        progress: 100,
        step: `✅ ASR 入表完成：已载入 ${rowCount} 个镜头。下一步可添加专属录屏/截图并点「✨ AI 全文导演策划」`,
      });
      onToast(
        `ASR 入表完成 (${res.asr_mode || "faster_whisper"} · ${rowCount} 镜头)。接下来可上传录屏/截图到「专属素材池」，再点「✨ AI 全文导演策划」！`
      );
    },
    [onPreflightChange, onTableChange, onToast, table.subtitle_position, table.subtitle_size, table.subtitle_style, userAssets, selectedBgmPath, bgmVolume, sfxVolume]
  );

  const pollBackgroundJobUntilDone = React.useCallback(
    async (
      jobId: string,
      opts: {
        kind: "ingest" | "matting" | "render" | "render_dual";
        targetName?: string;
        fallbackStep: string;
        onCompleted: (result: Record<string, unknown>) => void;
      }
    ) => {
      setActiveJobId(jobId);
      onBackgroundJobChange?.({ jobId, kind: opts.kind, progress: 8, step: opts.fallbackStep });
      try {
        window.sessionStorage.setItem("videolab_active_planning_job_v1", JSON.stringify({ jobId, kind: opts.kind, targetName: opts.targetName || "" }));
      } catch {
        // ignore storage failures
      }
      let netErrs = 0;
      while (!unmountedRef.current) {
        await new Promise((r) => window.setTimeout(r, 1200));
        if (unmountedRef.current) return;
        let st;
        try {
          st = await videolabApi.getBackgroundJob(jobId);
          netErrs = 0;
        } catch (err) {
          netErrs += 1;
          if (netErrs >= 10) {
            onBackgroundJobChange?.(null);
            throw new Error(`无法连接本地后端获取任务进度：${String(err)}`);
          }
          continue;
        }
        if (unmountedRef.current) return;
        const pct = st.progress || 10;
        const stepMsg = st.step || opts.fallbackStep;
        const isAlive = st.status === "running" || st.status === "queued";
        setRenderProg({ running: isAlive, progress: pct, step: stepMsg });
        if (isAlive) {
          onBackgroundJobChange?.({ jobId, kind: opts.kind, progress: pct, step: stepMsg });
        }
        if (st.status === "completed") {
          setActiveJobId("");
          onBackgroundJobChange?.(null);
          try {
            window.sessionStorage.removeItem("videolab_active_planning_job_v1");
          } catch {
            // ignore
          }
          if (st.result) {
            opts.onCompleted(st.result as Record<string, unknown>);
          } else {
            throw new Error("后台任务已完成但未返回结果数据");
          }
          return;
        }
        if (st.status === "failed" || st.status === "interrupted" || st.status === "canceled") {
          setActiveJobId("");
          onBackgroundJobChange?.(null);
          try {
            window.sessionStorage.removeItem("videolab_active_planning_job_v1");
          } catch {
            // ignore
          }
          throw new Error(st.error || st.step || "后台任务已中断");
        }
      }
    },
    [onBackgroundJobChange]
  );

  useEffect(() => {
    void videolabApi.listBgmLibrary().then((res) => {
      const list = res.custom_bgm || [];
      setCustomBgmList(list);
      setSelectedBgmPath((cur) => (cur && !list.some((b) => b.path === cur) ? "" : cur));
    }).catch(() => {});
    void videolabApi.getSettings().then((cfg) => {
      if (cfg.render_quality_preset === "preview" || cfg.render_quality_preset === "commercial") {
        setQualityPreset(cfg.render_quality_preset);
      }
      if (cfg.matting_provider) setMattingProvider(cfg.matting_provider);
      if (typeof cfg.matting_segments_only === "boolean") setMattingSegmentsOnly(cfg.matting_segments_only);
    }).catch(() => {});

    // Auto-recover ANY running background job (Remotion render / dual render / matting / ASR ingest)
    void videolabApi
      .listBackgroundJobs(16)
      .then((res) => {
        if (unmountedRef.current) return;
        const jobs = res.jobs || [];
        const runningJob = jobs.find(
          (j) =>
            (j.kind === "remotion_render" ||
              j.kind === "remotion_dual_render" ||
              j.kind === "portrait_matting" ||
              j.kind === "video_asr_ingest") &&
            (j.status === "running" || j.status === "queued")
        );
        if (runningJob) {
          const kindMap: Record<string, "ingest" | "matting" | "render" | "render_dual"> = {
            video_asr_ingest: "ingest",
            portrait_matting: "matting",
            remotion_render: "render",
            remotion_dual_render: "render_dual",
          };
          const k = kindMap[runningJob.kind] || "render";
          setBusy(k);
          setRenderProg({
            running: true,
            progress: runningJob.progress || 10,
            step: runningJob.step || "正在恢复后台任务进度...",
          });
          void pollBackgroundJobUntilDone(runningJob.job_id, {
            kind: k,
            targetName: runningJob.target_id,
            fallbackStep: runningJob.step || "后台处理中...",
            onCompleted: (result) => {
              if (k === "ingest") {
                applyIngestResult(result, runningJob.target_id);
              } else if (k === "matting") {
                applyMattingResult(result);
              } else if (k === "render_dual") {
                applyDualRenderResult(result);
              } else {
                applySingleRenderResult(result);
              }
            },
          })
            .catch((e) => {
              if (!unmountedRef.current) {
                setJobError(String(e));
                setRenderProg({ running: false, progress: 0, step: "" });
                onToast(`后台任务中断：${String(e)}`);
              }
            })
            .finally(() => {
              if (!unmountedRef.current) setBusy("");
            });
          return;
        }
        const latestCompletedAsr = jobs.find(
          (j) =>
            j.kind === "video_asr_ingest" &&
            j.status === "completed" &&
            j.result &&
            Array.isArray((j.result as { planning_table?: { rows?: unknown[] } }).planning_table?.rows)
        );
        if (latestCompletedAsr && latestCompletedAsr.result) {
          const asrClean = String((latestCompletedAsr.result as { clean_video?: string }).clean_video || "");
          const alreadyLoaded = Boolean(tableRef.current.speaker_src && asrClean && tableRef.current.speaker_src === asrClean);
          if (!alreadyLoaded) {
            const pt = (latestCompletedAsr.result as { planning_table: VisualPlanningTable }).planning_table;
            setRecoverableIngest({
              jobId: latestCompletedAsr.job_id,
              targetName: latestCompletedAsr.target_id || pt.title || "最近识别视频",
              rowCount: pt.rows.length,
              result: latestCompletedAsr.result as Record<string, unknown>,
            });
          }
        }
      })
      .catch(() => {});
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    if (!bridgedMedia) return;
    const curTbl = tableRef.current;
    const spk = bridgedMedia.alpha_video_path || bridgedMedia.avatar_video_path;
    if (bridgedMedia.avatar_video_path) setRawCleanSpeaker(bridgedMedia.avatar_video_path);
    if (bridgedMedia.audio_path) setIngestedAudio(bridgedMedia.audio_path);
    if (bridgedMedia.has_real_alpha && bridgedMedia.alpha_video_path) {
      setIngestedSpeaker(bridgedMedia.alpha_video_path);
      setAlphaVideoPath(bridgedMedia.alpha_video_path);
      setSpeakerHasAlpha(true);
    } else if (curTbl.speaker_has_alpha && curTbl.speaker_src) {
      // Preserve existing matted transparent portrait on the planning table; do NOT wipe back to opaque!
      setIngestedSpeaker(curTbl.speaker_src);
      setAlphaVideoPath(curTbl.speaker_src);
      setSpeakerHasAlpha(true);
    } else if (spk) {
      setIngestedSpeaker(spk);
    }
  }, [bridgedMedia]);

  const activePreset = presets.find((p) => p.id === stylePreset);
  const palette = styleRules?.palette || activePreset?.palette;

  const handleApplyTemplate = async (tplId: string) => {
    setBusy("tpl");
    try {
      const res = await videolabApi.applyTemplate(tplId);
      const cur = tableRef.current;
      onTableChange({
        ...res.planning_table,
        speaker_src: cur.speaker_src || ingestedSpeaker || "",
        raw_speaker_src: cur.raw_speaker_src || rawCleanSpeaker || "",
        audio_src: cur.audio_src || ingestedAudio || "",
        speaker_has_alpha: Boolean(alphaVideoPath && speakerHasAlpha),
        bgm_path: selectedBgmPath,
        bgm_volume: bgmVolume,
        sfx_volume: sfxVolume,
        user_assets: userAssets,
      });
      onPresetChange(res.planning_table.style_preset);
      onPreflightChange(res.preflight);
      onToast(`已一键套用整片模板「${res.planning_table.title}」(${res.planning_table.rows.length} 镜头)`);
    } catch (e) {
      onToast(`套用失败：${String(e)}`);
    } finally {
      setBusy("");
    }
  };

  const cleanFilePath = (raw: string): string =>
    raw
      .trim()
      .replace(/^["'“”]+|["'“”]+$/g, "")
      .trim();

  const videoInputRef = React.useRef<HTMLInputElement | null>(null);
  const pendingVideoActionRef = React.useRef<{
    cb?: (pickedPath: string) => void;
    resolve?: (val: string) => void;
    updateRefPath: boolean;
  } | null>(null);

  const pickVideoFile = async (
    onPicked?: (pickedPath: string) => void,
    updateRefPath = true
  ): Promise<string> => {
    const desktopApi = (window as unknown as { videolabDesktop?: { selectVideoFile?: () => Promise<string> } }).videolabDesktop;
    if (desktopApi?.selectVideoFile) {
      const picked = cleanFilePath((await desktopApi.selectVideoFile()) || "");
      if (picked) {
        if (updateRefPath) setRefVideoPath(picked);
        onPicked?.(picked);
      }
      return picked;
    }
    if (videoInputRef.current) {
      return new Promise<string>((resolve) => {
        pendingVideoActionRef.current = { cb: onPicked, resolve, updateRefPath };
        videoInputRef.current?.click();
      });
    }
    return "";
  };

  const handleBrowserVideoUpload = async (file?: File | null) => {
    const pending = pendingVideoActionRef.current;
    pendingVideoActionRef.current = null;
    if (!file) {
      pending?.resolve?.("");
      return;
    }
    setBusy("upload_video");
    try {
      const fd = new FormData();
      fd.append("file", file);
      const res = await fetch("/api/videolab/upload", { method: "POST", body: fd });
      if (!res.ok) throw new Error(await res.text());
      const data = (await res.json()) as { path?: string };
      const uploaded = cleanFilePath(data.path || "");
      if (uploaded) {
        if (pending?.updateRefPath !== false) setRefVideoPath(uploaded);
        onToast(`已选择文件：${file.name}`);
        pending?.cb?.(uploaded);
        pending?.resolve?.(uploaded);
      } else {
        pending?.resolve?.("");
      }
    } catch (e) {
      onToast(`文件上传失败：${String(e)}`);
      pending?.resolve?.("");
    } finally {
      setBusy("");
    }
  };

  const handleCancelActiveJob = async () => {
    if (!activeJobId) return;
    try {
      await videolabApi.cancelBackgroundJob(activeJobId);
      onToast("已发送取消指令，正在安全停止当前后台任务...");
    } catch (e) {
      onToast(`取消失败：${String(e)}`);
    }
  };

  const runVideoIngestWithPath = async (rawTarget: string) => {
    const target = cleanFilePath(rawTarget);
    if (!target) return;
    const baseName = target.split(/[\\/]/).pop() || target;
    setBusy("ingest");
    setJobError("");
    setRenderProg({ running: true, progress: 5, step: "1/5 正在提交本地视频 ASR 识别任务（不调 AI / 不跑抠像）..." });
    try {
      const job = await videolabApi.videoToPlanningAsync({
        video_path: target,
        aspect,
        fps: table.fps || 30,
        style_preset: stylePreset,
        bgm_mood: table.bgm_mood || "magazine_funk",
        rough_cut: true,
        use_llm: false,
        enhance_voice: enhanceVoiceOn,
        detect_face: true,
        // Never hijack ASR ingest with a slow full-video matting pass; users trigger matting explicitly via「生成透明人像」
        matte_portrait: false,
        matting_quality: mattingQuality,
        fallback_script: scriptInput,
      });

      await pollBackgroundJobUntilDone(job.job_id, {
        kind: "ingest",
        targetName: baseName,
        fallbackStep: "ASR 识别处理中...",
        onCompleted: (result) => applyIngestResult(result, baseName),
      });
    } catch (e) {
      const msg = String(e);
      setJobError(`视频 ASR 入表失败：${msg}`);
      setRenderProg({ running: false, progress: 0, step: "" });
      onToast(`视频解析失败：${msg}`);
    } finally {
      setBusy("");
    }
  };

  const handleVideoIngest = async () => {
    const cleaned = cleanFilePath(refVideoPath);
    if (cleaned) {
      if (cleaned !== refVideoPath) setRefVideoPath(cleaned);
      await runVideoIngestWithPath(cleaned);
      return;
    }
    const picked = await pickVideoFile((p) => {
      void runVideoIngestWithPath(p);
    });
    if (!picked && demoMedia?.before_video) {
      await runVideoIngestWithPath(demoMedia.before_video);
    }
  };

  const handleMattePortrait = async () => {
    // Prefer the already rough-cut 1080p lip-synced speaker video over raw 4K source!
    let target =
      cleanFilePath(rawCleanSpeaker) ||
      (!speakerHasAlpha ? cleanFilePath(ingestedSpeaker) : "") ||
      cleanFilePath(refVideoPath) ||
      demoMedia?.before_video ||
      "";
    if (!target) {
      target = await pickVideoFile();
    }
    if (!target) {
      onToast("请先导入并完成「视频 ASR 入表」或选择口播视频文件");
      return;
    }
    setBusy("matting");
    setJobError("");
    setRenderProg({ running: true, progress: 8, step: "正在启动本地 RVM / 云端发丝级人像抠像任务..." });
    try {
      const isPaidCloud = mattingProvider === "fal_bria" || mattingProvider === "replicate_rvm";
      const bhRow =
        table.rows.find((r) => r.component_type === "behind_head" || r.component_type === "chapter_impact") ||
        table.rows[0];
      // Only slice a short clip when user explicitly selected a paid cloud provider + checked cost saver
      const sliceArgs =
        isPaidCloud && mattingSegmentsOnly && bhRow
          ? { start_sec: bhRow.start, end_sec: Math.max(bhRow.start + 1.0, bhRow.end) }
          : {};
      const job = await videolabApi.mattePortraitAsync({
        video_path: target,
        quality: mattingQuality,
        engine: "auto",
        provider: mattingProvider,
        ...sliceArgs,
      });

      await pollBackgroundJobUntilDone(job.job_id, {
        kind: "matting",
        targetName: target.split(/[\\/]/).pop() || "portrait",
        fallbackStep: "正在逐帧生成透明人像（RVM 发丝抠像）...",
        onCompleted: (rawRes) => {
          if (!rawCleanSpeaker) setRawCleanSpeaker(target);
          applyMattingResult(rawRes, target);
        },
      });
    } catch (e) {
      const msg = String(e);
      setJobError(`人像抠像失败：${msg}`);
      setRenderProg({ running: false, progress: 0, step: "" });
      onToast(`人像抠像失败：${msg}`);
    } finally {
      setBusy("");
    }
  };

  const handleDetectFace = async () => {
    let target = cleanFilePath(refVideoPath) || ingestedSpeaker || demoMedia?.before_video || "";
    if (!target) {
      target = await pickVideoFile();
    }
    if (!target) {
      onToast("请先选择口播视频文件");
      return;
    }
    setBusy("face");
    try {
      const fb = await videolabApi.detectFace(target);
      const nextTable = { ...table, face_box: fb };
      const pre = await videolabApi.preflightPlanning(nextTable, true);
      onTableChange(pre.planning_table);
      onPreflightChange(pre.preflight);
      onToast(`动态人脸框探测完成 (${fb.engine_used})：中心 (${fb.cx}, ${fb.cy})，贴纸推荐锚点 ${fb.recommended_anchor}`);
    } catch (e) {
      onToast(`人脸探测失败：${String(e)}`);
    } finally {
      setBusy("");
    }
  };

  const handleGenerate = async () => {
    setBusy("generate");
    try {
      const lines = scriptInput
        .split(/\n+/)
        .map((s) => s.trim())
        .filter(Boolean);
      const segDur = 3.0;
      const segments = lines.map((text, idx) => ({
        id: idx + 1,
        out_start: idx * segDur,
        out_end: (idx + 1) * segDur,
        text,
      }));
      const res = await videolabApi.generatePlanning({
        title: table.title || "AI 导演全自动剪辑实战",
        duration_sec: Math.max(6, lines.length * segDur),
        aspect,
        fps: table.fps || 30,
        style_preset: stylePreset,
        segments,
        auto_fix: true,
      });
      onTableChange({
        ...res.planning_table,
        bgm_mood: table.bgm_mood || "magazine_funk",
        speaker_src: table.speaker_src || ingestedSpeaker || "",
        raw_speaker_src: table.raw_speaker_src || rawCleanSpeaker || "",
        audio_src: table.audio_src || ingestedAudio || "",
        bgm_path: selectedBgmPath,
        bgm_volume: bgmVolume,
        sfx_volume: sfxVolume,
        user_assets: userAssets,
        speaker_has_alpha: Boolean(alphaVideoPath && speakerHasAlpha),
        subtitle_position: table.subtitle_position || "standard",
        subtitle_size: table.subtitle_size || "md",
        subtitle_style: table.subtitle_style || "stroke",
        face_box: table.face_box,
        style_rules: styleRules || res.planning_table.style_rules,
      });
      onPreflightChange(res.preflight);
      onToast(`已生成 ${res.planning_table.rows.length} 行毫秒卡点《视觉编排表》`);
    } catch (e) {
      onToast(`生成失败：${String(e)}`);
    } finally {
      setBusy("");
    }
  };

  const handleAnalyzeRef = async () => {
    let target = cleanFilePath(refVideoPath) || demoMedia?.after_video || "";
    if (!target) {
      target = await pickVideoFile();
    }
    if (!target) {
      onToast("请先选择对标视频文件");
      return;
    }
    setBusy("style");
    try {
      const pack = await videolabApi.analyzeStyle(target, stylePreset);
      onStyleRulesChange(pack);
      onTableChange({ ...table, style_rules: pack });
      onToast(`对标风格拆解完成：平均 ${pack.avg_shot_sec}s 切镜，已锁定三色板`);
    } catch (e) {
      onToast(`拆解失败：${String(e)}`);
    } finally {
      setBusy("");
    }
  };

  const handleMakeSticker = async () => {
    let target = cleanFilePath(refVideoPath) || ingestedSpeaker || demoMedia?.before_video || "";
    if (!target) {
      target = await pickVideoFile();
    }
    if (!target) {
      onToast("请先选择源视频文件");
      return;
    }
    setBusy("sticker");
    try {
      const alphaPath = speakerHasAlpha && ingestedSpeaker ? ingestedSpeaker : "";
      const res = await videolabApi.createSticker(target, palette?.accent || "#F5C518", alphaPath);
      setStickerPreview(res.preview_url);
      setStickerPath(res.sticker_png);
      onToast(alphaPath ? "已基于真实透明人像通道生成高精度网点贴纸" : "黑白报纸网点抠图贴纸已生成");
    } catch (e) {
      onToast(`贴纸生成失败：${String(e)}`);
    } finally {
      setBusy("");
    }
  };

  const handleUploadBgm = async (file?: File) => {
    if (!file) return;
    setBusy("bgm_upload");
    try {
      const up = await videolabApi.uploadBgmTrack(file);
      setCustomBgmList((prev) => [up, ...prev.filter((x) => x.path !== up.path)]);
      setSelectedBgmPath(up.path);
      onToast(`已上传真实商用 BGM「${up.name}」(${up.duration_sec || "--"}s)，终渲时将自动侧链闪避混音`);
    } catch (e) {
      onToast(`BGM 上传失败：${String(e)}`);
    } finally {
      setBusy("");
    }
  };

  const handleDeleteBgm = async () => {
    const cur = customBgmList.find((b) => b.path === selectedBgmPath);
    if (!cur) return;
    if (confirmDeleteBgmId !== cur.id) {
      setConfirmDeleteBgmId(cur.id);
      onToast(`再次点击「确认删除」即可永久删除 BGM「${cur.name}」`);
      return;
    }
    setConfirmDeleteBgmId("");
    try {
      await videolabApi.deleteBgmTrack(cur.id);
      setCustomBgmList((prev) => prev.filter((b) => b.path !== cur.path));
      setSelectedBgmPath("");
      onToast(`已从 BGM 库删除「${cur.name}」`);
    } catch (e) {
      onToast(`删除 BGM 失败：${String(e)}`);
    }
  };

  const toggleBgm = () => {
    if (bgmVolume > 0.001) {
      setLastBgmVolume(bgmVolume);
      setBgmVolume(0);
      onToast("🔇 已关闭 BGM：成片只保留口播人声 + 音效");
    } else {
      setBgmVolume(lastBgmVolume > 0.001 ? lastBgmVolume : DEFAULT_BGM_VOLUME);
      onToast("🔊 已开启 BGM（自动侧链闪避，始终压在人声下方）");
    }
  };

  /** Pre-render redline: never render without the speaker's own video/voice (old bug = voiceless black placeholder). */
  const resolveRenderMedia = (): { speaker: string; audio: string } | null => {
    const speaker = ingestedSpeaker || table.speaker_src || demoMedia?.before_video || "";
    const audio = ingestedAudio || table.audio_src || "";
    if (!speaker && !audio) {
      const msg =
        "未检测到口播视频/音频源，已阻止渲染（否则会导出无人声、黑色占位人像的废片）。请重新选择视频点「视频 ASR 入表」，或点击上方「一键载入最近 ASR 结果」。";
      setJobError(msg);
      onToast(msg);
      return null;
    }
    return { speaker, audio };
  };

  const handlePreflightFix = async () => {
    setBusy("preflight");
    try {
      const res = await videolabApi.preflightPlanning(table, true);
      onTableChange(res.planning_table);
      onPreflightChange(res.preflight);
      setShowPreflightDetail(true);
      const remain = res.preflight.issues.filter((x) => !x.fixed).length;
      if (res.preflight.fixed_count > 0) {
        onToast(`一键去坑完成：得分 ${res.preflight.score}/100，已自动修复 ${res.preflight.fixed_count} 项（已展开修复明细）`);
      } else if (remain === 0) {
        onToast(`去坑体检全部通过：${res.preflight.score}/100（扫描 ${res.planning_table.rows.length} 镜头，全部正常，无需修复）`);
      } else {
        onToast(`去坑体检得分 ${res.preflight.score}/100，剩余 ${remain} 项需人工确认（已展开明细）`);
      }
    } catch (e) {
      onToast(`体检失败：${String(e)}`);
    } finally {
      setBusy("");
    }
  };

  const [renderProg, setRenderProg] = useState<{ running: boolean; progress: number; step: string }>({
    running: false,
    progress: 0,
    step: "",
  });

  const upgradeRowsForAlpha = (srcTbl: VisualPlanningTable): { next: VisualPlanningTable; upgraded: number } => {
    let upgraded = 0;
    let hasBehindHead = srcTbl.rows.some((r) => r.component_type === "behind_head");
    const nextRows = srcTbl.rows.map((r, idx) => {
      // Promote first hook shot to behind_head if none exists yet
      if (!hasBehindHead && idx === 0 && r.component_type === "clean_talk") {
        hasBehindHead = true;
        upgraded += 1;
        return {
          ...r,
          component_type: "behind_head" as PlanningRow["component_type"],
          speaker_layout: "fullscreen" as PlanningRow["speaker_layout"],
          speaker_shape: "cutout" as PlanningRow["speaker_shape"],
          speaker_x: 50,
          speaker_y: 52,
          speaker_scale: 1.0,
          data: { ...(r.data || {}), big_text: (r.trigger_word || r.title || "核心重点").slice(0, 8), backdrop_word: (r.trigger_word || r.title || "核心重点").slice(0, 8) },
        };
      }
      // Upgrade framed PIP circles / rounded boxes to frameless transparent cutout
      if (r.speaker_layout !== "hidden" && r.speaker_layout !== "fullscreen" && r.speaker_shape !== "cutout") {
        upgraded += 1;
        return {
          ...r,
          speaker_shape: "cutout" as PlanningRow["speaker_shape"],
          speaker_outline: true,
        };
      }
      if (r.component_type === "behind_head" && r.speaker_shape !== "cutout") {
        upgraded += 1;
        return { ...r, speaker_shape: "cutout" as PlanningRow["speaker_shape"] };
      }
      return r;
    });
    return { next: { ...srcTbl, speaker_has_alpha: true, rows: nextRows }, upgraded };
  };

  const applyMattingResult = (rawRes: Record<string, unknown>, fallbackRawSpeaker = "") => {
    const res = rawRes as {
      alpha_video: string;
      preview_url?: string;
      has_real_alpha?: boolean;
      engine_used?: string;
      frame_count?: number;
      cost_saved_pct?: number;
      fallback_reason?: string;
      start_sec?: number;
      end_sec?: number;
      is_partial_segment?: boolean;
      sliced_segment?: [number, number] | null;
      billed_duration_sec?: number;
    };
    if (!res?.alpha_video) return;
    const latestTbl = tableRef.current;
    const totalDur = Math.max(
      Number(latestTbl.duration_sec || 0),
      ...latestTbl.rows.map((r) => Number(r.end || 0)),
      0
    );
    const segStart =
      typeof res.start_sec === "number"
        ? res.start_sec
        : Array.isArray(res.sliced_segment)
          ? Number(res.sliced_segment[0] || 0)
          : 0;
    const segEnd =
      typeof res.end_sec === "number" && res.end_sec > segStart + 0.05
        ? res.end_sec
        : Array.isArray(res.sliced_segment) && Number(res.sliced_segment[1] || 0) > segStart + 0.05
          ? Number(res.sliced_segment[1])
          : typeof res.billed_duration_sec === "number" && res.billed_duration_sec > 0.2
            ? segStart + res.billed_duration_sec
            : 0;
    const isPartial =
      Boolean(res.is_partial_segment) ||
      (segEnd > segStart + 0.05 && totalDur > 0 && segEnd - segStart < totalDur * 0.85);

    if (res.preview_url) setAlphaPreviewUrl(res.preview_url);
    const fullRawSpk = rawCleanSpeaker || latestTbl.raw_speaker_src || fallbackRawSpeaker || ingestedSpeaker || latestTbl.speaker_src || "";

    if (isPartial) {
      // Segment-level alpha matting: NEVER overwrite full-length speaker_src (prevents 96s black screen!).
      const existingSegs = Array.isArray(latestTbl.alpha_segments) ? [...latestTbl.alpha_segments] : [];
      const nextSegs = [
        ...existingSegs.filter((s) => !(Math.abs(s.start - segStart) < 0.2 && Math.abs(s.end - segEnd) < 0.2)),
        {
          start: Number(segStart.toFixed(2)),
          end: Number((segEnd || Math.min(totalDur, segStart + 6)).toFixed(2)),
          alpha_video: res.alpha_video,
          preview_url: res.preview_url,
          provider: res.engine_used,
        },
      ];
      let upgraded = 0;
      const nextRows = latestTbl.rows.map((r) => {
        const overlaps = r.start < (segEnd || segStart + 6) - 0.15 && r.end > segStart + 0.15;
        if (!overlaps) return r;
        upgraded += 1;
        return {
          ...r,
          speaker_shape: "cutout" as const,
          speaker_outline: true,
          data: {
            ...(r.data || {}),
            alpha_overlay_src: res.alpha_video,
            alpha_overlay_start: Number(segStart.toFixed(2)),
            alpha_overlay_end: Number((segEnd || Math.min(totalDur, segStart + 6)).toFixed(2)),
          },
        };
      });
      onTableChange({
        ...latestTbl,
        speaker_src: fullRawSpk || latestTbl.speaker_src || "",
        raw_speaker_src: fullRawSpk || latestTbl.raw_speaker_src || "",
        audio_src: ingestedAudio || latestTbl.audio_src || "",
        alpha_segments: nextSegs,
        rows: nextRows,
      });
      const saveTip = res.cost_saved_pct ? ` · 省费 ${res.cost_saved_pct}%` : "";
      setRenderProg({
        running: false,
        progress: 100,
        step: `✅ 分段透明抠像完成 [${segStart.toFixed(1)}s-${(segEnd || segStart + 6).toFixed(1)}s] · 已精准挂载至 ${upgraded} 个镜头（全片其余镜头保留完整原视频）`,
      });
      onToast(
        `分段透明人像已生成 [${segStart.toFixed(1)}s-${(segEnd || segStart + 6).toFixed(1)}s${saveTip}]，已自动挂载到对应 ${upgraded} 个高光镜头，全片其余镜头保持原画无黑屏！`
      );
      return;
    }

    // Full-video alpha matting
    setAlphaVideoPath(res.alpha_video);
    setIngestedSpeaker(res.alpha_video);
    setSpeakerHasAlpha(true);
    const baseTbl: VisualPlanningTable = {
      ...latestTbl,
      speaker_has_alpha: true,
      speaker_src: res.alpha_video,
      raw_speaker_src: fullRawSpk,
      audio_src: ingestedAudio || latestTbl.audio_src || "",
    };
    const { next, upgraded } = upgradeRowsForAlpha(baseTbl);
    onTableChange(next);
    const saveTip = res.cost_saved_pct ? ` · 省费 ${res.cost_saved_pct}%` : "";
    const fbTip = res.fallback_reason ? ` (${res.fallback_reason})` : "";
    const upTip = upgraded > 0 ? `，已自动升级 ${upgraded} 个镜头为「字在人后 / 无框抠像」` : "";
    setRenderProg({
      running: false,
      progress: 100,
      step: `✅ 透明人像抠像完成 [${res.engine_used || "onnx"} · ${res.frame_count || 0}帧]${upTip}`,
    });
    onToast(`透明人像已生成 [${res.engine_used || "onnx"} · ${res.frame_count || 0}帧${saveTip}]${fbTip}${upTip}！`);
  };

  const applySingleRenderResult = (rawRes: Record<string, unknown>) => {
    const res = rawRes as {
      preflight?: PreflightReport;
      download_url?: string;
      out_mp4?: string;
      voice_mastered?: boolean;
      bgm_source?: string;
      crf?: number;
      visual_qa?: VisualQAReport;
    };
    if (res.preflight) onPreflightChange(res.preflight);
    if (res.download_url && res.out_mp4) {
      setSingleOutput({ url: `${res.download_url}?t=${Date.now()}`, path: res.out_mp4 });
      onRenderedOutput(res.download_url, res.out_mp4, res.visual_qa);
    }
    const masterTag = res.voice_mastered ? " · -16 LUFS 母带" : "";
    const bgmTag = res.bgm_source === "custom" ? " · 真实商用 BGM" : res.bgm_source === "none" ? " · 纯人声无 BGM" : "";
    const crfTag = res.crf ? ` · CRF ${res.crf}` : "";
    setRenderProg({ running: false, progress: 100, step: `✅ Remotion 商业成片已完成${masterTag}${bgmTag}${crfTag}` });
    onToast(`Remotion 商业成片渲染 + 视觉 QA 已完成${masterTag}${bgmTag}${crfTag}！`);
  };

  const applyDualRenderResult = (rawRes: Record<string, unknown>) => {
    const res = rawRes as {
      download_url?: string;
      out_mp4?: string;
      portrait?: { download_url?: string; out_mp4?: string; visual_qa?: VisualQAReport };
      landscape?: { download_url?: string; out_mp4?: string };
    };
    setDualOutputs({
      portraitUrl: res.portrait?.download_url,
      landscapeUrl: res.landscape?.download_url,
    });
    if (res.download_url && res.out_mp4) onRenderedOutput(res.download_url, res.out_mp4, res.portrait?.visual_qa);
    setRenderProg({ running: false, progress: 100, step: "✅ 9:16 竖屏 + 16:9 横屏双版成片已完成" });
    onToast("🎉 一鱼两吃完成！已同时生成 9:16 竖屏（抖音/小红书）与 16:9 横屏（B站）商业成片！");
  };

  /** Single source of truth for transparent matting across table + local UI state (prevents tab/refresh resets from overwriting cutout back to raw video). */
  const resolveEffectiveAlpha = (srcTbl: VisualPlanningTable) => {
    const tblHasFull = Boolean(srcTbl.speaker_has_alpha && srcTbl.speaker_src);
    const localHasFull = Boolean(alphaVideoPath && speakerHasAlpha);
    const hasFullAlpha = tblHasFull || localHasFull;
    const alphaPath = (localHasFull ? alphaVideoPath : "") || (tblHasFull ? srcTbl.speaker_src || "" : "");
    const segs = Array.isArray(srcTbl.alpha_segments) ? srcTbl.alpha_segments.filter((s) => Boolean(s?.alpha_video)) : [];
    return {
      hasFullAlpha: Boolean(hasFullAlpha && alphaPath),
      alphaPath,
      hasSegmentAlpha: segs.length > 0,
      alphaSegments: segs,
    };
  };

  const handleRender = async () => {
    const media = resolveRenderMedia();
    if (!media) return;
    setJobError("");
    setBusy("render");
    setDualOutputs(null);
    setRenderProg({ running: true, progress: 6, step: "已提交 Remotion 后台渲染队列..." });
    try {
      const alphaInfo = resolveEffectiveAlpha(table);
      const effSpk = alphaInfo.hasFullAlpha ? alphaInfo.alphaPath : media.speaker;
      const job = await videolabApi.renderFromPlanningAsync({
        table: {
          ...table,
          speaker_src: effSpk,
          speaker_has_alpha: alphaInfo.hasFullAlpha,
        },
        speaker_src: effSpk,
        speaker_has_alpha: alphaInfo.hasFullAlpha,
        audio_src: media.audio,
        sticker_src: stickerPath,
        bgm_path: selectedBgmPath,
        bgm_volume: bgmVolume,
        sfx_volume: sfxVolume,
        auto_enhance_voice: enhanceVoiceOn,
        quality_preset: qualityPreset,
        run_visual_qa: true,
      });
      await pollBackgroundJobUntilDone(job.job_id, {
        kind: "render",
        targetName: table.title || "storyboard",
        fallbackStep: "Remotion 正在渲染商业成片...",
        onCompleted: (result) => applySingleRenderResult(result),
      });
    } catch (e) {
      const msg = String(e);
      setJobError(`商业成片渲染失败：${msg}`);
      setRenderProg({ running: false, progress: 0, step: "" });
      onToast(`渲染失败：${msg}`);
    } finally {
      setBusy("");
    }
  };

  // Trigger render immediately when user clicks the top-right "渲染导出" button while on PlanningView
  useEffect(() => {
    if (renderRequestSeq > lastRenderSeqRef.current) {
      lastRenderSeqRef.current = renderRequestSeq;
      if (!busy) {
        void handleRender();
      }
    }
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [renderRequestSeq]);

  const handleRenderDual = async () => {
    const media = resolveRenderMedia();
    if (!media) return;
    setJobError("");
    setBusy("render_dual");
    setDualOutputs(null);
    setRenderProg({ running: true, progress: 5, step: "已提交「一鱼两吃」9:16 竖屏 + 16:9 横屏双版渲染队列..." });
    try {
      const alphaInfo = resolveEffectiveAlpha(table);
      const effSpk = alphaInfo.hasFullAlpha ? alphaInfo.alphaPath : media.speaker;
      const job = await videolabApi.renderDualAspectAsync({
        table: {
          ...table,
          speaker_src: effSpk,
          speaker_has_alpha: alphaInfo.hasFullAlpha,
        },
        speaker_src: effSpk,
        speaker_has_alpha: alphaInfo.hasFullAlpha,
        audio_src: media.audio,
        sticker_src: stickerPath,
        bgm_path: selectedBgmPath,
        bgm_volume: bgmVolume,
        sfx_volume: sfxVolume,
        auto_enhance_voice: enhanceVoiceOn,
        quality_preset: qualityPreset,
        run_visual_qa: true,
      });
      await pollBackgroundJobUntilDone(job.job_id, {
        kind: "render_dual",
        targetName: `${table.title || "storyboard"} (9:16+16:9)`,
        fallbackStep: "正在双比例渲染 9:16 + 16:9...",
        onCompleted: (result) => applyDualRenderResult(result),
      });
    } catch (e) {
      const msg = String(e);
      setJobError(`双比例渲染失败：${msg}`);
      setRenderProg({ running: false, progress: 0, step: "" });
      onToast(`双比例渲染失败：${msg}`);
    } finally {
      setBusy("");
    }
  };

  const handlePreviewRow = async (rowId: number) => {
    setJobError("");
    setBusy(`still_${rowId}`);
    try {
      const alphaInfo = resolveEffectiveAlpha(table);
      const effSpk = alphaInfo.hasFullAlpha
        ? alphaInfo.alphaPath
        : table.speaker_src || rawCleanSpeaker || ingestedSpeaker || demoMedia?.before_video || "";
      const res = await videolabApi.previewPlanningFrame({
        table: {
          ...table,
          speaker_src: effSpk,
          speaker_has_alpha: alphaInfo.hasFullAlpha,
        },
        row_id: rowId,
        speaker_src: effSpk,
        speaker_has_alpha: alphaInfo.hasFullAlpha,
        sticker_src: stickerPath,
      });
      setStillPreview({
        rowId,
        url: `${res.preview_url}?t=${Date.now()}`,
        timestamp: res.timestamp_sec,
        comp: res.composition,
      });
      onToast(`已秒级渲染第 #${rowId} 镜头真实 Remotion 单帧预览 (@${res.timestamp_sec}s)`);
    } catch (e) {
      const msg = String(e);
      setJobError(`单帧预览失败（镜头 #${rowId}）：${msg}`);
      onToast(`单帧预览失败：${msg}`);
    } finally {
      setBusy("");
    }
  };

  const handleGenerateCover = async (overrideTitle?: string, overrideAspect?: "9:16" | "3:4" | "16:9") => {
    const useAspect = overrideAspect || coverAspect;
    const useTitle = (overrideTitle || table.title || table.rows[0]?.title || "爆款干货实测").trim();
    const useSub = table.rows[0]?.subtitle?.slice(0, 22) || "";
    setJobError("");
    setBusy("cover");
    try {
      const res = await videolabApi.generateViralCover({
        title: useTitle,
        subtitle: useSub,
        aspect: useAspect,
        portrait_media: alphaVideoPath || rawCleanSpeaker || ingestedSpeaker || table.speaker_src || refVideoPath.trim() || demoMedia?.before_video || "",
        badge_text: table.rows[0]?.trigger_word?.slice(0, 8) || "深度实测",
        style_preset: stylePreset,
        mode: coverMode,
        ai_prompt: coverAiPrompt.trim() || String(table.director_rules?.cover_art_direction || ""),
      });
      setCoverResult({ ...res, preview_url: `${res.preview_url}?t=${Date.now()}` });
      const engLabel =
        res.engine === "fal_ai_bg_composite"
          ? "fal.ai Flux AI 背景 + 人像合成"
          : res.engine === "fal_ai_direct"
            ? "fal.ai Flux AI 直出视觉"
            : "本地电影级全幅排版";
      onToast(
        `已生成 ${useAspect} (${res.width}×${res.height}) 封面 PNG [${engLabel}]${res.ai_note ? ` · ${res.ai_note}` : ""}`
      );
    } catch (e) {
      const msg = String(e);
      setJobError(`封面生成失败：${msg}`);
      onToast(`封面生成失败：${msg}`);
    } finally {
      setBusy("");
    }
  };

  const syncUserAssets = (next: UserMediaAsset[]) => {
    setUserAssets(next);
    onTableChange({ ...table, user_assets: next });
  };

  const handlePickUserAsset = async () => {
    const dApi = (
      window as unknown as {
        videolabDesktop?: {
          selectMediaFiles?: () => Promise<string[]>;
          selectMediaFile?: () => Promise<string>;
          selectVideoFile?: () => Promise<string>;
        };
      }
    ).videolabDesktop;
    if (dApi?.selectMediaFiles || dApi?.selectMediaFile || dApi?.selectVideoFile) {
      let pickedList: string[] = [];
      if (dApi.selectMediaFiles) {
        pickedList = ((await dApi.selectMediaFiles()) || []).map(cleanFilePath).filter(Boolean);
      } else {
        const one = cleanFilePath((await (dApi.selectMediaFile || dApi.selectVideoFile)!()) || "");
        if (one) pickedList = [one];
      }
      if (pickedList.length === 0) return;
      setBusy("user_asset");
      try {
        let current = [...userAssets];
        let visionOk = 0;
        let lastErr = "";
        for (const picked of pickedList) {
          const asset = await videolabApi.analyzeUserAsset(picked);
          if (asset.vision_used) visionOk += 1;
          else if (asset.vision_error) lastErr = asset.vision_error;
          current = [...current.filter((a) => a.file_path !== asset.file_path), asset];
        }
        syncUserAssets(current);
        onToast(
          visionOk === pickedList.length
            ? `✅ 视觉 AI 已看懂全部 ${pickedList.length} 个专属素材！`
            : `已入库 ${pickedList.length} 个素材（视觉识别成功 ${visionOk} 个${lastErr ? `；提示：${lastErr}` : ""}）`
        );
      } catch (e) {
        onToast(`素材识别失败：${String(e)}`);
      } finally {
        setBusy("");
      }
      return;
    }
    userAssetInputRef.current?.click();
  };

  const handleUploadUserAssets = async (files: FileList | null) => {
    if (!files || files.length === 0) return;
    setBusy("user_asset");
    try {
      let current = [...userAssets];
      let added = 0;
      for (const file of Array.from(files)) {
        const asset = await videolabApi.uploadAnalyzeUserAsset(file);
        current = [...current.filter((a) => a.file_path !== asset.file_path), asset];
        added += 1;
      }
      syncUserAssets(current);
      onToast(`已上传并识别 ${added} 个专属素材（录屏/截图），点「✨ AI 全文导演策划」即可自动安排时间节点与动效！`);
    } catch (e) {
      onToast(`专属素材上传识别失败：${String(e)}`);
    } finally {
      setBusy("");
    }
  };

  const updateUserAsset = (assetId: string, patch: Partial<UserMediaAsset>) => {
    const next = userAssets.map((a) => (a.asset_id === assetId ? { ...a, ...patch } : a));
    syncUserAssets(next);
  };

  const removeUserAsset = (assetId: string) => {
    const next = userAssets.filter((a) => a.asset_id !== assetId);
    syncUserAssets(next);
  };

  const handleDraftDirectorRules = async () => {
    setJobError("");
    setBusy("ai_rules");
    try {
      const segs =
        ingestedSegments.length > 0
          ? ingestedSegments
          : tableRef.current.rows.map((r) => ({
              id: r.row_id,
              out_start: r.start,
              out_end: r.end,
              text: r.subtitle || r.title,
            }));
      const alphaInfo = resolveEffectiveAlpha(tableRef.current);
      const effSpk = alphaInfo.hasFullAlpha
        ? alphaInfo.alphaPath
        : ingestedSpeaker || tableRef.current.speaker_src || "";
      const res = await videolabApi.draftDirectorRules({
        segments: segs,
        user_assets: userAssets,
        planning_table: {
          ...tableRef.current,
          user_assets: userAssets,
          speaker_src: effSpk,
          raw_speaker_src: rawCleanSpeaker || tableRef.current.raw_speaker_src || "",
          speaker_has_alpha: alphaInfo.hasFullAlpha,
          alpha_segments: alphaInfo.alphaSegments,
        },
        style_rules: tableRef.current.style_rules || null,
        director_instruction: directorInstruction.trim(),
      });
      const rulesObj = (res.director_rules || {}) as VisualPlanningTable["director_rules"];
      const rulesTrace = (res.trace || {}) as Record<string, unknown>;
      const rulesErr = String(rulesTrace.error || rulesTrace.note || "").trim();
      onTableChange({ ...tableRef.current, director_rules: rulesObj });
      if (rulesObj?.generated_by !== "llm" && rulesErr && String(rulesTrace.provider || "") !== "rules_only") {
        setJobError(`⚠️ 大模型未成功响应（已回退本地规则制定）：${rulesErr}`);
        onToast(`⚠️ 大模型调用失败，已用本地规则生成规则卡：${rulesErr}`);
      } else {
        onToast(
          `🧠 AI 导演已根据本片口播与工作台素材清单制定《本片导演规则》（${rulesObj?.content_genre || "已就绪"}），审阅修改后点「✨ AI 全文导演策划」落地！`
        );
      }
    } catch (e) {
      const msg = String(e);
      setJobError(`生成本片导演规则失败：${msg}`);
      onToast(`生成本片导演规则失败：${msg}`);
    } finally {
      setBusy("");
    }
  };

  const handleAiDirectorPlan = async (reviseMode = false) => {
    if (reviseMode && !directorInstruction.trim()) {
      onToast("请先在导演指令输入框里写明修改要求（例如：第3镜改用3D透视展示我的录屏、减少红章）");
      return;
    }
    setJobError("");
    setBusy(reviseMode ? "ai_revise" : "ai_director");
    const snapshot = JSON.parse(JSON.stringify(tableRef.current)) as VisualPlanningTable;
    const alphaInfo = resolveEffectiveAlpha(tableRef.current);
    const effSpeaker = alphaInfo.hasFullAlpha
      ? alphaInfo.alphaPath
      : ingestedSpeaker || tableRef.current.speaker_src || "";
    const effRawSpeaker = rawCleanSpeaker || tableRef.current.raw_speaker_src || "";
    const effAlpha = alphaInfo.hasFullAlpha;
    const effAlphaSegs = alphaInfo.alphaSegments;
    try {
      const res = await videolabApi.aiDirectorPlan({
        planning_table: {
          ...tableRef.current,
          user_assets: userAssets,
          speaker_src: effSpeaker,
          raw_speaker_src: effRawSpeaker,
          speaker_has_alpha: effAlpha,
          alpha_segments: effAlphaSegs,
        },
        segments: ingestedSegments.length > 0 ? ingestedSegments : undefined,
        user_assets: userAssets,
        director_instruction: directorInstruction.trim(),
        director_rules: (tableRef.current.director_rules || undefined) as Record<string, unknown> | undefined,
        revise_mode: reviseMode,
        auto_fetch_broll: autoFetchStockBroll,
      });
      setPreviousTable(snapshot);
      const nextAlpha = Boolean(res.planning_table.speaker_has_alpha || effAlpha);
      const nextSpk = nextAlpha ? (alphaInfo.alphaPath || res.planning_table.speaker_src || effSpeaker) : (res.planning_table.speaker_src || effSpeaker);
      const nextSegs =
        Array.isArray(res.planning_table.alpha_segments) && res.planning_table.alpha_segments.length > 0
          ? res.planning_table.alpha_segments
          : effAlphaSegs;
      onTableChange({
        ...res.planning_table,
        speaker_src: nextSpk,
        raw_speaker_src: res.planning_table.raw_speaker_src || effRawSpeaker,
        speaker_has_alpha: nextAlpha,
        alpha_segments: nextSegs,
      });
      onPreflightChange(res.preflight);
      const trace = (res.trace || {}) as Record<string, unknown>;
      const changed = Array.isArray(trace.changed_row_ids)
        ? (trace.changed_row_ids as number[]).map((n) => Number(n)).filter((n) => !Number.isNaN(n))
        : [];
      setChangedRowIds(changed);
      const llmUsed = Boolean(trace.llm_used);
      const provider = String(trace.provider || "rules");
      const traceErr = String(trace.error || trace.note || "").trim();
      const assetUsed = Number(trace.user_assets_placed || 0);
      const stockUsed = Number(trace.broll_downloaded_rows || 0);
      const stockNote =
        stockUsed > 0
          ? ` · ${stockUsed} 个外部实拍空镜已补配`
          : autoFetchStockBroll
            ? " · 外部空镜未命中（请确认已保存 Pixabay/Pexels Key 且网络畅通）"
            : "";
      if (!llmUsed && provider !== "rules_only" && traceErr) {
        setJobError(`⚠️ 大模型未成功执行（已回退本地规则 [${provider}]）：${traceErr}`);
      }
      if (reviseMode) {
        onToast(
          `🎯 AI 局部修改完成 [${provider}]：精准调整了 ${changed.length} 个镜头（已绿色高亮）${stockUsed > 0 ? ` · ${stockUsed} 个外部空镜已补配` : ""}，不满意可点「一键撤销」`
        );
      } else {
        onToast(
          llmUsed
            ? `✨ AI 全文导演策划完成 [${provider}]：${res.planning_table.rows.length} 镜头 · ${assetUsed} 个专属素材已入镜${stockNote} · 去坑 ${res.preflight.score}/100`
            : `⚠️ 已回退本地规则编排 [${provider}]（${traceErr || "未启用大模型"}）：${res.planning_table.rows.length} 镜头${stockNote} · 去坑 ${res.preflight.score}/100`
        );
      }
    } catch (e) {
      const msg = String(e);
      setJobError(`AI 导演策划失败：${msg}`);
      onToast(`AI 导演策划失败：${msg}`);
    } finally {
      setBusy("");
    }
  };

  const handleReanalyzeUserAsset = async (asset: UserMediaAsset) => {
    if (!asset.file_path) return;
    setBusy("user_asset");
    try {
      const updated = await videolabApi.analyzeUserAsset(asset.file_path);
      const merged: UserMediaAsset = { ...updated, asset_id: asset.asset_id };
      syncUserAssets(userAssets.map((a) => (a.asset_id === asset.asset_id ? merged : a)));
      onToast(
        merged.vision_used
          ? `✅ 视觉 AI 已重新看懂「${merged.filename}」：${merged.summary}`
          : `⚠️ 视觉识别仍未成功：${merged.vision_error || "请检查右上角「Key/模型」中的 API Key 与视觉模型名称"}`
      );
    } catch (e) {
      onToast(`重新看图识别失败：${String(e)}`);
    } finally {
      setBusy("");
    }
  };

  const handleReanalyzeAllAssets = async () => {
    if (userAssets.length === 0) return;
    setBusy("user_asset");
    try {
      const updatedList: UserMediaAsset[] = [];
      let okCount = 0;
      let lastErr = "";
      for (const a of userAssets) {
        try {
          const res = await videolabApi.analyzeUserAsset(a.file_path);
          if (res.vision_used) okCount += 1;
          else if (res.vision_error) lastErr = res.vision_error;
          updatedList.push({ ...res, asset_id: a.asset_id });
        } catch (err) {
          lastErr = String(err);
          updatedList.push(a);
        }
      }
      syncUserAssets(updatedList);
      onToast(
        okCount > 0
          ? `✅ 视觉 AI 已识别 ${okCount}/${updatedList.length} 个素材`
          : `⚠️ 全部未走视觉 AI：${lastErr || "请在右上角「Key/模型」检查 API Key 和视觉模型名"}`
      );
    } finally {
      setBusy("");
    }
  };

  const handleUndoDirectorPlan = () => {
    if (!previousTable) return;
    setUserAssets(previousTable.user_assets || []);
    onTableChange(previousTable);
    setPreviousTable(null);
    setChangedRowIds([]);
    onToast("↩️ 已撤销上一次 AI 导演修改，恢复到之前的编排表");
  };

  const handleImportToNle = async () => {
    setBusy("to_nle");
    try {
      const alphaInfo = resolveEffectiveAlpha(table);
      const rawSpk = rawCleanSpeaker || table.raw_speaker_src || ingestedSpeaker || table.speaker_src || demoMedia?.before_video || "";
      // Preserve transparent cutout speaker on NLE import instead of overwriting it back to raw opaque video!
      const spk = alphaInfo.hasFullAlpha ? alphaInfo.alphaPath : (table.speaker_src || rawSpk);
      const aud = ingestedAudio || table.audio_src || "";
      const res = await videolabApi.planningToNle({
        planning_table: {
          ...table,
          user_assets: userAssets,
          speaker_src: spk,
          raw_speaker_src: rawSpk,
          speaker_has_alpha: alphaInfo.hasFullAlpha,
          alpha_segments: alphaInfo.alphaSegments,
          audio_src: aud,
          bgm_path: selectedBgmPath,
          bgm_volume: bgmVolume,
          sfx_volume: sfxVolume,
        },
        speaker_src: spk,
        audio_src: aud,
        bgm_path: selectedBgmPath,
      });
      if (onImportedToNle) {
        onImportedToNle(res.project, res.preflight, {
          speaker_src: res.speaker_src || spk,
          audio_src: res.audio_src || aud,
          bgm_path: res.bgm_path || selectedBgmPath,
          speaker_url: res.speaker_url || "",
          audio_url: res.audio_url || "",
          bgm_url: res.bgm_url || "",
          speaker_has_alpha: Boolean(res.speaker_has_alpha || alphaInfo.hasFullAlpha),
        });
      }
      onToast(`📤 已将 ${table.rows.length} 个镜头导入 7 轨多轨时间轴（V1~V4 + A1~A3），精调后可点「同步回编排表 / Remotion 终渲」`);
    } catch (e) {
      onToast(`导入多轨时间轴失败：${String(e)}`);
    } finally {
      setBusy("");
    }
  };

  const handleAiAutoBroll = async () => {
    setBusy("ai_broll");
    try {
      const alphaInfo = resolveEffectiveAlpha(tableRef.current);
      const effSpk = alphaInfo.hasFullAlpha ? alphaInfo.alphaPath : (tableRef.current.speaker_src || ingestedSpeaker || "");
      const effRaw = rawCleanSpeaker || tableRef.current.raw_speaker_src || "";
      const res = await videolabApi.aiAutoBroll(
        {
          ...tableRef.current,
          speaker_src: effSpk,
          raw_speaker_src: effRaw,
          speaker_has_alpha: alphaInfo.hasFullAlpha,
          alpha_segments: alphaInfo.alphaSegments,
        },
        true
      );
      onTableChange({
        ...res.planning_table,
        speaker_src: alphaInfo.hasFullAlpha ? alphaInfo.alphaPath : (res.planning_table.speaker_src || effSpk),
        raw_speaker_src: res.planning_table.raw_speaker_src || effRaw,
        speaker_has_alpha: Boolean(res.planning_table.speaker_has_alpha || alphaInfo.hasFullAlpha),
        alpha_segments:
          Array.isArray(res.planning_table.alpha_segments) && res.planning_table.alpha_segments.length > 0
            ? res.planning_table.alpha_segments
            : alphaInfo.alphaSegments,
      });
      onPreflightChange(res.preflight);
      const brollCount = res.planning_table.rows.filter(
        (r) => Boolean((r.data as Record<string, unknown>)?.broll_query)
      ).length;
      const dlCount = Number((res.trace as Record<string, unknown>)?.broll_downloaded_rows || 0);
      onToast(
        dlCount > 0
          ? `AI 实拍空镜完成：已下载并装填 ${dlCount} 段真实高清空镜入编排表（共 ${brollCount} 行配词）`
          : `AI 实拍空镜配词完成：已为 ${brollCount}/${res.planning_table.rows.length} 个镜头补齐英文检索词（配置 Pexels/Pixabay Key 后自动下载实拍视频）`
      );
    } catch (e) {
      onToast(`AI 实拍空镜失败：${String(e)}`);
    } finally {
      setBusy("");
    }
  };

  const handleAiPolishPackaging = async () => {
    setBusy("ai_pack");
    try {
      // Polish the full transcript segments (ingestedSegments if available, else current table rows)
      const useIngested = ingestedSegments.length > 0;
      const segs = useIngested
        ? ingestedSegments.map((s, idx) => ({
            id: Number(s.id ?? idx + 1),
            out_start: Number(s.out_start ?? s.start ?? 0),
            out_end: Number(s.out_end ?? s.end ?? 2),
            text: String(s.text ?? ""),
            words: s.words,
          }))
        : table.rows.map((r) => ({
            id: r.row_id,
            out_start: r.start,
            out_end: r.end,
            text: r.subtitle || r.title,
          }));
      const res = await videolabApi.aiPolishPackaging(segs, table.title);
      setPackaging(res);
      let polishedCount = 0;
      if (Array.isArray(res.segments) && res.segments.length > 0) {
        if (useIngested && res.segments.length === ingestedSegments.length) {
          // 1. Update ingestedSegments in place so subsequent AI Director planning uses polished text!
          const nextSegs: Array<Record<string, unknown>> = ingestedSegments.map((s, i) => ({
            ...s,
            text: String(res.segments[i]?.text || s.text || ""),
          }));
          setIngestedSegments(nextSegs);
          // 2. Also sync polished text into matching Planning Table rows by timestamp overlap!
          const updatedRows = table.rows.map((r) => {
            const matched = nextSegs.filter((s) => {
              const ss = Number(s.out_start ?? s.start ?? 0);
              const se = Number(s.out_end ?? s.end ?? ss + 1);
              return ss < r.end - 0.08 && se > r.start + 0.08;
            });
            if (matched.length === 0) return r;
            const joined = matched.map((m) => String(m.text || "").trim()).filter(Boolean).join("，");
            if (!joined) return r;
            polishedCount += 1;
            return {
              ...r,
              subtitle: joined,
              title: r.title === r.subtitle?.slice(0, r.title.length) ? joined.slice(0, 14) : r.title,
            };
          });
          onTableChange({ ...table, rows: updatedRows });
        } else if (res.segments.length === table.rows.length) {
          const updatedRows = table.rows.map((r, i) => {
            const txt = String(res.segments[i]?.text || r.subtitle || "").trim();
            if (txt && txt !== r.subtitle) polishedCount += 1;
            return {
              ...r,
              subtitle: txt || r.subtitle,
              title: r.title === r.subtitle?.slice(0, r.title.length) ? txt.slice(0, 14) : r.title,
            };
          });
          onTableChange({ ...table, rows: updatedRows });
        }
      }
      onToast(
        `✅ 字幕精校 + 爆款包装完成：已同步更新 ${polishedCount || res.segments?.length || 0} 条编排表与口播稿字幕，并生成 ${res.cover_titles.length} 版封面标题`
      );
    } catch (e) {
      onToast(`字幕精校失败：${String(e)}`);
    } finally {
      setBusy("");
    }
  };

  const updateRow = (idx: number, patch: Partial<PlanningRow>) => {
    const rows = table.rows.map((r, i) => (i === idx ? { ...r, ...patch } : r));
    onTableChange({ ...table, rows });
  };

  const updateRowData = (idx: number, dataPatch: Record<string, unknown>) => {
    const rows = table.rows.map((r, i) =>
      i === idx ? { ...r, data: { ...(r.data || {}), ...dataPatch } } : r
    );
    onTableChange({ ...table, rows });
  };

  const beatCount = table.rows.filter((r) => r.trigger_word).length;
  const needsMattingCount = table.rows.filter(
    (r) => r.component_type === "behind_head" || r.speaker_shape === "cutout"
  ).length;
  const userAssetPathSet = new Set(userAssets.map((a) => a.file_path));

  return (
    <div className="h-full overflow-y-auto bg-bg p-5 space-y-4">
      {/* Top KPI Row — Shadcn Admin style */}
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <Card className="bg-bg-1 border-border py-3.5 gap-2">
          <CardHeader className="px-4 pb-0 flex flex-row items-center justify-between">
            <CardDescription className="text-xs text-fg-3">去坑体检得分</CardDescription>
            <Badge variant={preflight?.passed !== false ? "default" : "destructive"}>
              {preflight ? `${preflight.fixed_count} 项已修` : "待检"}
            </Badge>
          </CardHeader>
          <CardContent className="px-4">
            <div className="text-2xl font-bold font-mono text-fg">
              {preflight ? `${preflight.score}` : "待检"}
              {preflight && <span className="text-sm text-fg-3 font-normal"> / 100</span>}
            </div>
          </CardContent>
        </Card>

        <Card className="bg-bg-1 border-border py-3.5 gap-2">
          <CardHeader className="px-4 pb-0 flex flex-row items-center justify-between">
            <CardDescription className="text-xs text-fg-3">毫秒关键词卡点</CardDescription>
            <Badge variant="outline" className="text-accent border-accent/40">
              Word Beat
            </Badge>
          </CardHeader>
          <CardContent className="px-4">
            <div className="text-2xl font-bold font-mono text-fg">
              {beatCount}
              <span className="text-sm text-fg-3 font-normal"> / {table.rows.length} 镜头</span>
            </div>
          </CardContent>
        </Card>

        <Card className="bg-bg-1 border-border py-3.5 gap-2">
          <CardHeader className="px-4 pb-0 flex flex-row items-center justify-between">
            <CardDescription className="text-xs text-fg-3">输出画幅与帧率</CardDescription>
            <Badge variant="secondary">{stylePreset}</Badge>
          </CardHeader>
          <CardContent className="px-4">
            <div className="text-2xl font-bold font-mono text-fg">
              {table.width}×{table.height}
              <span className="text-sm text-fg-3 font-normal"> · {table.fps}fps</span>
            </div>
          </CardContent>
        </Card>

        <Card className="bg-bg-1 border-border py-3.5 gap-2">
          <CardHeader className="px-4 pb-0 flex flex-row items-center justify-between">
            <CardDescription className="text-xs text-fg-3">对标锁定三色板</CardDescription>
            <Palette className="h-3.5 w-3.5 text-fg-3" />
          </CardHeader>
          <CardContent className="px-4 flex items-center gap-2">
            {[palette?.bg_primary || "#0F172A", palette?.accent || "#F5C518", palette?.danger || "#E11D48"].map(
              (hex, i) => (
                <div key={i} className="flex items-center gap-1.5 rounded border border-border bg-bg-2 px-2 py-1">
                  <span className="h-3.5 w-3.5 rounded-sm border border-white/20" style={{ background: hex }} />
                  <span className="font-mono text-[11px] text-fg-2">{hex}</span>
                </div>
              )
            )}
          </CardContent>
        </Card>
      </div>

      {/* 4 Whole-Video Production Templates Bar */}
      {assets && assets.templates.length > 0 && (
        <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2 lg:grid-cols-4">
          {assets.templates.map((tpl) => (
            <button
              key={tpl.id}
              type="button"
              disabled={!!busy}
              onClick={() => void handleApplyTemplate(tpl.id)}
              className="text-left rounded-lg border border-border bg-bg-1 hover:border-accent p-3 transition-colors space-y-1"
            >
              <div className="flex items-center justify-between gap-1">
                <span className="text-xs font-semibold text-fg truncate">{tpl.name}</span>
                <Badge variant="outline" className="font-mono text-[10px] shrink-0">
                  {tpl.aspect} · {tpl.duration_sec}s
                </Badge>
              </div>
              <p className="text-[11px] text-fg-3 line-clamp-2">{tpl.desc}</p>
            </button>
          ))}
        </div>
      )}

      {/* Reference Style Cloner + Script Input Grid */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
        <Card className="lg:col-span-7 bg-bg-1 border-border py-4 gap-3">
          <CardHeader className="px-4 pb-0">
            <CardTitle className="text-sm flex items-center gap-2 text-fg">
              <Wand2 className="h-4 w-4 text-accent" />
              口播文稿 / 视频 ASR → 毫秒卡点《视觉编排表》
            </CardTitle>
            <CardDescription className="text-xs text-fg-3">
              支持纯文稿生成、口播视频 faster-whisper 词级粗剪入表、或套用上方 4 套整片模板
            </CardDescription>
          </CardHeader>
          <CardContent className="px-4 space-y-3">
            <Textarea
              rows={3}
              value={scriptInput}
              onChange={(e) => setScriptInput(e.target.value)}
              className="bg-bg-2 border-border text-fg text-xs font-sans"
              placeholder="每行一句口播文稿..."
            />
            <div className="flex flex-wrap items-center gap-2">
              <select
                value={stylePreset}
                onChange={(e) => onPresetChange(e.target.value as StylePresetId)}
                className="h-8 rounded-md border border-border bg-bg-2 px-2.5 text-xs text-fg"
              >
                {presets.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name}
                  </option>
                ))}
              </select>
              <select
                value={aspect}
                onChange={(e) => {
                  const next = e.target.value as "16:9" | "9:16";
                  setAspect(next);
                  onTableChange({
                    ...table,
                    width: next === "9:16" ? 1080 : 1920,
                    height: next === "9:16" ? 1920 : 1080,
                  });
                }}
                className="h-8 rounded-md border border-border bg-bg-2 px-2.5 text-xs text-fg"
              >
                <option value="16:9">16:9 横屏 (1920×1080)</option>
                <option value="9:16">9:16 竖屏 (1080×1920)</option>
              </select>
              <select
                value={table.fps || 30}
                onChange={(e) => onTableChange({ ...table, fps: Number(e.target.value) === 60 ? 60 : 30 })}
                className="h-8 rounded-md border border-border bg-bg-2 px-2 text-xs text-fg font-mono"
                title="30fps 标准高效渲染；60fps 丝滑高帧率商业输出"
              >
                <option value={30}>30fps 标准</option>
                <option value={60}>60fps 丝滑</option>
              </select>
              <select
                value={table.subtitle_position || "standard"}
                onChange={(e) =>
                  onTableChange({ ...table, subtitle_position: e.target.value as "low" | "standard" | "high" })
                }
                className="h-8 rounded-md border border-border bg-bg-2 px-2 text-xs text-fg"
                title="竖屏避开抖音/小红书底部操作栏的安全区高度"
              >
                <option value="low">字幕·低位</option>
                <option value="standard">字幕·标准</option>
                <option value="high">字幕·高位</option>
              </select>
              <select
                value={table.subtitle_size || "md"}
                onChange={(e) =>
                  onTableChange({ ...table, subtitle_size: e.target.value as "sm" | "md" | "lg" })
                }
                className="h-8 rounded-md border border-border bg-bg-2 px-2 text-xs text-fg"
                title="动效字幕字号"
              >
                <option value="sm">字号 S</option>
                <option value="md">字号 M</option>
                <option value="lg">字号 L</option>
              </select>
              <select
                value={table.subtitle_style || "stroke"}
                onChange={(e) =>
                  onTableChange({ ...table, subtitle_style: e.target.value as "stroke" | "pill" | "magazine" })
                }
                className="h-8 rounded-md border border-border bg-bg-2 px-2 text-xs text-fg"
                title="字幕质感样式：无框描边不挡人物胸口；磨砂胶囊影院感；杂志色条高反差"
              >
                <option value="stroke">样式·无框描边</option>
                <option value="pill">样式·磨砂胶囊</option>
                <option value="magazine">样式·杂志色条</option>
              </select>
              <select
                value={table.bgm_mood || "magazine_funk"}
                onChange={(e) => onTableChange({ ...table, bgm_mood: e.target.value })}
                className="h-8 rounded-md border border-border bg-bg-2 px-2.5 text-xs text-fg"
              >
                <option value="">无自动 BGM</option>
                {(assets?.bgm || [
                  { id: "magazine_funk", name: "杂志律动 Funk (112 BPM)" },
                  { id: "cyber_pulse", name: "赛博脉冲 Arpeggio (124 BPM)" },
                  { id: "lofi_focus", name: "暖调 Lo-Fi Rhodes (84 BPM)" },
                  { id: "launch_epic", name: "发布会清透 Pluck (118 BPM)" },
                  { id: "tension_cinematic", name: "悬念对比 Pulse (96 BPM)" },
                  { id: "minimal_ambient", name: "极简氛围床 (76 BPM)" },
                ]).map((b) => (
                  <option key={b.id} value={b.id}>
                    BGM: {b.name}
                  </option>
                ))}
              </select>
              <Button size="sm" onClick={handleGenerate} disabled={!!busy}>
                <Sparkles className="h-3.5 w-3.5" />
                {busy === "generate" ? "编排中..." : "文稿生成"}
              </Button>
              <Button size="sm" variant="outline" onClick={handleVideoIngest} disabled={!!busy}>
                <Film className="h-3.5 w-3.5" />
                {busy === "ingest" ? `ASR 入表 ${renderProg.progress}%` : "视频 ASR 入表"}
              </Button>
              {/* v1.2.2: Legacy "AI 导演 + 自动配实拍空镜" removed to avoid overwriting ✨ AI 全文导演策划 */}
              <Button
                size="sm"
                variant="outline"
                className="border-emerald-500/40 text-emerald-300 hover:bg-emerald-500/15"
                onClick={handleAiPolishPackaging}
                disabled={!!busy}
              >
                <FileText className="h-3.5 w-3.5" />
                {busy === "ai_pack" ? "精校生成中..." : "字幕精校 + 封面文案"}
              </Button>
              <Button size="sm" variant="outline" onClick={handlePreflightFix} disabled={!!busy}>
                <ShieldCheck className="h-3.5 w-3.5" />
                一键去坑
              </Button>
              <select
                value={qualityPreset}
                onChange={(e) => setQualityPreset(e.target.value as "commercial" | "preview")}
                className="h-8 rounded-md border border-border bg-bg-2 px-2 text-xs text-fg"
                title="商业母带档 CRF 17 + 192k 音频；快速预览档 CRF 24"
              >
                <option value="commercial">母带 CRF17</option>
                <option value="preview">预览 CRF24</option>
              </select>
              <Button size="sm" variant="default" className="bg-emerald-600 hover:bg-emerald-500 text-white" onClick={handleRender} disabled={!!busy}>
                <Play className="h-3.5 w-3.5" />
                {busy === "render" ? `后台终渲 ${renderProg.progress}%` : "渲染商业成片 (Remotion + QA)"}
              </Button>
              <Button
                size="sm"
                variant="outline"
                className="border-cyan-500/50 text-cyan-300 hover:bg-cyan-500/15"
                onClick={handleRenderDual}
                disabled={!!busy}
                title="同一套编排表一键同时渲染 9:16 竖屏（抖音/小红书）和 16:9 横屏（B站/YouTube）双版成片"
              >
                <Layers className="h-3.5 w-3.5" />
                {busy === "render_dual" ? `双版渲染 ${renderProg.progress}%` : "一鱼两吃 (9:16+16:9)"}
              </Button>
            </div>
            {singleOutput && (
              <div className="rounded-md border border-emerald-500/40 bg-emerald-500/10 p-2.5 space-y-2 text-xs">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="text-emerald-200 font-semibold">🎬 商业成片已就绪：</span>
                  <a
                    href={singleOutput.url}
                    download
                    className="inline-flex items-center gap-1 rounded bg-emerald-600 px-2.5 py-0.5 text-[11px] font-semibold text-white hover:bg-emerald-500"
                  >
                    <Download className="h-3 w-3" /> 下载成片 MP4
                  </a>
                  <button
                    type="button"
                    onClick={() => {
                      const dApi = (
                        window as unknown as {
                          videolabDesktop?: { showItemInFolder?: (p: string) => Promise<void>; openPath?: (p: string) => Promise<void> };
                        }
                      ).videolabDesktop;
                      if (dApi?.showItemInFolder) void dApi.showItemInFolder(singleOutput.path);
                      else if (dApi?.openPath) void dApi.openPath(singleOutput.path);
                      else onToast(`成片路径：${singleOutput.path}`);
                    }}
                    className="inline-flex items-center gap-1 rounded border border-emerald-400/50 bg-emerald-500/15 px-2 py-0.5 text-[11px] text-emerald-200 hover:bg-emerald-500/25"
                  >
                    📂 打开所在文件夹
                  </button>
                  <span className="text-[10px] font-mono text-fg-3 truncate ml-auto">{singleOutput.path}</span>
                </div>
                <video
                  src={singleOutput.url}
                  controls
                  className="w-full max-h-[280px] rounded border border-border bg-black object-contain"
                />
              </div>
            )}
            {dualOutputs && (dualOutputs.portraitUrl || dualOutputs.landscapeUrl) && (
              <div className="flex flex-wrap items-center gap-2 rounded-md border border-cyan-500/40 bg-cyan-500/10 px-3 py-1.5 text-xs">
                <span className="text-cyan-200 font-medium">🎉 双版商业成片已就绪：</span>
                {dualOutputs.portraitUrl && (
                  <a href={dualOutputs.portraitUrl} download className="inline-flex items-center gap-1 rounded bg-emerald-600 px-2.5 py-0.5 text-[11px] font-semibold text-white hover:bg-emerald-500">
                    <Download className="h-3 w-3" /> 下载 9:16 竖屏版
                  </a>
                )}
                {dualOutputs.landscapeUrl && (
                  <a href={dualOutputs.landscapeUrl} download className="inline-flex items-center gap-1 rounded bg-sky-600 px-2.5 py-0.5 text-[11px] font-semibold text-white hover:bg-sky-500">
                    <Download className="h-3 w-3" /> 下载 16:9 横屏版
                  </a>
                )}
              </div>
            )}
            <div className="flex flex-wrap items-center gap-2 rounded-md border border-border bg-bg-2/70 px-2.5 py-1.5 text-[11px]">
              <Music className="h-3.5 w-3.5 text-accent shrink-0" />
              <span className="text-fg-2 shrink-0">商用 BGM：</span>
              <select
                value={selectedBgmPath}
                onChange={(e) => setSelectedBgmPath(e.target.value)}
                className="h-6 rounded border border-border bg-bg-1 px-2 text-[11px] text-fg max-w-[230px]"
                title="优先选择上传的真实无版权商用 BGM，自动侧链闪避避让人声"
              >
                <option value="">内置伴奏 ({table.bgm_mood || "magazine_funk"})</option>
                {customBgmList.map((b) => (
                  <option key={b.path} value={b.path}>
                    ★ {b.name} ({b.size_kb}KB)
                  </option>
                ))}
              </select>
              <label className="inline-flex items-center gap-1 rounded border border-accent/40 bg-accent/10 hover:bg-accent/20 px-2 py-0.5 text-[11px] text-accent cursor-pointer">
                <Upload className="h-3 w-3" />
                <span>{busy === "bgm_upload" ? "上传中..." : "上传真实 MP3/WAV"}</span>
                <input
                  type="file"
                  accept=".mp3,.wav,.m4a,.ogg,.flac,.aac"
                  className="hidden"
                  onChange={(e) => {
                    const f = e.target.files?.[0];
                    void handleUploadBgm(f);
                    e.currentTarget.value = "";
                  }}
                />
              </label>
              <span
                className="rounded bg-emerald-500/15 px-1.5 py-0.5 text-[10px] text-emerald-300"
                title="上传的 BGM 保存在本机工作区 bgm_library，重启/升级/清理缓存都不会删除"
              >
                已积累 {customBgmList.length} 首商用 BGM（永久保存）
              </span>
              {(() => {
                const curBgm = customBgmList.find((b) => b.path === selectedBgmPath);
                if (!curBgm) return null;
                const confirming = confirmDeleteBgmId === curBgm.id;
                return (
                  <>
                    <audio
                      controls
                      preload="none"
                      src={curBgm.url}
                      className="h-6 max-w-[160px]"
                    />
                    <button
                      type="button"
                      onClick={() => void handleDeleteBgm()}
                      onBlur={() => {
                        if (confirming) setConfirmDeleteBgmId("");
                      }}
                      className={`rounded border px-1.5 py-0.5 text-[11px] ${
                        confirming
                          ? "border-rose-400 bg-rose-500/25 text-rose-100 font-medium"
                          : "border-rose-500/40 text-rose-300 hover:bg-rose-500/15"
                      }`}
                      title="从永久 BGM 库删除当前曲目"
                    >
                      {confirming ? "确认删除?" : "🗑️"}
                    </button>
                  </>
                );
              })()}
            </div>
            <div className="flex flex-wrap items-center gap-3 rounded-md border border-border bg-bg-2/70 px-2.5 py-1.5 text-[11px]">
              <button
                type="button"
                onClick={toggleBgm}
                className={`rounded border px-2 py-0.5 text-[11px] font-medium ${
                  bgmVolume > 0.001
                    ? "border-emerald-500/50 bg-emerald-500/15 text-emerald-200"
                    : "border-rose-500/50 bg-rose-500/15 text-rose-200"
                }`}
                title="一键开关 BGM（关闭后成片只有人声 + 音效）"
              >
                {bgmVolume > 0.001 ? "🔊 BGM 开" : "🔇 BGM 关"}
              </button>
              <label className="inline-flex items-center gap-1.5 text-fg-2" title="BGM 音量（有口播时会再自动侧链闪避）。默认 6% ≈ -24dB">
                BGM 音量
                <input
                  type="range"
                  min={0}
                  max={25}
                  step={1}
                  value={Math.round(bgmVolume * 100)}
                  onChange={(e) => setBgmVolume(Number(e.target.value) / 100)}
                  className="w-28 accent-emerald-500"
                />
                <span className="w-9 tabular-nums text-fg">{Math.round(bgmVolume * 100)}%</span>
              </label>
              <label className="inline-flex items-center gap-1.5 text-fg-2" title="关键词卡点音效音量，默认 90%">
                音效音量
                <input
                  type="range"
                  min={0}
                  max={150}
                  step={5}
                  value={Math.round(sfxVolume * 100)}
                  onChange={(e) => setSfxVolume(Number(e.target.value) / 100)}
                  className="w-28 accent-amber-500"
                />
                <span className="w-10 tabular-nums text-fg">{Math.round(sfxVolume * 100)}%</span>
              </label>
              <button
                type="button"
                onClick={() => {
                  setBgmVolume(DEFAULT_BGM_VOLUME);
                  setSfxVolume(DEFAULT_SFX_VOLUME);
                }}
                className="rounded border border-border px-1.5 py-0.5 text-[11px] text-fg-2 hover:bg-bg-1"
              >
                恢复默认
              </button>
              <span className={`ml-auto text-[10px] ${ingestedAudio || table.audio_src ? "text-emerald-300" : "text-rose-300"}`}>
                {ingestedAudio || table.audio_src
                  ? "✅ 口播人声已就绪（-16 LUFS 母带）"
                  : ingestedSpeaker || table.speaker_src
                    ? "🎙️ 将从口播视频中自动提取人声"
                    : "⚠️ 尚未载入口播视频/人声"}
              </span>
              <div className="flex flex-wrap items-center gap-1.5 ml-auto">
                <select
                  value={coverMode}
                  onChange={(e) => setCoverMode(e.target.value as "auto" | "ai_bg_composite" | "ai_direct" | "local_editorial")}
                  className="h-6 rounded border border-border bg-bg-1 px-1.5 text-[11px] text-fg"
                  title="选择封面生成引擎（配置 fal.ai Key 时默认调用 Flux AI 背景 + 主播人像无缝合成）"
                >
                  <option value="auto">AI封面：智能(Flux优先)</option>
                  <option value="ai_bg_composite">AI背景+人像合成 (Flux)</option>
                  <option value="ai_direct">AI纯视觉直出 (Flux)</option>
                  <option value="local_editorial">本地电影级全幅排版</option>
                </select>
                <select
                  value={coverAspect}
                  onChange={(e) => setCoverAspect(e.target.value as "9:16" | "3:4" | "16:9")}
                  className="h-6 rounded border border-border bg-bg-1 px-1.5 text-[11px] text-fg"
                >
                  <option value="9:16">封面 9:16 (抖音)</option>
                  <option value="3:4">封面 3:4 (小红书)</option>
                  <option value="16:9">封面 16:9 (B站)</option>
                </select>
                <Input
                  value={coverAiPrompt}
                  onChange={(e) => setCoverAiPrompt(e.target.value)}
                  placeholder="可选 AI 封面画面提示词..."
                  className="h-6 w-36 bg-bg-1 border-border text-[11px] px-1.5"
                />
                <Button size="sm" variant="outline" className="h-6 px-2 text-[11px] border-amber-400/50 text-amber-300" onClick={() => void handleGenerateCover()} disabled={!!busy}>
                  <ImageIcon className="h-3 w-3" /> {busy === "cover" ? "AI 出图中..." : "✨ AI 封面 PNG"}
                </Button>
              </div>
            </div>
            {coverResult && (
              <div className="flex items-center gap-3 rounded-md border border-amber-400/40 bg-bg-2 p-2">
                <img src={coverResult.preview_url} alt="Cover preview" className="h-24 w-auto rounded border border-border object-contain" />
                <div className="flex-1 text-xs space-y-1">
                  <div className="font-semibold text-amber-300 flex flex-wrap items-center gap-1.5">
                    <span>
                      爆款封面图已合成 ({coverResult.aspect} · {coverResult.width}×{coverResult.height})
                    </span>
                    {coverResult.engine && (
                      <Badge variant="outline" className="text-[10px] border-cyan-400/40 text-cyan-300">
                        {coverResult.engine === "fal_ai_bg_composite"
                          ? "✨ fal.ai Flux AI 背景+人像"
                          : coverResult.engine === "fal_ai_direct"
                            ? "✨ fal.ai Flux AI 直出"
                            : "🎬 电影级全幅排版"}
                      </Badge>
                    )}
                  </div>
                  {coverResult.ai_note && <div className="text-[10px] text-amber-200/80">{coverResult.ai_note}</div>}
                  <div className="flex flex-wrap items-center gap-2">
                    <a
                      href={coverResult.download_url}
                      download={`VideoLab_Cover_${coverResult.aspect.replace(":", "x")}.png`}
                      className="inline-flex items-center gap-1 rounded bg-amber-500 px-2.5 py-0.5 text-[11px] font-bold text-slate-950 hover:bg-amber-400"
                    >
                      <Download className="h-3 w-3" /> 另存为高清 PNG
                    </a>
                    {coverResult.cover_png && (
                      <Button
                        size="sm"
                        variant="outline"
                        className="h-6 px-2 text-[11px]"
                        onClick={async () => {
                          const dApi = (window as unknown as { videolabDesktop?: { showItemInFolder?: (p: string) => Promise<unknown> } }).videolabDesktop;
                          if (dApi?.showItemInFolder && coverResult.cover_png) {
                            await dApi.showItemInFolder(coverResult.cover_png);
                          } else {
                            onToast(`封面已保存在：${coverResult.cover_png}`);
                          }
                        }}
                      >
                        📂 打开所在文件夹
                      </Button>
                    )}
                    <Button size="sm" variant="ghost" className="h-6 px-2 text-[11px]" onClick={() => setCoverResult(null)}>
                      关闭
                    </Button>
                  </div>
                </div>
              </div>
            )}
            {(renderProg.running || renderProg.progress > 0) && (
              <div className="rounded-md border border-border bg-bg-2 px-3 py-2 space-y-1.5">
                <div className="flex items-center justify-between gap-2 text-[11px] font-mono">
                  <span className="text-cyan-300 truncate">{renderProg.step || "就绪"}</span>
                  <div className="flex items-center gap-2 shrink-0">
                    <span className="text-emerald-300">{renderProg.progress}%</span>
                    {renderProg.running && activeJobId && (
                      <button
                        type="button"
                        onClick={() => void handleCancelActiveJob()}
                        className="rounded border border-rose-500/50 bg-rose-500/15 px-1.5 py-0.5 text-[10px] text-rose-300 hover:bg-rose-500/25"
                      >
                        取消任务
                      </button>
                    )}
                  </div>
                </div>
                <div className="h-1.5 w-full rounded-full bg-bg-1 overflow-hidden">
                  <div
                    className="h-full bg-emerald-400 transition-all duration-300"
                    style={{ width: `${Math.min(100, Math.max(4, renderProg.progress))}%` }}
                  />
                </div>
              </div>
            )}
            {jobError && (
              <div className="flex items-start justify-between gap-2 rounded-md border border-rose-500/50 bg-rose-500/10 px-3 py-2 text-xs text-rose-200 max-h-36 overflow-y-auto">
                <span className="break-words leading-relaxed whitespace-pre-wrap">{jobError}</span>
                <button
                  type="button"
                  onClick={() => setJobError("")}
                  className="shrink-0 text-rose-300 hover:text-white"
                  title="关闭错误提示"
                >
                  <X className="h-3.5 w-3.5" />
                </button>
              </div>
            )}
            {recoverableIngest && !busy && (
              <div className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-emerald-500/40 bg-emerald-500/10 px-3 py-2 text-xs">
                <span className="text-emerald-200">
                  检测到后台已完成的 ASR 识别结果：<strong>{recoverableIngest.targetName}</strong>（{recoverableIngest.rowCount} 镜头）
                </span>
                <div className="flex items-center gap-1.5">
                  <Button
                    size="sm"
                    className="h-6 px-2.5 text-[11px] bg-emerald-600 hover:bg-emerald-500 text-white"
                    onClick={() => {
                      try {
                        applyIngestResult(recoverableIngest.result, recoverableIngest.targetName);
                      } catch (e) {
                        setJobError(String(e));
                      }
                    }}
                  >
                    一键载入编排表
                  </Button>
                  <Button
                    size="sm"
                    variant="ghost"
                    className="h-6 px-1.5 text-[11px] text-fg-3"
                    onClick={() => setRecoverableIngest(null)}
                  >
                    忽略
                  </Button>
                </div>
              </div>
            )}
          </CardContent>
        </Card>

        <Card className="lg:col-span-5 bg-bg-1 border-border py-4 gap-3">
          <CardHeader className="px-4 pb-0 flex flex-row items-start justify-between gap-2">
            <div>
              <CardTitle className="text-sm flex items-center gap-2 text-fg">
                <Film className="h-4 w-4 text-accent" />
                对标风格克隆 & 网点抠图贴纸
              </CardTitle>
              <CardDescription className="text-xs text-fg-3">
                本地抽帧 + 多模态看图反推色板/切镜密度，并零成本生成黑白报纸网点贴纸
              </CardDescription>
            </div>
            {onOpenSettings && (
              <Button size="sm" variant="outline" className="h-7 text-[11px] shrink-0" onClick={onOpenSettings}>
                <KeyRound className="h-3 w-3 text-accent" /> Key / 模型
              </Button>
            )}
          </CardHeader>
          <CardContent className="px-4 space-y-2.5">
            <input
              ref={videoInputRef}
              type="file"
              accept="video/*,.mp4,.mov,.mkv,.avi,.webm,.m4v"
              className="hidden"
              onChange={(e) => {
                const f = e.target.files?.[0];
                void handleBrowserVideoUpload(f);
                e.currentTarget.value = "";
              }}
            />
            <div className="flex gap-2">
              <Input
                value={refVideoPath}
                onChange={(e) => setRefVideoPath(e.target.value)}
                onBlur={(e) => setRefVideoPath(cleanFilePath(e.target.value))}
                placeholder={demoMedia?.after_video || "点击「选择视频」或粘贴本地视频路径..."}
                className="h-8 bg-bg-2 border-border text-xs"
              />
              <Button size="sm" variant="outline" onClick={() => void pickVideoFile()} disabled={!!busy}>
                <Upload className="h-3.5 w-3.5" />
                选择视频
              </Button>
              <Button size="sm" variant="outline" onClick={handleAnalyzeRef} disabled={!!busy}>
                拆解风格
              </Button>
              <Button size="sm" variant="outline" onClick={handleMakeSticker} disabled={!!busy}>
                <Sticker className="h-3.5 w-3.5" />
                网点贴纸
              </Button>
            </div>
            <div className="flex flex-wrap items-center gap-2 rounded-md border border-border bg-bg-2/70 p-2 text-[11px]">
              {(() => {
                const ai = resolveEffectiveAlpha(table);
                if (ai.hasFullAlpha) {
                  return (
                    <label
                      className="flex items-center gap-1.5 text-emerald-300 cursor-pointer font-medium"
                      title="已生成真实透明人像，可随时切换透明抠像 / 原画人像"
                    >
                      <input
                        type="checkbox"
                        checked={speakerHasAlpha || Boolean(table.speaker_has_alpha)}
                        onChange={(e) => {
                          const on = e.target.checked;
                          setSpeakerHasAlpha(on);
                          const nextSpk = on ? ai.alphaPath : rawCleanSpeaker || table.raw_speaker_src || ingestedSpeaker;
                          setIngestedSpeaker(nextSpk);
                          onTableChange({ ...table, speaker_has_alpha: on, speaker_src: nextSpk });
                        }}
                        className="accent-emerald-400"
                      />
                      <span>✅ 启用透明人像</span>
                    </label>
                  );
                }
                if (ai.hasSegmentAlpha) {
                  return (
                    <span
                      className="text-[11px] text-emerald-300 font-medium"
                      title="已生成分段透明人像，自动挂载到对应高光镜头，全片其余镜头保留完整原画"
                    >
                      ✅ 分段抠像 ({ai.alphaSegments.length}段)
                    </span>
                  );
                }
                return (
                  <span
                    className="text-[11px] text-fg-3"
                    title="先点「视频 ASR 入表」，再点右侧「生成透明人像」才会产出真透明通道（支持字在人后 & 无框浮窗）"
                  >
                    ⚪ 原画模式（抠像后解锁字在人后）
                  </span>
                );
              })()}
              <select
                value={mattingProvider}
                onChange={(e) => setMattingProvider(e.target.value as typeof mattingProvider)}
                className="h-6 rounded border border-border bg-bg-1 px-1.5 text-[11px] text-fg"
                title="选择云端 GPU 抠像 API 或本地 RVM 发丝级引擎（免费零 Key）"
              >
                <option value="auto">抠像: 自动(本地RVM/云端)</option>
                <option value="local">纯本地 RVM 免费抠像</option>
                <option value="fal_bria">云端 fal.ai Bria 3.0</option>
                <option value="replicate_rvm">云端 Replicate RVM</option>
                <option value="custom_http">自定义 HTTP API</option>
              </select>
              <select
                value={mattingQuality}
                onChange={(e) => setMattingQuality(e.target.value as "fast" | "high")}
                className="h-6 rounded border border-border bg-bg-1 px-1.5 text-[11px] text-fg"
              >
                <option value="fast">快速预览档</option>
                <option value="high">成片精细档</option>
              </select>
              <label
                className="flex items-center gap-1 text-emerald-300 cursor-pointer"
                title="仅在选择付费云端抠像 API 时生效：只切片上传单个片段省费；本地 RVM 免费自动抠全片保口型同步"
              >
                <input
                  type="checkbox"
                  checked={mattingSegmentsOnly}
                  onChange={(e) => setMattingSegmentsOnly(e.target.checked)}
                  className="accent-emerald-400"
                />
                <span>云端仅抠单段</span>
              </label>
              <Button size="sm" variant="outline" className="h-6 px-2 text-[11px]" onClick={handleMattePortrait} disabled={!!busy}>
                {busy === "matting" ? `抠像 ${renderProg.progress}%` : "生成透明人像"}
              </Button>
              <Button size="sm" variant="outline" className="h-6 px-2 text-[11px]" onClick={handleDetectFace} disabled={!!busy}>
                {busy === "face" ? "探测中..." : "动态人脸探测"}
              </Button>
              <label className="flex items-center gap-1 text-fg-3 cursor-pointer ml-auto">
                <input
                  type="checkbox"
                  checked={enhanceVoiceOn}
                  onChange={(e) => setEnhanceVoiceOn(e.target.checked)}
                  className="accent-emerald-400"
                />
                <span>-16 LUFS 降噪</span>
              </label>
            </div>
            {/* Gate 4 Smart Matting Status + Transparent Thumbnail Preview + 1-Click Apply */}
            <div className="text-[11px] flex flex-wrap items-center justify-between gap-2 rounded border border-border/70 bg-bg-2/50 px-2.5 py-1.5">
              {(() => {
                const ai = resolveEffectiveAlpha(table);
                if (ai.hasFullAlpha) {
                  return (
                    <div className="flex items-center gap-2 flex-1 min-w-0">
                      {alphaPreviewUrl && (
                        <img
                          src={alphaPreviewUrl}
                          alt="透明人像预览"
                          className="h-10 w-10 rounded border border-emerald-400/50 object-contain shrink-0"
                          style={{
                            backgroundImage:
                              "linear-gradient(45deg, #27272a 25%, transparent 25%), linear-gradient(-45deg, #27272a 25%, transparent 25%), linear-gradient(45deg, transparent 75%, #27272a 75%), linear-gradient(-45deg, transparent 75%, #27272a 75%)",
                            backgroundSize: "10px 10px",
                            backgroundPosition: "0 0, 0 5px, 5px -5px, -5px 0px",
                          }}
                        />
                      )}
                      <span className="text-emerald-300 truncate">
                        ✅ 全片真实透明人像已锁定（当前适配 {needsMattingCount} 个「字在人后 / 无框浮窗」镜头，AI 策划/进出多轨/终渲均自动保留）
                      </span>
                      <Button
                        size="sm"
                        variant="outline"
                        className="h-6 px-2 text-[10px] border-emerald-500/40 text-emerald-200 shrink-0 ml-auto"
                        onClick={() => {
                          const { next, upgraded } = upgradeRowsForAlpha({ ...table, speaker_has_alpha: true, speaker_src: ai.alphaPath });
                          onTableChange(next);
                          onToast(upgraded > 0 ? `✅ 已将 ${upgraded} 个镜头升级为「字在人后 / 无框透明人像」` : "当前编排表已全部适配透明人像");
                        }}
                      >
                        应用到编排表
                      </Button>
                    </div>
                  );
                }
                if (ai.hasSegmentAlpha) {
                  return (
                    <div className="flex items-center gap-2 flex-1 min-w-0">
                      <span className="text-emerald-300 truncate">
                        ✅ 分段透明抠像已锁定（{ai.alphaSegments.length} 段高光透明层，AI 策划/渲染均自动挂载保留）
                      </span>
                      <Button
                        size="sm"
                        variant="outline"
                        className="h-6 px-2 text-[10px] border-emerald-500/40 text-emerald-200 shrink-0 ml-auto"
                        onClick={() => {
                          let mounted = 0;
                          const nextRows = table.rows.map((r) => {
                            const hit = ai.alphaSegments.find((s) => r.start < Number(s.end) - 0.15 && r.end > Number(s.start) + 0.15);
                            if (!hit) return r;
                            mounted += 1;
                            return {
                              ...r,
                              speaker_shape: "cutout" as const,
                              speaker_outline: true,
                              data: {
                                ...(r.data || {}),
                                alpha_overlay_src: hit.alpha_video,
                                alpha_overlay_start: Number(hit.start),
                                alpha_overlay_end: Number(hit.end),
                              },
                            };
                          });
                          onTableChange({ ...table, rows: nextRows });
                          onToast(`✅ 已将 ${ai.alphaSegments.length} 段透明抠像重新挂载到 ${mounted} 个对应镜头`);
                        }}
                      >
                        重新挂载到编排表
                      </Button>
                    </div>
                  );
                }
                return (
                  <span className={needsMattingCount > 0 ? "text-amber-300" : "text-fg-3"}>
                    {needsMattingCount > 0
                      ? `⚠️ 当前有 ${needsMattingCount} 个「字在人后 / 抠像浮窗」镜头，但尚未生成透明人像！请先点上方「生成透明人像」（本地免费 RVM），否则渲染会自动降级原画避免挡字`
                      : "💡 想做「字在人后」或无边框抠像浮窗？顺序：① ASR 入表 → ② 点上方「生成透明人像」→ ③ 点「AI 全文导演策划」"}
                  </span>
                );
              })()}
            </div>
            {table.face_box && (
              <div className="text-[10px] font-mono text-emerald-400">
                ✓ 动态人脸框 ({table.face_box.engine_used})：中心 ({table.face_box.cx}, {table.face_box.cy}) · 贴纸避让锚点 {table.face_box.recommended_anchor}
              </div>
            )}
            <div className="flex items-start gap-3">
              <div className="flex-1 space-y-1">
                {(styleRules?.rules || [
                  "色板锁定：芥末黄 + 深藏青 + 暖朱红",
                  "节奏规则：每 2–3.5s 交替 A-roll 与 B-roll",
                  "安全区规范：贴纸仅放胸前或角落，严禁挡脸",
                ])
                  .slice(0, 3)
                  .map((rule, i) => (
                    <div key={i} className="flex items-center gap-1.5 text-[11px] text-fg-2">
                      <CheckCircle2 className="h-3 w-3 shrink-0 text-accent" />
                      <span className="truncate">{rule}</span>
                    </div>
                  ))}
              </div>
              {stickerPreview && (
                <img
                  src={stickerPreview}
                  alt="Halftone sticker"
                  className="h-16 w-16 rounded border border-border bg-bg-2 object-contain p-1"
                />
              )}
            </div>
          </CardContent>
        </Card>
      </div>

      {/* Gate 2 & Gate 3: AI Full-Transcript Director + User Asset Pool (Screen Recordings / Screenshots) */}
      <Card className="bg-bg-1 border-accent/40 py-4 gap-3">
        <CardHeader className="px-4 pb-0 flex flex-row flex-wrap items-center justify-between gap-2">
          <div>
            <CardTitle className="text-sm flex items-center gap-2 text-fg flex-wrap">
              <Sparkles className="h-4 w-4 text-accent" />
              <span>AI 全文通读导演 & 本片专属素材池（录屏 / 截图视觉识别）</span>
              <Badge variant="outline" className="text-[10px] border-accent/40 text-accent">
                Step 2-3 人机审核工作流
              </Badge>
            </CardTitle>
            <CardDescription className="text-xs text-fg-3">
              先上传你的工作台录屏或截图（视觉 AI 自动看懂画面），再让 AI 通读整篇口播一次性规划节奏、章节、动效与专属素材插入点，支持自然语言局部修改与一键撤销
            </CardDescription>
          </div>
          <div className="flex items-center gap-1.5">
            <input
              ref={userAssetInputRef}
              type="file"
              accept="video/*,image/*,.mp4,.mov,.webm,.png,.jpg,.jpeg,.webp"
              multiple
              className="hidden"
              onChange={(e) => {
                void handleUploadUserAssets(e.target.files);
                e.currentTarget.value = "";
              }}
            />
            <Button
              size="sm"
              variant="outline"
              className="h-7 px-2.5 text-xs border-cyan-500/40 text-cyan-300 hover:bg-cyan-500/15"
              onClick={() => void handlePickUserAsset()}
              disabled={!!busy}
            >
              <FolderPlus className="h-3.5 w-3.5" />
              {busy === "user_asset" ? "视觉AI识别中..." : "添加录屏/截图"}
            </Button>
            {userAssets.some((a) => !a.vision_used) && (
              <Button
                size="sm"
                variant="outline"
                className="h-7 px-2.5 text-xs border-amber-500/40 text-amber-300 hover:bg-amber-500/15"
                onClick={() => void handleReanalyzeAllAssets()}
                disabled={!!busy}
                title="改完右上角「Key/模型」后点此重新用视觉 AI 看图，无需重新上传"
              >
                🔄 重新视觉识别
              </Button>
            )}
            {previousTable && (
              <Button
                size="sm"
                variant="outline"
                className="h-7 px-2.5 text-xs border-amber-500/40 text-amber-300 hover:bg-amber-500/15"
                onClick={handleUndoDirectorPlan}
                disabled={!!busy}
              >
                <RotateCcw className="h-3.5 w-3.5" /> 一键撤销
              </Button>
            )}
          </div>
        </CardHeader>
        <CardContent className="px-4 space-y-3">
          {/* Gate 2: User Asset Pool Cards */}
          {userAssets.length > 0 ? (
            <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-2.5">
              {userAssets.map((asset) => (
                <div
                  key={asset.asset_id}
                  className="rounded-lg border border-border bg-bg-2 p-2.5 flex gap-2.5 items-start"
                >
                  {asset.thumbnail_url ? (
                    <img
                      src={asset.thumbnail_url}
                      alt={asset.filename}
                      className="h-16 w-24 rounded border border-border object-cover bg-black shrink-0"
                    />
                  ) : (
                    <div className="h-16 w-24 rounded border border-border bg-bg-1 flex items-center justify-center text-[10px] text-fg-3 shrink-0">
                      {asset.kind === "video" ? "录屏" : "截图"}
                    </div>
                  )}
                  <div className="flex-1 min-w-0 space-y-1.5">
                    <div className="flex items-center justify-between gap-1">
                      <span className="text-[11px] font-medium text-fg truncate" title={asset.filename}>
                        {asset.filename}
                      </span>
                      <div className="flex items-center gap-1 shrink-0">
                        <Badge variant="outline" className="text-[9px] px-1 py-0 font-mono">
                          {asset.kind === "video"
                            ? `${(asset.duration_sec || 0).toFixed(1)}s`
                            : "图"}
                        </Badge>
                        <button
                          type="button"
                          onClick={() => removeUserAsset(asset.asset_id)}
                          className="text-fg-3 hover:text-rose-400"
                          title="移出本片素材池"
                        >
                          <Trash2 className="h-3 w-3" />
                        </button>
                      </div>
                    </div>
                    <Input
                      value={asset.summary}
                      onChange={(e) => updateUserAsset(asset.asset_id, { summary: e.target.value })}
                      placeholder="素材内容描述（AI 依此决定插在口播哪一段）"
                      className="h-6 bg-bg-1 border-border text-[11px] px-1.5"
                    />
                    <div className="flex items-center gap-1.5">
                      <select
                        value={asset.recommended_style || "tech_window"}
                        onChange={(e) =>
                          updateUserAsset(asset.asset_id, {
                            recommended_style: e.target.value as UserMediaAsset["recommended_style"],
                          })
                        }
                        className="h-6 flex-1 rounded border border-border bg-bg-1 px-1.5 text-[10px] text-fg"
                        title="AI 放入该素材时使用的炫酷包装样式"
                      >
                        {DISPLAY_STYLE_OPTIONS.map((opt) => (
                          <option key={opt.value} value={opt.value}>
                            {opt.label}
                          </option>
                        ))}
                      </select>
                      {asset.vision_used ? (
                        <Badge variant="secondary" className="text-[9px] text-emerald-300 px-1 py-0 shrink-0">
                          ✓ Vision
                        </Badge>
                      ) : (
                        <button
                          type="button"
                          onClick={() => void handleReanalyzeUserAsset(asset)}
                          disabled={!!busy}
                          className="rounded border border-amber-500/40 bg-amber-500/10 px-1.5 py-0.5 text-[9px] text-amber-300 hover:bg-amber-500/20 shrink-0"
                          title={asset.vision_error || "点击重试视觉 AI 看图"}
                        >
                          🔄 重试看图
                        </button>
                      )}
                    </div>
                    {!asset.vision_used && (
                      <div
                        className="text-[10px] text-amber-300/90 truncate"
                        title={asset.vision_error || "未调用视觉模型，请检查右上角 Key/模型 中的视觉模型设置"}
                      >
                        ⚠️ {asset.vision_error || "未走视觉 AI（请检查「Key/模型」中的视觉模型名）"}
                      </div>
                    )}
                  </div>
                </div>
              ))}
            </div>
          ) : (
            <div className="rounded-md border border-dashed border-border bg-bg-2/40 px-3 py-2 text-[11px] text-fg-3 flex flex-wrap items-center justify-between gap-2">
              <span>
                暂无专属录屏/截图素材。若有软件演示录屏、界面截图，点击右上角「添加录屏/截图」，AI 会自动看懂内容并在最匹配的口播时间点用科技悬浮窗 / 3D 透视浮屏展示。
              </span>
              <span className="font-mono text-[10px] text-fg-3">支持 MP4 / MOV / WebM / PNG / JPG</span>
            </div>
          )}

          {/* Gate 3: AI Full Director Controls & Natural-Language Revision */}
          <div className="flex flex-wrap items-center gap-2">
            <Input
              value={directorInstruction}
              onChange={(e) => setDirectorInstruction(e.target.value)}
              placeholder="可选导演指令：如「前15秒紧凑抓人」「把工作台录屏放到介绍功能时并用3D透视」「不要编造数据图」..."
              className="h-8 flex-1 min-w-[260px] bg-bg-2 border-border text-xs"
            />
            <label
              className="flex items-center gap-1.5 text-[11px] text-fg-2 cursor-pointer rounded border border-border bg-bg-2 px-2 h-8"
              title="勾选后，对未绑定专属素材的空镜位也会尝试从 Pexels/Pixabay 拉取实拍空镜；已上传专属录屏/截图时建议保持关闭"
            >
              <input
                type="checkbox"
                checked={autoFetchStockBroll}
                onChange={(e) => setAutoFetchStockBroll(e.target.checked)}
                className="accent-amber-400"
              />
              <span>补配外部空镜</span>
            </label>
            <Button
              size="sm"
              variant="outline"
              className="h-8 border-cyan-500/50 text-cyan-300 hover:bg-cyan-500/15"
              onClick={() => void handleDraftDirectorRules()}
              disabled={!!busy}
              title="第一步：让 AI 大脑通读口播 + 工作台全部可用素材/组件清单，自主起草《本片导演规则》供你审阅修改"
            >
              <Sparkles className="h-3.5 w-3.5" />
              {busy === "ai_rules" ? "起草规则中..." : "🧠 AI 制定导演规则"}
            </Button>
            <Button
              size="sm"
              className="h-8 bg-amber-500 hover:bg-amber-400 text-slate-950 font-semibold"
              onClick={() => void handleAiDirectorPlan(false)}
              disabled={!!busy}
              title="第二步：按已审定的《本片导演规则》与工作台素材清单，一键生成无损落地的商业级编排表"
            >
              <Sparkles className="h-3.5 w-3.5" />
              {busy === "ai_director" ? "AI 导演通读策划中..." : "✨ AI 全文导演策划"}
            </Button>
            <Button
              size="sm"
              variant="outline"
              className="h-8 border-emerald-500/50 text-emerald-300 hover:bg-emerald-500/15"
              onClick={() => void handleAiDirectorPlan(true)}
              disabled={!!busy}
              title="仅按上方自然语言指令精准修改对应镜头，其他满意的镜头保持原样"
            >
              <Wand2 className="h-3.5 w-3.5" />
              {busy === "ai_revise" ? "精准修改中..." : "🎯 按指令局部修改"}
            </Button>
          </div>

          {/* Step 3a: Editable AI-Authored Director Rules Card */}
          {table.director_rules && Object.keys(table.director_rules).length > 0 && (
            <div className="rounded-md border border-cyan-500/40 bg-cyan-500/5 px-3 py-2.5 space-y-2 text-xs">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex flex-wrap items-center gap-1.5">
                  <span className="font-semibold text-cyan-300">🧠 《本片导演规则》（AI 自主制定 · 可直接改字审定）</span>
                  {table.director_rules.content_genre && (
                    <Badge variant="outline" className="text-[10px] border-cyan-400/50 text-cyan-200">
                      {table.director_rules.content_genre}
                    </Badge>
                  )}
                  {table.director_rules.recommended_style_preset && (
                    <Badge variant="outline" className="text-[10px] border-amber-400/50 text-amber-200 font-mono">
                      皮肤: {table.director_rules.recommended_style_preset}
                    </Badge>
                  )}
                </div>
                <button
                  type="button"
                  onClick={() => onTableChange({ ...table, director_rules: null })}
                  className="text-[10px] text-fg-3 hover:text-rose-300"
                >
                  清除规则
                </button>
              </div>
              <textarea
                rows={2}
                value={table.director_rules.rules_summary || ""}
                onChange={(e) =>
                  onTableChange({
                    ...table,
                    director_rules: { ...(table.director_rules || {}), rules_summary: e.target.value },
                  })
                }
                placeholder="可直接修改 AI 制定的导演规则摘要，修改后点击「✨ AI 全文导演策划」即按你的规则执行..."
                className="w-full rounded border border-border bg-bg-1 px-2 py-1.5 text-[11px] text-fg leading-relaxed focus:outline-none focus:border-cyan-400"
              />
              <div className="grid grid-cols-1 md:grid-cols-3 gap-2 text-[11px] text-fg-2">
                {table.director_rules.pacing_strategy && (
                  <div className="rounded bg-bg-2/70 px-2 py-1">
                    <span className="text-cyan-300 font-medium">节奏：</span>
                    {table.director_rules.pacing_strategy}
                  </div>
                )}
                {table.director_rules.matting_plan && (
                  <div className="rounded bg-bg-2/70 px-2 py-1">
                    <span className="text-emerald-300 font-medium">分段抠像建议：</span>
                    {table.director_rules.matting_plan}
                  </div>
                )}
                {table.director_rules.broll_strategy && (
                  <div className="rounded bg-bg-2/70 px-2 py-1">
                    <span className="text-amber-300 font-medium">录屏/空镜：</span>
                    {table.director_rules.broll_strategy}
                  </div>
                )}
              </div>
            </div>
          )}

          {/* AI Director Plan Summary & Chapters Strip */}
          {(table.director_plan_summary || (table.chapters && table.chapters.length > 0)) && (
            <div className="rounded-md border border-accent/30 bg-accent/5 px-3 py-2 space-y-1.5 text-xs">
              {table.director_plan_summary && (
                <div className="text-fg-2 leading-relaxed">
                  <span className="font-semibold text-accent mr-1.5">🎬 AI 导演策划思路：</span>
                  {table.director_plan_summary}
                </div>
              )}
              {table.chapters && table.chapters.length > 0 && (
                <div className="flex flex-wrap items-center gap-1.5">
                  <span className="text-[11px] text-fg-3">章节结构：</span>
                  {table.chapters.map((ch, i) => (
                    <Badge key={i} variant="outline" className="text-[10px] border-accent/40 text-fg">
                      {String(i + 1).padStart(2, "0")} {ch}
                    </Badge>
                  ))}
                </div>
              )}
            </div>
          )}
        </CardContent>
      </Card>

      {/* Transparent Inline Preflight Fix Detail Report */}
      {showPreflightDetail && preflight && (
        <Card className="bg-bg-1 border-emerald-500/40 py-3 gap-2">
          <CardHeader className="px-4 pb-0 flex flex-row items-center justify-between gap-2">
            <CardTitle className="text-xs flex items-center gap-2 text-emerald-300">
              <ShieldCheck className="h-4 w-4" />
              <span>
                去坑体检明细：得分 {preflight.score}/100 · 自动修复 {preflight.fixed_count} 项 · 剩余提醒{" "}
                {preflight.issues.filter((x) => !x.fixed).length} 项
              </span>
            </CardTitle>
            <Button size="sm" variant="ghost" className="h-6 px-2 text-[11px]" onClick={() => setShowPreflightDetail(false)}>
              收起
            </Button>
          </CardHeader>
          <CardContent className="px-4 text-xs">
            {preflight.issues.length === 0 ? (
              <div className="text-emerald-200">
                ✓ 全部 9 条商业避坑规则（整数帧对齐、真实时长、坐标安全区、A/B交替、防静态过长、低内存2D等）均已通过，无需修改！
              </div>
            ) : (
              <div className="space-y-1 max-h-40 overflow-y-auto pr-1">
                {preflight.issues.map((iss, idx) => (
                  <div
                    key={`${iss.rule_id}-${iss.target_id}-${idx}`}
                    className="flex items-start gap-2 rounded bg-bg-2 px-2.5 py-1.5 text-[11px]"
                  >
                    <Badge
                      variant={iss.fixed ? "secondary" : iss.severity === "error" ? "destructive" : "outline"}
                      className={`text-[10px] shrink-0 ${iss.fixed ? "text-emerald-300" : ""}`}
                    >
                      {iss.fixed ? "已自动修复" : iss.severity === "error" ? "阻断" : "提醒"}
                    </Badge>
                    <span className="font-mono text-fg-3 shrink-0">[{iss.rule_id} · {iss.target_id}]</span>
                    <span className="text-fg-2 leading-snug">{iss.message}</span>
                  </div>
                ))}
              </div>
            )}
          </CardContent>
        </Card>
      )}

      {/* Stage 5 Packaging Output Card: 3 Viral Cover Titles + Social Copy + Hashtags */}
      {packaging && (
        <Card className="bg-bg-1 border-emerald-500/40 py-4 gap-3">
          <CardHeader className="px-4 pb-0 flex flex-row items-center justify-between">
            <div>
              <CardTitle className="text-sm flex items-center gap-2 text-emerald-300">
                <FileText className="h-4 w-4" />
                AI 字幕精校 & 爆款发布包装（3 版封面标题 + 简介 + 话题标签）
              </CardTitle>
              <CardDescription className="text-xs text-fg-3">
                已保持原始时间戳毫秒不动，仅修正专有名词并自动生成配套发布素材
              </CardDescription>
            </div>
            <Button size="sm" variant="ghost" className="h-6 text-[11px]" onClick={() => setPackaging(null)}>
              收起
            </Button>
          </CardHeader>
          <CardContent className="px-4 grid grid-cols-1 lg:grid-cols-12 gap-3 text-xs">
            <div className="lg:col-span-6 space-y-1.5">
              <div className="text-[11px] font-semibold text-fg-2">3 版高点击封面大字标题：</div>
              {packaging.cover_titles.map((ct, idx) => (
                <div
                  key={idx}
                  className="rounded-md border border-border bg-bg-2 px-2.5 py-1.5 flex items-center justify-between gap-2 text-fg"
                >
                  <div className="flex items-center gap-2 min-w-0">
                    <Badge variant="outline" className="font-mono text-[10px] text-accent border-accent/40 shrink-0">
                      V{idx + 1}
                    </Badge>
                    <span className="font-medium truncate">{ct}</span>
                  </div>
                  <Button
                    size="sm"
                    variant="outline"
                    className="h-6 px-2 text-[10px] shrink-0 border-amber-400/50 text-amber-300"
                    disabled={!!busy}
                    onClick={() => void handleGenerateCover(ct)}
                  >
                    做封面 PNG
                  </Button>
                </div>
              ))}
            </div>
            <div className="lg:col-span-6 space-y-2">
              <div className="text-[11px] font-semibold text-fg-2">发布文案与推荐标签：</div>
              <div className="rounded-md border border-border bg-bg-2 p-2.5 text-fg-2 leading-relaxed">
                {packaging.social_caption}
              </div>
              <div className="flex flex-wrap gap-1.5">
                {packaging.hashtags.map((tag, i) => (
                  <Badge key={i} variant="secondary" className="text-[11px] text-accent">
                    {tag}
                  </Badge>
                ))}
              </div>
            </div>
          </CardContent>
        </Card>
      )}

      {/* Main Visual Planning Table — Authentic Shadcn Admin DataTable */}
      <Card className="bg-bg-1 border-border py-4 gap-3">
        <CardHeader className="px-4 pb-0 flex flex-row flex-wrap items-center justify-between gap-2">
          <div>
            <CardTitle className="text-sm text-fg flex items-center gap-2 flex-wrap">
              <span>《视觉编排表》Visual Planning Table ({table.rows.length} 镜头)</span>
              {loadedSourceLabel && (
                <Badge variant="outline" className="text-[10px] border-emerald-500/40 bg-emerald-500/10 text-emerald-300">
                  ✓ 已载入：{loadedSourceLabel}
                </Badge>
              )}
            </CardTitle>
            <CardDescription className="text-xs text-fg-3">
              每行可直接修改关键词卡点、A/B-roll、动效组件、四质感、音效与 AI 空镜词；编排满意后可一键导入 7 轨时间轴精调或直接终渲
            </CardDescription>
          </div>
          <div className="flex items-center gap-2 flex-wrap">
            {onImportedToNle && (
              <Button
                size="sm"
                variant="outline"
                className="h-7 px-2.5 text-xs border-sky-500/50 text-sky-300 hover:bg-sky-500/15"
                disabled={!!busy}
                onClick={() => void handleImportToNle()}
                title="把当前编排表一键物化为 V1-V4 + A1-A3 7条可拖拽轨道，进多轨时间轴精调后再无损同步回编排表终渲"
              >
                <Clapperboard className="h-3.5 w-3.5" />
                {busy === "to_nle" ? "导入时间轴..." : "📤 导入多轨时间轴精调"}
              </Button>
            )}
            <Badge variant="outline" className="font-mono text-xs">
              总时长 {table.duration_sec.toFixed(2)}s · {table.fps}fps 整数帧对齐
            </Badge>
          </div>
        </CardHeader>
        <CardContent className="px-4">
          <div className="w-full overflow-x-auto">
            <Table className="min-w-[1060px]">
              <TableHeader>
                <TableRow className="border-border hover:bg-transparent">
                  <TableHead className="w-10 text-fg-3">#</TableHead>
                  <TableHead className="w-28 text-fg-3">时间段</TableHead>
                  <TableHead className="w-32 text-fg-3">关键词卡点</TableHead>
                  <TableHead className="w-24 text-fg-3">A/B-roll</TableHead>
                  <TableHead className="w-36 text-fg-3">动效组件</TableHead>
                  <TableHead className="w-24 text-fg-3">四质感</TableHead>
                  <TableHead className="w-24 text-fg-3">音效</TableHead>
                  <TableHead className="w-24 text-fg-3">转场</TableHead>
                  <TableHead className="min-w-[190px] text-fg-3">画面主标题 / 导演说明 / 空镜</TableHead>
                  <TableHead className="w-[108px] text-right text-fg-3 sticky right-0 bg-bg-1 shadow-[-6px_0_12px_rgba(0,0,0,0.35)]">
                    预览 / 细调
                  </TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {table.rows.map((row, idx) => {
                  const rowData = (row.data || {}) as Record<string, unknown>;
                  const bq = String(rowData.broll_query || "");
                  const mediaSrcStr = String(rowData.media_src || "");
                  const hasStock = Boolean(mediaSrcStr);
                  const isUserMedia = Boolean(mediaSrcStr && userAssetPathSet.has(mediaSrcStr));
                  const isExpanded = expandedRowId === row.row_id;
                  const isChanged = changedRowIds.includes(row.row_id);
                  const isPortraitTable = table.height > table.width;
                  return (
                    <React.Fragment key={row.row_id}>
                      <TableRow
                        className={`border-border hover:bg-bg-2/60 ${
                          isChanged ? "bg-emerald-500/8 border-l-2 border-l-emerald-400" : ""
                        }`}
                      >
                        <TableCell className="font-mono text-xs text-fg-3">
                          <div className="flex flex-col items-start gap-0.5">
                            <span>{String(row.row_id).padStart(2, "0")}</span>
                            {isChanged && (
                              <span className="rounded bg-emerald-500/20 px-1 text-[9px] text-emerald-300">
                                已改
                              </span>
                            )}
                          </div>
                        </TableCell>
                        <TableCell className="font-mono text-[11px] text-fg whitespace-nowrap">
                          {row.start.toFixed(2)}s–{row.end.toFixed(2)}s
                        </TableCell>
                        <TableCell>
                          <div className="flex items-center gap-1">
                            <Input
                              value={row.trigger_word}
                              onChange={(e) => updateRow(idx, { trigger_word: e.target.value })}
                              className="h-7 w-14 bg-bg-2 border-border text-xs px-1"
                            />
                            <span className="font-mono text-[10px] text-amber-400 whitespace-nowrap">
                              @{row.trigger_time.toFixed(2)}s
                            </span>
                          </div>
                        </TableCell>
                        <TableCell>
                          <select
                            value={row.roll_type}
                            onChange={(e) => {
                              const nextRoll = e.target.value as "A-roll" | "B-roll" | "Split";
                              if (nextRoll === "A-roll") {
                                updateRow(idx, {
                                  roll_type: nextRoll,
                                  speaker_layout: "fullscreen",
                                  speaker_x: 50,
                                  speaker_y: 50,
                                  speaker_scale: 1.04,
                                  speaker_shape: speakerHasAlpha ? "cutout" : "full",
                                });
                              } else if (nextRoll === "B-roll") {
                                updateRow(idx, {
                                  roll_type: nextRoll,
                                  speaker_layout: "custom",
                                  speaker_x: isPortraitTable ? 77 : 18,
                                  speaker_y: isPortraitTable ? 75 : 68,
                                  speaker_scale: speakerHasAlpha ? 0.72 : 0.38,
                                  speaker_shape: speakerHasAlpha ? "cutout" : "circle",
                                });
                              } else {
                                updateRow(idx, {
                                  roll_type: nextRoll,
                                  speaker_layout: "custom",
                                  speaker_x: isPortraitTable ? 24 : 18,
                                  speaker_y: isPortraitTable ? 75 : 68,
                                  speaker_scale: speakerHasAlpha ? 0.75 : 0.42,
                                  speaker_shape: speakerHasAlpha ? "cutout" : "rounded",
                                });
                              }
                            }}
                            className="h-7 w-full rounded border border-border bg-bg-2 px-1 text-xs text-fg"
                          >
                            <option value="A-roll">全屏口播</option>
                            <option value="B-roll">动效+浮窗</option>
                            <option value="Split">画中画/抠像</option>
                          </select>
                        </TableCell>
                        <TableCell>
                          <select
                            value={row.component_type}
                            onChange={(e) => updateRow(idx, { component_type: e.target.value })}
                            className="h-7 w-full rounded border border-border bg-bg-2 px-1 text-xs text-fg"
                          >
                            {COMPONENT_TYPES.map((c) => (
                              <option key={c} value={c}>
                                {COMPONENT_LABELS[c] || c}
                              </option>
                            ))}
                          </select>
                        </TableCell>
                        <TableCell>
                          <select
                            value={row.texture}
                            onChange={(e) => updateRow(idx, { texture: e.target.value as MotionTexture })}
                            className="h-7 w-full rounded border border-border bg-bg-2 px-1 text-[11px] text-fg"
                          >
                            {TEXTURES.map((t) => (
                              <option key={t} value={t}>
                                {t}
                              </option>
                            ))}
                          </select>
                        </TableCell>
                        <TableCell>
                          <select
                            value={row.sfx}
                            onChange={(e) => updateRow(idx, { sfx: e.target.value })}
                            className="h-7 w-full rounded border border-border bg-bg-2 px-1 text-[11px] text-fg"
                          >
                            {SFX_LIST.map((s) => (
                              <option key={s} value={s}>
                                {s}
                              </option>
                            ))}
                          </select>
                        </TableCell>
                        <TableCell>
                          <select
                            value={row.transition_in || "zoom_punch"}
                            onChange={(e) => updateRow(idx, { transition_in: e.target.value })}
                            className="h-7 w-full rounded border border-border bg-bg-2 px-1 text-[11px] text-fg"
                          >
                            {TRANSITIONS.map((tr) => (
                              <option key={tr} value={tr}>
                                {tr}
                              </option>
                            ))}
                          </select>
                        </TableCell>
                        <TableCell>
                          <div className="space-y-1">
                            <Input
                              value={row.title}
                              onChange={(e) => updateRow(idx, { title: e.target.value })}
                              className="h-7 bg-bg-2 border-border text-xs font-medium"
                              title="卡片/分镜主标题"
                            />
                            <Input
                              value={row.subtitle || ""}
                              onChange={(e) => updateRow(idx, { subtitle: e.target.value })}
                              placeholder="口播字幕（可直接改错别字）"
                              className="h-6 bg-bg-1/80 border-border/60 text-[11px] text-fg-2"
                              title="该镜头实际渲染的口播字幕文案（点 AI 精校后也会同步到这里）"
                            />
                            {row.director_note && (
                              <div className="text-[10px] text-fg-3 truncate max-w-[280px]" title={row.director_note}>
                                🎬 {row.director_note}
                              </div>
                            )}
                            {(bq || hasStock || Boolean(rowData.alpha_overlay_src)) && (
                              <div className="flex flex-wrap items-center gap-1">
                                {Boolean(rowData.alpha_overlay_src) && (
                                  <Badge variant="secondary" className="text-[10px] font-mono text-cyan-300 px-1.5 py-0">
                                    ✨ 分段透明抠像
                                  </Badge>
                                )}
                                {isUserMedia && (
                                  <Badge variant="secondary" className="text-[10px] font-mono text-amber-300 px-1.5 py-0">
                                    ★ 专属素材 · {String(rowData.display_style || "tech_window")}
                                  </Badge>
                                )}
                                {bq && !isUserMedia && (
                                  <Badge variant="outline" className="text-[10px] font-mono text-sky-300 border-sky-400/40 px-1.5 py-0">
                                    B-roll: {bq}
                                  </Badge>
                                )}
                                {hasStock && !isUserMedia && (
                                  <Badge variant="secondary" className="text-[10px] font-mono text-emerald-300 px-1.5 py-0">
                                    ✓ 实拍已就绪{rowData.broll_source ? ` (${String(rowData.broll_source)})` : ""}
                                  </Badge>
                                )}
                              </div>
                            )}
                          </div>
                        </TableCell>
                        <TableCell className="text-right sticky right-0 bg-bg-1 shadow-[-6px_0_12px_rgba(0,0,0,0.35)]">
                          <div className="flex items-center justify-end gap-1">
                            <Button
                              size="sm"
                              variant="outline"
                              className="h-7 px-2 text-[11px] shrink-0"
                              disabled={!!busy}
                              onClick={() => void handlePreviewRow(row.row_id)}
                              title="3 秒秒级渲染该镜头真实 Remotion 单帧 PNG"
                            >
                              <Eye className="h-3 w-3 text-cyan-300" />
                              {busy === `still_${row.row_id}` ? "..." : "预览"}
                            </Button>
                            <Button
                              size="sm"
                              variant={isExpanded ? "secondary" : "outline"}
                              className="h-7 px-2 text-[11px] shrink-0"
                              onClick={() => setExpandedRowId(isExpanded ? null : row.row_id)}
                              title="展开编辑该卡片内部文案、构图、展示动效与推镜开关"
                            >
                              <Pencil className="h-3 w-3 text-accent" />
                            </Button>
                          </div>
                        </TableCell>
                      </TableRow>
                      {isExpanded && (
                        <TableRow className="border-border bg-bg-2/90">
                          <TableCell colSpan={10} className="p-3 whitespace-normal space-y-3">
                            <SpeakerStageMini
                              row={row}
                              isPortrait={isPortraitTable}
                              hasAlpha={speakerHasAlpha}
                              onChange={(patch) => updateRow(idx, patch)}
                            />
                            <div className="grid grid-cols-1 md:grid-cols-3 gap-3 text-xs">
                              <div className="flex flex-col gap-1 min-w-0">
                                <span className="block text-[10px] text-fg-3">口播字幕文案</span>
                                <Input
                                  value={row.subtitle}
                                  onChange={(e) => updateRow(idx, { subtitle: e.target.value })}
                                  className="h-7 w-full min-w-0 bg-bg-1 border-border text-xs"
                                />
                              </div>
                              <div className="flex flex-col gap-1 min-w-0">
                                <span className="block text-[10px] text-fg-3">实拍/录屏/截图路径 (media_src)</span>
                                <div className="flex items-center gap-1.5 min-w-0">
                                  <Input
                                    value={mediaSrcStr}
                                    onChange={(e) => updateRowData(idx, { media_src: e.target.value })}
                                    onBlur={(e) => updateRowData(idx, { media_src: cleanFilePath(e.target.value) })}
                                    placeholder="可选 MP4 / PNG / JPG 路径"
                                    className="h-7 flex-1 min-w-0 bg-bg-1 border-border font-mono text-[11px]"
                                  />
                                  <Button
                                    size="sm"
                                    variant="outline"
                                    className="h-7 px-2 text-[11px] shrink-0"
                                    onClick={async () => {
                                      const dApi = (
                                        window as unknown as {
                                          videolabDesktop?: {
                                            selectMediaFile?: () => Promise<string>;
                                            selectVideoFile?: () => Promise<string>;
                                          };
                                        }
                                      ).videolabDesktop;
                                      const fn = dApi?.selectMediaFile || dApi?.selectVideoFile;
                                      if (fn) {
                                        const p = cleanFilePath((await fn()) || "");
                                        if (p) updateRowData(idx, { media_src: p });
                                      } else {
                                        await pickVideoFile((p) => updateRowData(idx, { media_src: p }), false);
                                      }
                                    }}
                                  >
                                    选文件
                                  </Button>
                                </div>
                              </div>
                              <div className="flex items-end pb-1 min-w-0">
                                <label className="flex items-center gap-1.5 text-[11px] text-amber-300 cursor-pointer">
                                  <input
                                    type="checkbox"
                                    checked={Boolean(rowData.punch_in)}
                                    onChange={(e) => updateRowData(idx, { punch_in: e.target.checked })}
                                    className="accent-amber-400"
                                  />
                                  <span>重点词 110% Punch-in 推镜</span>
                                </label>
                              </div>

                              {(row.component_type === "broll_stage" || hasStock) && (
                                <>
                                  <div className="flex flex-col gap-1 min-w-0">
                                    <span className="block text-[10px] text-fg-3">录屏/截图展示动效 (display_style)</span>
                                    <select
                                      value={String(rowData.display_style || "tech_window")}
                                      onChange={(e) => updateRowData(idx, { display_style: e.target.value })}
                                      className="h-7 rounded border border-border bg-bg-1 px-2 text-xs text-fg"
                                    >
                                      {DISPLAY_STYLE_OPTIONS.map((opt) => (
                                        <option key={opt.value} value={opt.value}>
                                          {opt.label}
                                        </option>
                                      ))}
                                    </select>
                                  </div>
                                  <div className="flex flex-col gap-1 min-w-0">
                                    <span className="block text-[10px] text-fg-3">悬浮窗角标文案 (badge_text)</span>
                                    <Input
                                      value={String(rowData.badge_text || "")}
                                      onChange={(e) => updateRowData(idx, { badge_text: e.target.value })}
                                      placeholder="如：工作台实录 / AI 编排界面"
                                      className="h-7 w-full min-w-0 bg-bg-1 border-border text-xs"
                                    />
                                  </div>
                                  {userAssets.length > 0 && (
                                    <div className="flex flex-col gap-1 min-w-0">
                                      <span className="block text-[10px] text-fg-3">快速套用专属素材池文件</span>
                                      <select
                                        value={userAssetPathSet.has(mediaSrcStr) ? mediaSrcStr : ""}
                                        onChange={(e) => {
                                          const picked = userAssets.find((a) => a.file_path === e.target.value);
                                          if (picked) {
                                            updateRow(idx, {
                                              component_type: "broll_stage",
                                              data: {
                                                ...rowData,
                                                media_src: picked.file_path,
                                                display_style: picked.recommended_style || "tech_window",
                                                badge_text: picked.badge_text || picked.filename.slice(0, 12),
                                              },
                                            });
                                          }
                                        }}
                                        className="h-7 rounded border border-border bg-bg-1 px-2 text-xs text-fg"
                                      >
                                        <option value="">-- 选择已上传专属素材 --</option>
                                        {userAssets.map((a) => (
                                          <option key={a.asset_id} value={a.file_path}>
                                            ★ {a.filename} ({a.summary.slice(0, 18)})
                                          </option>
                                        ))}
                                      </select>
                                    </div>
                                  )}
                                </>
                              )}

                              {row.component_type === "vs_split" && (
                                <>
                                  <div className="flex flex-col gap-1 min-w-0">
                                    <span className="block text-[10px] text-fg-3">VS 左侧痛点标题</span>
                                    <Input value={String(rowData.left_title || "")} onChange={(e) => updateRowData(idx, { left_title: e.target.value })} className="h-7 w-full min-w-0 bg-bg-1 border-border text-xs" />
                                  </div>
                                  <div className="flex flex-col gap-1 min-w-0">
                                    <span className="block text-[10px] text-fg-3">VS 左侧说明</span>
                                    <Input value={String(rowData.left_desc || "")} onChange={(e) => updateRowData(idx, { left_desc: e.target.value })} className="h-7 w-full min-w-0 bg-bg-1 border-border text-xs" />
                                  </div>
                                  <div className="flex flex-col gap-1 min-w-0">
                                    <span className="block text-[10px] text-fg-3">VS 右侧解法标题</span>
                                    <Input value={String(rowData.right_title || "")} onChange={(e) => updateRowData(idx, { right_title: e.target.value })} className="h-7 w-full min-w-0 bg-bg-1 border-border text-xs" />
                                  </div>
                                  <div className="flex flex-col gap-1 min-w-0">
                                    <span className="block text-[10px] text-fg-3">VS 右侧说明</span>
                                    <Input value={String(rowData.right_desc || "")} onChange={(e) => updateRowData(idx, { right_desc: e.target.value })} className="h-7 w-full min-w-0 bg-bg-1 border-border text-xs" />
                                  </div>
                                </>
                              )}
                              {row.component_type === "magazine_collage" && (
                                <>
                                  <div className="flex flex-col gap-1 min-w-0">
                                    <span className="block text-[10px] text-fg-3">杂志大标题 (headline)</span>
                                    <Input value={String(rowData.headline || row.title)} onChange={(e) => updateRowData(idx, { headline: e.target.value })} className="h-7 w-full min-w-0 bg-bg-1 border-border text-xs" />
                                  </div>
                                  <div className="flex flex-col gap-1 min-w-0">
                                    <span className="block text-[10px] text-fg-3">砸屏红章字 (stamp)</span>
                                    <Input value={String(rowData.stamp || row.trigger_word)} onChange={(e) => updateRowData(idx, { stamp: e.target.value })} className="h-7 w-full min-w-0 bg-bg-1 border-border text-xs" />
                                  </div>
                                  <div className="md:col-span-2 flex flex-col gap-1 min-w-0">
                                    <span className="block text-[10px] text-fg-3">卡片正文 (body)</span>
                                    <Input value={String(rowData.body || row.subtitle)} onChange={(e) => updateRowData(idx, { body: e.target.value })} className="h-7 w-full min-w-0 bg-bg-1 border-border text-xs" />
                                  </div>
                                </>
                              )}
                              {row.component_type === "outro_cta" && (
                                <>
                                  <div className="flex flex-col gap-1 min-w-0">
                                    <span className="block text-[10px] text-fg-3">博主账号 (handle)</span>
                                    <Input value={String(rowData.handle || "")} onChange={(e) => updateRowData(idx, { handle: e.target.value })} className="h-7 w-full min-w-0 bg-bg-1 border-border text-xs" />
                                  </div>
                                  <div className="flex flex-col gap-1 min-w-0">
                                    <span className="block text-[10px] text-fg-3">主按钮文案 (cta_main)</span>
                                    <Input value={String(rowData.cta_main || "")} onChange={(e) => updateRowData(idx, { cta_main: e.target.value })} className="h-7 w-full min-w-0 bg-bg-1 border-border text-xs" />
                                  </div>
                                  <div className="md:col-span-2 flex flex-col gap-1 min-w-0">
                                    <span className="block text-[10px] text-fg-3">话题标签（逗号分隔）</span>
                                    <Input
                                      value={Array.isArray(rowData.tags) ? (rowData.tags as string[]).join(",") : ""}
                                      onChange={(e) => updateRowData(idx, { tags: e.target.value.split(/[，,]+/).map((s) => s.trim()).filter(Boolean) })}
                                      className="h-7 w-full min-w-0 bg-bg-1 border-border text-xs"
                                    />
                                  </div>
                                </>
                              )}
                              {row.component_type === "behind_head" && (
                                <div className="flex flex-col gap-1 min-w-0">
                                  <span className="block text-[10px] text-fg-3">背后超大字 (2-5字最佳)</span>
                                  <Input value={String(rowData.big_text || row.trigger_word)} onChange={(e) => updateRowData(idx, { big_text: e.target.value })} className="h-7 w-full min-w-0 bg-bg-1 border-border text-xs" />
                                </div>
                              )}
                            </div>
                          </TableCell>
                        </TableRow>
                      )}
                    </React.Fragment>
                  );
                })}
              </TableBody>
            </Table>
          </div>
        </CardContent>
      </Card>

      {/* Instant Single-Frame Remotion Still Preview Lightbox */}
      {stillPreview && (() => {
        const curIdx = table.rows.findIndex((r) => r.row_id === stillPreview.rowId);
        const prevRow = curIdx > 0 ? table.rows[curIdx - 1] : null;
        const nextRow = curIdx >= 0 && curIdx < table.rows.length - 1 ? table.rows[curIdx + 1] : null;
        return (
          <div className="fixed inset-0 z-50 bg-black/80 flex items-center justify-center p-6" onClick={() => setStillPreview(null)}>
            <div className="bg-bg-1 border border-border rounded-xl max-w-4xl max-h-[90vh] p-4 space-y-3 shadow-2xl" onClick={(e) => e.stopPropagation()}>
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="text-sm font-semibold text-fg flex items-center gap-2">
                  <Eye className="h-4 w-4 text-cyan-300" />
                  <span>第 #{stillPreview.rowId} 镜头 · Remotion 真帧预览 ({stillPreview.comp} @{stillPreview.timestamp}s)</span>
                </div>
                <div className="flex items-center gap-1.5">
                  <Button
                    size="sm"
                    variant="outline"
                    className="h-7 px-2 text-xs"
                    disabled={!prevRow || !!busy}
                    onClick={() => prevRow && void handlePreviewRow(prevRow.row_id)}
                  >
                    ← 上一镜
                  </Button>
                  <Button
                    size="sm"
                    variant="outline"
                    className="h-7 px-2 text-xs"
                    disabled={!nextRow || !!busy}
                    onClick={() => nextRow && void handlePreviewRow(nextRow.row_id)}
                  >
                    下一镜 →
                  </Button>
                  <Button size="sm" variant="ghost" onClick={() => setStillPreview(null)}>
                    <X className="h-4 w-4" />
                  </Button>
                </div>
              </div>
              <img src={stillPreview.url} alt="Single frame preview" className="max-h-[75vh] w-auto mx-auto rounded-lg border border-border object-contain" />
            </div>
          </div>
        );
      })()}
    </div>
  );
};
