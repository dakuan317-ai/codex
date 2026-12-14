import React, { useEffect, useState } from "react";
import { CheckCircle2, KeyRound, PlugZap, Save, Sparkles, X, XCircle } from "lucide-react";
import { Button } from "./ui/button";
import { Input } from "./ui/input";
import { Label } from "./ui/label";
import { Switch } from "./ui/switch";
import type { VideoLabSettingsInfo } from "../types";
import { videolabApi } from "../api";

interface Props {
  open: boolean;
  onClose: () => void;
  onToast: (msg: string) => void;
  onSaved?: (info: VideoLabSettingsInfo) => void;
}

export const SettingsModal: React.FC<Props> = ({ open, onClose, onToast, onSaved }) => {
  const [info, setInfo] = useState<VideoLabSettingsInfo | null>(null);
  const [pexelsKey, setPexelsKey] = useState("");
  const [pixabayKey, setPixabayKey] = useState("");
  const [openaiKey, setOpenaiKey] = useState("");
  const [openaiBase, setOpenaiBase] = useState("");
  const [provider, setProvider] = useState<VideoLabSettingsInfo["llm_provider"]>("auto");
  const [llmModel, setLlmModel] = useState("gemini-2.5-flash");
  const [visionModel, setVisionModel] = useState("gemini-2.5-flash");
  const [agyModel, setAgyModel] = useState("");
  const [codexModel, setCodexModel] = useState("gpt-5.3-codex");

  const [st1, setSt1] = useState(true);
  const [st2, setSt2] = useState(true);
  const [st3, setSt3] = useState(true);
  const [st4, setSt4] = useState(true);
  const [st5, setSt5] = useState(true);

  // Cloud Portrait Matting ("字在人后")
  const [mattingProvider, setMattingProvider] = useState<VideoLabSettingsInfo["matting_provider"]>("auto");
  const [falKey, setFalKey] = useState("");
  const [replicateToken, setReplicateToken] = useState("");
  const [customMattingUrl, setCustomMattingUrl] = useState("");
  const [customMattingKey, setCustomMattingKey] = useState("");
  const [mattingSegmentsOnly, setMattingSegmentsOnly] = useState(true);

  // Section E: TTS Voice Cloning (MiniMax / ElevenLabs) & Digital Human Avatar (fal.ai primary + HeyGen)
  const [ttsProvider, setTtsProvider] = useState<NonNullable<VideoLabSettingsInfo["tts_provider"]>>("auto");
  const [minimaxKey, setMinimaxKey] = useState("");
  const [minimaxGroupId, setMinimaxGroupId] = useState("");
  const [minimaxRegion, setMinimaxRegion] = useState<"cn" | "global">("cn");
  const [minimaxVoiceId, setMinimaxVoiceId] = useState("male-qn-qingse");
  const [minimaxSpeechModel, setMinimaxSpeechModel] = useState("speech-2.8-hd");
  const [elevenlabsKey, setElevenlabsKey] = useState("");
  const [elevenlabsVoiceId, setElevenlabsVoiceId] = useState("");
  const [avatarProvider, setAvatarProvider] = useState<NonNullable<VideoLabSettingsInfo["avatar_provider"]>>("fal_omnihuman");
  const [falAvatarModel, setFalAvatarModel] = useState("fal-ai/bytedance/omnihuman");
  const [falLipsyncModel, setFalLipsyncModel] = useState("fal-ai/sync-lipsync/v3");
  const [heygenKey, setHeygenKey] = useState("");
  const [heygenAvatarId, setHeygenAvatarId] = useState("");
  const [avatarGreenScreen, setAvatarGreenScreen] = useState(true);
  const [dailyBudgetUsd, setDailyBudgetUsd] = useState(20);
  const [maxSingleJobUsd, setMaxSingleJobUsd] = useState(10);
  const [brandAuthorTag, setBrandAuthorTag] = useState("");
  const [brandDisclaimer, setBrandDisclaimer] = useState("");
  const [showCornerHud, setShowCornerHud] = useState(true);
  const [showChapterBar, setShowChapterBar] = useState(true);
  const [renderQualityPreset, setRenderQualityPreset] = useState<"preview" | "commercial">("commercial");
  const [storageMb, setStorageMb] = useState<number | null>(null);
  const [todaySpentUsd, setTodaySpentUsd] = useState<number>(0);
  const [busy, setBusy] = useState("");
  const [testResults, setTestResults] = useState<Record<string, { ok: boolean; message: string }> | null>(null);

  useEffect(() => {
    if (!open) return;
    void (async () => {
      try {
        let s = await videolabApi.getSettings();
        // Auto-migrate legacy keys ONLY when real backend is reachable (never wipe localStorage in standalone offline mode!)
        try {
          const rawCached = window.localStorage.getItem("videolab_settings_v1");
          if (rawCached && window.location.protocol !== "file:") {
            const healthCheck = await fetch("/api/videolab/health").then((r) => r.ok).catch(() => false);
            if (healthCheck) {
              const cached = JSON.parse(rawCached) as Record<string, unknown>;
              const migratePatch: Record<string, unknown> = {};
              const keyMap: Array<[string, boolean]> = [
                ["pexels_api_key", Boolean(s.pexels_configured)],
                ["pixabay_api_key", Boolean(s.pixabay_configured)],
                ["openai_api_key", Boolean(s.openai_configured)],
                ["fal_api_key", Boolean(s.fal_configured)],
                ["replicate_api_token", Boolean(s.replicate_configured)],
                ["minimax_api_key", Boolean(s.minimax_configured)],
                ["elevenlabs_api_key", Boolean(s.elevenlabs_configured)],
                ["heygen_api_key", Boolean(s.heygen_configured)],
              ];
              for (const [k, alreadySet] of keyMap) {
                const v = String(cached[k] || "").trim();
                if (!alreadySet && v && !v.includes("****") && !v.includes("••••")) {
                  migratePatch[k] = v;
                }
              }
              if (Object.keys(migratePatch).length > 0) {
                s = await videolabApi.saveSettings(migratePatch);
                onToast(`已将此前暂存的 ${Object.keys(migratePatch).length} 项 API Key 自动同步写入本地后端`);
              }
              window.localStorage.removeItem("videolab_settings_v1");
            }
          }
        } catch {
          // ignore localStorage migration errors
        }
        setInfo(s);
        setPexelsKey("");
        setPixabayKey("");
        setOpenaiKey("");
        setOpenaiBase(s.openai_base_url || "");
        setProvider(s.llm_provider || "auto");
        setLlmModel(s.llm_model || "gemini-2.5-flash");
        setVisionModel(s.vision_model || "gemini-2.5-flash");
        setAgyModel(s.agy_model || "");
        setCodexModel(s.codex_model || "gpt-5.3-codex");
        setSt1(s.enable_semantic_rough_cut);
        setSt2(s.enable_ai_director_broll);
        setSt3(s.enable_multimodal_style);
        setSt4(s.enable_multimodal_qa);
        setSt5(s.enable_subtitle_polish_copy);
        setMattingProvider(s.matting_provider || "auto");
        setFalKey("");
        setReplicateToken("");
        setCustomMattingUrl(s.matting_custom_url || "");
        setCustomMattingKey("");
        setMattingSegmentsOnly(s.matting_segments_only !== false);
        setTtsProvider(s.tts_provider || "auto");
        setMinimaxKey("");
        setMinimaxGroupId(s.minimax_group_id || "");
        setMinimaxRegion(s.minimax_region || "cn");
        setMinimaxVoiceId(s.minimax_voice_id || "male-qn-qingse");
        setMinimaxSpeechModel(s.minimax_speech_model || "speech-2.8-hd");
        setElevenlabsKey("");
        setElevenlabsVoiceId(s.elevenlabs_voice_id || "");
        setAvatarProvider(s.avatar_provider || "fal_omnihuman");
        setFalAvatarModel(s.fal_avatar_model || "fal-ai/bytedance/omnihuman");
        setFalLipsyncModel(s.fal_lipsync_model || "fal-ai/sync-lipsync/v3");
        setHeygenKey("");
        setHeygenAvatarId(s.heygen_avatar_id || "");
        setAvatarGreenScreen(s.avatar_green_screen !== false);
        setDailyBudgetUsd(s.daily_budget_usd ?? 20);
        setMaxSingleJobUsd(s.max_single_job_usd ?? 10);
        setBrandAuthorTag(s.brand_author_tag || "");
        setBrandDisclaimer(s.brand_disclaimer || "");
        setShowCornerHud(s.show_corner_hud !== false);
        setShowChapterBar(s.show_chapter_bar !== false);
        setRenderQualityPreset(s.render_quality_preset || "commercial");
        void videolabApi.getOpsStorage().then((st) => setStorageMb(st.total_mb)).catch(() => {});
        void videolabApi.getOpsLedger().then((lg) => setTodaySpentUsd(lg.today_spent_usd)).catch(() => {});
      } catch (e) {
        onToast(`读取配置失败：${String(e)}`);
      }
    })();
  }, [open, onToast]);

  if (!open) return null;

  const buildCurrentPatch = (): Record<string, unknown> => {
    const patch: Record<string, unknown> = {
      llm_provider: provider,
      openai_base_url: openaiBase.trim(),
      llm_model: llmModel.trim() || "gemini-2.5-flash",
      vision_model: visionModel.trim() || "gemini-2.5-flash",
      agy_model: agyModel.trim(),
      codex_model: codexModel.trim() || "gpt-5.3-codex",
      matting_provider: mattingProvider,
      matting_custom_url: customMattingUrl.trim(),
      matting_segments_only: mattingSegmentsOnly,
      tts_provider: ttsProvider,
      minimax_group_id: minimaxGroupId.trim(),
      minimax_region: minimaxRegion,
      minimax_voice_id: minimaxVoiceId.trim() || "male-qn-qingse",
      minimax_speech_model: minimaxSpeechModel.trim() || "speech-2.8-hd",
      elevenlabs_voice_id: elevenlabsVoiceId.trim(),
      avatar_provider: avatarProvider,
      fal_avatar_model: falAvatarModel.trim() || "fal-ai/bytedance/omnihuman",
      fal_lipsync_model: falLipsyncModel.trim() || "fal-ai/sync-lipsync/v3",
      heygen_avatar_id: heygenAvatarId.trim(),
      avatar_green_screen: avatarGreenScreen,
      daily_budget_usd: Math.max(0, Number(dailyBudgetUsd) || 0),
      max_single_job_usd: Math.max(0, Number(maxSingleJobUsd) || 0),
      brand_author_tag: brandAuthorTag.trim(),
      brand_disclaimer: brandDisclaimer.trim(),
      show_corner_hud: showCornerHud,
      show_chapter_bar: showChapterBar,
      render_quality_preset: renderQualityPreset,
      enable_semantic_rough_cut: st1,
      enable_ai_director_broll: st2,
      enable_multimodal_style: st3,
      enable_multimodal_qa: st4,
      enable_subtitle_polish_copy: st5,
    };
    if (pexelsKey.trim()) patch.pexels_api_key = pexelsKey.trim();
    if (pixabayKey.trim()) patch.pixabay_api_key = pixabayKey.trim();
    if (openaiKey.trim()) patch.openai_api_key = openaiKey.trim();
    if (falKey.trim()) patch.fal_api_key = falKey.trim();
    if (replicateToken.trim()) patch.replicate_api_token = replicateToken.trim();
    if (customMattingKey.trim()) patch.matting_custom_key = customMattingKey.trim();
    if (minimaxKey.trim()) patch.minimax_api_key = minimaxKey.trim();
    if (elevenlabsKey.trim()) patch.elevenlabs_api_key = elevenlabsKey.trim();
    if (heygenKey.trim()) patch.heygen_api_key = heygenKey.trim();
    return patch;
  };

  const handleClearKey = async (field: string, label: string) => {
    setBusy(`clear_${field}`);
    try {
      const updated = await videolabApi.saveSettings({ clear_fields: [field] });
      setInfo(updated);
      onSaved?.(updated);
      onToast(`已清除 ${label}`);
    } catch (e) {
      onToast(`清除 ${label} 失败：${String(e)}`);
    } finally {
      setBusy("");
    }
  };

  const handleCodexBrowserLogin = async () => {
    setBusy("codex_login");
    try {
      const res = await videolabApi.startCodexLogin();
      onToast("🔑 已在系统浏览器打开 ChatGPT Plus (Codex) 登录页，完成后这里会自动变绿！");
      if (res.auth_url && window.location.protocol !== "file:") {
        window.open(res.auth_url, "_blank", "noopener,noreferrer");
      }
      // Poll status for up to 60s so user sees green badge automatically right after OAuth callback
      for (let i = 0; i < 30; i += 1) {
        await new Promise((r) => setTimeout(r, 2000));
        const st = await videolabApi.getCodexStatus();
        if (st.logged_in) {
          const fresh = await videolabApi.getSettings();
          setInfo(fresh);
          onSaved?.(fresh);
          onToast(`✅ Codex OAuth 登录成功：${st.email || "ChatGPT Plus"}`);
          break;
        }
      }
    } catch (e) {
      onToast(`启动 Codex 登录失败：${String(e)}`);
    } finally {
      setBusy("");
    }
  };

  const handleCodexImportCli = async () => {
    setBusy("codex_import");
    try {
      const st = await videolabApi.importLocalCodex();
      const fresh = await videolabApi.getSettings();
      setInfo(fresh);
      onSaved?.(fresh);
      onToast(`✅ 已导入本机 ~/.codex 登录凭证：${st.email || "ChatGPT Plus"}`);
    } catch (e) {
      onToast(`导入本机 ~/.codex 失败：${String(e)}`);
    } finally {
      setBusy("");
    }
  };

  const handleCodexLogout = async () => {
    setBusy("codex_logout");
    try {
      await videolabApi.logoutCodex();
      const fresh = await videolabApi.getSettings();
      setInfo(fresh);
      onSaved?.(fresh);
      onToast("已退出 Codex OAuth 登录");
    } catch (e) {
      onToast(`退出登录失败：${String(e)}`);
    } finally {
      setBusy("");
    }
  };

  const handleCleanupStorage = async (maxAgeHours = 168) => {
    setBusy(maxAgeHours <= 0 ? "cleanup_all" : "cleanup");
    try {
      const res = await videolabApi.runOpsCleanup(maxAgeHours, false);
      setStorageMb(res.storage_after.total_mb);
      onToast(
        `🧹 已清理 ${res.removed_files} 个临时缓存文件，释放 ${res.freed_mb} MB（工程草稿、原素材与自定义 BGM 均安全保留）`
      );
    } catch (e) {
      onToast(`清理失败：${String(e)}`);
    } finally {
      setBusy("");
    }
  };

  const handleSave = async () => {
    setBusy("save");
    try {
      const updated = await videolabApi.saveSettings(buildCurrentPatch());
      setInfo(updated);
      setPexelsKey("");
      setPixabayKey("");
      setOpenaiKey("");
      setFalKey("");
      setReplicateToken("");
      setCustomMattingKey("");
      setMinimaxKey("");
      setElevenlabsKey("");
      setHeygenKey("");
      onSaved?.(updated);
      onToast("已保存 Key、大模型、云端抠像、最新数字人/配音模型与预算熔断配置！");
    } catch (e) {
      onToast(`保存配置失败：${String(e)}`);
    } finally {
      setBusy("");
    }
  };

  const handleTest = async () => {
    setBusy("test");
    try {
      // Pass current unsaved form values so testing immediately verifies what the user typed!
      const res = await videolabApi.testSettings(buildCurrentPatch());
      setTestResults(res.results);
      onToast("连通性检测已完成（已按当前表单配置实时检测）");
    } catch (e) {
      onToast(`检测失败：${String(e)}`);
    } finally {
      setBusy("");
    }
  };

  return (
    <div className="fixed inset-0 z-50 bg-black/70 backdrop-blur-sm flex items-center justify-center p-4">
      <div className="w-full max-w-2xl max-h-[88vh] rounded-xl border border-border bg-bg-1 shadow-2xl flex flex-col overflow-hidden">
        <div className="h-12 px-4 border-b border-border flex items-center justify-between">
          <div className="flex items-center gap-2">
            <KeyRound className="h-4 w-4 text-accent" />
            <span className="text-sm font-bold text-fg">API Key 与 5 环节大模型导演配置中心</span>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-md p-1 text-fg-3 hover:bg-bg-2 hover:text-fg"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="flex-1 overflow-y-auto p-4 space-y-5 text-xs">
          {/* Section A: Pexels / Pixabay Stock B-roll Keys */}
          <div className="rounded-lg border border-border bg-bg-2/70 p-3.5 space-y-3">
            <div className="flex items-center justify-between">
              <div className="font-semibold text-fg">A. 海量高清实拍空镜素材库 Keys（免费申请）</div>
              <div className="flex gap-1.5 font-mono text-[10px]">
                <span className={info?.pexels_configured ? "text-emerald-400" : "text-fg-3"}>
                  Pexels: {info?.pexels_configured ? info.pexels_api_key_masked : "未配置"}
                </span>
                <span className={info?.pixabay_configured ? "text-emerald-400" : "text-fg-3"}>
                  Pixabay: {info?.pixabay_configured ? info.pixabay_api_key_masked : "未配置"}
                </span>
              </div>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div className="space-y-1">
                <div className="flex items-center justify-between">
                  <Label className="text-[11px] text-fg-2">Pexels API Key (pexels.com/api)</Label>
                  {info?.pexels_configured && (
                    <button type="button" onClick={() => void handleClearKey("pexels_api_key", "Pexels Key")} className="text-[10px] text-rose-400 hover:underline">清除</button>
                  )}
                </div>
                <Input
                  type="password"
                  value={pexelsKey}
                  onChange={(e) => setPexelsKey(e.target.value)}
                  placeholder={info?.pexels_configured ? `已保存 (${info.pexels_api_key_masked})，留空不变` : "粘贴免费 Pexels Key"}
                  className="h-8 bg-bg-1 border-border font-mono text-xs"
                />
              </div>
              <div className="space-y-1">
                <div className="flex items-center justify-between">
                  <Label className="text-[11px] text-fg-2">Pixabay API Key (pixabay.com/api/docs)</Label>
                  {info?.pixabay_configured && (
                    <button type="button" onClick={() => void handleClearKey("pixabay_api_key", "Pixabay Key")} className="text-[10px] text-rose-400 hover:underline">清除</button>
                  )}
                </div>
                <Input
                  type="password"
                  value={pixabayKey}
                  onChange={(e) => setPixabayKey(e.target.value)}
                  placeholder={info?.pixabay_configured ? `已保存 (${info.pixabay_api_key_masked})，留空不变` : "粘贴免费 Pixabay Key"}
                  className="h-8 bg-bg-1 border-border font-mono text-xs"
                />
              </div>
            </div>
          </div>

          {/* Section B: Unified LLM Director Engine */}
          <div className="rounded-lg border border-border bg-bg-2/70 p-3.5 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="font-semibold text-fg flex items-center gap-1.5">
                <Sparkles className="h-3.5 w-3.5 text-accent" /> B. 大模型导演引擎（反重力 agy / Codex OAuth / OpenAI 兼容）
              </div>
              <span className="font-mono text-[10px] text-fg-3">
                反重力 agy:{" "}
                <span className={info?.providers_status?.antigravity_cli?.available ? "text-emerald-400" : "text-fg-3"}>
                  {info?.providers_status?.antigravity_cli?.available ? "可用" : "未检测到"}
                </span>
                {" · "}
                Codex:{" "}
                <span className={info?.providers_status?.chatgpt_oauth?.available ? "text-emerald-400" : "text-fg-3"}>
                  {info?.providers_status?.chatgpt_oauth?.available
                    ? info.providers_status.chatgpt_oauth.email || "已登录"
                    : "未登录"}
                </span>
              </span>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div className="space-y-1">
                <Label className="text-[11px] text-fg-2">路由策略（可自由切反重力 agy / Codex / API）</Label>
                <select
                  value={provider}
                  onChange={(e) => setProvider(e.target.value as VideoLabSettingsInfo["llm_provider"])}
                  className="h-8 w-full rounded-md border border-border bg-bg-1 px-2 text-xs text-fg"
                >
                  <option value="auto">自动（优先反重力 agy → Codex OAuth → OpenAI 兼容）</option>
                  <option value="antigravity_cli">指定本机反重力 Antigravity CLI (agy)</option>
                  <option value="chatgpt_oauth">指定本机 Codex (ChatGPT Plus OAuth)</option>
                  <option value="openai_api">指定 OpenAI 兼容 API（Gemini / DeepSeek / 中转）</option>
                  <option value="rules_only">纯本地规则引擎（零模型费用）</option>
                </select>
              </div>
              <div className="space-y-1">
                <div className="flex items-center justify-between">
                  <Label className="text-[11px] text-fg-2">OpenAI 兼容 API Key</Label>
                  {info?.openai_configured && (
                    <button type="button" onClick={() => void handleClearKey("openai_api_key", "OpenAI Key")} className="text-[10px] text-rose-400 hover:underline">清除</button>
                  )}
                </div>
                <Input
                  type="password"
                  value={openaiKey}
                  onChange={(e) => setOpenaiKey(e.target.value)}
                  placeholder={info?.openai_configured ? `已保存 (${info.openai_api_key_masked})，留空不变` : "sk-...（留空可走本机 agy 或 Codex）"}
                  className="h-8 bg-bg-1 border-border font-mono text-xs"
                />
              </div>
              <div className="space-y-1">
                <Label className="text-[11px] text-fg-2">Base URL（中转/DeepSeek/Gemini 端点）</Label>
                <Input
                  value={openaiBase}
                  onChange={(e) => setOpenaiBase(e.target.value)}
                  placeholder="https://api.openai.com/v1 或 https://api.deepseek.com/v1"
                  className="h-8 bg-bg-1 border-border font-mono text-xs"
                />
              </div>
              <div className="space-y-1">
                <Label className="text-[11px] text-fg-2">文本导演模型（编排 / 粗剪 / 字幕）</Label>
                <Input
                  value={llmModel}
                  onChange={(e) => setLlmModel(e.target.value)}
                  placeholder="gemini-2.5-flash / deepseek-chat / gpt-4o-mini"
                  className="h-8 bg-bg-1 border-border font-mono text-xs"
                />
              </div>
              <div className="space-y-1">
                <Label className="text-[11px] text-fg-2">多模态看图模型（对标拆解 / 视觉 QA）</Label>
                <Input
                  value={visionModel}
                  onChange={(e) => setVisionModel(e.target.value)}
                  placeholder="gemini-2.5-flash / gpt-4o"
                  className="h-8 bg-bg-1 border-border font-mono text-xs"
                />
              </div>
              <div className="space-y-1">
                <Label className="text-[11px] text-fg-2">本机反重力 CLI (agy) 模型（留空用默认，最快）</Label>
                <Input
                  value={agyModel}
                  onChange={(e) => setAgyModel(e.target.value)}
                  placeholder="留空使用本机 agy 默认模型（推荐）"
                  className="h-8 bg-bg-1 border-border font-mono text-xs"
                />
              </div>
              <div className="space-y-1.5 sm:col-span-2">
                <Label className="text-[11px] text-fg-2">本机 Codex (ChatGPT Plus OAuth) 模型 & 一键登录</Label>
                <div className="flex flex-wrap items-center gap-2">
                  <Input
                    value={codexModel}
                    onChange={(e) => setCodexModel(e.target.value)}
                    placeholder="gpt-5.3-codex"
                    className="h-8 flex-1 min-w-[160px] bg-bg-1 border-border font-mono text-xs"
                  />
                  <Button
                    type="button"
                    size="sm"
                    variant="outline"
                    className="h-8 text-xs shrink-0"
                    disabled={!!busy}
                    onClick={() => void handleCodexBrowserLogin()}
                  >
                    {busy === "codex_login" ? "等待浏览器登录..." : "🔑 浏览器登录 ChatGPT Plus"}
                  </Button>
                  <Button
                    type="button"
                    size="sm"
                    variant="outline"
                    className="h-8 text-xs shrink-0"
                    disabled={!!busy}
                    onClick={() => void handleCodexImportCli()}
                  >
                    {busy === "codex_import" ? "导入中..." : "📥 导入 ~/.codex"}
                  </Button>
                  {info?.providers_status?.chatgpt_oauth?.available && (
                    <Button
                      type="button"
                      size="sm"
                      variant="ghost"
                      className="h-8 text-xs text-rose-400 shrink-0"
                      disabled={!!busy}
                      onClick={() => void handleCodexLogout()}
                    >
                      退出登录
                    </Button>
                  )}
                </div>
              </div>
            </div>
          </div>

          {/* Section C: 5 Toggleable LLM Pipeline Stages */}
          <div className="rounded-lg border border-border bg-bg-2/70 p-3.5 space-y-2.5">
            <div className="font-semibold text-fg">C. 5 个大模型参与环节开关（按需启停，关闭或无 Key 自动回退本地规则）</div>
            {[
              { label: "1. 智能语义粗剪（去重录 NG、口癖废词、挑出黄金钩子）", val: st1, set: setSt1 },
              { label: "2. AI 导演编排 + 自动英文检索词拉取 Pexels/Pixabay 实拍空镜", val: st2, set: setSt2 },
              { label: "3. 多模态对标视频深度拆解（6 帧拼图反推排版与节奏规则）", val: st3, set: setSt3 },
              { label: "4. 多模态「看图审片」视觉 QA（排查挡脸、文字溢出与低对比度）", val: st4, set: setSt4 },
              { label: "5. 字幕专有名词精校（不改时间轴）+ 3 版封面标题与发布文案", val: st5, set: setSt5 },
            ].map((item, idx) => (
              <div key={idx} className="flex items-center justify-between gap-3 py-1 border-b border-border/50 last:border-0">
                <span className="text-fg-2">{item.label}</span>
                <Switch checked={item.val} onCheckedChange={item.set} />
              </div>
            ))}
          </div>

          {/* Section D: Cloud GPU Portrait Matting API ("字在人后") */}
          <div className="rounded-lg border border-border bg-bg-2/70 p-3.5 space-y-3">
            <div className="flex items-center justify-between gap-2">
              <div className="font-semibold text-fg">D. 「字在人后」云端 GPU 人像抠图 API（免本地显卡）</div>
              <span className="font-mono text-[10px] text-emerald-400">
                {info?.fal_configured
                  ? `fal.ai (${info.fal_api_key_masked})`
                  : info?.replicate_configured
                    ? `Replicate (${info.replicate_api_token_masked})`
                    : info?.matting_custom_configured
                      ? "自定义端点已配"
                      : "未配置（自动回退本地）"}
              </span>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div className="space-y-1">
                <Label className="text-[11px] text-fg-2">抠像引擎路由</Label>
                <select
                  value={mattingProvider}
                  onChange={(e) => setMattingProvider(e.target.value as VideoLabSettingsInfo["matting_provider"])}
                  className="h-8 w-full rounded-md border border-border bg-bg-1 px-2 text-xs text-fg"
                >
                  <option value="auto">自动（优先云端 GPU → 失败自动回退本地）</option>
                  <option value="fal_bria">fal.ai Bria VRMBG 3.0（推荐 · ~$0.0033/秒）</option>
                  <option value="replicate_rvm">Replicate Robust Video Matting (RVM)</option>
                  <option value="custom_http">自定义 HTTP 抠像端点（国内/自建 GPU）</option>
                  <option value="local">纯本地 CPU（零费用）</option>
                </select>
              </div>
              <div className="space-y-1">
                <div className="flex items-center justify-between">
                  <Label className="text-[11px] text-fg-2">fal.ai API Key (fal.ai/dashboard/keys)</Label>
                  {info?.fal_configured && (
                    <button type="button" onClick={() => void handleClearKey("fal_api_key", "fal.ai Key")} className="text-[10px] text-rose-400 hover:underline">清除</button>
                  )}
                </div>
                <Input
                  type="password"
                  value={falKey}
                  onChange={(e) => setFalKey(e.target.value)}
                  placeholder={info?.fal_configured ? `已保存 (${info.fal_api_key_masked})，留空不变` : "粘贴 FAL_KEY"}
                  className="h-8 bg-bg-1 border-border font-mono text-xs"
                />
              </div>
              <div className="space-y-1">
                <div className="flex items-center justify-between">
                  <Label className="text-[11px] text-fg-2">Replicate API Token</Label>
                  {info?.replicate_configured && (
                    <button type="button" onClick={() => void handleClearKey("replicate_api_token", "Replicate Token")} className="text-[10px] text-rose-400 hover:underline">清除</button>
                  )}
                </div>
                <Input
                  type="password"
                  value={replicateToken}
                  onChange={(e) => setReplicateToken(e.target.value)}
                  placeholder={info?.replicate_configured ? `已保存 (${info.replicate_api_token_masked})，留空不变` : "r8_..."}
                  className="h-8 bg-bg-1 border-border font-mono text-xs"
                />
              </div>
              <div className="space-y-1">
                <Label className="text-[11px] text-fg-2">自定义抠像 API URL（可选）</Label>
                <Input
                  value={customMattingUrl}
                  onChange={(e) => setCustomMattingUrl(e.target.value)}
                  placeholder="https://your-gpu-host/matte (POST multipart video)"
                  className="h-8 bg-bg-1 border-border font-mono text-xs"
                />
              </div>
              <div className="space-y-1 sm:col-span-2">
                <div className="flex items-center justify-between">
                  <Label className="text-[11px] text-fg-2">自定义端点 Bearer Key（可选）</Label>
                  {info?.matting_custom_key_masked && (
                    <button type="button" onClick={() => void handleClearKey("matting_custom_key", "自定义抠像 Key")} className="text-[10px] text-rose-400 hover:underline">清除</button>
                  )}
                </div>
                <Input
                  type="password"
                  value={customMattingKey}
                  onChange={(e) => setCustomMattingKey(e.target.value)}
                  placeholder={info?.matting_custom_key_masked ? `已保存 (${info.matting_custom_key_masked})，留空不变` : "留空表示免鉴权"}
                  className="h-8 bg-bg-1 border-border font-mono text-xs"
                />
              </div>
            </div>

            <div className="flex items-center justify-between gap-3 pt-1 border-t border-border/50">
              <span className="text-fg-2">
                仅切片上传「字在人后」片段（只抠 10～15 秒，省 75%+ 云端费用与等待时间）
              </span>
              <Switch checked={mattingSegmentsOnly} onCheckedChange={setMattingSegmentsOnly} />
            </div>
          </div>

          {/* Section E: TTS Voice Cloning (MiniMax / ElevenLabs) & Digital Human Avatar (fal.ai Primary + HeyGen) */}
          <div className="rounded-lg border border-border bg-bg-2/70 p-3.5 space-y-3">
            <div className="flex items-center justify-between gap-2">
              <div className="font-semibold text-fg">E. 配音声音克隆（MiniMax / ElevenLabs）与数字人驱动（fal.ai 首选）</div>
              <span className="font-mono text-[10px] text-emerald-400">
                {info?.fal_configured ? "fal.ai ✓" : "fal.ai 未填"} · {info?.minimax_configured ? "MiniMax ✓" : "MiniMax 未填"}{info?.elevenlabs_configured ? " · 11Labs ✓" : ""}
              </span>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div className="space-y-1">
                <Label className="text-[11px] text-fg-2">配音引擎路由</Label>
                <select
                  value={ttsProvider}
                  onChange={(e) => setTtsProvider(e.target.value as NonNullable<VideoLabSettingsInfo["tts_provider"]>)}
                  className="h-8 w-full rounded-md border border-border bg-bg-1 px-2 text-xs text-fg"
                >
                  <option value="auto">自动（优先 MiniMax → 本地试听）</option>
                  <option value="minimax">MiniMax Speech v2（中文口播推荐）</option>
                  <option value="elevenlabs">ElevenLabs（多语种）</option>
                  <option value="local_edge">本地零费用试听</option>
                </select>
              </div>
              <div className="space-y-1">
                <div className="flex items-center justify-between">
                  <Label className="text-[11px] text-fg-2">MiniMax API Key</Label>
                  {info?.minimax_configured && (
                    <button type="button" onClick={() => void handleClearKey("minimax_api_key", "MiniMax Key")} className="text-[10px] text-rose-400 hover:underline">清除</button>
                  )}
                </div>
                <Input
                  type="password"
                  value={minimaxKey}
                  onChange={(e) => setMinimaxKey(e.target.value)}
                  placeholder={info?.minimax_configured ? `已保存 (${info.minimax_api_key_masked})，留空不变` : "粘贴 MINIMAX_API_KEY"}
                  className="h-8 bg-bg-1 border-border font-mono text-xs"
                />
              </div>
              <div className="space-y-1">
                <div className="flex items-center justify-between">
                  <Label className="text-[11px] text-fg-2">ElevenLabs API Key（可选）</Label>
                  {info?.elevenlabs_configured && (
                    <button type="button" onClick={() => void handleClearKey("elevenlabs_api_key", "ElevenLabs Key")} className="text-[10px] text-rose-400 hover:underline">清除</button>
                  )}
                </div>
                <Input
                  type="password"
                  value={elevenlabsKey}
                  onChange={(e) => setElevenlabsKey(e.target.value)}
                  placeholder={info?.elevenlabs_configured ? `已保存 (${info.elevenlabs_api_key_masked})，留空不变` : "sk_..."}
                  className="h-8 bg-bg-1 border-border font-mono text-xs"
                />
              </div>
              <div className="space-y-1">
                <Label className="text-[11px] text-fg-2">ElevenLabs Voice ID（可选）</Label>
                <Input
                  value={elevenlabsVoiceId}
                  onChange={(e) => setElevenlabsVoiceId(e.target.value)}
                  placeholder="21m00Tcm4TlvDq8ikWAM"
                  className="h-8 bg-bg-1 border-border font-mono text-xs"
                />
              </div>
              <div className="space-y-1">
                <Label className="text-[11px] text-fg-2">MiniMax Group ID & 区域</Label>
                <div className="flex gap-1.5">
                  <Input
                    value={minimaxGroupId}
                    onChange={(e) => setMinimaxGroupId(e.target.value)}
                    placeholder="GroupId（可选）"
                    className="h-8 bg-bg-1 border-border font-mono text-xs flex-1"
                  />
                  <select
                    value={minimaxRegion}
                    onChange={(e) => setMinimaxRegion(e.target.value as "cn" | "global")}
                    className="h-8 rounded-md border border-border bg-bg-1 px-2 text-xs text-fg"
                  >
                    <option value="cn">国内 cn</option>
                    <option value="global">国际 global</option>
                  </select>
                </div>
              </div>
              <div className="space-y-1">
                <Label className="text-[11px] text-fg-2">默认音色 / 克隆 Voice ID</Label>
                <Input
                  value={minimaxVoiceId}
                  onChange={(e) => setMinimaxVoiceId(e.target.value)}
                  placeholder="male-qn-qingse 或你的克隆音色 ID"
                  className="h-8 bg-bg-1 border-border font-mono text-xs"
                />
              </div>
              <div className="space-y-1">
                <Label className="text-[11px] text-fg-2">MiniMax Speech 模型（匹配官方 Skill）</Label>
                <select
                  value={minimaxSpeechModel}
                  onChange={(e) => setMinimaxSpeechModel(e.target.value)}
                  className="h-8 w-full rounded-md border border-border bg-bg-1 px-2 text-xs text-fg"
                >
                  <option value="speech-2.8-hd">speech-2.8-hd（官方最新旗舰 · 自动兼容回退 02-hd）</option>
                  <option value="speech-2.6-hd">speech-2.6-hd（高拟真稳定）</option>
                  <option value="speech-02-hd">speech-02-hd（经典兼容版）</option>
                </select>
              </div>
              <div className="space-y-1">
                <Label className="text-[11px] text-fg-2">数字人首选引擎（与 D 区共用 FAL_KEY）</Label>
                <select
                  value={avatarProvider}
                  onChange={(e) => setAvatarProvider(e.target.value as NonNullable<VideoLabSettingsInfo["avatar_provider"]>)}
                  className="h-8 w-full rounded-md border border-border bg-bg-1 px-2 text-xs text-fg"
                >
                  <option value="fal_omnihuman">fal.ai ByteDance OmniHuman（首选 · 1张照+音频）</option>
                  <option value="fal_lipsync">fal.ai Sync Labs v3（实拍底片+音频唇形同步）</option>
                  <option value="heygen">HeyGen v2/v3 Presenter（商业备选）</option>
                  <option value="local_demo">本地演练数字人（零费用测试）</option>
                </select>
              </div>
              <div className="space-y-1">
                <Label className="text-[11px] text-fg-2">fal.ai OmniHuman / Lip-Sync v3 模型</Label>
                <div className="flex gap-1.5">
                  <Input
                    value={falAvatarModel}
                    onChange={(e) => setFalAvatarModel(e.target.value)}
                    placeholder="fal-ai/bytedance/omnihuman"
                    className="h-8 bg-bg-1 border-border font-mono text-[11px] flex-1"
                  />
                  <Input
                    value={falLipsyncModel}
                    onChange={(e) => setFalLipsyncModel(e.target.value)}
                    placeholder="fal-ai/sync-lipsync/v3"
                    className="h-8 bg-bg-1 border-border font-mono text-[11px] flex-1"
                  />
                </div>
              </div>
              <div className="space-y-1">
                <div className="flex items-center justify-between">
                  <Label className="text-[11px] text-fg-2">HeyGen API Key（备选）</Label>
                  {info?.heygen_configured && (
                    <button type="button" onClick={() => void handleClearKey("heygen_api_key", "HeyGen Key")} className="text-[10px] text-rose-400 hover:underline">清除</button>
                  )}
                </div>
                <Input
                  type="password"
                  value={heygenKey}
                  onChange={(e) => setHeygenKey(e.target.value)}
                  placeholder={info?.heygen_configured ? `已保存 (${info.heygen_api_key_masked})，留空不变` : "留空则使用 fal.ai"}
                  className="h-8 bg-bg-1 border-border font-mono text-xs"
                />
              </div>
              <div className="space-y-1">
                <Label className="text-[11px] text-fg-2">HeyGen Avatar ID（备选）</Label>
                <Input
                  value={heygenAvatarId}
                  onChange={(e) => setHeygenAvatarId(e.target.value)}
                  placeholder="可选，填你的 HeyGen 分身 ID"
                  className="h-8 bg-bg-1 border-border font-mono text-xs"
                />
              </div>
            </div>

            <div className="flex items-center justify-between gap-3 pt-1 border-t border-border/50">
              <span className="text-fg-2">数字人默认绿幕直出（HeyGen/演练自动转 VP9-Alpha 真透明通道）</span>
              <Switch checked={avatarGreenScreen} onCheckedChange={setAvatarGreenScreen} />
            </div>
          </div>

          {/* Section F: Commercial Cost Budget Circuit Breaker & Workspace Disk Cleanup */}
          <div className="rounded-lg border border-border bg-bg-2/70 p-3.5 space-y-3">
            <div className="flex items-center justify-between">
              <div className="font-semibold text-fg">F. 商用成本熔断防呆 & 磁盘空间治理</div>
              <span className="font-mono text-[10px] text-emerald-300">
                今日已花 ${todaySpentUsd.toFixed(2)} / 上限 ${dailyBudgetUsd}
              </span>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 items-end">
              <div className="space-y-1">
                <Label className="text-[11px] text-fg-2">每日云端消费上限 (USD)</Label>
                <Input
                  type="number"
                  min={0}
                  step={1}
                  value={dailyBudgetUsd}
                  onChange={(e) => setDailyBudgetUsd(Number(e.target.value))}
                  className="h-8 bg-bg-1 border-border font-mono text-xs"
                />
              </div>
              <div className="space-y-1">
                <Label className="text-[11px] text-fg-2">单次任务熔断上限 (USD)</Label>
                <Input
                  type="number"
                  min={0}
                  step={1}
                  value={maxSingleJobUsd}
                  onChange={(e) => setMaxSingleJobUsd(Number(e.target.value))}
                  className="h-8 bg-bg-1 border-border font-mono text-xs"
                />
              </div>
              <div className="space-y-1">
                <Label className="text-[11px] text-fg-2">
                  工作区占用：{storageMb != null ? `${storageMb} MB` : "统计中..."}
                </Label>
                <div className="flex items-center gap-1.5">
                  <Button
                    size="sm"
                    variant="outline"
                    className="flex-1 h-8 text-[11px] px-2"
                    disabled={!!busy}
                    onClick={() => void handleCleanupStorage(168)}
                  >
                    {busy === "cleanup" ? "清理中..." : "🧹 7天前"}
                  </Button>
                  <Button
                    size="sm"
                    variant="outline"
                    className="flex-1 h-8 text-[11px] px-2 border-amber-500/40 text-amber-300 hover:bg-amber-500/10"
                    disabled={!!busy}
                    onClick={() => void handleCleanupStorage(0)}
                    title="清理全部渲染/预览/抠像临时缓存，工程草稿、原素材与自定义 BGM 均安全保留"
                  >
                    {busy === "cleanup_all" ? "清理中..." : "🗑️ 清理全部缓存"}
                  </Button>
                </div>
              </div>
            </div>
          </div>

          {/* Section G: Commercial White-Label Branding & Render Mastering */}
          <div className="rounded-lg border border-border bg-bg-2/70 p-3.5 space-y-3">
            <div className="flex items-center justify-between">
              <div className="font-semibold text-fg">G. 商用白标去水印 & 成片画质默认档</div>
              <span className="font-mono text-[10px] text-amber-300">留空即零第三方水印</span>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
              <div className="space-y-1">
                <Label className="text-[11px] text-fg-2">左上角品牌/频道名（留空隐藏）</Label>
                <Input
                  value={brandAuthorTag}
                  onChange={(e) => setBrandAuthorTag(e.target.value)}
                  placeholder="例如 @你的频道名（留空无水印）"
                  className="h-8 bg-bg-1 border-border text-xs"
                />
              </div>
              <div className="space-y-1">
                <Label className="text-[11px] text-fg-2">左下角角标说明（留空隐藏）</Label>
                <Input
                  value={brandDisclaimer}
                  onChange={(e) => setBrandDisclaimer(e.target.value)}
                  placeholder="留空不显示任何底部字样"
                  className="h-8 bg-bg-1 border-border text-xs"
                />
              </div>
              <div className="space-y-1">
                <Label className="text-[11px] text-fg-2">默认终渲编码档位</Label>
                <select
                  value={renderQualityPreset}
                  onChange={(e) => setRenderQualityPreset(e.target.value as "preview" | "commercial")}
                  className="h-8 w-full rounded-md border border-border bg-bg-1 px-2 text-xs text-fg"
                >
                  <option value="commercial">商业母带档 (CRF 17 · 192k)</option>
                  <option value="preview">快速预览档 (CRF 24 · 128k)</option>
                </select>
              </div>
            </div>
            <div className="flex flex-wrap items-center gap-6 pt-1 border-t border-border/50 text-[11px] text-fg-2">
              <label className="flex items-center gap-2 cursor-pointer">
                <Switch checked={showCornerHud} onCheckedChange={setShowCornerHud} />
                <span>显示顶部 HUD / 时间码</span>
              </label>
              <label className="flex items-center gap-2 cursor-pointer">
                <Switch checked={showChapterBar} onCheckedChange={setShowChapterBar} />
                <span>显示顶部动态章节进度条</span>
              </label>
            </div>
          </div>

          {/* Live Test Results */}
          {testResults && (
            <div className="rounded-lg border border-border bg-bg-2 p-3 space-y-1.5">
              <div className="font-semibold text-fg">连通性检测结果</div>
              {Object.entries(testResults).map(([k, v]) => (
                <div key={k} className="flex items-center justify-between text-[11px]">
                  <span className="font-mono text-fg-2">{k}</span>
                  <span className={`flex items-center gap-1 ${v.ok ? "text-emerald-400" : "text-amber-300"}`}>
                    {v.ok ? <CheckCircle2 className="h-3.5 w-3.5" /> : <XCircle className="h-3.5 w-3.5" />}
                    {v.message}
                  </span>
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="h-12 px-4 border-t border-border bg-bg-1 flex items-center justify-between">
          <Button size="sm" variant="outline" disabled={!!busy} onClick={() => void handleTest()}>
            <PlugZap className="h-3.5 w-3.5" /> {busy === "test" ? "检测中..." : "一键测试连通性"}
          </Button>
          <div className="flex items-center gap-2">
            <Button size="sm" variant="ghost" onClick={onClose}>取消</Button>
            <Button size="sm" disabled={!!busy} onClick={() => void handleSave()}>
              <Save className="h-3.5 w-3.5" /> {busy === "save" ? "保存中..." : "保存并立即生效"}
            </Button>
          </div>
        </div>
      </div>
    </div>
  );
};
