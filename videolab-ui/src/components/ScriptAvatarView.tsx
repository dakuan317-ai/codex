import React, { useEffect, useRef, useState } from "react";
import {
  AudioLines,
  BookmarkPlus,
  CheckCircle2,
  Clapperboard,
  Lock,
  RefreshCw,
  ShieldAlert,
  Sparkles,
  Trash2,
  Unlock,
  Upload,
  UserCheck,
  Wand2,
} from "lucide-react";
import { Badge } from "./ui/badge";
import { Button } from "./ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "./ui/card";
import { Input } from "./ui/input";
import { Label } from "./ui/label";
import { Switch } from "./ui/switch";
import type {
  AvatarProfile,
  BridgedMedia,
  CostEstimate,
  ScriptDraft,
  ScriptSegment,
  StylePresetId,
  TimelineProject,
  VendorSkillInfo,
  VideoLabSettingsInfo,
  VisualPlanningTable,
} from "../types";
import { videolabApi } from "../api";

interface Props {
  stylePreset: StylePresetId;
  settingsInfo: VideoLabSettingsInfo | null;
  onOpenSettings: () => void;
  onImportedToNle: (project: TimelineProject, table: VisualPlanningTable, bridgedMedia?: BridgedMedia) => void;
  onToast: (msg: string) => void;
}

const ROLE_COLORS: Record<ScriptSegment["role"], string> = {
  hook: "bg-rose-500/20 text-rose-300 border-rose-500/40",
  pain: "bg-amber-500/20 text-amber-300 border-amber-500/40",
  insight: "bg-cyan-500/20 text-cyan-300 border-cyan-500/40",
  proof: "bg-emerald-500/20 text-emerald-300 border-emerald-500/40",
  cta: "bg-violet-500/20 text-violet-300 border-violet-500/40",
};

