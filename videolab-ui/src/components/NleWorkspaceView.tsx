import React, { useEffect, useMemo, useRef, useState } from "react";
import {
  Columns2,
  Download,
  Film,
  FolderPlus,
  KeyRound,
  Layers,
  Magnet,
  Music,
  Palette,
  Pause,
  Play,
  Plus,
  Redo2,
  Save,
  Scissors,
  Search,
  ShieldCheck,
  Sparkles,
  Sticker,
  Trash2,
  Undo2,
  Upload,
  Volume2,
  ZoomIn,
  ZoomOut,
} from "lucide-react";
import { Badge } from "./ui/badge";
import { Button } from "./ui/button";
import { Input } from "./ui/input";
import { Label } from "./ui/label";
import { Slider } from "./ui/slider";
import { Switch } from "./ui/switch";
import type {
  AssetAmmunition,
  BridgedMedia,
  MotionTexture,
  PreflightReport,
  ShotcraftRecipe,
  StylePreset,
  StylePresetId,
  StyleRulePack,
  TimelineClip,
  TimelineProject,
  VisualPlanningTable,
} from "../types";
import { videolabApi } from "../api";
import { playSynthSfx, stopSynthBgm, toggleSynthBgm } from "../audioSynth";
import { computeMagneticSnap } from "../lib/timelineSnap";
import { RemotionMonitor } from "./RemotionMonitor";
import type { VideoLabStoryboardProps } from "@studio/videolab/types";

interface Props {
  isActive?: boolean;
  project: TimelineProject | null;
  onProjectChange: (p: TimelineProject) => void;
  onCanvasSizeChange?: (width: number, height: number) => void;
  recipes: ShotcraftRecipe[];
  presets: StylePreset[];
  assets: AssetAmmunition | null;
  stylePreset: StylePresetId;
  onPresetChange: (id: StylePresetId) => void;
  styleRules: StyleRulePack | null;
  table: VisualPlanningTable;
  preflight: PreflightReport | null;
  onPreflightChange: (r: PreflightReport) => void;
  demoMedia: { before_video: string; after_video: string; before_url: string; after_url: string } | null;
  bridgedMedia?: BridgedMedia | null;
  onSeedDemo: () => Promise<{ before_video: string; after_video: string; before_url: string; after_url: string } | null>;
  onRenderedOutput: (url: string, path: string) => void;
  onSyncedToPlanning?: (
    table: VisualPlanningTable,
    preflight: PreflightReport,
    mediaPatch?: { speaker_src: string; audio_src: string; speaker_has_alpha: boolean }
  ) => void;
  onJumpMode: (mode: "motion" | "planning" | "qa") => void;
  onOpenSettings?: () => void;
  onToast: (msg: string) => void;
}

type RailTab = "recipes" | "stickers" | "audio" | "broll" | "media" | "compare" | "style";

const TRACK_COLORS: Record<string, string> = {
  V1: "bg-sky-500/80 border-sky-300/60",
  V2: "bg-amber-500/80 border-amber-300/60",
  V3: "bg-rose-500/80 border-rose-300/60",
  V4: "bg-violet-500/80 border-violet-300/60",
  A1: "bg-emerald-500/75 border-emerald-300/60",
  A2: "bg-cyan-500/75 border-cyan-300/60",
  A3: "bg-teal-500/75 border-teal-300/60",
};