export const ScriptAvatarView: React.FC<Props> = ({
  stylePreset,
  settingsInfo,
  onOpenSettings,
  onImportedToNle,
  onToast,
}) => {
  const [vendorSkills, setVendorSkills] = useState<VendorSkillInfo[]>([]);
  const [profiles, setProfiles] = useState<AvatarProfile[]>([]);
  const [draftHistory, setDraftHistory] = useState<ScriptDraft[]>([]);
  const [profileName, setProfileName] = useState("我的默认数字人");
  const [idea, setIdea] = useState("为什么大家用 AI 做口播视频还是像广告机器人？3 步用真实口语 + fal.ai 数字人做出杂志质感成片");
  const [persona, setPersona] = useState("干货拆解");
  const [targetDur, setTargetDur] = useState(45);
  const [aspect, setAspect] = useState<"9:16" | "16:9">("9:16");
  const [refCopy, setRefCopy] = useState("");
  const [ledger, setLedger] = useState<{ today_spent_usd: number; daily_budget_usd: number } | null>(null);

  const [draft, setDraft] = useState<ScriptDraft | null>(null);
  const [cost, setCost] = useState<CostEstimate | null>(null);
  const [audioUrl, setAudioUrl] = useState("");
  const [avatarUrl, setAvatarUrl] = useState("");

  // Step 3 Voice params
  const [ttsProvider, setTtsProvider] = useState<string>("auto");
  const [voiceId, setVoiceId] = useState<string>("");
  const [speed, setSpeed] = useState<number>(1.0);

  // Step 4 Digital Human params (fal.ai primary) + async progress state
  const [avatarProvider, setAvatarProvider] = useState<string>("fal_omnihuman");
  const [portraitImage, setPortraitImage] = useState<string>("");
  const [baseVideo, setBaseVideo] = useState<string>("");
  const [heygenAvatarId, setHeygenAvatarId] = useState<string>("");
  const [greenScreen, setGreenScreen] = useState<boolean>(true);
  const [avatarProgress, setAvatarProgress] = useState<{
    running: boolean;
    progress: number;
    step: string;
    segDone: number;
    segTotal: number;
  }>({ running: false, progress: 0, step: "", segDone: 0, segTotal: 1 });
  const [busy, setBusy] = useState<string>("");

  const portraitUploadRef = useRef<HTMLInputElement | null>(null);
  const baseVideoUploadRef = useRef<HTMLInputElement | null>(null);
  const voiceCloneUploadRef = useRef<HTMLInputElement | null>(null);
  const pollTimerRef = useRef<number | null>(null);
  const activeDraftIdRef = useRef<string>("");
  const settingsInitializedRef = useRef(false);

  const syncDraftState = (next: ScriptDraft | null) => {
    activeDraftIdRef.current = next?.draft_id || "";
    setDraft(next);
    if (next) {
      setDraftHistory((prev) => [next, ...prev.filter((d) => d.draft_id !== next.draft_id)]);
    }
  };

  const refreshLedger = () => {
    void videolabApi
      .getOpsLedger()
      .then((lg) => setLedger({ today_spent_usd: lg.today_spent_usd, daily_budget_usd: lg.daily_budget_usd }))
      .catch(() => {});
  };

  const startPollingAvatarJob = (draftId: string) => {
    if (pollTimerRef.current) window.clearInterval(pollTimerRef.current);
    let consecutiveErrors = 0;
    const pollOnce = async () => {
      try {
        const st = await videolabApi.getAvatarJobStatus(draftId);
        consecutiveErrors = 0;
        // Always update history cache, but only mutate active UI if user is still viewing this draft!
        setDraftHistory((prev) => [st.draft, ...prev.filter((d) => d.draft_id !== st.draft.draft_id)]);
        if (activeDraftIdRef.current && activeDraftIdRef.current !== draftId) {
          if (st.status !== "running" && pollTimerRef.current) {
            window.clearInterval(pollTimerRef.current);
            pollTimerRef.current = null;
          }
          return;
        }
        setDraft(st.draft);
        setAvatarProgress({
          running: st.status === "running",
          progress: st.progress,
          step: st.current_step || "正在渲染...",
          segDone: st.seg_done,
          segTotal: st.seg_total,
        });
        if (st.status === "completed") {
          if (pollTimerRef.current) window.clearInterval(pollTimerRef.current);
          pollTimerRef.current = null;
          setBusy("");
          refreshLedger();
          if (st.avatar_url) setAvatarUrl(`${st.avatar_url}?t=${Date.now()}`);
          onToast(
            st.fallback_reason
              ? `数字人完成 (${st.seg_total}段 · ${st.fallback_reason})`
              : `🎬 fal.ai 数字人全部 ${st.seg_total} 段渲染并拼接完成！`
          );
        } else if (st.status === "failed" || st.status === "canceled" || st.status === "interrupted") {
          if (pollTimerRef.current) window.clearInterval(pollTimerRef.current);
          pollTimerRef.current = null;
          setBusy("");
          refreshLedger();
          onToast(`数字人任务状态 (${st.status})：${st.error || st.current_step}`);
        }
      } catch (err) {
        consecutiveErrors += 1;
        if (consecutiveErrors >= 5) {
          if (pollTimerRef.current) window.clearInterval(pollTimerRef.current);
          pollTimerRef.current = null;
          setBusy("");
          setAvatarProgress((prev) => ({ ...prev, running: false, step: `轮询连接中断：${String(err)}` }));
          onToast(`数字人进度轮询失败：${String(err)}`);
        }
      }
    };
    void pollOnce();
    pollTimerRef.current = window.setInterval(() => void pollOnce(), 1200);
  };

  const selectHistoricalDraft = (d: ScriptDraft) => {
    if (pollTimerRef.current) {
      window.clearInterval(pollTimerRef.current);
      pollTimerRef.current = null;
    }
    setBusy("");
    activeDraftIdRef.current = d.draft_id;
    setDraft(d);
    setIdea(d.idea || "");
    setPersona(d.persona || "干货拆解");
    setTargetDur(d.target_duration_sec || 45);
    if (d.aspect === "9:16" || d.aspect === "16:9") setAspect(d.aspect);
    setAudioUrl(d.audio_path ? `/api/videolab/script/${d.draft_id}/media/audio?t=${Date.now()}` : "");
    setAvatarUrl(d.avatar_video_path ? `/api/videolab/script/${d.draft_id}/media/avatar?t=${Date.now()}` : "");
    const job = (d.avatar_job || {}) as Record<string, unknown>;
    if (d.status === "avatar_rendering" || job.status === "running") {
      setBusy("avatar");
      setAvatarProgress({
        running: true,
        progress: Number(job.progress || 15),
        step: String(job.current_step || "正在恢复后台数字人任务进度..."),
        segDone: Number(job.seg_done || 0),
        segTotal: Number(job.seg_total || 1),
      });
      startPollingAvatarJob(d.draft_id);
    } else if (d.avatar_video_path) {
      setAvatarProgress({
        running: false,
        progress: 100,
        step: String(job.current_step || "数字人成片已就绪"),
        segDone: d.avatar_segments?.length || 1,
        segTotal: d.avatar_segments?.length || 1,
      });
    } else {
      setAvatarProgress({ running: false, progress: 0, step: "", segDone: 0, segTotal: 1 });
    }
  };

  useEffect(() => {
    void videolabApi
      .listVendorSkills()
      .then((res) => setVendorSkills(res.skills || []))
      .catch(() => {});
    void videolabApi
      .listAvatarProfiles()
      .then((res) => setProfiles(res.profiles || []))
      .catch(() => {});
    refreshLedger();
    void videolabApi
      .listScriptDrafts()
      .then((res) => {
        const list = res.drafts || [];
        setDraftHistory(list);
        if (list.length > 0) {
          selectHistoricalDraft(list[0]);
        }
      })
      .catch(() => {});
    return () => {
      if (pollTimerRef.current) window.clearInterval(pollTimerRef.current);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Initialize provider/voice defaults ONLY ONCE when settings load — never snap back user edits on keystrokes!
  useEffect(() => {
    if (!settingsInfo || settingsInitializedRef.current) return;
    settingsInitializedRef.current = true;
    if (settingsInfo.avatar_provider) setAvatarProvider(settingsInfo.avatar_provider);
    if (settingsInfo.minimax_voice_id) setVoiceId(settingsInfo.minimax_voice_id);
    if (settingsInfo.heygen_avatar_id) setHeygenAvatarId(settingsInfo.heygen_avatar_id);
  }, [settingsInfo]);

  const isLocked = draft != null && draft.status !== "draft";

  const handleUploadAsset = async (file: File | undefined, kind: "portrait" | "base_video") => {
    if (!file) return;
    setBusy(`upload_${kind}`);
    try {
      const up = await videolabApi.uploadMedia(file);
      if (kind === "portrait") {
        setPortraitImage(up.path);
        onToast(`📷 已上传参考半身照：${file.name}`);
      } else {
        setBaseVideo(up.path);
        onToast(`🎥 已上传数字人底片视频：${file.name}`);
      }
    } catch (e) {
      onToast(`上传失败：${String(e)}`);
    } finally {
      setBusy("");
    }
  };

  const handleCloneVoiceSample = async (file: File | undefined) => {
    if (!file) return;
    setBusy("clone_voice");
    try {
      const up = await videolabApi.uploadMedia(file);
      const res = await videolabApi.cloneVoice(up.path, voiceId.trim());
      setVoiceId(res.voice_id);
      onToast(
        res.fallback_reason
          ? `🎙 音色 ID 已登记 (${res.voice_id})：${res.fallback_reason}`
          : `🎙 MiniMax 声音克隆完成！专属 Voice ID：${res.voice_id}`
      );
    } catch (e) {
      onToast(`音色克隆失败：${String(e)}`);
    } finally {
      setBusy("");
    }
  };

  const handleSaveProfile = async () => {
    setBusy("save_profile");
    try {
      const res = await videolabApi.saveAvatarProfile({
        name: profileName.trim() || "我的数字人分身",
        provider: avatarProvider,
        portrait_image: portraitImage.trim(),
        base_video: baseVideo.trim(),
        heygen_avatar_id: heygenAvatarId.trim(),
        voice_id: voiceId.trim(),
        green_screen: greenScreen,
      });
      setProfiles(res.profiles);
      onToast(`✅ 已保存数字人形象档案「${res.profile.name}」，下次一键选用`);
    } catch (e) {
      onToast(`保存形象失败：${String(e)}`);
    } finally {
      setBusy("");
    }
  };

  const handleApplyProfile = (p: AvatarProfile) => {
    setProfileName(p.name);
    setAvatarProvider(p.provider || "fal_omnihuman");
    setPortraitImage(p.portrait_image || "");
    setBaseVideo(p.base_video || "");
    setHeygenAvatarId(p.heygen_avatar_id || "");
    if (p.voice_id) setVoiceId(p.voice_id);
    setGreenScreen(p.green_screen !== false);
    onToast(`已加载数字人形象「${p.name}」(${p.provider})`);
  };

  const handleDeleteProfile = async (pid: string) => {
    try {
      const res = await videolabApi.deleteAvatarProfile(pid);
      setProfiles(res.profiles);
      onToast("已移除该数字人形象档案");
    } catch (e) {
      onToast(`删除失败：${String(e)}`);
    }
  };

  const handleGenerateScript = async () => {
    if (!idea.trim()) {
      onToast("请先输入你的视频创意或主题");
      return;
    }
    setBusy("gen");
    try {
      const res = await videolabApi.generateScriptDraft({
        idea: idea.trim(),
        target_duration_sec: targetDur,
        persona,
        aspect,
        reference_copy: refCopy.trim(),
      });
      syncDraftState(res.draft);
      setCost(res.cost_estimate);
      setAudioUrl("");
      setAvatarUrl("");
      setAvatarProgress({ running: false, progress: 0, step: "", segDone: 0, segTotal: 1 });
      onToast(`已按花叔爆款 Skill 生成 ${res.draft.segments.length} 段结构化口播稿，请人工审阅修改`);
    } catch (e) {
      onToast(`生成口播稿失败：${String(e)}`);
    } finally {
      setBusy("");
    }
  };

  const handleEditSegText = (segId: string, text: string) => {
    if (!draft || isLocked) return;
    syncDraftState({
      ...draft,
      segments: draft.segments.map((s) => (s.seg_id === segId ? { ...s, text } : s)),
    });
  };

  const handleSaveManualEdits = async () => {
    if (!draft || isLocked) return;
    setBusy("save");
    try {
      const res = await videolabApi.updateScriptSegments(draft.draft_id, draft.segments, draft.title);
      syncDraftState(res.draft);
      setCost(res.cost_estimate);
      onToast(`已保存人工修订（v${res.draft.version}）`);
    } catch (e) {
      onToast(`保存修改失败：${String(e)}`);
    } finally {
      setBusy("");
    }
  };

  const handlePolishSegment = async (segId: string) => {
    if (!draft || isLocked) return;
    setBusy(`polish_${segId}`);
    try {
      await videolabApi.updateScriptSegments(draft.draft_id, draft.segments, draft.title);
      const res = await videolabApi.polishScriptSegment(draft.draft_id, segId);
      syncDraftState(res.draft);
      onToast("已按 huashu-script-polish 去 AI 味润色该段");
    } catch (e) {
      onToast(`润色失败：${String(e)}`);
    } finally {
      setBusy("");
    }
  };

  const handleProofread = async () => {
    if (!draft) return;
    setBusy("proofread");
    try {
      if (!isLocked) {
        await videolabApi.updateScriptSegments(draft.draft_id, draft.segments, draft.title);
      }
      const res = await videolabApi.proofreadScriptDraft(draft.draft_id);
      syncDraftState(res.draft);
      onToast(
        res.issues.length === 0
          ? "huashu-proofreading 三遍审校通过：0 违禁词、0 AI 套话！"
          : `发现 ${res.issues.length} 处违禁词/书面腔/气口提示，请按建议微调`
      );
    } catch (e) {
      onToast(`审校失败：${String(e)}`);
    } finally {
      setBusy("");
    }
  };

  const handleToggleApprove = async (approved: boolean) => {
    if (!draft) return;
    setBusy("approve");
    try {
      if (approved && !isLocked) {
        await videolabApi.updateScriptSegments(draft.draft_id, draft.segments, draft.title);
      }
      const res = await videolabApi.approveScriptDraft(draft.draft_id, approved);
      syncDraftState(res.draft);
      setCost(res.cost_estimate);
      onToast(
        approved
          ? "✅ 口播稿已终审锁定！现在可以安全进入第 3 步合成配音试听"
          : "🔓 已解锁口播稿，可以继续人工修改文案"
      );
    } catch (e) {
      onToast(`审核门禁切换失败：${String(e)}`);
    } finally {
      setBusy("");
    }
  };

  const handleSynthesizeVoice = async () => {
    if (!draft) return;
    setBusy("tts");
    try {
      const res = await videolabApi.synthesizeDraftVoice(draft.draft_id, {
        provider: ttsProvider,
        voice_id: voiceId.trim(),
        speed,
      });
      syncDraftState(res.draft);
      setAudioUrl(res.audio_url ? `${res.audio_url}?t=${Date.now()}` : "");
      onToast(
        res.fallback_reason
          ? `配音完成 (${res.duration_sec}s · ${res.fallback_reason})`
          : `🎙 配音试听就绪（${res.provider_used} · ${res.duration_sec}s），请先听满意再生成数字人`
      );
    } catch (e) {
      onToast(`配音合成失败：${String(e)}`);
    } finally {
      setBusy("");
    }
  };

  const handleGenerateAvatar = async () => {
    if (!draft) return;
    if (pollTimerRef.current) window.clearInterval(pollTimerRef.current);
    setBusy("avatar");
    setAvatarProgress({ running: true, progress: 8, step: "已提交后台异步队列（超 25 秒自动分段防漂移）...", segDone: 0, segTotal: 1 });
    try {
      const startRes = await videolabApi.generateDigitalHumanAsync(draft.draft_id, {
        provider: avatarProvider,
        portrait_image: portraitImage.trim(),
        base_video: baseVideo.trim(),
        heygen_avatar_id: heygenAvatarId.trim(),
        green_screen: greenScreen,
        max_chunk_sec: 25.0,
      });
      syncDraftState(startRes.draft);

      if (startRes.status === "completed") {
        setAvatarProgress({ running: false, progress: 100, step: "数字人演练片已就绪", segDone: 1, segTotal: 1 });
        setBusy("");
        onToast("🎬 数字人口播已就绪，可一键导入 7 轨剪辑台");
        return;
      }

      startPollingAvatarJob(draft.draft_id);
    } catch (e) {
      setAvatarProgress({ running: false, progress: 0, step: "", segDone: 0, segTotal: 1 });
      setBusy("");
      onToast(`数字人任务启动失败：${String(e)}`);
    }
  };

  const handleRerenderSegment = async (segIndex: number) => {
    if (!draft) return;
    setBusy(`rerender_${segIndex}`);
    try {
      const res = await videolabApi.rerenderAvatarSegment(draft.draft_id, segIndex, {
        provider: avatarProvider,
        portrait_image: portraitImage.trim(),
        base_video: baseVideo.trim(),
        heygen_avatar_id: heygenAvatarId.trim(),
        green_screen: greenScreen,
      });
      syncDraftState(res.draft);
      if (res.avatar_url) setAvatarUrl(`${res.avatar_url}?t=${Date.now()}`);
      onToast(`🔄 已单段重跑第 ${segIndex + 1} 段并重新无损拼接成片（不重花其余片段费用）`);
    } catch (e) {
      onToast(`单段重跑失败：${String(e)}`);
    } finally {
      setBusy("");
    }
  };

  const handleCancelAvatar = async () => {
    if (!draft) return;
    try {
      const res = await videolabApi.cancelAvatarJob(draft.draft_id);
      syncDraftState(res.draft);
      if (pollTimerRef.current) window.clearInterval(pollTimerRef.current);
      pollTimerRef.current = null;
      setAvatarProgress({ running: false, progress: 0, step: "已请求安全取消任务（停止后续分段扣费）", segDone: 0, segTotal: 1 });
      setBusy("");
      onToast("⏹ 已取消当前数字人后台任务，未执行分段不会扣费");
    } catch (e) {
      onToast(`取消失败：${String(e)}`);
    }
  };

  const handleBridgeToNle = async () => {
    if (!draft) return;
    setBusy("bridge");
    try {
      const res = await videolabApi.bridgeDraftToNle(draft.draft_id, stylePreset, aspect);
      syncDraftState(res.draft);
      onImportedToNle(res.project, res.planning_table, res.bridged_media);
      const alphaTip = res.bridged_media?.has_real_alpha
        ? "已自动转为 VP9-Alpha 真透明通道（直通字在人后）"
        : "实景数字人已挂载（如需字在人后可在编排表点云端局部抠像）";
      onToast(`🚀 已按 ${aspect} 画幅挂载数字人(V1)+48kHz干声(A1)+字幕(V4)，${alphaTip}！`);
    } catch (e) {
      onToast(`导入 7 轨剪辑台失败：${String(e)}`);
    } finally {
      setBusy("");
    }
  };

  const totalChars = draft ? draft.segments.reduce((acc, s) => acc + s.text.replace(/\s+/g, "").length, 0) : 0;
  const totalEstSec = draft ? Number(draft.segments.reduce((acc, s) => acc + (s.est_duration_sec || 0), 0).toFixed(1)) : 0;

  return (
    <div className="h-full overflow-y-auto bg-bg p-4 space-y-4">
      {/* Top Official Vendor Skills Status Strip */}
      <div className="rounded-lg border border-border bg-bg-1 p-3 flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-xs font-semibold text-fg flex items-center gap-1.5">
            <Sparkles className="h-3.5 w-3.5 text-accent" />
            内核已复用官方高星 Agent Skills：
          </span>
          {vendorSkills.map((sk) => (
            <Badge
              key={sk.id}
              variant={sk.installed ? "outline" : "secondary"}
              className={`font-mono text-[10px] ${sk.installed ? "border-emerald-500/40 bg-emerald-500/15 text-emerald-300" : ""}`}
              title={`${sk.upstream_repo} — ${sk.role}`}
            >
              {sk.installed ? "✓ " : ""}
              {sk.id} ({sk.stars})
            </Badge>
          ))}
        </div>
        <div className="flex items-center gap-2">
          {ledger && (
            <span className="rounded-full border border-emerald-500/35 bg-emerald-500/10 px-2.5 py-1 font-mono text-[10px] text-emerald-300">
              今日消耗 ${ledger.today_spent_usd.toFixed(2)} / 熔断 ${ledger.daily_budget_usd}
            </span>
          )}
          <Button size="sm" variant="outline" className="h-7 text-xs" onClick={onOpenSettings}>
            ⚙ Key / 模型 / 预算
          </Button>
        </div>
      </div>

      {/* History Draft Switcher (Refresh-Safe Recovery) */}
      {draftHistory.length > 0 && (
        <div className="rounded-lg border border-border bg-bg-1/80 px-3 py-2 flex flex-wrap items-center justify-between gap-2 text-xs">
          <div className="flex items-center gap-2 min-w-0 flex-1">
            <span className="text-[11px] font-semibold text-fg-2 shrink-0">历史草稿箱 ({draftHistory.length})：</span>
            <select
              value={draft?.draft_id || ""}
              onChange={(e) => {
                const found = draftHistory.find((d) => d.draft_id === e.target.value);
                if (found) selectHistoricalDraft(found);
              }}
              className="h-7 max-w-md flex-1 rounded-md border border-border bg-bg-2 px-2 text-[11px] text-fg"
            >
              {draftHistory.map((d) => (
                <option key={d.draft_id} value={d.draft_id}>
                  [{d.status}] {d.title || d.idea.slice(0, 24)} (v{d.version} · {d.segments.length}段)
                </option>
              ))}
            </select>
          </div>
          <Button
            size="sm"
            variant="ghost"
            className="h-7 text-[11px] text-accent"
            onClick={() => {
              if (pollTimerRef.current) {
                window.clearInterval(pollTimerRef.current);
                pollTimerRef.current = null;
              }
              setBusy("");
              syncDraftState(null);
              setAudioUrl("");
              setAvatarUrl("");
              setAvatarProgress({ running: false, progress: 0, step: "", segDone: 0, segTotal: 1 });
              onToast("已切换至空白新草稿");
            }}
          >
            ＋ 新建草稿
          </Button>
        </div>
      )}

      {/* Pipeline 4-Step Grid */}
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-4">
        {/* Left Column: Step 1 (Idea -> Script) + Step 2 (Human Review & Approval Gate) */}
        <div className="xl:col-span-7 space-y-4">
          <Card className="bg-bg-1 border-border">
            <CardHeader className="py-3 px-4 border-b border-border flex flex-row items-center justify-between">
              <CardTitle className="text-xs font-semibold flex items-center gap-2">
                <span className="rounded bg-accent/20 text-accent px-1.5 py-0.5 font-mono">STEP 1</span>
                只提创意 → 按花叔爆款 Skill 生成口播稿
              </CardTitle>
              <span className="text-[11px] text-fg-2 font-mono">huashu-douyin-script · agy/API 双路由</span>
            </CardHeader>
            <CardContent className="p-4 space-y-3">
              <div className="space-y-1">
                <Label className="text-[11px] text-fg-2">一句话创意 / 选题主题</Label>
                <textarea
                  value={idea}
                  onChange={(e) => setIdea(e.target.value)}
                  rows={2}
                  className="w-full rounded-md border border-border bg-bg-2 px-3 py-2 text-xs text-fg focus:outline-none focus:ring-1 focus:ring-accent"
                  placeholder="例如：对比传统手剪 3 小时与 AI 数字人 10 分钟出片的真实避坑指南..."
                />
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-4 gap-2.5">
                <div className="space-y-1">
                  <Label className="text-[11px] text-fg-2">画幅比例（直通数字人与剪辑台）</Label>
                  <select
                    value={aspect}
                    onChange={(e) => setAspect(e.target.value as "9:16" | "16:9")}
                    className="h-8 w-full rounded-md border border-border bg-bg-2 px-2 text-xs text-fg"
                  >
                    <option value="9:16">9:16 竖屏（抖音/小红书）</option>
                    <option value="16:9">16:9 横屏（B站/YouTube）</option>
                  </select>
                </div>
                <div className="space-y-1">
                  <Label className="text-[11px] text-fg-2">口播人设风格</Label>
                  <select
                    value={persona}
                    onChange={(e) => setPersona(e.target.value)}
                    className="h-8 w-full rounded-md border border-border bg-bg-2 px-2 text-xs text-fg"
                  >
                    <option value="干货拆解">干货拆解（节奏明快）</option>
                    <option value="毒舌避坑">毒舌避坑（强反转钩子）</option>
                    <option value="杂志测评">杂志测评（数据实测感）</option>
                    <option value="创始人直聊">创始人直聊（真诚口语）</option>
                  </select>
                </div>
                <div className="space-y-1">
                  <Label className="text-[11px] text-fg-2">目标时长</Label>
                  <select
                    value={targetDur}
                    onChange={(e) => setTargetDur(Number(e.target.value))}
                    className="h-8 w-full rounded-md border border-border bg-bg-2 px-2 text-xs text-fg"
                  >
                    <option value={30}>30 秒（快节奏 ~130 字）</option>
                    <option value={45}>45 秒（黄金完播 ~200 字）</option>
                    <option value={60}>60 秒（深度干货 ~265 字）</option>
                    <option value={90}>90 秒（详细拆解 ~400 字）</option>
                  </select>
                </div>
                <div className="flex items-end">
                  <Button
                    size="sm"
                    className="w-full h-8 text-xs"
                    disabled={!!busy}
                    onClick={() => void handleGenerateScript()}
                  >
                    <Wand2 className="h-3.5 w-3.5" />
                    {busy === "gen" ? "生成中..." : "按爆款 Skill 生成"}
                  </Button>
                </div>
              </div>

              <div className="space-y-1">
                <Label className="text-[11px] text-fg-2">可选：对标参考文案（留空直接按创意生成）</Label>
                <Input
                  value={refCopy}
                  onChange={(e) => setRefCopy(e.target.value)}
                  placeholder="粘贴你想借鉴结构的爆款文案片段（可选）"
                  className="h-8 bg-bg-2 border-border text-xs"
                />
              </div>
            </CardContent>
          </Card>

          {/* Step 2: Human Review, Edit, Polish & Approval Lock Gate */}
          <Card className="bg-bg-1 border-border">
            <CardHeader className="py-3 px-4 border-b border-border flex flex-wrap items-center justify-between gap-2">
              <CardTitle className="text-xs font-semibold flex items-center gap-2">
                <span className="rounded bg-amber-500/20 text-amber-300 px-1.5 py-0.5 font-mono">STEP 2</span>
                人工校验修改 + 终审锁稿门禁
                {draft && (
                  <Badge
                    variant="outline"
                    className={`text-[10px] ${
                      isLocked
                        ? "border-emerald-500/40 bg-emerald-500/15 text-emerald-300"
                        : "border-amber-500/40 bg-amber-500/15 text-amber-300"
                    }`}
                  >
                    {isLocked ? `🔒 已终审锁定 (${draft.status})` : `✏ 草稿 v${draft.version}（待审）`}
                  </Badge>
                )}
              </CardTitle>
              {draft && (
                <div className="flex items-center gap-2 text-[11px] font-mono text-fg-2">
                  <span>{totalChars} 字</span>
                  <span>≈ {totalEstSec}s</span>
                  <Button size="sm" variant="outline" className="h-7 text-[11px]" disabled={!!busy} onClick={() => void handleProofread()}>
                    <ShieldAlert className="h-3 w-3" /> 三遍审校
                  </Button>
                  {!isLocked && (
                    <Button size="sm" variant="outline" className="h-7 text-[11px]" disabled={!!busy} onClick={() => void handleSaveManualEdits()}>
                      保存修订
                    </Button>
                  )}
                </div>
              )}
            </CardHeader>
            <CardContent className="p-4 space-y-3">
              {!draft ? (
                <div className="rounded-lg border border-dashed border-border p-8 text-center text-xs text-fg-2">
                  先在上方输入创意并点击「按爆款 Skill 生成口播稿」，生成后可在此逐段人工改字、一键去 AI 味并终审锁稿。
                </div>
              ) : (
                <>
                  <div className="space-y-2.5">
                    {draft.segments.map((seg) => (
                      <div key={seg.seg_id} className="rounded-lg border border-border bg-bg-2/70 p-3 space-y-2">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <div className="flex items-center gap-2">
                            <span className={`rounded border px-1.5 py-0.5 text-[10px] font-semibold ${ROLE_COLORS[seg.role]}`}>
                              {seg.label}
                            </span>
                            <span className="font-mono text-[10px] text-fg-2">
                              卡点词「{seg.keyword}」 · 约 {seg.est_duration_sec}s
                            </span>
                          </div>
                          {!isLocked && (
                            <Button
                              size="sm"
                              variant="ghost"
                              className="h-6 px-2 text-[11px] text-cyan-300"
                              disabled={!!busy}
                              onClick={() => void handlePolishSegment(seg.seg_id)}
                            >
                              🪄 去 AI 味润色
                            </Button>
                          )}
                        </div>
                        <textarea
                          value={seg.text}
                          disabled={isLocked}
                          onChange={(e) => handleEditSegText(seg.seg_id, e.target.value)}
                          rows={2}
                          className={`w-full rounded border px-2.5 py-1.5 text-xs leading-relaxed ${
                            isLocked
                              ? "border-emerald-500/30 bg-bg-1/70 text-fg-2 cursor-not-allowed"
                              : "border-border bg-bg-1 text-fg focus:outline-none focus:ring-1 focus:ring-accent"
                          }`}
                        />
                        <div className="flex items-center justify-between text-[10px] text-fg-2">
                          <span>画面分镜建议：{seg.visual_cue}</span>
                          {seg.polish_notes && <span className="text-emerald-400">{seg.polish_notes}</span>}
                        </div>
                      </div>
                    ))}
                  </div>

                  {draft.proofread_issues.length > 0 && (
                    <div className="rounded-lg border border-amber-500/40 bg-amber-500/10 p-3 space-y-1.5">
                      <div className="text-xs font-semibold text-amber-300">
                        huashu-proofreading 审校提示（{draft.proofread_issues.length} 项）
                      </div>
                      {draft.proofread_issues.map((iss, idx) => (
                        <div key={idx} className="text-[11px] text-amber-200/90">
                          • [{iss.category}] {iss.message} — <span className="text-emerald-300">{iss.suggestion}</span>
                        </div>
                      ))}
                    </div>
                  )}

                  <div className="rounded-lg border border-border bg-bg-2 p-3 flex flex-wrap items-center justify-between gap-3">
                    <div className="text-xs text-fg-2">
                      {isLocked ? (
                        <span className="text-emerald-400 font-medium flex items-center gap-1.5">
                          <CheckCircle2 className="h-4 w-4" />
                          已人工终审锁稿，现已解锁配音试听与 fal.ai 数字人渲染
                        </span>
                      ) : (
                        <span>硬门禁保护：确认文案无误后点右侧「终审锁稿」，才会开放云端配音与数字人生成</span>
                      )}
                    </div>
                    {isLocked ? (
                      <Button size="sm" variant="outline" disabled={!!busy} onClick={() => void handleToggleApprove(false)}>
                        <Unlock className="h-3.5 w-3.5" /> 解锁修订
                      </Button>
                    ) : (
                      <Button size="sm" className="bg-emerald-600 hover:bg-emerald-500 text-white" disabled={!!busy} onClick={() => void handleToggleApprove(true)}>
                        <Lock className="h-3.5 w-3.5" /> 终审通过 · 锁定口播稿
                      </Button>
                    )}
                  </div>
                </>
              )}
            </CardContent>
          </Card>
        </div>

        {/* Right Column: Step 3 (MiniMax TTS Audition) + Step 4 (Avatar Profiles + Direct Upload + Async fal.ai + 7-Track Bridge) */}
        <div className="xl:col-span-5 space-y-4">
          <Card className="bg-bg-1 border-border">
            <CardHeader className="py-3 px-4 border-b border-border flex flex-row items-center justify-between">
              <CardTitle className="text-xs font-semibold flex items-center gap-2">
                <span className="rounded bg-cyan-500/20 text-cyan-300 px-1.5 py-0.5 font-mono">STEP 3</span>
                配音 / 声音克隆试听（先听满意再驱脸）
              </CardTitle>
              <span className="text-[10px] font-mono text-fg-2">MiniMax Speech</span>
            </CardHeader>
            <CardContent className="p-4 space-y-3">
              <div className="grid grid-cols-2 gap-2.5">
                <div className="space-y-1">
                  <Label className="text-[11px] text-fg-2">配音引擎</Label>
                  <select
                    value={ttsProvider}
                    onChange={(e) => setTtsProvider(e.target.value)}
                    className="h-8 w-full rounded-md border border-border bg-bg-2 px-2 text-xs text-fg"
                  >
                    <option value="auto">自动（优先 MiniMax → 本地试听）</option>
                    <option value="minimax">MiniMax Speech v2（中文自然）</option>
                    <option value="elevenlabs">ElevenLabs（多语种）</option>
                    <option value="local_edge">本地零费用试听（免 Key）</option>
                  </select>
                </div>
                <div className="space-y-1">
                  <Label className="text-[11px] text-fg-2">音色 / 克隆 Voice ID</Label>
                  <div className="flex gap-1">
                    <Input
                      value={voiceId}
                      onChange={(e) => setVoiceId(e.target.value)}
                      placeholder="male-qn-qingse 或克隆 ID"
                      className="h-8 bg-bg-2 border-border font-mono text-xs flex-1"
                    />
                    <input
                      ref={voiceCloneUploadRef}
                      type="file"
                      accept="audio/*"
                      className="hidden"
                      onChange={(e) => void handleCloneVoiceSample(e.target.files?.[0])}
                    />
                    <Button
                      size="sm"
                      variant="outline"
                      className="h-8 px-2 text-[10px] shrink-0"
                      disabled={!!busy}
                      onClick={() => voiceCloneUploadRef.current?.click()}
                      title="上传 10-30 秒本人干声 WAV/MP3，一键调 MiniMax 克隆专属音色 ID"
                    >
                      <Upload className="h-3 w-3" /> {busy === "clone_voice" ? "克隆中" : "15s克隆"}
                    </Button>
                  </div>
                </div>
              </div>

              <div className="flex items-center justify-between gap-3">
                <label className="text-[11px] text-fg-2 flex items-center gap-2">
                  <span>语速：{speed.toFixed(2)}x</span>
                  <input
                    type="range"
                    min={0.8}
                    max={1.35}
                    step={0.05}
                    value={speed}
                    onChange={(e) => setSpeed(Number(e.target.value))}
                    className="w-28 accent-emerald-400"
                  />
                </label>
                <Button
                  size="sm"
                  disabled={!isLocked || !!busy}
                  onClick={() => void handleSynthesizeVoice()}
                  title={!isLocked ? "请先完成第 2 步终审锁稿" : "合成 48kHz 干声并试听"}
                >
                  <AudioLines className="h-3.5 w-3.5" />
                  {busy === "tts" ? "合成中..." : "合成干声试听"}
                </Button>
              </div>

              {draft?.audio_path && (
                <div className="rounded-lg border border-emerald-500/30 bg-emerald-500/5 p-3 space-y-2">
                  <div className="flex items-center justify-between text-[11px]">
                    <span className="text-emerald-300 font-medium">
                      ✓ 干声已就绪 ({draft.audio_provider} · {draft.audio_duration_sec}s)
                    </span>
                    <span className="font-mono text-fg-2">{draft.word_timestamps.length} 条精准词句时间戳</span>
                  </div>
                  {audioUrl && <audio controls src={audioUrl} className="w-full h-8" />}
                  {draft.audio_waveform.length > 0 && (
                    <div className="h-8 flex items-center gap-[1px] rounded bg-bg-2/80 px-1.5">
                      {draft.audio_waveform.slice(0, 64).map((p, i) => (
                        <span
                          key={i}
                          style={{ height: `${Math.max(15, Math.round(p * 95))}%` }}
                          className="flex-1 rounded-sm bg-emerald-400/80"
                        />
                      ))}
                    </div>
                  )}
                </div>
              )}
            </CardContent>
          </Card>

          <Card className="bg-bg-1 border-border">
            <CardHeader className="py-3 px-4 border-b border-border flex flex-row items-center justify-between">
              <CardTitle className="text-xs font-semibold flex items-center gap-2">
                <span className="rounded bg-emerald-500/20 text-emerald-300 px-1.5 py-0.5 font-mono">STEP 4</span>
                fal.ai 数字人异步队列 → 一键进 7 轨
              </CardTitle>
              <Badge variant="outline" className="text-[10px] border-emerald-500/40 bg-emerald-500/15 text-emerald-300">fal.ai 首选 · ≤25s自动分段</Badge>
            </CardHeader>
            <CardContent className="p-4 space-y-3">
              {/* Reusable Avatar Profile Library Bar */}
              <div className="rounded-md border border-border bg-bg-2/60 p-2.5 space-y-2">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-[11px] font-semibold text-fg">我的数字人形象库（一键复用）</span>
                  <div className="flex items-center gap-1.5">
                    <Input
                      value={profileName}
                      onChange={(e) => setProfileName(e.target.value)}
                      placeholder="形象名称"
                      className="h-6 w-28 bg-bg-1 border-border text-[11px] px-2"
                    />
                    <Button size="sm" variant="outline" className="h-6 px-2 text-[10px]" disabled={!!busy} onClick={() => void handleSaveProfile()}>
                      <BookmarkPlus className="h-3 w-3" /> 存为形象
                    </Button>
                  </div>
                </div>
                {profiles.length > 0 ? (
                  <div className="flex flex-wrap gap-1.5">
                    {profiles.map((p) => (
                      <div key={p.profile_id} className="flex items-center gap-1 rounded border border-border bg-bg-1 px-2 py-0.5 text-[10px]">
                        <button type="button" onClick={() => handleApplyProfile(p)} className="text-emerald-300 hover:underline font-medium">
                          🧑‍💻 {p.name} ({p.provider})
                        </button>
                        <button type="button" onClick={() => void handleDeleteProfile(p.profile_id)} className="text-fg-2 hover:text-rose-400">
                          <Trash2 className="h-2.5 w-2.5" />
                        </button>
                      </div>
                    ))}
                  </div>
                ) : (
                  <div className="text-[10px] text-fg-2">上传参考照片/底片并绑定音色后，点「存为形象」下次直接复用。</div>
                )}
              </div>

              <div className="space-y-1">
                <Label className="text-[11px] text-fg-2">数字人驱动引擎（默认共用 D 区 FAL_KEY）</Label>
                <select
                  value={avatarProvider}
                  onChange={(e) => setAvatarProvider(e.target.value)}
                  className="h-8 w-full rounded-md border border-border bg-bg-2 px-2 text-xs text-fg"
                >
                  <option value="fal_omnihuman">fal.ai ByteDance OmniHuman（首选 · 1张照+音频）</option>
                  <option value="fal_lipsync">fal.ai Sync Labs v2（实拍底片+音频唇形同步）</option>
                  <option value="heygen">HeyGen v2/v3 Presenter（商业备选）</option>
                  <option value="local_demo">本地零费用演练数字人（免 Key 快速跑通剪辑台）</option>
                </select>
              </div>

              {avatarProvider === "fal_omnihuman" && (
                <div className="space-y-1">
                  <Label className="text-[11px] text-fg-2">参考半身正脸照（支持浏览器直传或填 URL）</Label>
                  <div className="flex gap-1.5">
                    <Input
                      value={portraitImage}
                      onChange={(e) => setPortraitImage(e.target.value)}
                      placeholder="点击右侧上传照片，或粘贴 URL"
                      className="h-8 bg-bg-2 border-border font-mono text-xs flex-1"
                    />
                    <input
                      ref={portraitUploadRef}
                      type="file"
                      accept="image/*"
                      className="hidden"
                      onChange={(e) => void handleUploadAsset(e.target.files?.[0], "portrait")}
                    />
                    <Button size="sm" variant="outline" className="h-8 px-2.5 text-xs shrink-0" disabled={!!busy} onClick={() => portraitUploadRef.current?.click()}>
                      <Upload className="h-3.5 w-3.5" /> 上传照片
                    </Button>
                  </div>
                </div>
              )}

              {avatarProvider === "fal_lipsync" && (
                <div className="space-y-1">
                  <Label className="text-[11px] text-fg-2">本人静默底片视频（支持浏览器直传或填 URL）</Label>
                  <div className="flex gap-1.5">
                    <Input
                      value={baseVideo}
                      onChange={(e) => setBaseVideo(e.target.value)}
                      placeholder="点击右侧上传 MP4 底片，或粘贴 URL"
                      className="h-8 bg-bg-2 border-border font-mono text-xs flex-1"
                    />
                    <input
                      ref={baseVideoUploadRef}
                      type="file"
                      accept="video/*"
                      className="hidden"
                      onChange={(e) => void handleUploadAsset(e.target.files?.[0], "base_video")}
                    />
                    <Button size="sm" variant="outline" className="h-8 px-2.5 text-xs shrink-0" disabled={!!busy} onClick={() => baseVideoUploadRef.current?.click()}>
                      <Upload className="h-3.5 w-3.5" /> 上传底片
                    </Button>
                  </div>
                </div>
              )}

              {avatarProvider === "heygen" && (
                <div className="space-y-1">
                  <Label className="text-[11px] text-fg-2">HeyGen Avatar ID（留空使用配置中心默认 ID）</Label>
                  <Input
                    value={heygenAvatarId}
                    onChange={(e) => setHeygenAvatarId(e.target.value)}
                    placeholder="例如：Kristin_public_3_20240108"
                    className="h-8 bg-bg-2 border-border font-mono text-xs"
                  />
                </div>
              )}

              <div className="flex items-center justify-between rounded-md border border-border bg-bg-2/70 px-3 py-2 gap-2">
                <span className="text-[11px] text-emerald-300">
                  {avatarProvider === "heygen" || avatarProvider === "local_demo"
                    ? "绿幕直出 → 导入时自动零成本转 VP9-Alpha 透明通道（真「字在人后」）"
                    : "实景底图提示：fal.ai 保留原图背景（非绿幕照请在编排表点「云端局部抠像」）"}
                </span>
                <Switch checked={greenScreen} onCheckedChange={setGreenScreen} />
              </div>

              {cost && (
                <div className="rounded-md border border-border bg-bg-2 px-3 py-2 text-[11px] flex items-center justify-between">
                  <span className="text-fg-2">
                    预估消耗（{cost.char_count} 字 / {cost.est_duration_sec}s）
                  </span>
                  <span className="font-mono text-amber-300">
                    TTS ${cost.est_tts_usd} + 数字人 ${cost.est_avatar_usd} ≈ ¥{cost.est_total_cny}
                  </span>
                </div>
              )}

              <div className="flex gap-2">
                <Button
                  size="sm"
                  className="flex-1 h-9 text-xs"
                  disabled={!draft?.audio_path || !!busy}
                  onClick={() => void handleGenerateAvatar()}
                  title={!draft?.audio_path ? "请先完成第 3 步干声试听" : "后台异步生成数字人口播视频"}
                >
                  <UserCheck className="h-3.5 w-3.5" />
                  {avatarProgress.running ? `后台渲染中 ${avatarProgress.progress}% (${avatarProgress.segDone}/${avatarProgress.segTotal}段)` : "🎬 异步生成数字人口播视频"}
                </Button>
                {avatarProgress.running && (
                  <Button
                    size="sm"
                    variant="destructive"
                    className="h-9 px-3 text-xs shrink-0"
                    onClick={() => void handleCancelAvatar()}
                  >
                    ⏹ 取消
                  </Button>
                )}
              </div>

              {/* Async Job Live Progress Bar */}
              {(avatarProgress.running || avatarProgress.progress > 0) && (
                <div className="rounded-md border border-border bg-bg-2 p-2.5 space-y-1.5">
                  <div className="flex items-center justify-between text-[10px] font-mono">
                    <span className="text-cyan-300 truncate">{avatarProgress.step || "就绪"}</span>
                    <span className="text-emerald-300">{avatarProgress.progress}%</span>
                  </div>
                  <div className="h-1.5 w-full rounded-full bg-bg-1 overflow-hidden">
                    <div
                      className="h-full bg-emerald-400 transition-all duration-300"
                      style={{ width: `${Math.min(100, Math.max(4, avatarProgress.progress))}%` }}
                    />
                  </div>
                </div>
              )}

              {draft?.avatar_video_path && (
                <div className="rounded-lg border border-emerald-500/40 bg-emerald-500/10 p-3 space-y-2.5">
                  <div className="flex items-center justify-between text-xs text-emerald-300 font-semibold">
                    <span>✓ 数字人成片就绪 ({draft.avatar_provider})</span>
                    {draft.avatar_green_screen && (
                      <Badge variant="outline" className="text-[10px] border-emerald-500/40 bg-emerald-500/15 text-emerald-300">
                        绿幕直出
                      </Badge>
                    )}
                  </div>
                  {avatarUrl && (
                    <video
                      src={avatarUrl}
                      controls
                      className="w-full aspect-video rounded border border-border bg-black object-contain"
                    />
                  )}

                  {/* Per-Segment Chunk List + Single-Segment Re-Run */}
                  {draft.avatar_segments && draft.avatar_segments.length > 0 && (
                    <div className="space-y-1">
                      <div className="text-[10px] font-mono text-fg-2">
                        分段明细（共 {draft.avatar_segments.length} 段，不满意可仅重跑单段省费）：
                      </div>
                      <div className="space-y-1">
                        {draft.avatar_segments.map((seg) => (
                          <div
                            key={seg.seg_index}
                            className="flex items-center justify-between rounded border border-border/70 bg-bg-1/80 px-2 py-1 text-[10px]"
                          >
                            <span className="font-mono text-fg-2">
                              第 {seg.seg_index + 1} 段 · {seg.start.toFixed(1)}s–{seg.end.toFixed(1)}s ({seg.provider})
                            </span>
                            <Button
                              size="sm"
                              variant="ghost"
                              className="h-5 px-1.5 text-[10px] text-amber-300"
                              disabled={!!busy}
                              onClick={() => void handleRerenderSegment(seg.seg_index)}
                            >
                              <RefreshCw className="h-2.5 w-2.5" />
                              {busy === `rerender_${seg.seg_index}` ? "重跑中..." : "单段重跑"}
                            </Button>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}

                  <Button
                    size="sm"
                    className="w-full h-9 bg-emerald-600 hover:bg-emerald-500 text-white font-semibold"
                    disabled={!!busy}
                    onClick={() => void handleBridgeToNle()}
                  >
                    <Clapperboard className="h-4 w-4" />
                    {busy === "bridge" ? "导入中..." : "🚀 一键导入 7 轨剪辑台（自动挂片 + 干声 + 渲染参数）"}
                  </Button>
                </div>
              )}
            </CardContent>
          </Card>
        </div>
      </div>
    </div>
  );
};