export const NleWorkspaceView: React.FC<Props> = ({
  isActive = true,
  project,
  onProjectChange,
  onCanvasSizeChange,
  recipes,
  presets,
  assets,
  stylePreset,
  onPresetChange,
  styleRules,
  table,
  preflight,
  onPreflightChange,
  demoMedia,
  bridgedMedia,
  onSeedDemo,
  onRenderedOutput,
  onSyncedToPlanning,
  onJumpMode,
  onOpenSettings,
  onToast,
}) => {
  const [railTab, setRailTab] = useState<RailTab>("stickers");
  const [stickerCat, setStickerCat] = useState<string>("全部");
  const [stickerQuery, setStickerQuery] = useState<string>("");
  const [playingBgmId, setPlayingBgmId] = useState<string | null>(null);
  const [selectedClipId, setSelectedClipId] = useState<string>("");
  const [playheadSec, setPlayheadSec] = useState(1.42);
  const [showSafeZone, setShowSafeZone] = useState(true);
  const [separateAudio, setSeparateAudio] = useState(true);
  const [inspectorTex, setInspectorTex] = useState<MotionTexture>("2d_canvas");
  const [activeTextureCss, setActiveTextureCss] = useState<{ bg: string; size: string } | null>(null);
  const [compareUrl, setCompareUrl] = useState("");
  const [brollQuery, setBrollQuery] = useState("cyberpunk neon");
  const [brollResults, setBrollResults] = useState<Array<Record<string, unknown>>>([]);
  const [auditionUrl, setAuditionUrl] = useState("");
  const [busy, setBusy] = useState("");

  const [clipTextDraft, setClipTextDraft] = useState("");
  const [clipStartDraft, setClipStartDraft] = useState("0.00");
  const [clipDurDraft, setClipDurDraft] = useState("3.00");
  const [clipVolumeDraft, setClipVolumeDraft] = useState(1.0);
  const [videoNaturalAspect, setVideoNaturalAspect] = useState<number | null>(null);
  const [coordX, setCoordX] = useState(-0.25);
  const [coordY, setCoordY] = useState(0.0);
  const [coordW, setCoordW] = useState(0.5);
  const [coordH, setCoordH] = useState(1.0);
  const [localVideoUrl, setLocalVideoUrl] = useState("");
  const [localVideoName, setLocalVideoName] = useState("");
  const [dragPreview, setDragPreview] = useState<{
    clipId: string;
    trackId: string;
    startSec: number;
    endSec: number;
  } | null>(null);
  const [magnetSnap, setMagnetSnap] = useState(true);
  const [snapGuide, setSnapGuide] = useState<{
    sec: number;
    reason: string;
    isDock: boolean;
  } | null>(null);
  const [isPlaying, setIsPlaying] = useState(false);
  const [timelineZoom, setTimelineZoom] = useState(1.0);
  const [waveformPeaks, setWaveformPeaks] = useState<number[]>(() =>
    Array.from({ length: 96 }, (_, i) =>
      Number((0.2 + 0.72 * Math.abs(Math.sin(i * 0.43) * Math.cos(i * 0.19))).toFixed(3))
    )
  );
  const [filmstripFrames, setFilmstripFrames] = useState<string[]>([]);
  const [liveStoryboard, setLiveStoryboard] = useState<VideoLabStoryboardProps | null>(null);
  const [liveStoryboardBusy, setLiveStoryboardBusy] = useState(false);

  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const localPreviewInputRef = useRef<HTMLInputElement | null>(null);
  const localVideoRef = useRef<HTMLVideoElement | null>(null);
  const monitorBoxRef = useRef<HTMLDivElement | null>(null);
  const timelineTracksRef = useRef<HTMLDivElement | null>(null);
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const lastPlayedA2Ref = useRef<string>("");

  const allClips = useMemo(
    () => (project ? project.tracks.flatMap((t) => t.clips) : []),
    [project]
  );
  const selectedClip: TimelineClip | undefined = useMemo(
    () => allClips.find((c) => c.id === selectedClipId) || allClips[0],
    [allClips, selectedClipId]
  );

  const selectClipAndReveal = (clip: TimelineClip) => {
    setSelectedClipId(clip.id);
    setCoordX(clip.rect.x);
    setCoordY(clip.rect.y);
    setCoordW(clip.rect.width);
    setCoordH(clip.rect.height);
    window.requestAnimationFrame(() => {
      const el = timelineTracksRef.current?.querySelector(`[data-clip-id="${clip.id}"]`) as HTMLElement | null;
      el?.scrollIntoView({ behavior: "smooth", block: "nearest", inline: "center" });
    });
  };

  const activePreset = presets.find((p) => p.id === stylePreset);
  const palette = styleRules?.palette || activePreset?.palette;
  const totalSec = Math.max(project?.duration_sec || 0, table.duration_sec || 12, 6);

  // Active multi-track clips at current playhead for real-time synchronized V1+V2+V3+V4+A1+A2+A3 playback
  const v1Track = useMemo(() => project?.tracks.find((t) => t.id === "V1"), [project]);
  const v2Track = useMemo(() => project?.tracks.find((t) => t.id === "V2"), [project]);
  const v3Track = useMemo(() => project?.tracks.find((t) => t.id === "V3"), [project]);
  const v4Track = useMemo(() => project?.tracks.find((t) => t.id === "V4"), [project]);
  const a1Track = useMemo(() => project?.tracks.find((t) => t.id === "A1"), [project]);
  const a2Track = useMemo(() => project?.tracks.find((t) => t.id === "A2"), [project]);
  const a3Track = useMemo(() => project?.tracks.find((t) => t.id === "A3"), [project]);

  const activeV1Clip = useMemo(() => {
    if (!v1Track || v1Track.muted) return null;
    return v1Track.clips.find((c) => playheadSec >= c.start_sec && playheadSec <= c.end_sec) || null;
  }, [v1Track, playheadSec]);

  const activeV2Clip = useMemo(() => {
    if (!v2Track || v2Track.muted) return null;
    return v2Track.clips.find((c) => playheadSec >= c.start_sec && playheadSec <= c.end_sec) || null;
  }, [v2Track, playheadSec]);

  const activeV3Clip = useMemo(() => {
    if (!v3Track || v3Track.muted) return null;
    return v3Track.clips.find((c) => playheadSec >= c.start_sec && playheadSec <= c.end_sec) || null;
  }, [v3Track, playheadSec]);

  const activeV4Clip = useMemo(() => {
    if (!v4Track || v4Track.muted) return null;
    return v4Track.clips.find((c) => playheadSec >= c.start_sec && playheadSec <= c.end_sec) || null;
  }, [v4Track, playheadSec]);

  const activeA1Clip = useMemo(() => {
    if (!a1Track || a1Track.muted) return null;
    return a1Track.clips.find((c) => playheadSec >= c.start_sec && playheadSec <= c.end_sec) || null;
  }, [a1Track, playheadSec]);

  const activeRow = useMemo(
    () => table.rows.find((r) => playheadSec >= r.start && playheadSec <= r.end) || table.rows[0],
    [table.rows, playheadSec]
  );

  const activeV1SourceTime = useMemo(() => {
    if (!activeV1Clip) return 0;
    return Number(((activeV1Clip.trim_in_sec || 0) + Math.max(0, playheadSec - activeV1Clip.start_sec)).toFixed(2));
  }, [activeV1Clip, playheadSec]);

  const activeA1SourceTime = useMemo(() => {
    if (!activeA1Clip) return playheadSec;
    return Number(((activeA1Clip.trim_in_sec || 0) + Math.max(0, playheadSec - activeA1Clip.start_sec)).toFixed(2));
  }, [activeA1Clip, playheadSec]);

  // Resolve playable stream URLs automatically from bridgedMedia OR track source_path OR planning table
  const effectiveVideoUrl = useMemo(() => {
    if (localVideoUrl) return localVideoUrl;
    if (bridgedMedia?.avatar_url) return bridgedMedia.avatar_url;
    const rawSpk = activeV1Clip?.source_path || v1Track?.clips[0]?.source_path || table.speaker_src || "";
    return videolabApi.mediaStreamUrl(rawSpk);
  }, [localVideoUrl, bridgedMedia?.avatar_url, activeV1Clip?.source_path, v1Track, table.speaker_src]);

  const effectiveAudioUrl = useMemo(() => {
    if (bridgedMedia?.audio_url) return bridgedMedia.audio_url;
    const rawAud = activeA1Clip?.source_path || a1Track?.clips[0]?.source_path || table.audio_src || "";
    return videolabApi.mediaStreamUrl(rawAud);
  }, [bridgedMedia?.audio_url, activeA1Clip?.source_path, a1Track, table.audio_src]);

  const effectiveBgmUrl = useMemo(() => {
    if (bridgedMedia?.bgm_url) return bridgedMedia.bgm_url;
    const rawBgm = a3Track?.clips[0]?.source_path || table.bgm_path || "";
    return videolabApi.mediaStreamUrl(rawBgm);
  }, [bridgedMedia?.bgm_url, a3Track, table.bgm_path]);

  const activeV2MediaUrl = useMemo(() => {
    const raw = activeV2Clip?.source_path || String((activeV2Clip?.metadata as Record<string, unknown> | undefined)?.row_data && ((activeV2Clip?.metadata as Record<string, Record<string, unknown>>).row_data?.media_src || "")) || "";
    return videolabApi.mediaStreamUrl(raw);
  }, [activeV2Clip]);

  const activeV3StickerUrl = useMemo(() => {
    const raw = activeV3Clip?.source_path || "";
    if (!raw || !/\.(svg|png|jpe?g|webp|gif)$/i.test(raw)) return "";
    return videolabApi.mediaStreamUrl(raw);
  }, [activeV3Clip]);

  const isPortraitCanvas = (project?.height || table.height || 1080) > (project?.width || table.width || 1920);
  const videoAspectMismatch = Boolean(
    videoNaturalAspect !== null &&
      ((isPortraitCanvas && videoNaturalAspect > 1.15) || (!isPortraitCanvas && videoNaturalAspect < 0.85))
  );

  // Extract real audio waveform peaks & filmstrip frames directly in browser from local MP4
  const extractLocalMediaVisuals = (file: File, objectUrl: string) => {
    void (async () => {
      try {
        const buf = await file.arrayBuffer();
        const Ctx = window.AudioContext || (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
        if (Ctx) {
          const ctx = new Ctx();
          const audioBuf = await ctx.decodeAudioData(buf.slice(0));
          const ch = audioBuf.getChannelData(0);
          const bars = 120;
          const step = Math.max(1, Math.floor(ch.length / bars));
          const rawPeaks: number[] = [];
          for (let i = 0; i < bars; i++) {
            let sum = 0;
            const start = i * step;
            const end = Math.min(ch.length, start + step);
            for (let j = start; j < end; j++) sum += ch[j] * ch[j];
            rawPeaks.push(Math.sqrt(sum / Math.max(1, end - start)));
          }
          const mx = Math.max(...rawPeaks, 1e-4);
          setWaveformPeaks(rawPeaks.map((p) => Number(Math.max(0.08, Math.min(1, p / mx)).toFixed(3))));
          await ctx.close();
        }
      } catch {
        // Keep synthetic waveform if browser cannot decode codec audio
      }
    })();

    void (async () => {
      try {
        const v = document.createElement("video");
        v.muted = true;
        v.preload = "auto";
        v.src = objectUrl;
        await new Promise<void>((resolve, reject) => {
          v.onloadedmetadata = () => resolve();
          v.onerror = () => reject(new Error("video load failed"));
        });
        const dur = Math.max(0.5, v.duration || 4);
        const canvas = document.createElement("canvas");
        canvas.width = 96;
        canvas.height = 54;
        const c2d = canvas.getContext("2d");
        if (!c2d) return;
        const thumbs: string[] = [];
        const count = 8;
        for (let i = 0; i < count; i++) {
          const ts = Math.min(dur - 0.05, (dur * (i + 0.5)) / count);
          v.currentTime = Math.max(0, ts);
          await new Promise<void>((res) => {
            v.onseeked = () => res();
            setTimeout(res, 220);
          });
          c2d.drawImage(v, 0, 0, canvas.width, canvas.height);
          thumbs.push(canvas.toDataURL("image/jpeg", 0.55));
        }
        setFilmstripFrames(thumbs);
      } catch {
        // ignore thumbnail errors
      }
    })();
  };

  const playheadFloatRef = useRef<number>(playheadSec);
  const compareVideoRef = useRef<HTMLVideoElement | null>(null);

  useEffect(() => {
    playheadFloatRef.current = playheadSec;
  }, [playheadSec]);

  useEffect(() => {
    return () => {
      if (localVideoUrl && localVideoUrl.startsWith("blob:")) {
        URL.revokeObjectURL(localVideoUrl);
      }
    };
  }, [localVideoUrl]);

  // Pause compare video & stop audition audio immediately when leaving NLE tab
  useEffect(() => {
    if (!isActive) {
      setIsPlaying(false);
      stopSynthBgm();
      setPlayingBgmId(null);
      try {
        compareVideoRef.current?.pause();
        audioRef.current?.pause();
      } catch {
        // ignore
      }
    }
  }, [isActive]);

  // Auto-compile live Remotion VideoLabStoryboard (~3ms backend) whenever NLE project tracks/clips/style change
  useEffect(() => {
    if (!project?.project_id) {
      setLiveStoryboard(null);
      return;
    }
    let canceled = false;
    const timer = window.setTimeout(() => {
      setLiveStoryboardBusy(true);
      void videolabApi
        .getLiveStoryboard(project.project_id, table)
        .then((res) => {
          if (canceled) return;
          if (res?.storyboard) {
            setLiveStoryboard(res.storyboard as unknown as VideoLabStoryboardProps);
          }
        })
        .catch(() => {})
        .finally(() => {
          if (!canceled) setLiveStoryboardBusy(false);
        });
    }, 50);
    return () => {
      canceled = true;
      window.clearTimeout(timer);
    };
  }, [project, stylePreset, table]);

  const effectiveLiveStoryboard: VideoLabStoryboardProps | null = useMemo(() => {
    if (!liveStoryboard) return null;
    if (!liveStoryboard.speaker_src && localVideoUrl) {
      return { ...liveStoryboard, speaker_src: localVideoUrl };
    }
    return liveStoryboard;
  }, [liveStoryboard, localVideoUrl]);

  const useRemotionMonitor = Boolean(effectiveLiveStoryboard);

  // Transport playback clock (only when RemotionMonitor is NOT driving native Player playback)
  useEffect(() => {
    if (!isPlaying || !isActive || useRemotionMonitor) return;
    let rafId = 0;
    let lastTs = performance.now();
    playheadFloatRef.current = playheadSec;
    const tick = (now: number) => {
      const dt = Math.min(0.1, Math.max(0, (now - lastTs) / 1000));
      lastTs = now;
      let nxt = playheadFloatRef.current + dt;
      if (nxt >= totalSec) nxt = 0;
      playheadFloatRef.current = nxt;
      setPlayheadSec(nxt);
      rafId = requestAnimationFrame(tick);
    };
    rafId = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(rafId);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isPlaying, isActive, totalSec, useRemotionMonitor]);

  const bridgedAudioRef = useRef<HTMLAudioElement | null>(null);
  const bgmAudioRef = useRef<HTMLAudioElement | null>(null);
  const v2VideoRef = useRef<HTMLVideoElement | null>(null);

  // Sync Inspector text, time, volume, texture, AND canvas coordinates whenever selected clip changes
  useEffect(() => {
    if (!selectedClip) {
      setClipTextDraft("");
      return;
    }
    setCoordX(selectedClip.rect.x);
    setCoordY(selectedClip.rect.y);
    setCoordW(selectedClip.rect.width);
    setCoordH(selectedClip.rect.height);
    setClipStartDraft(selectedClip.start_sec.toFixed(2));
    setClipDurDraft(Math.max(0.1, selectedClip.end_sec - selectedClip.start_sec).toFixed(2));
    setClipVolumeDraft(typeof selectedClip.volume === "number" ? selectedClip.volume : 1.0);
    const meta = (selectedClip.metadata || {}) as Record<string, unknown>;
    if (typeof meta.texture === "string" && ["2d_canvas", "spring_ui", "camera_3d", "shader_fx"].includes(meta.texture)) {
      setInspectorTex(meta.texture as MotionTexture);
    }
    if (selectedClip.track_id === "V4" || selectedClip.track_id === "V3") {
      setClipTextDraft(String(meta.text || selectedClip.label || selectedClip.name || ""));
    } else if (selectedClip.track_id === "V2") {
      setClipTextDraft(String(meta.title || selectedClip.name || ""));
    } else {
      setClipTextDraft(selectedClip.name || "");
    }
  }, [selectedClip]);

  // Audition A2 SFX clips live when playhead crosses them during playback
  useEffect(() => {
    if (!isPlaying || !isActive || !a2Track || a2Track.muted) {
      if (!isPlaying) lastPlayedA2Ref.current = "";
      return;
    }
    const hit = a2Track.clips.find((c) => !c.muted && playheadSec >= c.start_sec && playheadSec <= c.start_sec + 0.16);
    if (hit && lastPlayedA2Ref.current !== hit.id) {
      lastPlayedA2Ref.current = hit.id;
      const meta = (hit.metadata || {}) as Record<string, unknown>;
      const sfxId = String(meta.sfx_id || hit.label || hit.source_path || "pop");
      if (sfxId && sfxId !== "none") {
        playSynthSfx(sfxId);
      }
    }
  }, [isPlaying, isActive, a2Track, playheadSec]);

  // Synchronize V2 screen-recording <video> preview with playhead
  useEffect(() => {
    const v2 = v2VideoRef.current;
    if (!v2 || !activeV2Clip || activeV2Clip.media_type !== "video" || !activeV2MediaUrl) return;
    const relT = Math.max(0, playheadSec - activeV2Clip.start_sec);
    const dur = Number.isFinite(v2.duration) && v2.duration > 0.1 ? v2.duration : 0;
    const target = dur > 0 ? relT % dur : relT;
    if (isPlaying && isActive) {
      if (v2.readyState >= 1 && Math.abs(v2.currentTime - target) > 0.35) {
        try {
          v2.currentTime = target;
        } catch {
          // ignore
        }
      }
      if (v2.paused) v2.play().catch(() => {});
    } else {
      if (!v2.paused) v2.pause();
      if (v2.readyState >= 1 && Math.abs(v2.currentTime - target) > 0.08) {
        try {
          v2.currentTime = target;
        } catch {
          // ignore
        }
      }
    }
  }, [activeV2Clip, activeV2MediaUrl, playheadSec, isPlaying, isActive]);

  // Pause audio/video cleanly if user switches to another top tab
  useEffect(() => {
    if (!isActive && isPlaying) {
      setIsPlaying(false);
    }
  }, [isActive, isPlaying]);

  // Auto-mount bridged speaker video + A1 waveform when imported from Script Studio or Planning Table
  useEffect(() => {
    if (!bridgedMedia) return;
    if (bridgedMedia.avatar_url) {
      const sep = bridgedMedia.avatar_url.includes("?") ? "&" : "?";
      setLocalVideoUrl(`${bridgedMedia.avatar_url}${sep}t=${Date.now()}`);
      setLocalVideoName(
        bridgedMedia.draft_id.startsWith("planning_to_nle") ? "编排表口播主轨" : `数字人口播 (${bridgedMedia.draft_id})`
      );
      setPlayheadSec(0);
    }
    if (bridgedMedia.waveform && bridgedMedia.waveform.length >= 16) {
      setWaveformPeaks(bridgedMedia.waveform);
    } else if (bridgedMedia.audio_path) {
      void videolabApi
        .mediaWaveform(bridgedMedia.audio_path, 96)
        .then((res) => {
          if (res.peaks?.length) setWaveformPeaks(res.peaks);
        })
        .catch(() => {});
    }
  }, [bridgedMedia]);

  // Synchronize A1 dry vocal <audio> element with NLE playhead & playback
  useEffect(() => {
    const aud = bridgedAudioRef.current;
    if (!aud || !effectiveAudioUrl) return;
    const hasA1Clips = (a1Track?.clips.length || 0) > 0;
    if (a1Track?.muted || (hasA1Clips && !activeA1Clip)) {
      if (!aud.paused) aud.pause();
      return;
    }
    aud.volume = Math.max(0, Math.min(1, activeA1Clip?.volume ?? 1.0));
    const targetTime = activeA1SourceTime;
    if (isPlaying && isActive) {
      if (aud.readyState >= 1 && Math.abs(aud.currentTime - targetTime) > 0.28) {
        try {
          aud.currentTime = targetTime;
        } catch {
          // ignore before metadata
        }
      }
      if (aud.paused) aud.play().catch(() => {});
    } else {
      if (!aud.paused) aud.pause();
      if (aud.readyState >= 1 && Math.abs(aud.currentTime - targetTime) > 0.06) {
        try {
          aud.currentTime = targetTime;
        } catch {
          // ignore
        }
      }
    }
  }, [effectiveAudioUrl, playheadSec, isPlaying, isActive, a1Track, activeA1Clip, activeA1SourceTime]);

  // Synchronize A3 BGM <audio> element with NLE playhead & volume
  useEffect(() => {
    const bgm = bgmAudioRef.current;
    if (!bgm || !effectiveBgmUrl) return;
    const vol = typeof table.bgm_volume === "number" ? table.bgm_volume : 0.06;
    if (a3Track?.muted || vol <= 0.001) {
      if (!bgm.paused) bgm.pause();
      return;
    }
    bgm.volume = Math.max(0, Math.min(0.5, vol));
    if (isPlaying && isActive) {
      const dur = Number.isFinite(bgm.duration) && bgm.duration > 0.2 ? bgm.duration : 0;
      const target = dur > 0 ? playheadSec % dur : playheadSec;
      if (bgm.readyState >= 1 && Math.abs(bgm.currentTime - target) > 0.35) {
        try {
          bgm.currentTime = target;
        } catch {
          // ignore
        }
      }
      if (bgm.paused) bgm.play().catch(() => {});
    } else {
      if (!bgm.paused) bgm.pause();
    }
  }, [effectiveBgmUrl, playheadSec, isPlaying, isActive, a3Track, table.bgm_volume]);

  // Real-time Multi-Clip V1 Synchronized <video> Playback Engine
  useEffect(() => {
    const vid = localVideoRef.current;
    if (!vid || !effectiveVideoUrl) return;
    const hasV1Clips = (v1Track?.clips.length || 0) > 0;
    if (hasV1Clips && !activeV1Clip) {
      if (!vid.paused) vid.pause();
      return;
    }
    const dur = Number.isFinite(vid.duration) && vid.duration > 0.1 ? vid.duration : 0;
    const rawTarget = activeV1Clip ? activeV1SourceTime : playheadSec;
    const targetTime = dur > 0 ? Math.min(dur - 0.02, rawTarget % dur) : rawTarget;
    if (isPlaying && isActive) {
      if (vid.readyState >= 1 && Math.abs(vid.currentTime - targetTime) > 0.28) {
        try {
          vid.currentTime = targetTime;
        } catch {
          // ignore before metadata
        }
      }
      if (vid.paused) vid.play().catch(() => {});
    } else {
      if (!vid.paused) vid.pause();
      if (vid.readyState >= 1 && Math.abs(vid.currentTime - targetTime) > 0.05) {
        try {
          vid.currentTime = targetTime;
        } catch {
          // ignore before metadata
        }
      }
    }
  }, [effectiveVideoUrl, playheadSec, isPlaying, isActive, activeV1Clip, activeV1SourceTime, v1Track]);

  const faceBox = table.face_box || {
    detected: false,
    engine_used: "default",
    x_min: 0.31,
    y_min: 0.14,
    width: 0.38,
    height: 0.5,
    x_max: 0.69,
    y_max: 0.64,
    cx: 0.5,
    cy: 0.39,
    norm_x: 0,
    norm_y: -0.11,
    recommended_anchor: "chest_right",
  };

  const overlayCollidesFace = useMemo(() => {
    const px = coordX + 0.5;
    const py = coordY + 0.5;
    return px >= faceBox.x_min && px <= faceBox.x_max && py >= faceBox.y_min && py <= faceBox.y_max;
  }, [coordX, coordY, faceBox]);

  const handleAutoDodgeFace = async () => {
    const safeX = faceBox.cx > 0.56 ? -0.32 : 0.32;
    const safeY = 0.24;
    setCoordX(safeX);
    setCoordY(safeY);
    if (project && selectedClip) {
      try {
        const res = await videolabApi.updateClip(project.project_id, selectedClip.id, { x: safeX, y: safeY });
        onProjectChange(res.project);
      } catch {
        // ignore
      }
    }
    onToast(`已将叠加层自动避让至人脸安全区外 (${safeX.toFixed(2)}, ${safeY.toFixed(2)})`);
  };

  const [isScrubbing, setIsScrubbing] = useState(false);
  const rulerLaneRef = useRef<HTMLDivElement | null>(null);

  const computeSecFromClientX = (clientX: number, el?: HTMLElement | null): number => {
    const lane = el || rulerLaneRef.current;
    if (!lane) return playheadSec;
    const rect = lane.getBoundingClientRect();
    if (rect.width <= 1) return playheadSec;
    const ratio = Math.max(0, Math.min(1, (clientX - rect.left) / rect.width));
    return Number((ratio * totalSec).toFixed(2));
  };

  const startPlayheadScrub = (e: React.PointerEvent, laneOverride?: HTMLElement | null) => {
    if (e.button !== 0) return;
    e.stopPropagation();
    e.preventDefault();
    const lane = laneOverride || rulerLaneRef.current;
    if (!lane) return;
    setIsPlaying(false);
    setIsScrubbing(true);
    setPlayheadSec(computeSecFromClientX(e.clientX, lane));

    const onMove = (mv: PointerEvent) => {
      setPlayheadSec(computeSecFromClientX(mv.clientX, lane));
    };

    const onEnd = () => {
      window.removeEventListener("pointermove", onMove);
      window.removeEventListener("pointerup", onEnd);
      window.removeEventListener("pointercancel", onEnd);
      window.removeEventListener("blur", onEnd);
      setIsScrubbing(false);
    };

    window.addEventListener("pointermove", onMove);
    window.addEventListener("pointerup", onEnd);
    window.addEventListener("pointercancel", onEnd);
    window.addEventListener("blur", onEnd);
  };

  const startClipDrag = (
    e: React.PointerEvent,
    cl: TimelineClip,
    mode: "move" | "resize-l" | "resize-r"
  ) => {
    if (!project || e.button !== 0) return;
    const origTrack = project.tracks.find((t) => t.id === cl.track_id);
    if (origTrack?.locked) {
      e.stopPropagation();
      onToast(`🔒 轨道 ${origTrack.id} 已锁定，请先解锁后再拖拽或裁剪`);
      return;
    }
    e.stopPropagation();
    e.preventDefault();
    setSelectedClipId(cl.id);
    setCoordX(cl.rect.x);
    setCoordY(cl.rect.y);
    setCoordW(cl.rect.width);
    setCoordH(cl.rect.height);

    const laneEl = (e.currentTarget.closest("[data-track-lane]") as HTMLElement | null) || rulerLaneRef.current;
    const laneWidth = laneEl?.getBoundingClientRect().width || 600;
    const startClientX = e.clientX;
    const startClientY = e.clientY;
    const origStart = cl.start_sec;
    const origEnd = cl.end_sec;
    const origDur = Math.max(0.2, origEnd - origStart);
    const sameKindTracks = project.tracks.filter((t) => t.kind === origTrack?.kind);
    const otherSpans = allClips
      .filter((c) => c.id !== cl.id)
      .map((c) => ({ id: c.id, trackId: c.track_id, startSec: c.start_sec, endSec: c.end_sec }));
    const beatMarkers = table.rows.map((r) => r.trigger_time);
    let latest = { clipId: cl.id, trackId: cl.track_id, startSec: origStart, endSec: origEnd };
    let lastSnapReason = "";
    let didMove = false;
    setDragPreview(latest);
    setSnapGuide(null);

    const onMove = (mv: PointerEvent) => {
      if (!didMove && Math.hypot(mv.clientX - startClientX, mv.clientY - startClientY) < 3) {
        return;
      }
      didMove = true;
      const dxSec = ((mv.clientX - startClientX) / Math.max(100, laneWidth)) * totalSec;
      let targetTrackId = cl.track_id;

      if (mode === "move") {
        // Detect vertical cross-track target among same-kind tracks
        const hovered = document.elementFromPoint(mv.clientX, mv.clientY)?.closest("[data-track-id]") as HTMLElement | null;
        const hTid = hovered?.dataset.trackId;
        if (hTid && sameKindTracks.some((t) => t.id === hTid && !t.locked)) {
          targetTrackId = hTid;
        }
      }

      const rawStart =
        mode === "resize-r"
          ? origStart
          : mode === "resize-l"
            ? Math.max(0, Math.min(origEnd - 0.2, origStart + dxSec))
            : Math.max(0, origStart + dxSec);
      const rawEnd =
        mode === "move"
          ? rawStart + origDur
          : mode === "resize-l"
            ? origEnd
            : Math.max(origStart + 0.2, origEnd + dxSec);

      const snapped = computeMagneticSnap({
        mode,
        clipId: cl.id,
        targetTrackId,
        origStart,
        origEnd,
        rawStart,
        rawEnd,
        totalSec,
        laneWidthPx: laneWidth,
        playheadSec,
        beatMarkers,
        otherClips: otherSpans,
        enabled: magnetSnap && !mv.altKey,
      });

      latest = { clipId: cl.id, trackId: targetTrackId, startSec: snapped.startSec, endSec: snapped.endSec };
      lastSnapReason = snapped.snapLineSec !== null ? snapped.snapReason : "";
      setDragPreview(latest);
      setSnapGuide(
        snapped.snapLineSec !== null
          ? { sec: snapped.snapLineSec, reason: snapped.snapReason, isDock: snapped.isSameTrackDock }
          : null
      );
    };

    const cleanup = () => {
      window.removeEventListener("pointermove", onMove);
      window.removeEventListener("pointerup", onUp);
      window.removeEventListener("pointercancel", onCancel);
      window.removeEventListener("blur", onCancel);
      setDragPreview(null);
      setSnapGuide(null);
    };

    const onCancel = () => {
      cleanup();
    };

    const onUp = async () => {
      cleanup();
      if (!didMove) return;
      const dur = Math.max(0.2, Number((latest.endSec - latest.startSec).toFixed(2)));
      const patch: Record<string, unknown> = {
        track_id: latest.trackId,
        start_sec: latest.startSec,
        duration_sec: dur,
      };
      if (mode === "resize-l") {
        const deltaIn = latest.startSec - origStart;
        patch.trim_in_sec = Math.max(0, Number(((cl.trim_in_sec || 0) + deltaIn).toFixed(3)));
      }
      try {
        const res = await videolabApi.updateClip(project.project_id, cl.id, patch);
        onProjectChange(res.project);
        onToast(
          `已调整 [${latest.trackId}] ${cl.name} → ${latest.startSec.toFixed(2)}s–${latest.endSec.toFixed(2)}s${lastSnapReason ? `（🧲 ${lastSnapReason}）` : ""}`
        );
      } catch (err) {
        onToast(`调整片段失败：${String(err)}`);
      }
    };

    window.addEventListener("pointermove", onMove);
    window.addEventListener("pointerup", onUp);
    window.addEventListener("pointercancel", onCancel);
    window.addEventListener("blur", onCancel);
  };

  const startMonitorOverlayDrag = (
    e: React.PointerEvent,
    mode: "move" | "resize",
    targetClipOverride?: TimelineClip
  ) => {
    const clip = targetClipOverride || selectedClip;
    if (!clip) return;
    e.stopPropagation();
    e.preventDefault();
    selectClipAndReveal(clip);
    const box = monitorBoxRef.current?.getBoundingClientRect();
    if (!box || box.width <= 1 || box.height <= 1) return;
    const startX = e.clientX;
    const startY = e.clientY;
    const origX = clip.rect.x;
    const origY = clip.rect.y;
    const origW = clip.rect.width;
    const origH = clip.rect.height;
    let curX = origX;
    let curY = origY;
    let curW = origW;
    let curH = origH;
    let didDrag = false;

    const onMove = (mv: PointerEvent) => {
      if (!didDrag && Math.hypot(mv.clientX - startX, mv.clientY - startY) < 3) return;
      didDrag = true;
      const dx = (mv.clientX - startX) / box.width;
      const dy = (mv.clientY - startY) / box.height;
      if (mode === "move") {
        curX = Number(Math.max(-0.5, Math.min(0.5, origX + dx)).toFixed(2));
        curY = Number(Math.max(-0.5, Math.min(0.5, origY + dy)).toFixed(2));
        setCoordX(curX);
        setCoordY(curY);
      } else {
        curW = Number(Math.max(0.12, Math.min(1.0, origW + dx * 1.4)).toFixed(2));
        curH = Number(Math.max(0.1, Math.min(1.0, origH + dy * 1.4)).toFixed(2));
        setCoordW(curW);
        setCoordH(curH);
      }
    };

    const cleanup = () => {
      window.removeEventListener("pointermove", onMove);
      window.removeEventListener("pointerup", onUp);
      window.removeEventListener("pointercancel", onCancel);
      window.removeEventListener("blur", onCancel);
    };

    const onCancel = () => {
      cleanup();
    };

    const onUp = async () => {
      cleanup();
      if (!didDrag) return;
      if (project) {
        try {
          const res = await videolabApi.updateClip(project.project_id, clip.id, {
            x: curX,
            y: curY,
            width: curW,
            height: curH,
          });
          onProjectChange(res.project);
          onToast(`已更新 [${clip.track_id}] 画布位置 (${curX.toFixed(2)}, ${curY.toFixed(2)}) · ${Math.round(curW * 100)}%`);
        } catch (err) {
          onToast(`保存画布坐标失败：${String(err)}`);
        }
      }
    };

    window.addEventListener("pointermove", onMove);
    window.addEventListener("pointerup", onUp);
    window.addEventListener("pointercancel", onCancel);
    window.addEventListener("blur", onCancel);
  };

  const ensureProject = async (): Promise<TimelineProject> => {
    if (project) return project;
    const p = await videolabApi.createProject({
      name: table.title || "VideoLab 多轨工程",
      width: table.width || 1920,
      height: table.height || 1080,
      fps: table.fps || 30,
      style_preset: stylePreset,
      low_memory_2d_mode: true,
    });
    onProjectChange(p);
    return p;
  };

  const playAudition = (url: string, label: string, kind: "sfx" | "bgm", id: string) => {
    // Stop any existing HTML audio audition cleanly before toggling
    try {
      if (audioRef.current) {
        audioRef.current.pause();
        audioRef.current.currentTime = 0;
      }
    } catch {
      // ignore
    }

    if (kind === "sfx") {
      if (url && !url.startsWith("mock://")) {
        setAuditionUrl(url);
        window.setTimeout(() => {
          audioRef.current?.play().catch(() => {
            playSynthSfx(id);
          });
        }, 40);
      } else {
        playSynthSfx(id);
      }
      onToast(`🔊 正在试听音效：${label}`);
      return;
    }

    // BGM toggle: if clicking the currently playing BGM, stop cleanly without restarting!
    if (playingBgmId === id) {
      stopSynthBgm();
      setPlayingBgmId(null);
      setAuditionUrl("");
      onToast("⏹ 已停止 BGM 试听");
      return;
    }

    stopSynthBgm();
    if (url && !url.startsWith("mock://")) {
      setPlayingBgmId(id);
      setAuditionUrl(url);
      window.setTimeout(() => {
        audioRef.current?.play().catch(() => {
          const started = toggleSynthBgm(id);
          setPlayingBgmId(started ? id : null);
        });
      }, 40);
      onToast(`🎵 正在试听 BGM：${label}`);
    } else {
      const started = toggleSynthBgm(id);
      setPlayingBgmId(started ? id : null);
      onToast(started ? `🎵 正在试听 BGM：${label}` : "⏹ 已停止 BGM 试听");
    }
  };

  const handleInsertAudioClip = async (trackId: "A2" | "A3", id: string, label: string, dur: number) => {
    setBusy("audio_add");
    try {
      const proj = await ensureProject();
      const res = await videolabApi.addClip(proj.project_id, {
        track_id: trackId,
        name: label,
        media_type: "audio",
        source_path: id,
        start_sec: trackId === "A3" ? 0 : playheadSec,
        duration_sec: dur,
        separate_audio: false,
      });
      onProjectChange(res.project);
      onToast(`已将「${label}」插入 ${trackId} 轨道`);
    } catch (e) {
      onToast(`插入音频失败：${String(e)}`);
    } finally {
      setBusy("");
    }
  };

  const handleUploadAndPlace = async (file?: File) => {
    if (!file) return;
    setBusy("upload");
    try {
      const up = await videolabApi.uploadMedia(file);
      const proj = await ensureProject();
      const res = await videolabApi.addClip(proj.project_id, {
        track_id: "V1",
        name: file.name,
        source_path: up.path,
        start_sec: proj.duration_sec,
        x: coordX,
        y: coordY,
        width: coordW,
        height: coordH,
        separate_audio: separateAudio,
      });
      onProjectChange(res.project);
      onToast(`已导入 ${file.name} 到 V1（整数帧对齐${separateAudio ? "，人声已抽离 A1" : ""}）`);
    } catch (e) {
      onToast(`导入失败：${String(e)}`);
    } finally {
      setBusy("");
    }
  };

  const handleAddStickerToV3 = async (stickerId: string, name: string) => {
    setBusy("sticker");
    try {
      const exp = await videolabApi.exportSticker(stickerId);
      const proj = await ensureProject();
      const res = await videolabApi.addClip(proj.project_id, {
        track_id: "V3",
        name,
        media_type: "sticker",
        source_path: exp.path,
        start_sec: playheadSec,
        duration_sec: 2.0,
        x: 0.28,
        y: 0.22,
        width: 0.24,
        height: 0.2,
        separate_audio: false,
      });
      onProjectChange(res.project);
      onToast(`贴纸「${name}」已插入 V3 轨道 @${playheadSec.toFixed(2)}s（安全区）`);
    } catch (e) {
      onToast(`添加贴纸失败：${String(e)}`);
    } finally {
      setBusy("");
    }
  };

  const handleSearchBroll = async () => {
    setBusy("broll");
    try {
      const res = await videolabApi.searchBroll(brollQuery);
      setBrollResults(res.items || []);
      onToast(`已检索到 ${res.items?.length || 0} 条 B-roll 空镜候选`);
    } catch (e) {
      onToast(`检索失败：${String(e)}`);
    } finally {
      setBusy("");
    }
  };

  const handleGenerateBrollToV2 = async (theme: string, label: string) => {
    setBusy("broll_gen");
    try {
      const gen = await videolabApi.generateBroll(theme);
      const proj = await ensureProject();
      const res = await videolabApi.addClip(proj.project_id, {
        track_id: "V2",
        name: label,
        source_path: gen.path,
        start_sec: playheadSec,
        duration_sec: 4.0,
        x: 0,
        y: 0,
        width: 1,
        height: 1,
        muted: true,
        separate_audio: false,
      });
      onProjectChange(res.project);
      setCompareUrl(gen.download_url);
      onToast(`程序化动态空镜「${label}」已生成并插入 V2 轨道`);
    } catch (e) {
      onToast(`生成失败：${String(e)}`);
    } finally {
      setBusy("");
    }
  };

  const handleQuickDemoMultiTrack = async () => {
    setBusy("demo");
    try {
      const demo = demoMedia || (await onSeedDemo());
      if (!demo) return;
      const proj = await ensureProject();
      const r1 = await videolabApi.addClip(proj.project_id, {
        track_id: "V1",
        name: "主口播原片",
        source_path: demo.before_video,
        start_sec: 0,
        x: -0.25,
        y: 0,
        width: 0.5,
        height: 1.0,
        separate_audio: true,
      });
      const r2 = await videolabApi.addClip(r1.project.project_id, {
        track_id: "V2",
        name: "AI 包装成片",
        source_path: demo.after_video,
        start_sec: 0,
        x: 0.25,
        y: 0,
        width: 0.5,
        height: 1.0,
        muted: true,
        separate_audio: false,
      });
      onProjectChange(r2.project);
      onToast("已排布 V1/V2 左右对比轨道 + A1 纯净分离音轨");
    } catch (e) {
      onToast(`操作失败：${String(e)}`);
    } finally {
      setBusy("");
    }
  };

  const handleSaveClipRect = async () => {
    if (!project || !selectedClip) return;
    try {
      const res = await videolabApi.updateClip(project.project_id, selectedClip.id, {
        x: coordX,
        y: coordY,
        width: coordW,
        height: coordH,
      });
      onProjectChange(res.project);
      onToast(`已将比例坐标保存回片段「${selectedClip.name}」`);
    } catch (e) {
      onToast(`保存失败：${String(e)}`);
    }
  };

  const handleSplitAtPlayhead = async () => {
    if (!project) return;
    // Smart Split: if selectedClip doesn't span playhead, auto-pick the unlocked clip directly under playhead!
    const spans = (c?: TimelineClip | null) =>
      Boolean(c && playheadSec > c.start_sec + 0.04 && playheadSec < c.end_sec - 0.04);
    const unlocked = (c?: TimelineClip | null) =>
      Boolean(c && !project.tracks.find((t) => t.id === c.track_id)?.locked);
    const target =
      (spans(selectedClip) && unlocked(selectedClip) ? selectedClip : null) ||
      [activeV1Clip, activeV2Clip, activeV4Clip, activeV3Clip, activeA1Clip].find(
        (c) => spans(c) && unlocked(c)
      ) ||
      selectedClip;
    if (!target) {
      onToast("当前播放头位置下没有可切分的片段");
      return;
    }
    try {
      const res = await videolabApi.splitClip(project.project_id, target.id, playheadSec);
      onProjectChange(res.project);
      setSelectedClipId(target.id);
      onToast(`已在 ${playheadSec.toFixed(2)}s 整数帧边界无损切分 [${target.track_id}]「${target.name}」`);
    } catch (e) {
      onToast(`切分提示：${String(e)}`);
    }
  };

  const handleDeleteSelected = async (ripple = false) => {
    if (!project || !selectedClip) return;
    try {
      const res = await videolabApi.deleteClip(project.project_id, selectedClip.id, ripple);
      onProjectChange(res.project);
      setSelectedClipId("");
      onToast(
        ripple
          ? `⚡ 已波纹删除「${selectedClip.name}」并自动左移补缝（Cmd+Z 可撤销）`
          : `已删除片段「${selectedClip.name}」（Cmd+Z 可撤销）`
      );
    } catch (e) {
      onToast(`删除失败：${String(e)}`);
    }
  };

  const handleUndo = async () => {
    if (!project) return;
    try {
      const res = await videolabApi.undoProject(project.project_id);
      onProjectChange(res.project);
      onToast("已撤销上一步时间轴操作");
    } catch (e) {
      onToast(`撤销失败：${String(e)}`);
    }
  };

  const handleRedo = async () => {
    if (!project) return;
    try {
      const res = await videolabApi.redoProject(project.project_id);
      onProjectChange(res.project);
      onToast("已重做时间轴操作");
    } catch (e) {
      onToast(`重做失败：${String(e)}`);
    }
  };

  const handleToggleCanvasOrientation = async (target: "16:9" | "9:16") => {
    const nextW = target === "9:16" ? 1080 : 1920;
    const nextH = target === "9:16" ? 1920 : 1080;
    onCanvasSizeChange?.(nextW, nextH);
    if (!project) {
      onToast(`已切换监视器画幅为 ${target} (${nextW}×${nextH})`);
      return;
    }
    setBusy("canvas_size");
    try {
      const res = await videolabApi.updateProjectSettings(project.project_id, {
        width: nextW,
        height: nextH,
      });
      const updated = (res && "project" in res && res.project ? res.project : (res as unknown as TimelineProject));
      onProjectChange(updated);
      onToast(`✅ 监视器与多轨工程已切换为 ${target} (${nextW}×${nextH})，预览/同步编排表/导出均已对齐`);
    } catch (e) {
      onToast(`切换横竖屏失败：${String(e)}`);
    } finally {
      setBusy("");
    }
  };

  const shortcutCtxRef = useRef({
    selectedClip,
    totalSec,
    handleUndo,
    handleRedo,
    handleSplitAtPlayhead,
    handleDeleteSelected,
    onToast,
  });
  shortcutCtxRef.current = {
    selectedClip,
    totalSec,
    handleUndo,
    handleRedo,
    handleSplitAtPlayhead,
    handleDeleteSelected,
    onToast,
  };

  // CapCut / Premiere NLE Keyboard Shortcuts — strictly active ONLY when NLE tab is visible & no modal/input focused!
  useEffect(() => {
    if (!isActive) return;
    const onKeyDown = (e: KeyboardEvent) => {
      const el = e.target as HTMLElement | null;
      const tag = el?.tagName || "";
      if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT" || el?.isContentEditable) {
        return;
      }
      const ctx = shortcutCtxRef.current;
      const mod = e.metaKey || e.ctrlKey;
      if (e.code === "Space") {
        e.preventDefault();
        setIsPlaying((p) => !p);
      } else if (mod && e.key.toLowerCase() === "z" && !e.shiftKey) {
        e.preventDefault();
        void ctx.handleUndo();
      } else if ((mod && e.key.toLowerCase() === "z" && e.shiftKey) || (mod && e.key.toLowerCase() === "y")) {
        e.preventDefault();
        void ctx.handleRedo();
      } else if (!mod && (e.key.toLowerCase() === "b" || e.key.toLowerCase() === "s")) {
        e.preventDefault();
        void ctx.handleSplitAtPlayhead();
      } else if (e.key === "Delete" || e.key === "Backspace") {
        if (ctx.selectedClip) {
          e.preventDefault();
          void ctx.handleDeleteSelected(e.shiftKey);
        }
      } else if (e.key === "ArrowLeft") {
        e.preventDefault();
        const step = e.shiftKey ? 1.0 : 0.1;
        setPlayheadSec((p) => Number(Math.max(0, p - step).toFixed(2)));
      } else if (e.key === "ArrowRight") {
        e.preventDefault();
        const step = e.shiftKey ? 1.0 : 0.1;
        setPlayheadSec((p) => Number(Math.min(ctx.totalSec, p + step).toFixed(2)));
      } else if (!mod && e.key.toLowerCase() === "m") {
        e.preventDefault();
        setMagnetSnap((m) => {
          const nxt = !m;
          ctx.onToast(nxt ? "🧲 磁吸对齐已开启" : "磁吸对齐已关闭");
          return nxt;
        });
      } else if (!mod && (e.key === "=" || e.key === "+")) {
        e.preventDefault();
        setTimelineZoom((z) => Number(Math.min(4.0, z + 0.25).toFixed(2)));
      } else if (!mod && e.key === "-") {
        e.preventDefault();
        setTimelineZoom((z) => Number(Math.max(0.5, z - 0.25).toFixed(2)));
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [isActive]);

  const handleSplitCompareExport = async () => {
    setBusy("compare");
    try {
      const demo = demoMedia || (await onSeedDemo());
      if (!demo) return;
      const res = await videolabApi.compareSplit({
        left_video: demo.before_video,
        right_video: demo.after_video,
        title: "原片 BEFORE vs AI 成片 AFTER",
        orientation: "horizontal",
        fps: 30,
        width: 1280,
        height: 720,
        render: true,
      });
      onProjectChange(res.project);
      setCompareUrl(res.download_url);
      onRenderedOutput(res.download_url, res.out_mp4);
      onToast("左右分屏对比成片已合成！");
    } catch (e) {
      onToast(`分屏对比失败：${String(e)}`);
    } finally {
      setBusy("");
    }
  };

  const handleExportMultiTrack = async () => {
    if (!project) {
      onToast("请先填入演示多轨或上传素材");
      return;
    }
    setBusy("export");
    try {
      const res = await videolabApi.exportProject(project.project_id);
      setCompareUrl(res.download_url);
      onRenderedOutput(res.download_url, res.out_mp4);
      onToast("多轨工程已导出 MP4（已烧录 V4 字幕与 V3 贴纸/转场）！");
    } catch (e) {
      onToast(`导出失败：${String(e)}`);
    } finally {
      setBusy("");
    }
  };

  const handleSyncToRemotion = async () => {
    if (!project) {
      onToast("请先创建或导入多轨工程");
      return;
    }
    setBusy("sync_remotion");
    try {
      const res = await videolabApi.syncProjectToPlanning(project.project_id, table);
      onSyncedToPlanning?.(res.planning_table, res.preflight, {
        speaker_src: res.speaker_src,
        audio_src: res.audio_src,
        speaker_has_alpha: res.speaker_has_alpha,
      });
      onToast(
        `⚡ 已将多轨精修同步至 Remotion 终渲表（${res.planning_table.rows.length} 镜头 / ${res.synced_clips.v4} 条字幕）`
      );
    } catch (e) {
      onToast(`同步终渲表失败：${String(e)}`);
    } finally {
      setBusy("");
    }
  };

  const handleSaveClipText = async () => {
    if (!project || !selectedClip) return;
    const val = clipTextDraft.trim();
    if (!val) {
      onToast("文案不能为空");
      return;
    }
    try {
      const payload =
        selectedClip.track_id === "V4" || selectedClip.track_id === "V3"
          ? { text: val }
          : selectedClip.track_id === "V2"
            ? { title: val }
            : { name: val };
      const res = await videolabApi.updateClip(project.project_id, selectedClip.id, payload);
      onProjectChange(res.project);
      onToast(`✅ 已保存 ${selectedClip.track_id} 文案，监视器已同步更新（回传终渲自动生效）`);
    } catch (e) {
      onToast(`保存文案失败：${String(e)}`);
    }
  };

  const handleToggleTrackMute = async (trackId: string, nextMuted: boolean) => {
    if (!project) return;
    try {
      const res = await videolabApi.updateTrack(project.project_id, trackId, { muted: nextMuted });
      onProjectChange(res.project);
      onToast(`${trackId} 轨道已${nextMuted ? "静音/隐藏" : "开启"}`);
    } catch (e) {
      onToast(`切换轨道状态失败：${String(e)}`);
    }
  };

  const handleToggleTrackLock = async (trackId: string, nextLocked: boolean) => {
    if (!project) return;
    try {
      const res = await videolabApi.updateTrack(project.project_id, trackId, { locked: nextLocked });
      onProjectChange(res.project);
      onToast(`${trackId} 轨道已${nextLocked ? "锁定 🔒" : "解锁 🔓"}`);
    } catch (e) {
      onToast(`切换轨道锁定失败：${String(e)}`);
    }
  };

  const handleSaveClipTiming = async () => {
    if (!project || !selectedClip) return;
    const s = Math.max(0, Number(clipStartDraft));
    const d = Math.max(0.1, Number(clipDurDraft));
    if (!Number.isFinite(s) || !Number.isFinite(d)) {
      onToast("请输入有效的起止时间数字");
      return;
    }
    try {
      const res = await videolabApi.updateClip(project.project_id, selectedClip.id, {
        start_sec: Number(s.toFixed(2)),
        duration_sec: Number(d.toFixed(2)),
      });
      onProjectChange(res.project);
      onToast(`✅ 已更新 [${selectedClip.track_id}] 时间：${s.toFixed(2)}s（时长 ${d.toFixed(2)}s）`);
    } catch (e) {
      onToast(`更新时间失败：${String(e)}`);
    }
  };

  const handleSaveClipVolume = async (nextVol: number) => {
    setClipVolumeDraft(nextVol);
    if (!project || !selectedClip) return;
    try {
      const res = await videolabApi.updateClip(project.project_id, selectedClip.id, { volume: nextVol });
      onProjectChange(res.project);
    } catch (e) {
      onToast(`调整音量失败：${String(e)}`);
    }
  };

  const handleSaveClipTexture = async (tex: MotionTexture) => {
    setInspectorTex(tex);
    if (!project || !selectedClip) return;
    try {
      const res = await videolabApi.updateClip(project.project_id, selectedClip.id, {
        metadata: { ...(selectedClip.metadata || {}), texture: tex },
      });
      onProjectChange(res.project);
      onToast(`✅ 已将 [${selectedClip.track_id}] 质感设为 ${tex}`);
    } catch (e) {
      onToast(`保存质感失败：${String(e)}`);
    }
  };

  const handlePreflightProject = async () => {
    if (!project) return;
    try {
      const res = await videolabApi.preflightProject(project.project_id, true);
      onProjectChange(res.project);
      onPreflightChange(res.preflight);
      onToast(`多轨避坑体检完成：${res.preflight.score}/100，已修复 ${res.preflight.fixed_count} 项`);
    } catch (e) {
      onToast(`多轨体检失败：${String(e)}`);
    }
  };

  return (
    <div className="flex flex-col h-full min-h-0 bg-bg">
      <audio ref={audioRef} src={auditionUrl} className="hidden" />

      {/* Upper 3-Column OpenReel NLE Workspace */}
      <div className="flex flex-1 min-h-0 border-b border-border">
        {/* Far-Left OpenReel Action Icon Rail (7 Ammunition Tabs) */}
        <nav className="w-12 shrink-0 border-r border-border bg-bg-1 flex flex-col items-center py-2 gap-1">
          {(
            [
              { id: "stickers", icon: Sticker, label: "贴纸24" },
              { id: "audio", icon: Music, label: "音频22" },
              { id: "broll", icon: Search, label: "空镜" },
              { id: "recipes", icon: Sparkles, label: "配方12" },
              { id: "media", icon: FolderPlus, label: "素材" },
              { id: "compare", icon: Columns2, label: "对比" },
              { id: "style", icon: Palette, label: "纹理8" },
            ] as const
          ).map((item) => {
            const Icon = item.icon;
            const active = railTab === item.id;
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => setRailTab(item.id)}
                className={`w-10 py-1.5 rounded-md flex flex-col items-center gap-0.5 text-[10px] transition-colors ${
                  active ? "bg-selected text-accent font-semibold" : "text-fg-3 hover:bg-hover hover:text-fg"
                }`}
              >
                <Icon className="h-3.5 w-3.5" />
                <span>{item.label}</span>
              </button>
            );
          })}
        </nav>

        {/* Left Drawer Panel (286px) — Rich Asset Ammunition Vault */}
        <div className="w-[286px] shrink-0 border-r border-border bg-bg-1 flex flex-col min-h-0">
          <div className="h-9 px-3 border-b border-border flex items-center justify-between">
            <span className="text-xs font-semibold text-fg">
              {railTab === "stickers" && `矢量贴纸库 (${assets?.stickers.length || 64})`}
              {railTab === "audio" && `音效(${assets?.sfx.length || 24}) & BGM(${assets?.bgm.length || 10})`}
              {railTab === "broll" && "B-roll 空镜检索 & 生成"}
              {railTab === "recipes" && `Shotcraft ${recipes.length} 动效配方`}
              {railTab === "media" && "本地素材 & 真实时长探测"}
              {railTab === "compare" && "Editroom 左右对比分屏"}
              {railTab === "style" && `风格预设 & ${assets?.textures.length || 14} 种纹理`}
            </span>
            <Badge variant="outline" className="font-mono text-[10px]">弹药库</Badge>
          </div>

          <div className="flex-1 overflow-y-auto p-2.5 space-y-2.5">
            {railTab === "stickers" && (() => {
              const allStickers = assets?.stickers || [];
              const cats = ["全部", ...Array.from(new Set(allStickers.map((s) => s.category)))];
              const filtered = allStickers.filter(
                (st) =>
                  (stickerCat === "全部" || st.category === stickerCat) &&
                  (!stickerQuery.trim() || st.name.toLowerCase().includes(stickerQuery.trim().toLowerCase()))
              );
              return (
                <div className="space-y-2">
                  <Input
                    value={stickerQuery}
                    onChange={(e) => setStickerQuery(e.target.value)}
                    placeholder="搜索贴纸，如 红章 / 箭头 / 气泡..."
                    className="h-7 bg-bg-2 border-border text-[11px]"
                  />
                  <div className="flex flex-wrap gap-1">
                    {cats.map((c) => (
                      <button
                        key={c}
                        type="button"
                        onClick={() => setStickerCat(c)}
                        className={`rounded px-1.5 py-0.5 text-[10px] ${
                          stickerCat === c
                            ? "bg-accent text-slate-950 font-semibold"
                            : "bg-bg-2 text-fg-3 hover:text-fg"
                        }`}
                      >
                        {c}
                      </button>
                    ))}
                  </div>
                  <div className="grid grid-cols-2 gap-2">
                    {filtered.map((st) => (
                      <button
                        key={st.id}
                        type="button"
                        disabled={!!busy}
                        onClick={() => void handleAddStickerToV3(st.id, st.name)}
                        className="rounded-lg border border-border bg-bg-2 p-2 text-left hover:border-accent transition-colors space-y-1"
                      >
                        <div
                          className="h-12 w-full flex items-center justify-center rounded bg-slate-950/70 p-1 overflow-hidden [&>svg]:max-h-full [&>svg]:max-w-full"
                          dangerouslySetInnerHTML={{ __html: st.svg }}
                        />
                        <div className="text-[10px] font-medium text-fg truncate">{st.name}</div>
                        <div className="text-[9px] text-fg-3">{st.category} · 点击入 V3</div>
                      </button>
                    ))}
                  </div>
                </div>
              );
            })()}

            {railTab === "audio" && (
              <div className="space-y-3">
                <div className="space-y-1.5">
                  <div className="flex items-center justify-between">
                    <span className="text-[11px] font-semibold text-accent">
                      {assets?.bgm.length || 10} 首免版权 BGM (点击试听)
                    </span>
                    {playingBgmId && (
                      <button
                        type="button"
                        onClick={() => {
                          stopSynthBgm();
                          audioRef.current?.pause();
                          setPlayingBgmId(null);
                          onToast("⏹ 已停止 BGM 试听");
                        }}
                        className="rounded bg-rose-500/20 text-rose-300 px-1.5 py-0.5 text-[10px]"
                      >
                        ⏹ 停止
                      </button>
                    )}
                  </div>
                  {(assets?.bgm || []).map((b) => {
                    const isPlaying = playingBgmId === b.id;
                    return (
                      <div
                        key={b.id}
                        className={`w-full rounded-md border p-2 flex items-center justify-between gap-1.5 ${
                          isPlaying ? "border-accent bg-selected/50" : "border-border bg-bg-2"
                        }`}
                      >
                        <button
                          type="button"
                          onClick={() => playAudition(`/api/videolab/assets/bgm/${b.id}`, b.name, "bgm", b.id)}
                          className="min-w-0 flex-1 text-left"
                        >
                          <div className="text-[11px] font-semibold text-fg truncate">
                            {isPlaying ? "⏸ " : "▶ "}
                            {b.name}
                          </div>
                          <div className="text-[10px] text-fg-3 truncate">{b.mood}</div>
                        </button>
                        <button
                          type="button"
                          onClick={() => void handleInsertAudioClip("A3", b.id, b.name, 9.0)}
                          className="rounded border border-border bg-bg-1 hover:border-accent px-1.5 py-0.5 text-[10px] text-accent shrink-0"
                        >
                          +A3
                        </button>
                      </div>
                    );
                  })}
                </div>
                <div className="space-y-1.5 pt-2 border-t border-border">
                  <div className="text-[11px] font-semibold text-fg-2">
                    {assets?.sfx.length || 24} 种工作室音效 (左键试听 · +入 A2)
                  </div>
                  <div className="grid grid-cols-2 gap-1.5">
                    {(assets?.sfx || []).map((s) => (
                      <div
                        key={s.id}
                        className="rounded border border-border bg-bg-2 hover:border-accent px-1.5 py-1 flex items-center justify-between gap-1"
                        title={s.desc}
                      >
                        <button
                          type="button"
                          onClick={() => playAudition(`/api/videolab/assets/sfx/${s.id}`, s.name, "sfx", s.id)}
                          className="text-left text-[10px] text-fg truncate flex-1"
                        >
                          🔊 {s.name}
                        </button>
                        <button
                          type="button"
                          onClick={() => void handleInsertAudioClip("A2", s.id, s.name, 0.45)}
                          className="text-[9px] text-accent font-mono shrink-0 hover:underline"
                          title="插入 A2 卡点音效轨"
                        >
                          +A2
                        </button>
                      </div>
                    ))}
                  </div>
                </div>
              </div>
            )}

            {railTab === "broll" && (
              <div className="space-y-2.5">
                <button
                  type="button"
                  onClick={() => onOpenSettings?.()}
                  className="w-full rounded-md border border-accent/40 bg-accent/10 hover:bg-accent/20 px-2.5 py-1.5 text-[11px] font-medium text-accent flex items-center justify-center gap-1.5 transition-colors"
                >
                  <KeyRound className="h-3.5 w-3.5 shrink-0" />
                  <span>配置 Pexels / Pixabay Key（解锁实拍空镜）</span>
                </button>
                <div className="flex gap-1.5">
                  <Input
                    value={brollQuery}
                    onChange={(e) => setBrollQuery(e.target.value)}
                    placeholder="英文关键词如 neon studio..."
                    className="h-8 bg-bg-2 border-border text-xs"
                  />
                  <Button size="sm" onClick={handleSearchBroll} disabled={!!busy}>搜</Button>
                </div>
                <div className="text-[11px] text-fg-3">离线免 Key 动态空镜一键生成入 V2：</div>
                <div className="space-y-1.5">
                  {[
                    { id: "tech_grid", label: "科技脉冲网格空镜 (4s)" },
                    { id: "aurora_wave", label: "极光流体渐变空镜 (4s)" },
                    { id: "magazine_dots", label: "商业杂志网点扫光空镜 (4s)" },
                  ].map((g) => (
                    <Button
                      key={g.id}
                      size="sm"
                      variant="outline"
                      className="w-full justify-start text-xs"
                      disabled={!!busy}
                      onClick={() => void handleGenerateBrollToV2(g.id, g.label)}
                    >
                      <Plus className="h-3.5 w-3.5 text-accent" /> {g.label}
                    </Button>
                  ))}
                </div>
                {brollResults.length > 0 && (
                  <div className="space-y-1.5 pt-2 border-t border-border">
                    {brollResults.map((it, idx) => (
                      <div key={idx} className="rounded border border-border bg-bg-2 p-2 text-[11px] flex items-center justify-between gap-2">
                        <span className="truncate text-fg-2">{String(it.title || "B-roll")}</span>
                        <Badge variant="secondary" className="text-[9px]">{String(it.source)}</Badge>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            )}

            {railTab === "recipes" && (
              <div className="grid grid-cols-2 gap-2">
                {recipes.map((r) => (
                  <button
                    key={r.id}
                    type="button"
                    onClick={() => onJumpMode("motion")}
                    className="rounded-lg border border-border bg-bg-2 p-2 text-left hover:border-accent transition-colors"
                  >
                    <div className="h-10 rounded bg-gradient-to-br from-slate-800 to-black border border-white/10 mb-1 flex items-center justify-center font-mono text-[9px] text-accent">
                      {r.texture.toUpperCase()}
                    </div>
                    <div className="text-[11px] font-medium text-fg truncate">{r.name}</div>
                  </button>
                ))}
              </div>
            )}

            {railTab === "media" && (
              <div className="space-y-2.5">
                <input
                  ref={fileInputRef}
                  type="file"
                  accept="video/*,audio/*,image/*"
                  className="hidden"
                  onChange={(e) => void handleUploadAndPlace(e.target.files?.[0])}
                />
                <Button size="sm" className="w-full" disabled={!!busy} onClick={() => fileInputRef.current?.click()}>
                  <Upload className="h-3.5 w-3.5" /> 上传本地视频入轨
                </Button>
                <Button size="sm" variant="secondary" className="w-full" disabled={!!busy} onClick={handleQuickDemoMultiTrack}>
                  <Plus className="h-3.5 w-3.5" /> 一键填入演示多轨 (V1/V2/A1)
                </Button>
              </div>
            )}

            {railTab === "compare" && (
              <div className="space-y-2.5">
                <div className="rounded-md border border-border bg-bg-2 p-2.5 text-[11px] text-fg-3">
                  左半屏中心 x = -0.25，右半屏中心 x = +0.25，原片音轨自动静音。
                </div>
                <Button size="sm" className="w-full" disabled={!!busy} onClick={handleSplitCompareExport}>
                  <Columns2 className="h-3.5 w-3.5" /> 一键合成 Before/After 对比
                </Button>
                <Button size="sm" variant="outline" className="w-full" disabled={!!busy} onClick={handleExportMultiTrack}>
                  <Film className="h-3.5 w-3.5" /> 导出当前多轨 MP4
                </Button>
              </div>
            )}

            {railTab === "style" && (
              <div className="space-y-2.5">
                <div className="text-[11px] font-semibold text-fg-2">4 套风格预设</div>
                {presets.map((p) => (
                  <button
                    key={p.id}
                    type="button"
                    onClick={() => onPresetChange(p.id)}
                    className={`w-full text-left rounded-lg border p-2 ${
                      stylePreset === p.id ? "border-accent bg-selected/50" : "border-border bg-bg-2"
                    }`}
                  >
                    <div className="text-xs font-semibold text-fg">{p.name}</div>
                  </button>
                ))}
                <div className="text-[11px] font-semibold text-fg-2 pt-2 border-t border-border">8 种质感纹理叠加</div>
                <div className="grid grid-cols-2 gap-1.5">
                  {(assets?.textures || []).map((tx) => (
                    <button
                      key={tx.id}
                      type="button"
                      onClick={() => {
                        setActiveTextureCss({ bg: tx.css_bg, size: tx.css_size });
                        onToast(`已叠加纹理：${tx.name}`);
                      }}
                      className="rounded border border-border bg-bg-2 hover:border-accent p-1.5 text-left"
                    >
                      <div
                        className="h-7 rounded mb-1 bg-slate-950"
                        style={{ backgroundImage: tx.css_bg, backgroundSize: tx.css_size }}
                      />
                      <div className="text-[10px] text-fg truncate">{tx.name}</div>
                    </button>
                  ))}
                </div>
              </div>
            )}
          </div>
        </div>

        {/* Center NLE Stage Monitor */}
        <div className="flex-1 min-w-0 bg-stage-bg flex flex-col">
          <div className="h-9 px-3 border-b border-border bg-bg-1 flex items-center justify-between gap-2">
            <div className="flex items-center gap-2 text-xs text-fg-2 min-w-0">
              <Layers className="h-3.5 w-3.5 text-accent shrink-0" />
              <span className="truncate">
                监视器 ({project?.width || table.width || 1920}×{project?.height || table.height || 1080})
                {localVideoName ? ` · 本机试看: ${localVideoName}` : ""}
              </span>
              {/* 16:9 <-> 9:16 Instant Canvas Orientation Toggle */}
              <div
                className="inline-flex items-center rounded border border-border bg-bg-2 p-0.5 shrink-0"
                title="一键切换监视器与工程画幅（横屏 16:9 / 竖屏 9:16），同步更新编排表与导出尺寸"
              >
                <button
                  type="button"
                  disabled={busy === "canvas_size"}
                  onClick={() => void handleToggleCanvasOrientation("16:9")}
                  className={`rounded px-1.5 py-0.5 text-[10px] font-mono transition-colors ${
                    !isPortraitCanvas
                      ? "bg-accent text-accent-fg font-bold"
                      : "text-fg-3 hover:text-fg"
                  }`}
                >
                  16:9 横
                </button>
                <button
                  type="button"
                  disabled={busy === "canvas_size"}
                  onClick={() => void handleToggleCanvasOrientation("9:16")}
                  className={`rounded px-1.5 py-0.5 text-[10px] font-mono transition-colors ${
                    isPortraitCanvas
                      ? "bg-accent text-accent-fg font-bold"
                      : "text-fg-3 hover:text-fg"
                  }`}
                >
                  9:16 竖
                </button>
              </div>
            </div>
            <div className="flex items-center gap-2 text-[11px] text-fg-3 shrink-0">
              <input
                ref={localPreviewInputRef}
                type="file"
                accept="video/*"
                className="hidden"
                onChange={(e) => {
                  const f = e.target.files?.[0];
                  e.target.value = "";
                  if (!f) return;
                  if (localVideoUrl) URL.revokeObjectURL(localVideoUrl);
                  const objUrl = URL.createObjectURL(f);
                  setLocalVideoUrl(objUrl);
                  setLocalVideoName(f.name);
                  extractLocalMediaVisuals(f, objUrl);
                  onToast(`已加载本机视频「${f.name}」并启动多段 V1 同步回放、真波形与缩略图抽帧！`);
                }}
              />
              <Button
                size="sm"
                variant="outline"
                className="h-6 px-2 text-[11px]"
                onClick={() => localPreviewInputRef.current?.click()}
              >
                <Upload className="h-3 w-3 text-accent" /> 本机真视频试看
              </Button>
              {overlayCollidesFace && (
                <button
                  type="button"
                  onClick={() => void handleAutoDodgeFace()}
                  className="rounded bg-rose-500/20 border border-rose-400/60 px-2 py-0.5 text-[10px] font-semibold text-rose-300 hover:bg-rose-500/30"
                >
                  ⚠ 遮挡人脸 · 一键避让
                </button>
              )}
              <label className="flex items-center gap-1.5 cursor-pointer">
                <span>人脸安全区</span>
                <Switch checked={showSafeZone} onCheckedChange={setShowSafeZone} />
              </label>
            </div>
          </div>

          <div className="flex-1 min-h-0 flex items-center justify-center p-4 overflow-hidden">
            {compareUrl ? (
              <div
                className={`relative rounded-md overflow-hidden border border-border bg-black shadow-lg ${
                  isPortraitCanvas ? "h-full max-h-[420px] aspect-[9/16]" : "w-full max-w-[780px] aspect-video"
                }`}
              >
                <video ref={compareVideoRef} src={compareUrl} controls autoPlay loop className="w-full h-full object-contain" />
                <div className="absolute top-2 right-2 flex items-center gap-1.5">
                  <button
                    type="button"
                    onClick={() => {
                      try {
                        compareVideoRef.current?.pause();
                      } catch {
                        // ignore
                      }
                      setCompareUrl("");
                    }}
                    className="rounded bg-rose-600/90 hover:bg-rose-500 border border-white/25 px-2.5 py-1 text-[11px] font-semibold text-white shadow"
                  >
                    ✕ 返回多轨监视器
                  </button>
                  <a
                    href={compareUrl}
                    download
                    className="rounded bg-black/75 border border-white/20 px-2 py-1 text-[11px] text-white flex items-center gap-1"
                  >
                    <Download className="h-3 w-3" /> 下载
                  </a>
                </div>
              </div>
            ) : (
              <div
                ref={monitorBoxRef}
                className={`relative rounded-md overflow-hidden border border-border shadow-lg flex items-center justify-center ${
                  isPortraitCanvas ? "h-full max-h-[420px] aspect-[9/16]" : "w-full max-w-[780px] aspect-video"
                }`}
                style={{
                  backgroundColor: palette?.bg_primary || "#0F172A",
                  backgroundImage: activeTextureCss?.bg || "radial-gradient(rgba(245,197,24,0.16) 1.5px, transparent 1.5px)",
                  backgroundSize: activeTextureCss?.size || "16px 16px",
                }}
              >
                {effectiveAudioUrl && (
                  <audio ref={bridgedAudioRef} src={effectiveAudioUrl} preload="auto" className="hidden" />
                )}
                {effectiveBgmUrl && (
                  <audio ref={bgmAudioRef} src={effectiveBgmUrl} preload="auto" loop className="hidden" />
                )}
                {useRemotionMonitor && effectiveLiveStoryboard ? (
                  <>
                    <RemotionMonitor
                      storyboard={effectiveLiveStoryboard}
                      playheadSec={playheadSec}
                      isPlaying={isPlaying}
                      isActive={isActive}
                      onFrameSecChange={setPlayheadSec}
                      onPlayingChange={setIsPlaying}
                    />
                    {/* Transparent interactive click-to-select hit layer (NO ugly fake boxes covering Remotion render!) */}
                    <div
                      onClick={() => {
                        const target =
                          activeV2Clip &&
                          String((activeV2Clip.metadata as Record<string, unknown>)?.component_type || "") !== "clean_talk"
                            ? activeV2Clip
                            : activeV1Clip || activeV2Clip;
                        if (target) selectClipAndReveal(target);
                      }}
                      className="absolute inset-0 z-10 cursor-pointer"
                      title={
                        activeV2Clip
                          ? `点击选中 [${activeV2Clip.track_id}] ${activeV2Clip.name}（${String(
                              (activeV2Clip.metadata as Record<string, unknown>)?.component_type || activeV2Clip.label
                            )}）`
                          : "点击选中当前时间线片段"
                      }
                    />
                    {activeV4Clip && (
                      <div
                        onClick={(e) => {
                          e.stopPropagation();
                          selectClipAndReveal(activeV4Clip);
                        }}
                        className={`absolute inset-x-4 bottom-2 h-14 z-20 rounded cursor-pointer transition-colors ${
                          selectedClip?.id === activeV4Clip.id
                            ? "border-2 border-dashed border-violet-400/90 bg-violet-500/5"
                            : "border border-transparent hover:border-dashed hover:border-violet-300/70"
                        }`}
                        title="点击选中 V4 字幕轨并在右侧直接修改错别字"
                      />
                    )}
                    <div className="pointer-events-none absolute left-2 top-2 z-30 flex flex-wrap items-center gap-1.5">
                      <span className="rounded bg-black/75 border border-emerald-400/50 px-2 py-0.5 font-mono text-[10px] text-emerald-300">
                        {liveStoryboardBusy ? "⟳ 同步帧..." : "✨ Remotion 真画面"}
                      </span>
                      <span className="rounded bg-black/75 border border-sky-400/40 px-1.5 py-0.5 font-mono text-[10px] text-sky-200">
                        {effectiveAudioUrl && !a1Track?.muted ? "🔊 A1 人声" : !v1Track?.muted ? "🔊 原片音轨" : "🔇 静音"}
                      </span>
                    </div>
                  </>
                ) : effectiveVideoUrl ? (
                  <>
                    {/* Soft blurred ambient backdrop when portrait video sits inside 16:9 canvas (prevents head cropping!) */}
                    {videoAspectMismatch && (
                      <div
                        className="pointer-events-none absolute inset-0 bg-gradient-to-br from-slate-900 via-slate-950 to-slate-900 opacity-95"
                      />
                    )}
                    <video
                      ref={localVideoRef}
                      src={effectiveVideoUrl}
                      preload="auto"
                      playsInline
                      muted={Boolean(effectiveAudioUrl ? !a1Track?.muted : v1Track?.muted)}
                      onLoadedMetadata={(e) => {
                        const v = e.currentTarget;
                        if (v.videoWidth > 0 && v.videoHeight > 0) {
                          setVideoNaturalAspect(v.videoWidth / v.videoHeight);
                        }
                      }}
                      onClick={(e) => {
                        if (activeV1Clip) {
                          e.stopPropagation();
                          selectClipAndReveal(activeV1Clip);
                        }
                      }}
                      style={
                        activeV1Clip
                          ? {
                              left: `${(activeV1Clip.rect.x + 0.5) * 100}%`,
                              top: `${(activeV1Clip.rect.y + 0.5) * 100}%`,
                              width: `${Math.max(15, activeV1Clip.rect.width * 100)}%`,
                              height: `${Math.max(15, activeV1Clip.rect.height * 100)}%`,
                              transform: "translate(-50%, -50%)",
                            }
                          : undefined
                      }
                      className={`absolute ${videoAspectMismatch ? "object-contain" : "object-cover"} bg-black transition-[opacity] duration-75 cursor-pointer ${
                        activeV1Clip && selectedClip?.id === activeV1Clip.id ? "ring-2 ring-sky-400/80 ring-inset" : ""
                      } ${
                        (v1Track?.clips.length || 0) > 0 && !activeV1Clip
                          ? "opacity-0 pointer-events-none inset-0 w-full h-full"
                          : activeV1Clip
                            ? "opacity-100"
                            : "inset-0 w-full h-full opacity-100"
                      }`}
                      title={activeV1Clip ? `点击选中 V1 轨道片段「${activeV1Clip.name}」` : undefined}
                    />
                    {(v1Track?.clips.length || 0) > 0 && !activeV1Clip && (
                      <div className="absolute inset-0 bg-black/90 flex items-center justify-center z-10 pointer-events-none">
                        <span className="rounded border border-white/15 bg-black/70 px-3 py-1 font-mono text-xs text-slate-400">
                          ⬛ V1 空隙（当前时间无主视频片段 · 可用波纹删补缝）
                        </span>
                      </div>
                    )}
                    <div className="pointer-events-none absolute left-2 top-2 z-20 flex flex-wrap items-center gap-1.5">
                      <span className="rounded bg-black/75 border border-emerald-400/40 px-2 py-0.5 font-mono text-[10px] text-emerald-300">
                        {activeV1Clip
                          ? `🎬 V1 ${activeV1SourceTime.toFixed(2)}s`
                          : (v1Track?.clips.length || 0) > 0
                            ? "🎬 V1 空隙"
                            : `🎬 @${playheadSec.toFixed(2)}s`}
                      </span>
                      <span className="rounded bg-black/75 border border-sky-400/40 px-1.5 py-0.5 font-mono text-[10px] text-sky-200">
                        {effectiveAudioUrl && !a1Track?.muted ? "🔊 A1 人声" : !v1Track?.muted ? "🔊 原片音轨" : "🔇 静音"}
                      </span>
                    </div>
                  </>
                ) : null}

                {/* Offline fallback overlays only when RemotionMonitor is not active */}
                {!useRemotionMonitor &&
                  activeV2Clip &&
                  (activeV2MediaUrl ||
                    String((activeV2Clip.metadata as Record<string, unknown>)?.component_type || "") !== "clean_talk") && (() => {
                    const isV2Selected = selectedClip?.id === activeV2Clip.id;
                    const effX = isV2Selected ? coordX : activeV2Clip.rect.x;
                    const effY = isV2Selected ? coordY : activeV2Clip.rect.y;
                    const effW = isV2Selected ? coordW : activeV2Clip.rect.width;
                    const isDefaultFull = Math.abs(effX) < 0.01 && Math.abs(effY) < 0.01 && effW >= 0.95;
                    return (
                      <div
                        onPointerDown={(e) => startMonitorOverlayDrag(e, "move", activeV2Clip)}
                        style={
                          isDefaultFull
                            ? { left: "50%", top: "28%", width: "86%", transform: "translate(-50%, -50%)" }
                            : {
                                left: `${(effX + 0.5) * 100}%`,
                                top: `${(effY + 0.5) * 100}%`,
                                width: `${Math.max(20, Math.min(94, effW * 100))}%`,
                                transform: "translate(-50%, -50%)",
                              }
                        }
                        className={`absolute z-20 cursor-grab active:cursor-grabbing select-none rounded-lg transition-shadow ${
                          isV2Selected
                            ? "ring-2 ring-amber-300 shadow-[0_0_20px_rgba(251,191,36,0.35)]"
                            : "hover:ring-1 hover:ring-amber-300/70"
                        }`}
                        title="点击选中 V2 轨道对应片段，按住直接拖动位置"
                      >
                        {activeV2MediaUrl && (activeV2Clip.media_type === "image" || activeV2Clip.media_type === "video") ? (
                          <div className="w-full rounded-lg overflow-hidden border-2 border-amber-400/80 bg-slate-950/90 shadow-2xl">
                            {activeV2Clip.media_type === "video" ? (
                              <video
                                ref={v2VideoRef}
                                src={activeV2MediaUrl}
                                muted
                                playsInline
                                preload="auto"
                                className="w-full max-h-[180px] object-contain bg-black pointer-events-none"
                              />
                            ) : (
                              <img src={activeV2MediaUrl} alt={activeV2Clip.name} className="w-full max-h-[180px] object-contain bg-black pointer-events-none" />
                            )}
                            <div className="px-2 py-0.5 text-[10px] font-mono text-amber-200 bg-black/80 flex justify-between">
                              <span className="truncate">{activeV2Clip.media_type === "video" ? "🎞️" : "🖼️"} V2 {activeV2Clip.name}</span>
                              <span className="shrink-0 ml-2">{String((activeV2Clip.metadata as Record<string, unknown>)?.component_type || activeV2Clip.label)}</span>
                            </div>
                          </div>
                        ) : (
                          <div className="w-full rounded-md border border-amber-400/70 bg-slate-950/80 backdrop-blur-sm px-2.5 py-1.5 text-center shadow-xl">
                            <div className="text-[9px] font-mono uppercase tracking-wider text-amber-300">
                              V2 动效 · {String((activeV2Clip.metadata as Record<string, unknown>)?.component_type || activeV2Clip.label)}
                            </div>
                            <div className="text-xs font-bold text-white truncate">
                              {String((activeV2Clip.metadata as Record<string, unknown>)?.title || activeV2Clip.name)}
                            </div>
                          </div>
                        )}
                        {isV2Selected && (
                          <div
                            onPointerDown={(e) => startMonitorOverlayDrag(e, "resize", activeV2Clip)}
                            className="absolute -right-1.5 -bottom-1.5 h-3.5 w-3.5 rounded-sm bg-amber-400 border border-slate-950 cursor-nwse-resize z-30"
                            title="拖拽缩放 V2 叠加层宽度"
                          />
                        )}
                      </div>
                    );
                  })()}

                {/* Offline fallback V3 sticker */}
                {!useRemotionMonitor && activeV3Clip && (() => {
                  const isV3Selected = selectedClip?.id === activeV3Clip.id;
                  const effX = isV3Selected ? coordX : activeV3Clip.rect.x;
                  const effY = isV3Selected ? coordY : activeV3Clip.rect.y;
                  const effW = isV3Selected ? coordW : activeV3Clip.rect.width;
                  const isDefaultFull = Math.abs(effX) < 0.01 && Math.abs(effY) < 0.01 && effW >= 0.95;
                  return (
                    <div
                      onPointerDown={(e) => startMonitorOverlayDrag(e, "move", activeV3Clip)}
                      style={
                        isDefaultFull
                          ? { right: "12px", top: "40px" }
                          : {
                              left: `${(effX + 0.5) * 100}%`,
                              top: `${(effY + 0.5) * 100}%`,
                              width: activeV3StickerUrl ? `${Math.max(14, Math.min(60, effW * 100))}%` : undefined,
                              transform: "translate(-50%, -50%)",
                            }
                      }
                      className={`absolute z-30 cursor-grab active:cursor-grabbing select-none rounded transition-shadow ${
                        isV3Selected ? "ring-2 ring-rose-400 shadow-[0_0_16px_rgba(251,113,133,0.45)]" : "hover:ring-1 hover:ring-rose-300"
                      }`}
                      title="点击选中 V3 轨道贴纸/红章片段，按住拖动位置"
                    >
                      {activeV3StickerUrl ? (
                        <img
                          src={activeV3StickerUrl}
                          alt={activeV3Clip.name}
                          className="w-full h-auto max-h-28 object-contain drop-shadow-lg pointer-events-none"
                        />
                      ) : (
                        <div className="rounded bg-amber-400 text-slate-950 font-black text-xs px-2.5 py-1 shadow-lg border border-slate-950 whitespace-nowrap">
                          {String((activeV3Clip.metadata as Record<string, unknown>)?.text || activeV3Clip.name)}
                        </div>
                      )}
                      {isV3Selected && (
                        <div
                          onPointerDown={(e) => startMonitorOverlayDrag(e, "resize", activeV3Clip)}
                          className="absolute -right-1.5 -bottom-1.5 h-3 w-3 rounded-sm bg-rose-400 border border-slate-950 cursor-nwse-resize"
                          title="拖拽缩放贴纸大小"
                        />
                      )}
                    </div>
                  );
                })()}

                {/* Offline fallback V4 subtitle */}
                {!useRemotionMonitor && (activeV4Clip || activeRow?.subtitle) && (() => {
                  const isV4Selected = Boolean(activeV4Clip && selectedClip?.id === activeV4Clip.id);
                  return (
                    <div
                      onClick={(e) => {
                        if (activeV4Clip) {
                          e.stopPropagation();
                          selectClipAndReveal(activeV4Clip);
                        }
                      }}
                      className="absolute inset-x-3 bottom-3 z-30 flex justify-center pointer-events-auto"
                    >
                      <div
                        className={`rounded bg-black/80 px-3 py-1 text-center text-xs font-bold text-white shadow-lg max-w-[94%] line-clamp-2 cursor-pointer transition-all ${
                          isV4Selected
                            ? "border-2 border-violet-400 ring-2 ring-violet-400/40"
                            : "border border-white/15 hover:border-violet-300/70"
                        }`}
                        title={activeV4Clip ? "点击选中 V4 字幕轨道并在右侧直接改错别字" : undefined}
                      >
                        {String(
                          (activeV4Clip?.metadata as Record<string, unknown> | undefined)?.text ||
                            activeV4Clip?.name ||
                            activeRow?.subtitle ||
                            ""
                        )}
                      </div>
                    </div>
                  );
                })()}
                {showSafeZone && (
                  <div
                    className={`pointer-events-none absolute border-2 border-dashed rounded transition-colors z-20 ${
                      overlayCollidesFace
                        ? "border-rose-500 bg-rose-500/15"
                        : "border-emerald-400/70"
                    }`}
                    style={{
                      left: `${faceBox.x_min * 100}%`,
                      top: `${faceBox.y_min * 100}%`,
                      width: `${faceBox.width * 100}%`,
                      height: `${faceBox.height * 100}%`,
                    }}
                  >
                    <span
                      className={`absolute -top-5 left-0 px-1.5 py-0.5 rounded text-[10px] font-mono whitespace-nowrap ${
                        overlayCollidesFace
                          ? "bg-rose-600 text-white font-bold"
                          : "bg-black/80 text-emerald-400"
                      }`}
                    >
                      {overlayCollidesFace
                        ? "⚠ 警报：叠加层侵入说话人人脸！"
                        : `FACE SAFE ZONE (${faceBox.detected ? "动态探测" : "默认居中"})`}
                    </span>
                  </div>
                )}

                {!useRemotionMonitor && !effectiveVideoUrl && (
                  <div
                    className="w-[74%] rounded-md border-4 border-slate-950 p-4 shadow-2xl -rotate-1 pointer-events-none"
                    style={{ backgroundColor: palette?.accent || "#F5C518", color: "#0F172A" }}
                  >
                    <div className="text-[10px] font-mono font-bold tracking-widest border-b-2 border-slate-950 pb-1 mb-2 flex justify-between">
                      <span>#{activeRow?.row_id || 1} // {activeRow?.component_type || stylePreset}</span>
                      <span>@{playheadSec.toFixed(2)}s</span>
                    </div>
                    <div className="text-lg font-black leading-tight">{activeRow?.title || "AI 导演全自动剪辑"}</div>
                    <div className="mt-2 bg-white border-2 border-slate-950 px-2 py-1 text-[11px] font-bold line-clamp-2">
                      {activeRow?.subtitle || "尚未载入视频源，请先在「对标编排表」导入视频"}
                    </div>
                    {activeRow?.trigger_word && (
                      <div
                        className="inline-block mt-2 px-2.5 py-0.5 text-xs font-black text-white -rotate-2 border-2 border-white shadow"
                        style={{ backgroundColor: palette?.danger || "#E11D48" }}
                      >
                        {activeRow.trigger_word}
                      </div>
                    )}
                  </div>
                )}

                {!useRemotionMonitor && !effectiveVideoUrl && (
                  <div className="absolute left-3 bottom-12 w-36 h-24 rounded-lg border-2 border-amber-400 bg-slate-900/90 flex flex-col items-center justify-center text-[10px] font-mono text-fg-2 shadow-xl pointer-events-none">
                    <span className="text-accent font-bold">● ON AIR</span>
                    <span>{table.speaker_has_alpha ? "ALPHA 透明人像" : "SPEAKER PIP"}</span>
                  </div>
                )}
              </div>
            )}
          </div>

          {/* Transport + Live NLE Edit Toolbar (Play / Split / Ripple Delete / Magnet / Zoom / Shortcuts) */}
          <div className="h-10 border-t border-border bg-bg-1 px-3 flex items-center justify-between gap-2 overflow-x-auto">
            <div className="flex items-center gap-1.5 shrink-0">
              <Button
                size="icon-xs"
                variant="secondary"
                onClick={() => setIsPlaying((p) => !p)}
                title="播放 / 暂停 (Space)"
              >
                {isPlaying ? <Pause className="h-3 w-3" /> : <Play className="h-3 w-3" />}
              </Button>
              <Button size="icon-xs" variant="ghost" onClick={handleUndo} disabled={!project} title="撤销 (Cmd/Ctrl+Z)">
                <Undo2 className="h-3.5 w-3.5" />
              </Button>
              <Button size="icon-xs" variant="ghost" onClick={handleRedo} disabled={!project} title="重做 (Cmd/Ctrl+Shift+Z)">
                <Redo2 className="h-3.5 w-3.5" />
              </Button>
              <Button size="sm" variant="ghost" className="h-7 px-2 text-xs" onClick={handleSplitAtPlayhead} disabled={!selectedClip} title="在播放头处整数帧切分 (B / S)">
                <Scissors className="h-3.5 w-3.5" /> 切分
              </Button>
              <Button size="sm" variant="ghost" className="h-7 px-2 text-xs text-rose-400" onClick={() => void handleDeleteSelected(false)} disabled={!selectedClip} title="普通删除 (Del)">
                <Trash2 className="h-3.5 w-3.5" /> 删除
              </Button>
              <Button size="sm" variant="ghost" className="h-7 px-2 text-xs text-amber-300" onClick={() => void handleDeleteSelected(true)} disabled={!selectedClip} title="波纹删除：删后同轨右侧片段自动左移补缝 (Shift+Del)">
                ⚡ 波纹删
              </Button>
              <Button
                size="sm"
                variant={magnetSnap ? "secondary" : "ghost"}
                className={`h-7 px-2 text-xs ${magnetSnap ? "border border-cyan-400/60 bg-cyan-500/15 text-cyan-300" : "text-fg-3"}`}
                onClick={() => {
                  const next = !magnetSnap;
                  setMagnetSnap(next);
                  onToast(next ? "🧲 已开启时间轴磁吸对齐（含同轨防误重叠，按住 Alt 可临时微调）" : "已关闭时间轴磁吸");
                }}
                title="开启/关闭片段边缘磁吸与防重叠 (M，拖动按 Alt 微调)"
              >
                <Magnet className="h-3.5 w-3.5" /> {magnetSnap ? "磁吸: 开" : "磁吸: 关"}
              </Button>
              <div className="flex items-center gap-0.5 rounded border border-border bg-bg-2 px-1 h-7" title="时间轴缩放（也支持 Ctrl+滚轮 或 +/- 键）">
                <button
                  type="button"
                  onClick={() => setTimelineZoom((z) => Number(Math.max(0.5, z - 0.25).toFixed(2)))}
                  className="p-0.5 text-fg-3 hover:text-fg"
                >
                  <ZoomOut className="h-3 w-3" />
                </button>
                <span className="font-mono text-[10px] text-fg-2 px-1">{Math.round(timelineZoom * 100)}%</span>
                <button
                  type="button"
                  onClick={() => setTimelineZoom((z) => Number(Math.min(4.0, z + 0.25).toFixed(2)))}
                  className="p-0.5 text-fg-3 hover:text-fg"
                >
                  <ZoomIn className="h-3 w-3" />
                </button>
              </div>
              <span className="font-mono text-xs text-fg ml-1">
                {playheadSec.toFixed(2)}s / {totalSec.toFixed(1)}s
              </span>
            </div>
            <div className="flex items-center gap-1.5 shrink-0">
              <Button size="sm" variant="ghost" className="h-7 text-xs" onClick={handleSplitCompareExport} disabled={!!busy}>
                <Columns2 className="h-3.5 w-3.5" /> 左右对比
              </Button>
              <Button size="sm" variant="secondary" className="h-7 text-xs" onClick={handleExportMultiTrack} disabled={!!busy} title="FFmpeg 快速合成多轨视频与静态 ASS 字幕，适合粗剪核对节奏">
                <Film className="h-3.5 w-3.5" /> 粗剪预览 (FFmpeg)
              </Button>
              <Button size="sm" variant="default" className="h-7 text-xs bg-emerald-600 hover:bg-emerald-500 text-white" onClick={() => void handleSyncToRemotion()} disabled={!!busy} title="将多轨切割/删段/字幕精修一键同步进 Remotion 商业动效终渲（20 套动效 + 逐词弹跳字幕 + -16 LUFS 母带）">
                <Sparkles className="h-3.5 w-3.5" /> 去 Remotion 终渲
              </Button>
            </div>
          </div>
        </div>

        {/* Right Inspector Panel (290px) */}
        <div className="w-[290px] shrink-0 border-l border-border bg-bg-1 flex flex-col min-h-0">
          <div className="h-9 px-3 border-b border-border flex items-center justify-between">
            <span className="text-xs font-semibold text-fg">Inspector · 片段属性与避坑</span>
            <Button size="sm" variant="ghost" className="h-6 px-2 text-[11px] text-accent" onClick={handleSaveClipRect} disabled={!selectedClip}>
              <Save className="h-3 w-3" /> 保存坐标
            </Button>
          </div>

          <div className="flex-1 overflow-y-auto p-3 space-y-3.5">
            {selectedClip && (selectedClip.track_id === "V4" || selectedClip.track_id === "V3" || selectedClip.track_id === "V2") && (
              <div className="space-y-1.5 rounded-md border border-emerald-500/40 bg-emerald-500/5 p-2.5">
                <div className="flex items-center justify-between">
                  <span className="text-[11px] font-semibold text-emerald-300">
                    {selectedClip.track_id === "V4"
                      ? "✏️ V4 字幕正文精修（改错别字）"
                      : selectedClip.track_id === "V3"
                        ? "✏️ V3 关键词贴纸文案"
                        : "✏️ V2 镜头标题"}
                  </span>
                  <Badge variant="outline" className="font-mono text-[9px] px-1 py-0">
                    {selectedClip.start_sec.toFixed(1)}s-{selectedClip.end_sec.toFixed(1)}s
                  </Badge>
                </div>
                <textarea
                  value={clipTextDraft}
                  onChange={(e) => setClipTextDraft(e.target.value)}
                  onKeyDown={(e) => {
                    if ((e.metaKey || e.ctrlKey) && e.key === "Enter") {
                      e.preventDefault();
                      void handleSaveClipText();
                    }
                  }}
                  rows={selectedClip.track_id === "V4" ? 3 : 2}
                  placeholder="输入修改后的字幕或标题文案..."
                  className="w-full rounded border border-border bg-bg-2 px-2 py-1.5 text-xs text-fg focus:outline-none focus:border-emerald-400 resize-none"
                />
                <Button
                  size="sm"
                  className="h-7 w-full text-xs bg-emerald-600 hover:bg-emerald-500 text-white"
                  onClick={() => void handleSaveClipText()}
                  disabled={!project}
                >
                  <Save className="h-3 w-3" /> 保存{selectedClip.track_id === "V4" ? "字幕" : "文案"} (Ctrl+Enter)
                </Button>
                {selectedClip.track_id === "V2" && project && (
                  <div className="pt-2 mt-1 border-t border-emerald-500/25 grid grid-cols-2 gap-1.5">
                    <label className="text-[10px] text-fg-3">
                      动效组件
                      <select
                        value={String((selectedClip.metadata as Record<string, unknown>)?.component_type || "clean_talk")}
                        onChange={(e) => {
                          const nextComp = e.target.value;
                          void videolabApi
                            .updateClip(project.project_id, selectedClip.id, {
                              label: nextComp,
                              metadata: { ...(selectedClip.metadata || {}), component_type: nextComp },
                            })
                            .then((res) => {
                              onProjectChange(res.project);
                              onToast(`✨ 已切换镜头组件为 ${nextComp}，监视器已同步真画面`);
                            })
                            .catch((err) => onToast(`切换组件失败：${String(err)}`));
                        }}
                        className="mt-0.5 h-6 w-full rounded border border-border bg-bg-1 px-1 text-[10px] text-fg"
                      >
                        {[
                          ["clean_talk", "纯净口播"],
                          ["behind_head", "字在人后"],
                          ["typewriter_board", "打字机黑板"],
                          ["vs_split", "VS 对比卡片"],
                          ["broll_stage", "录屏/空镜舞台"],
                          ["chart_reveal", "柱状图动效"],
                          ["stat_counter", "巨型数字"],
                          ["diagram_flow", "流程图"],
                          ["checklist", "勾选清单"],
                          ["torn_paper_gallery", "撕纸画廊"],
                          ["magazine_collage", "杂志红章"],
                          ["chapter_impact", "整屏章节"],
                          ["spotlight_focus", "聚光概念卡"],
                          ["chat_bubble_flow", "对话气泡"],
                          ["code_diff_terminal", "代码终端"],
                          ["outro_cta", "结尾关注卡"],
                        ].map(([id, lbl]) => (
                          <option key={id} value={id}>{lbl}</option>
                        ))}
                      </select>
                    </label>
                    <label className="text-[10px] text-fg-3">
                      人像机位
                      <select
                        value={String((selectedClip.metadata as Record<string, unknown>)?.speaker_layout || "fullscreen")}
                        onChange={(e) => {
                          const nextLayout = e.target.value;
                          const nextShape =
                            nextLayout === "fullscreen"
                              ? table.speaker_has_alpha ? "cutout" : "full"
                              : table.speaker_has_alpha ? "cutout" : "rounded";
                          void videolabApi
                            .updateClip(project.project_id, selectedClip.id, {
                              metadata: {
                                ...(selectedClip.metadata || {}),
                                speaker_layout: nextLayout,
                                speaker_shape: nextShape,
                                speaker_x: nextLayout === "fullscreen" ? 50 : isPortraitCanvas ? 74 : 18,
                                speaker_y: nextLayout === "fullscreen" ? 50 : 62,
                                speaker_scale: nextLayout === "fullscreen" ? 1.04 : 0.42,
                              },
                            })
                            .then((res) => {
                              onProjectChange(res.project);
                              onToast(`🎥 已切换人像机位为 ${nextLayout}，监视器已同步`);
                            })
                            .catch((err) => onToast(`切换机位失败：${String(err)}`));
                        }}
                        className="mt-0.5 h-6 w-full rounded border border-border bg-bg-1 px-1 text-[10px] text-fg"
                      >
                        <option value="fullscreen">全屏主讲</option>
                        <option value="pip_bottom_left">左下画中画</option>
                        <option value="custom">侧边悬浮框</option>
                        <option value="hidden">隐藏人像</option>
                      </select>
                    </label>
                  </div>
                )}
              </div>
            )}
            {selectedClip && (
              <div className="space-y-2 rounded-md border border-border bg-bg-2/70 p-2.5">
                <div className="text-[11px] font-semibold text-fg-2 flex items-center justify-between">
                  <span>⏱ 精确起止时间 (秒)</span>
                  <span className="font-mono text-[10px] text-cyan-300">{selectedClip.track_id}</span>
                </div>
                <div className="grid grid-cols-2 gap-1.5">
                  <label className="text-[10px] text-fg-3">
                    开始 (s)
                    <Input
                      type="number"
                      step="0.1"
                      min="0"
                      value={clipStartDraft}
                      onChange={(e) => setClipStartDraft(e.target.value)}
                      className="h-6 mt-0.5 px-1.5 font-mono text-[11px] bg-bg-1 border-border"
                    />
                  </label>
                  <label className="text-[10px] text-fg-3">
                    时长 (s)
                    <Input
                      type="number"
                      step="0.1"
                      min="0.1"
                      value={clipDurDraft}
                      onChange={(e) => setClipDurDraft(e.target.value)}
                      className="h-6 mt-0.5 px-1.5 font-mono text-[11px] bg-bg-1 border-border"
                    />
                  </label>
                </div>
                <Button size="sm" variant="outline" className="h-6 w-full text-[11px]" onClick={() => void handleSaveClipTiming()} disabled={!project}>
                  应用精确时间
                </Button>
                {(selectedClip.media_type === "audio" || selectedClip.media_type === "video") && (
                  <div className="pt-1 border-t border-border/60 space-y-1">
                    <div className="flex items-center justify-between text-[10px] text-fg-3">
                      <span>🔊 片段音量</span>
                      <span className="font-mono text-fg">{Math.round(clipVolumeDraft * 100)}%</span>
                    </div>
                    <Slider
                      value={[clipVolumeDraft]}
                      min={0}
                      max={2}
                      step={0.05}
                      onValueChange={([v]) => setClipVolumeDraft(v)}
                      onValueCommit={([v]) => void handleSaveClipVolume(v)}
                    />
                  </div>
                )}
              </div>
            )}

            <div className="space-y-2">
              <div className="text-[11px] font-semibold text-fg-2">比例坐标系 [-0.5, 0.5] (松手自动保存)</div>
              {(
                [
                  { label: "X", key: "x" as const, val: coordX, set: setCoordX, min: -0.5, max: 0.5 },
                  { label: "Y", key: "y" as const, val: coordY, set: setCoordY, min: -0.5, max: 0.5 },
                  { label: "W", key: "width" as const, val: coordW, set: setCoordW, min: 0.1, max: 1.0 },
                  { label: "H", key: "height" as const, val: coordH, set: setCoordH, min: 0.1, max: 1.0 },
                ] as const
              ).map((item) => (
                <div key={item.label} className="grid grid-cols-[20px_1fr_58px] items-center gap-2">
                  <Label className="font-mono text-[11px] text-fg-3">{item.label}</Label>
                  <Slider
                    value={[item.val]}
                    min={item.min}
                    max={item.max}
                    step={0.05}
                    onValueChange={([v]) => item.set(v)}
                    onValueCommit={([v]) => {
                      if (project && selectedClip) {
                        void videolabApi
                          .updateClip(project.project_id, selectedClip.id, { [item.key]: v })
                          .then((res) => onProjectChange(res.project))
                          .catch(() => {});
                      }
                    }}
                  />
                  <Input
                    value={item.val.toFixed(2)}
                    readOnly
                    className="h-6 px-1 text-center font-mono text-[11px] bg-bg-2 border-border"
                  />
                </div>
              ))}
            </div>

            <div className="space-y-1.5 pt-2 border-t border-border">
              <div className="text-[11px] font-semibold text-fg-2">Vibe Motion 四质感选择 (写入选中片段)</div>
              <div className="grid grid-cols-2 gap-1.5">
                {(["2d_canvas", "spring_ui", "camera_3d", "shader_fx"] as MotionTexture[]).map((tex) => (
                  <button
                    key={tex}
                    type="button"
                    onClick={() => void handleSaveClipTexture(tex)}
                    className={`rounded border px-2 py-1.5 font-mono text-[11px] ${
                      inspectorTex === tex
                        ? "border-accent bg-selected text-accent font-semibold"
                        : "border-border bg-bg-2 text-fg-2 hover:bg-bg-3"
                    }`}
                  >
                    {tex}
                  </button>
                ))}
              </div>
            </div>

            <div className="space-y-2 pt-2 border-t border-border">
              <div className="flex items-center justify-between">
                <span className="text-xs text-fg-2 flex items-center gap-1.5">
                  <Volume2 className="h-3.5 w-3.5 text-accent" />
                  抽离纯净音轨到 A1
                </span>
                <Switch checked={separateAudio} onCheckedChange={setSeparateAudio} />
              </div>

              <div className="rounded-md border border-border bg-bg-2 p-2.5 space-y-1">
                <div className="flex items-center justify-between text-xs">
                  <span className="text-fg-2">当前选中片段</span>
                  <Badge variant="outline" className="font-mono text-[10px]">
                    {selectedClip ? selectedClip.track_id : "未选"}
                  </Badge>
                </div>
                <div className="text-[11px] text-fg-3 truncate">
                  {selectedClip
                    ? `${selectedClip.name} (${selectedClip.start_frame}f → ${selectedClip.end_frame}f)`
                    : "按住轨道片段可左右/跨轨拖动，拖左右边缘伸缩时长"}
                </div>
              </div>

              <Button size="sm" variant="outline" className="w-full" onClick={handlePreflightProject} disabled={!project}>
                <ShieldCheck className="h-3.5 w-3.5" />
                运行多轨避坑体检 ({preflight ? `${preflight.score}/100` : "就绪"})
              </Button>
              <Button size="sm" variant="ghost" className="w-full text-xs text-accent" onClick={() => onJumpMode("qa")}>
                打开关键帧视觉 QA 面板 →
              </Button>
            </div>
          </div>
        </div>
      </div>

      {/* Bottom Full-Width OpenReel 7-Track Timeline (Zoom / Waveform / Filmstrip / Magnetic Snap / Ripple) */}
      <div
        className="h-[37%] min-h-[215px] bg-tl-bg flex flex-col overflow-hidden"
        onWheel={(e) => {
          if (e.ctrlKey || e.metaKey) {
            e.preventDefault();
            const delta = e.deltaY < 0 ? 0.2 : -0.2;
            setTimelineZoom((z) => Number(Math.max(0.5, Math.min(4.0, z + delta)).toFixed(2)));
          }
        }}
      >
        <div ref={timelineTracksRef} className="flex-1 overflow-auto relative">
          <div
            style={{
              width: timelineZoom <= 1 ? "100%" : `calc(172px + (100% - 172px) * ${timelineZoom})`,
              minWidth: "100%",
            }}
            className="relative flex flex-col"
          >
            {/* Sticky Ruler Row */}
            <div className="h-8 border-b border-border bg-bg-1 flex items-center sticky top-0 z-30">
              <div className="w-[172px] shrink-0 h-full px-3 border-r border-border bg-bg-1 sticky left-0 z-40 flex items-center justify-between text-[11px] font-mono text-fg-3">
                <span>7 轨时间轴</span>
                <span className="text-cyan-300">{Math.round(timelineZoom * 100)}%</span>
              </div>
              <div
                ref={rulerLaneRef}
                className="relative flex-1 h-full cursor-ew-resize select-none"
                title="按住左右拖动时间线指针（支持任意轨道空白处拖拉）"
                onPointerDown={(e) => startPlayheadScrub(e, e.currentTarget)}
              >
                {Array.from({ length: Math.max(7, Math.ceil(totalSec * timelineZoom)) }).map((_, i, arr) => (
                  <div
                    key={i}
                    className="pointer-events-none absolute top-0 bottom-0 border-l border-border/70 pl-1 pt-1 font-mono text-[10px] text-fg-muted"
                    style={{ left: `${(i / Math.max(1, arr.length - 1)) * 100}%` }}
                  >
                    {((i / Math.max(1, arr.length - 1)) * totalSec).toFixed(1)}s
                  </div>
                ))}
                {table.rows.map((r) => (
                  <div
                    key={r.row_id}
                    title={`关键词卡点「${r.trigger_word}」@${r.trigger_time.toFixed(2)}s`}
                    onPointerDown={(e) => {
                      e.stopPropagation();
                      setIsPlaying(false);
                      setPlayheadSec(Number(Math.max(0, Math.min(totalSec, r.trigger_time)).toFixed(2)));
                    }}
                    className="absolute bottom-1 w-2.5 h-2.5 bg-amber-400 rotate-45 -translate-x-1/2 shadow cursor-pointer hover:scale-125 transition-transform"
                    style={{ left: `${Math.min(98, (r.trigger_time / Math.max(0.5, totalSec)) * 100)}%` }}
                  />
                ))}
                {/* Draggable Playhead Cap Handle on Ruler */}
                <div
                  onPointerDown={(e) => startPlayheadScrub(e, rulerLaneRef.current)}
                  className="absolute top-0 bottom-0 -translate-x-1/2 w-5 flex flex-col items-center cursor-ew-resize z-30 group"
                  style={{ left: `${Math.max(0, Math.min(100, (playheadSec / totalSec) * 100))}%` }}
                  title={`当前时间线 ${playheadSec.toFixed(2)}s（按住左右拖动）`}
                >
                  <div
                    className={`w-3.5 h-3.5 rounded-b-md bg-rose-500 border border-white/80 shadow transition-transform ${
                      isScrubbing ? "scale-125 bg-rose-400" : "group-hover:scale-110"
                    }`}
                  />
                  <div className="w-0.5 flex-1 bg-rose-500" />
                  {isScrubbing && (
                    <span className="pointer-events-none absolute -top-0.5 left-4 whitespace-nowrap rounded bg-rose-500 px-1.5 py-0.5 font-mono text-[10px] font-bold text-white shadow">
                      {playheadSec.toFixed(2)}s
                    </span>
                  )}
                </div>
                {snapGuide && (
                  <div
                    className="pointer-events-none absolute top-0 bottom-0 z-20"
                    style={{ left: `${Math.max(0, Math.min(99.5, (snapGuide.sec / totalSec) * 100))}%` }}
                  >
                    <div className={`w-0.5 h-full ${snapGuide.isDock ? "bg-amber-300 shadow-[0_0_8px_rgba(252,211,77,0.9)]" : "bg-cyan-300 shadow-[0_0_8px_rgba(103,232,249,0.9)]"}`} />
                    <span
                      className={`absolute top-0.5 left-1.5 whitespace-nowrap rounded px-1.5 py-0.5 font-mono text-[10px] font-bold shadow ${
                        snapGuide.isDock ? "bg-amber-400 text-slate-950" : "bg-cyan-400 text-slate-950"
                      }`}
                    >
                      🧲 {snapGuide.sec.toFixed(2)}s · {snapGuide.reason}
                    </span>
                  </div>
                )}
              </div>
            </div>

            {/* 7 Track Rows */}
            <div className="relative">
              {(() => {
                const tracks = project?.tracks || [
                  { id: "V1", kind: "video", role: "主口播", muted: false, clips: [] },
                  { id: "V2", kind: "video", role: "B-roll/动效", muted: false, clips: [] },
                  { id: "V3", kind: "video", role: "贴纸/红章", muted: false, clips: [] },
                  { id: "V4", kind: "video", role: "双语字幕", muted: false, clips: [] },
                  { id: "A1", kind: "audio", role: "纯净分离人声", muted: false, clips: [] },
                  { id: "A2", kind: "audio", role: "卡点音效", muted: false, clips: [] },
                  { id: "A3", kind: "audio", role: "BGM 自动避让", muted: false, clips: [] },
                ];
                const draggedOrigClip = dragPreview
                  ? allClips.find((c) => c.id === dragPreview.clipId) || null
                  : null;
                return tracks.map((tr) => {
                  const isDropHighlight = dragPreview && dragPreview.trackId === tr.id;
                  const isAudioWaveTrack = tr.id === "A1" || tr.id === "A3";
                  const isFilmstripTrack = tr.id === "V1";
                  // Render dragged clip live inside its target track row while dragging across tracks
                  const visibleClips = tr.clips.filter(
                    (cl) => !(dragPreview && dragPreview.clipId === cl.id && dragPreview.trackId !== tr.id)
                  );
                  if (
                    dragPreview &&
                    draggedOrigClip &&
                    dragPreview.trackId === tr.id &&
                    draggedOrigClip.track_id !== tr.id
                  ) {
                    visibleClips.push(draggedOrigClip);
                  }
                  return (
                    <div
                      key={tr.id}
                      data-track-id={tr.id}
                      className={`h-9 border-b border-border/60 flex items-center ${
                        isDropHighlight ? "bg-emerald-500/10" : "bg-track-bg"
                      }`}
                    >
                      <div className="w-[172px] shrink-0 h-full px-2 border-r border-border bg-bg-1 sticky left-0 z-20 flex items-center justify-between gap-1 text-[11px]">
                        <span className={`font-mono font-bold ${tr.muted ? "text-fg-3 line-through" : "text-fg-2"}`}>{tr.id}</span>
                        <span className={`truncate flex-1 ml-1 ${tr.muted ? "text-fg-3/60" : "text-fg-3"}`}>{tr.role}</span>
                        <button
                          type="button"
                          onClick={() => void handleToggleTrackLock(tr.id, !("locked" in tr && tr.locked))}
                          disabled={!project}
                          className={`rounded px-1 py-0.5 text-[10px] shrink-0 ${
                            "locked" in tr && tr.locked ? "bg-amber-500/20 text-amber-300" : "text-fg-3 hover:bg-bg-2 hover:text-fg"
                          }`}
                          title={"locked" in tr && tr.locked ? "解锁此轨道" : "锁定此轨道防止误操作"}
                        >
                          {"locked" in tr && tr.locked ? "🔒" : "🔓"}
                        </button>
                        <button
                          type="button"
                          onClick={() => void handleToggleTrackMute(tr.id, !tr.muted)}
                          disabled={!project}
                          className={`rounded px-1 py-0.5 text-[10px] shrink-0 ${
                            tr.muted ? "bg-rose-500/20 text-rose-300" : "text-fg-3 hover:bg-bg-2 hover:text-fg"
                          }`}
                          title={tr.kind === "audio" ? (tr.muted ? "取消静音" : "静音此音轨") : (tr.muted ? "显示此画面轨" : "隐藏此画面轨")}
                        >
                          {tr.kind === "audio" ? (tr.muted ? "🔇" : "🔊") : tr.muted ? "🚫" : "👁"}
                        </button>
                      </div>
                      <div
                        data-track-lane
                        className="relative flex-1 h-full cursor-crosshair"
                        onPointerDown={(e) => startPlayheadScrub(e, e.currentTarget)}
                      >
                        {visibleClips.map((cl) => {
                          const live = dragPreview && dragPreview.clipId === cl.id ? dragPreview : null;
                          const sSec = live ? live.startSec : cl.start_sec;
                          const eSec = live ? live.endSec : cl.end_sec;
                          const leftPct = Math.max(0, Math.min(99, (sSec / totalSec) * 100));
                          const widthPct = Math.max(2.5, ((eSec - sSec) / totalSec) * 100);
                          const isSel = selectedClip?.id === cl.id;
                          const isSnappedLive = Boolean(live && snapGuide);
                          const barCount = Math.min(48, Math.max(12, Math.round(widthPct * 0.7)));
                          const showResizeHandles = widthPct >= 3.5 || isSel;
                          return (
                            <div
                              key={cl.id}
                              data-clip-id={cl.id}
                              onPointerDown={(e) => startClipDrag(e, cl, "move")}
                              style={{ left: `${leftPct}%`, width: `${Math.min(100 - leftPct, widthPct)}%` }}
                              className={`group absolute top-1 bottom-1 rounded border overflow-hidden px-2 text-left text-[11px] font-medium text-white truncate flex items-center cursor-grab active:cursor-grabbing select-none ${
                                TRACK_COLORS[tr.id] || "bg-sky-500/80 border-sky-300"
                              } ${isSnappedLive ? "ring-2 ring-amber-300 z-20" : isSel ? "ring-2 ring-white z-10" : ""}`}
                              title="拖动对齐(自动磁吸，Alt微调) · B切分 · Del删除 · Shift+Del波纹删"
                            >
                              {/* V1 Filmstrip Thumbnails */}
                              {isFilmstripTrack && filmstripFrames.length > 0 && (
                                <div className="pointer-events-none absolute inset-0 flex opacity-45">
                                  {filmstripFrames.map((src, idx) => (
                                    <img key={idx} src={src} alt="" className="h-full flex-1 object-cover border-r border-black/30" />
                                  ))}
                                </div>
                              )}
                              {/* A1/A3 Audio Waveform Bars */}
                              {isAudioWaveTrack && (
                                <div className="pointer-events-none absolute inset-x-1 inset-y-0.5 flex items-center gap-[1px] opacity-45">
                                  {Array.from({ length: barCount }).map((_, idx) => {
                                    const p = waveformPeaks[Math.floor((idx / barCount) * waveformPeaks.length)] || 0.35;
                                    return (
                                      <span
                                        key={idx}
                                        className="flex-1 rounded-sm bg-white/85"
                                        style={{ height: `${Math.max(16, Math.round(p * 95))}%` }}
                                      />
                                    );
                                  })}
                                </div>
                              )}
                              {showResizeHandles && (
                                <div
                                  onPointerDown={(e) => startClipDrag(e, cl, "resize-l")}
                                  className="absolute left-0 top-0 bottom-0 w-2 cursor-ew-resize bg-white/0 group-hover:bg-white/60 rounded-l z-10"
                                />
                              )}
                              <span className="relative z-10 truncate pointer-events-none drop-shadow">{cl.name}</span>
                              {showResizeHandles && (
                                <div
                                  onPointerDown={(e) => startClipDrag(e, cl, "resize-r")}
                                  className="absolute right-0 top-0 bottom-0 w-2 cursor-ew-resize bg-white/0 group-hover:bg-white/60 rounded-r z-10"
                                />
                              )}
                            </div>
                          );
                        })}
                        {visibleClips.length === 0 && tr.id === "V2" &&
                          table.rows.map((r) => {
                            const leftPct = (r.start / totalSec) * 100;
                            const widthPct = Math.max(4, ((r.end - r.start) / totalSec) * 100);
                            return (
                              <div
                                key={r.row_id}
                                title={`编排表预览：${r.title} (${r.start.toFixed(1)}s–${r.end.toFixed(1)}s)，点击定位时间线`}
                                onPointerDown={(e) => {
                                  e.stopPropagation();
                                  setIsPlaying(false);
                                  setPlayheadSec(Number(r.start.toFixed(2)));
                                }}
                                style={{ left: `${leftPct}%`, width: `${Math.min(100 - leftPct, widthPct)}%` }}
                                className="absolute top-1 bottom-1 rounded border border-amber-400/50 bg-amber-500/35 px-1.5 text-[10px] text-amber-100 truncate flex items-center cursor-pointer hover:bg-amber-500/50"
                              >
                                {r.component_type}
                              </div>
                            );
                          })}
                        {visibleClips.length === 0 && tr.id === "A2" &&
                          table.rows.map((r) => (
                            <div
                              key={r.row_id}
                              title={`${r.sfx} @${r.trigger_time}s`}
                              onPointerDown={(e) => {
                                e.stopPropagation();
                                setIsPlaying(false);
                                setPlayheadSec(Number(r.trigger_time.toFixed(2)));
                              }}
                              style={{ left: `${Math.min(97, (r.trigger_time / totalSec) * 100)}%` }}
                              className="absolute top-1.5 bottom-1.5 w-2 rounded-sm bg-cyan-400 cursor-pointer"
                            />
                          ))}
                      </div>
                    </div>
                  );
                });
              })()}

              {/* Full-Height Interactive Playhead Line & Magnetic Snap Guide */}
              <div className="pointer-events-none absolute top-0 bottom-0 left-[172px] right-0 z-20">
                <div
                  onPointerDown={(e) => startPlayheadScrub(e, rulerLaneRef.current)}
                  className="pointer-events-auto absolute top-0 bottom-0 -translate-x-1/2 w-3.5 flex justify-center cursor-ew-resize group"
                  style={{ left: `${Math.max(0, Math.min(100, (playheadSec / totalSec) * 100))}%` }}
                  title={`按住左右拖动时间线 (${playheadSec.toFixed(2)}s)`}
                >
                  <div
                    className={`w-0.5 h-full transition-colors ${
                      isScrubbing ? "bg-rose-400 shadow-[0_0_8px_rgba(251,113,133,0.95)]" : "bg-rose-500/85 group-hover:bg-rose-400"
                    }`}
                  />
                </div>
                {snapGuide && (
                  <div
                    className={`absolute top-0 bottom-0 w-0.5 ${
                      snapGuide.isDock
                        ? "bg-amber-300 shadow-[0_0_10px_rgba(252,211,77,0.95)]"
                        : "bg-cyan-300 shadow-[0_0_10px_rgba(103,232,249,0.95)]"
                    }`}
                    style={{ left: `${Math.max(0, Math.min(99.5, (snapGuide.sec / totalSec) * 100))}%` }}
                  />
                )}
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};
