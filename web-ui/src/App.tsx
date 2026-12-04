import React, { useEffect, useMemo, useRef, useState } from "react";
import {
  Alert,
  Badge,
  Button,
  Card,
  Checkbox,
  Collapse,
  Empty,
  Form,
  Input,
  Layout,
  List,
  Progress,
  Row,
  Col,
  Segmented,
  Select,
  Space,
  Statistic,
  Steps,
  Switch,
  Table,
  Tabs,
  Tag,
  Typography,
  message,
} from "antd";
import {
  CheckCircleOutlined,
  CloseCircleOutlined,
  DownloadOutlined,
  FileTextOutlined,
  FolderOpenOutlined,
  InboxOutlined,
  LoadingOutlined,
  PlayCircleOutlined,
  RobotOutlined,
  ScissorOutlined,
  SettingOutlined,
  ThunderboltOutlined,
  VideoCameraOutlined,
} from "@ant-design/icons";
import { SettingsModal } from "./SettingsModal";
import type {
  AuthStatusResponse,
  EditSegment,
  HealthResponse,
  JobData,
  LogEntry,
  ModelCallTrace,
  SceneItem,
  StepInfo,
} from "./types";

const { Header, Content } = Layout;

const ACCENT_PRESETS = ["#F5C518", "#38BDF8", "#FB7185", "#10B981"];

const SCENE_TYPE_OPTIONS = [
  { value: "opener_wall", label: "开场大标题墙 (opener_wall)" },
  { value: "behind_head", label: "人物背后大字 (behind_head)" },
  { value: "checklist", label: "要点清单卡 (checklist)" },
  { value: "timeline", label: "时间轴卡 (timeline)" },
  { value: "prompt_box", label: "提示词高亮框 (prompt_box)" },
  { value: "stat_counter", label: "数字增长卡 (stat_counter)" },
  { value: "diagram_flow", label: "流程架构图 (diagram_flow)" },
  { value: "notify_stack", label: "通知弹窗栈 (notify_stack)" },
  { value: "broll_stage", label: "全屏空镜素材 (broll_stage)" },
];

const DEFAULT_STEPS: StepInfo[] = [
  { id: "preprocess", label: "音视频预处理", state: "pending", detail: "降噪 / -16 LUFS / 抠像", elapsed_ms: 0 },
  { id: "asr", label: "语音识别 ASR", state: "pending", detail: "Faster-Whisper 词级对齐", elapsed_ms: 0 },
  { id: "rough_cut", label: "智能粗剪 EDL", state: "pending", detail: "去静音 / 语气词 / 口误判重", elapsed_ms: 0 },
  { id: "director", label: "AI 导演分镜", state: "pending", detail: "章节 / 动效卡片 / 字幕", elapsed_ms: 0 },
  { id: "render", label: "Remotion 合成", state: "pending", detail: "混音 / 逐帧渲染 MP4", elapsed_ms: 0 },
];

function tagColorForLevel(level?: string): string {
  if (level === "ok") return "success";
  if (level === "warn") return "warning";
  if (level === "error") return "error";
  return "processing";
}

export const App: React.FC = () => {
  const [messageApi, contextHolder] = message.useMessage();
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [authStatus, setAuthStatus] = useState<AuthStatusResponse | null>(null);
  const [settingsOpen, setSettingsOpen] = useState(false);

  // Left workbench form state
  const [mode, setMode] = useState<"video" | "script">("video");
  const [videoPath, setVideoPath] = useState("");
  const [chosenFileName, setChosenFileName] = useState("");
  const [scriptText, setScriptText] = useState("");
  const [mainTitle, setMainTitle] = useState("");
  const [aspect, setAspect] = useState("16:9");
  const [accent, setAccent] = useState("#F5C518");
  const [roughCut, setRoughCut] = useState(true);
  const [greenScreen, setGreenScreen] = useState(false);
  const [useHeygen, setUseHeygen] = useState(false);

  // Job & live telemetry state
  const [jobId, setJobId] = useState<string | null>(null);
  const [jobData, setJobData] = useState<JobData | null>(null);
  const [steps, setSteps] = useState<StepInfo[]>(DEFAULT_STEPS);
  const [logs, setLogs] = useState<LogEntry[]>([]);
  const [modelCalls, setModelCalls] = useState<ModelCallTrace[]>([]);
  const [progress, setProgress] = useState(0);
  const [statusMessage, setStatusMessage] = useState("准备就绪，选择素材后点击启动");
  const [jobStatus, setJobStatus] = useState<string>("idle");
  const [analyzing, setAnalyzing] = useState(false);
  const [rendering, setRendering] = useState(false);
  const [activeTab, setActiveTab] = useState<string>("telemetry");
  const [keepIds, setKeepIds] = useState<Set<number>>(new Set());

  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const consoleEndRef = useRef<HTMLDivElement | null>(null);
  const esRef = useRef<EventSource | null>(null);

  async function refreshEnvAndAuth() {
    try {
      const [h, a] = await Promise.all([
        fetch("/api/health").then((r) => r.json()),
        fetch("/api/auth/status").then((r) => r.json()),
      ]);
      setHealth(h);
      setAuthStatus(a);
    } catch {
      // ignore initial boot transient
    }
  }

  useEffect(() => {
    void refreshEnvAndAuth();
    return () => {
      esRef.current?.close();
    };
  }, []);

  useEffect(() => {
    consoleEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [logs]);

  const activeBrainLabel = useMemo(() => {
    if (!authStatus) return { text: "检测中...", status: "default" as const };
    const b = authStatus.brains || {};
    const p = authStatus.selected_provider || "auto";
    if (p === "rules") return { text: "纯本地规则", status: "warning" as const };
    if (b.antigravity_cli?.available && (p === "auto" || p === "antigravity")) {
      return { text: "Antigravity CLI", status: "success" as const };
    }
    if (b.chatgpt_oauth?.logged_in && (p === "auto" || p === "chatgpt_oauth")) {
      return { text: "ChatGPT Plus", status: "success" as const };
    }
    if (b.openai_api?.available && (p === "auto" || p === "openai_api")) {
      return { text: "OpenAI API", status: "success" as const };
    }
    return { text: "本地规则回退", status: "warning" as const };
  }, [authStatus]);

  async function handleChooseVideo() {
    if (window.autocutDesktop?.selectVideoFile) {
      const path = await window.autocutDesktop.selectVideoFile();
      if (path) {
        setVideoPath(path);
        setChosenFileName(path);
      }
      return;
    }
    fileInputRef.current?.click();
  }

  async function handleFileUpload(file?: File) {
    if (!file) return;
    setStatusMessage(`正在上传 ${file.name}...`);
    const fd = new FormData();
    fd.append("file", file);
    try {
      const res = await fetch("/api/upload", { method: "POST", body: fd });
      const data = await res.json();
      setVideoPath(data.path);
      setChosenFileName(file.name);
      setStatusMessage("视频上传完成，可点击启动分析");
    } catch (err) {
      messageApi.error(`上传失败：${String(err)}`);
    }
  }

  async function refreshJob(id: string) {
    const data: JobData = await fetch(`/api/jobs/${id}`).then((r) => r.json());
    setJobData(data);
    setSteps(data.steps || DEFAULT_STEPS);
    setModelCalls(data.model_calls || []);
    if (data.logs?.length) setLogs(data.logs);
    if (data.edl?.segments) {
      setKeepIds(new Set(data.edl.segments.filter((s) => s.keep).map((s) => s.id)));
    }
  }

  function listenJobEvents(id: string, onFinal?: (status: string) => void) {
    esRef.current?.close();
    const es = new EventSource(`/api/jobs/${id}/events`);
    esRef.current = es;
    es.onmessage = async (ev) => {
      const data = JSON.parse(ev.data);
      if (data.type === "log" && data.entry) {
        setLogs((prev) => [...prev, data.entry as LogEntry]);
      } else if (data.type === "steps") {
        setSteps(data.steps || DEFAULT_STEPS);
      } else if (data.type === "model_calls") {
        setModelCalls(data.model_calls || []);
      } else if (data.type === "status") {
        setProgress(data.progress || 0);
        setStatusMessage(data.message || "");
        setJobStatus(data.status || "running");
        if (data.steps) setSteps(data.steps);
        if (["analyzed", "done", "error"].includes(data.status)) {
          es.close();
          await refreshJob(id);
          onFinal?.(data.status);
        }
      }
    };
  }

  async function handleStartAnalyze() {
    setAnalyzing(true);
    setLogs([]);
    setModelCalls([]);
    setJobData(null);
    setProgress(4);
    setJobStatus("running");
    setStatusMessage("初始化处理流水线...");
    setActiveTab("telemetry");
    try {
      const res = await fetch("/api/jobs/analyze", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          mode,
          input_video: videoPath,
          script_text: scriptText,
          aspect,
          title: mainTitle,
          accent,
          rough_cut: roughCut,
          green_screen: greenScreen,
          use_heygen: useHeygen,
        }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "任务启动失败");
      setJobId(data.job_id);
      listenJobEvents(data.job_id, (st) => {
        setAnalyzing(false);
        if (st === "error") messageApi.error("分析任务失败，请查看控制台日志");
        else messageApi.success("分析与 AI 分镜编排完成！");
      });
    } catch (err) {
      setAnalyzing(false);
      setJobStatus("error");
      messageApi.error(err instanceof Error ? err.message : String(err));
    }
  }

  async function handleApplyRecut() {
    if (!jobId) return;
    setProgress(60);
    setStatusMessage("按勾选句段重新裁剪并刷新分镜...");
    try {
      const res = await fetch(`/api/jobs/${jobId}/recut`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          keep_ids: Array.from(keepIds),
          aspect,
          title: mainTitle,
          accent,
        }),
      });
      if (!res.ok) throw new Error("重排失败");
      await refreshJob(jobId);
      setProgress(100);
      setStatusMessage("时间轴与分镜已更新");
      messageApi.success("已应用勾选重排并刷新分镜");
    } catch (err) {
      messageApi.error(String(err));
    }
  }

  async function handleStartRender() {
    if (!jobId || !jobData) return;
    setRendering(true);
    setJobStatus("rendering");
    setActiveTab("telemetry");
    const sbKeys = Object.keys(jobData.storyboards || {});
    const singleSb = sbKeys.length === 1 ? jobData.storyboards[sbKeys[0]] : null;
    try {
      const res = await fetch(`/api/jobs/${jobId}/render`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ aspect, storyboard: singleSb }),
      });
      if (!res.ok) throw new Error("无法启动渲染");
      listenJobEvents(jobId, (st) => {
        setRendering(false);
        if (st === "done") {
          setActiveTab("output");
          messageApi.success("Remotion 成片渲染完成！");
        } else if (st === "error") {
          messageApi.error("渲染失败，请检查控制台日志");
        }
      });
    } catch (err) {
      setRendering(false);
      messageApi.error(String(err));
    }
  }

  function handleUpdateScene(idx: number, field: "type" | "title", val: string) {
    if (!jobData) return;
    const next = { ...jobData, storyboards: { ...jobData.storyboards } };
    Object.keys(next.storyboards).forEach((k) => {
      const sb = next.storyboards[k];
      const scenes = [...sb.scenes];
      const sc = { ...scenes[idx] };
      sc[field] = val;
      if (field === "type") {
        sc.speaker_layout = val === "behind_head" ? "fullscreen" : "pip_bottom_left";
      }
      if (field === "title" && sc.type === "behind_head") {
        sc.data = { ...(sc.data || {}), big_text: val };
      }
      scenes[idx] = sc;
      next.storyboards[k] = { ...sb, scenes };
    });
    setJobData(next);
  }

  async function handleOpenOutDir() {
    if (!jobData?.job_dir) return;
    if (window.autocutDesktop?.openPath) {
      await window.autocutDesktop.openPath(jobData.job_dir);
    } else {
      messageApi.info(`输出目录：${jobData.job_dir}`);
    }
  }

  const edlSegments = jobData?.edl?.segments || [];
  const keptCount = edlSegments.filter((s) => keepIds.has(s.id)).length;

  const firstSbKey = Object.keys(jobData?.storyboards || {})[0];
  const currentSb = firstSbKey ? jobData?.storyboards[firstSbKey] : null;
  const outputEntries = Object.entries(jobData?.outputs || {});

  const cutStatText = useMemo(() => {
    const edl = jobData?.edl;
    if (!edl || edl.duration_src <= 0) return "--";
    const pct = Math.round((1 - edl.duration_out / edl.duration_src) * 100);
    return `${edl.duration_src.toFixed(1)}s → ${edl.duration_out.toFixed(1)}s (${pct >= 0 ? `-${pct}` : `+${Math.abs(pct)}`}%)`;
  }, [jobData?.edl]);

  const currentStepIndex = useMemo(() => {
    const runIdx = steps.findIndex((s) => s.state === "running" || s.state === "error");
    if (runIdx >= 0) return runIdx;
    const doneCount = steps.filter((s) => s.state === "done").length;
    return Math.min(doneCount, steps.length - 1);
  }, [steps]);

  return (
    <Layout className="studio-shell">
      {contextHolder}
      <Header className="studio-header">
        <Space size="middle">
          <Space size="small">
            <ScissorOutlined style={{ fontSize: 18, color: "#f5c518" }} />
            <Typography.Text strong style={{ fontSize: 16 }}>
              AutoCut Studio
            </Typography.Text>
            <Tag color="gold" className="mono">
              v0.2.1
            </Tag>
          </Space>
          <Typography.Text type="secondary" style={{ fontSize: 12 }}>
            智能粗剪与 Remotion 包装工作台
          </Typography.Text>
        </Space>

        <Space size="middle">
          <Tag
            style={{ cursor: "pointer", padding: "3px 10px" }}
            onClick={() => setSettingsOpen(true)}
          >
            <Badge status={activeBrainLabel.status} text={`AI 大脑：${activeBrainLabel.text}`} />
          </Tag>

          <Tag style={{ padding: "3px 10px" }}>
            <Badge
              status={health?.ffmpeg ? "success" : "error"}
              text={`${health?.ffmpeg ? "FFmpeg 就绪" : "缺少 FFmpeg"} · ${health?.chrome ? "Chrome 就绪" : "内置引擎"}`}
            />
          </Tag>

          <Button
            type="primary"
            ghost
            size="small"
            icon={<SettingOutlined />}
            onClick={() => setSettingsOpen(true)}
          >
            AI 授权与设置
          </Button>
        </Space>
      </Header>

      <Content className="studio-content">
        {/* 5-Stage Pipeline Steps */}
        <Card size="small" bordered>
          <Steps
            size="small"
            current={currentStepIndex}
            items={steps.map((st, idx) => ({
              title: `${String(idx + 1).padStart(2, "0")} ${st.label}`,
              subTitle: st.elapsed_ms ? `${(st.elapsed_ms / 1000).toFixed(1)}s` : undefined,
              description: st.detail,
              status:
                st.state === "done"
                  ? "finish"
                  : st.state === "running"
                  ? "process"
                  : st.state === "error"
                  ? "error"
                  : "wait",
              icon:
                st.state === "running" ? (
                  <LoadingOutlined />
                ) : st.state === "done" ? (
                  <CheckCircleOutlined />
                ) : st.state === "error" ? (
                  <CloseCircleOutlined />
                ) : undefined,
            }))}
          />
        </Card>

        <div className="workbench-grid">
          {/* Left Inspector */}
          <Card
            size="small"
            title={
              <Space>
                <VideoCameraOutlined style={{ color: "#f5c518" }} />
                <span>素材输入与包装参数</span>
              </Space>
            }
          >
            <Space direction="vertical" size="middle" style={{ width: "100%" }}>
              <Segmented
                block
                value={mode}
                onChange={(v) => setMode(v as "video" | "script")}
                options={[
                  { label: "本地视频导入", value: "video", icon: <VideoCameraOutlined /> },
                  { label: "纯文稿驱动", value: "script", icon: <FileTextOutlined /> },
                ]}
              />

              {mode === "video" ? (
                <Space direction="vertical" size="small" style={{ width: "100%" }}>
                  <div
                    className="drop-box"
                    onClick={handleChooseVideo}
                    onDragOver={(e) => e.preventDefault()}
                    onDrop={(e) => {
                      e.preventDefault();
                      const file = e.dataTransfer.files?.[0];
                      if (file) void handleFileUpload(file);
                    }}
                  >
                    <InboxOutlined style={{ fontSize: 26, color: "#f5c518" }} />
                    <div style={{ marginTop: 6, fontSize: 13 }}>
                      点击选择本地 MP4 / MOV（或拖拽到此处）
                    </div>
                    {chosenFileName && (
                      <Typography.Text
                        type="warning"
                        style={{ fontSize: 12, wordBreak: "break-all", display: "block", marginTop: 4 }}
                      >
                        {chosenFileName}
                      </Typography.Text>
                    )}
                  </div>
                  <input
                    ref={fileInputRef}
                    type="file"
                    accept="video/*"
                    style={{ display: "none" }}
                    onChange={(e) => void handleFileUpload(e.target.files?.[0])}
                  />
                  <Input
                    value={videoPath}
                    onChange={(e) => setVideoPath(e.target.value)}
                    placeholder="例如 C:\Videos\raw_talk.mp4"
                    prefix={<FolderOpenOutlined />}
                  />
                </Space>
              ) : (
                <Input.TextArea
                  rows={5}
                  value={scriptText}
                  onChange={(e) => setScriptText(e.target.value)}
                  placeholder="把口播逐字稿粘贴到这里，每句一行效果更佳..."
                />
              )}

              <Form layout="vertical" size="middle">
                <Form.Item label="开场主标题（留空由 AI 自动提炼）" style={{ marginBottom: 10 }}>
                  <Input
                    value={mainTitle}
                    onChange={(e) => setMainTitle(e.target.value)}
                    placeholder="例如：AI 一键剪辑自由"
                  />
                </Form.Item>

                <Row gutter={12}>
                  <Col span={14}>
                    <Form.Item label="输出画幅" style={{ marginBottom: 10 }}>
                      <Select
                        value={aspect}
                        onChange={setAspect}
                        options={[
                          { value: "16:9", label: "16:9 横屏 (1920×1080)" },
                          { value: "9:16", label: "9:16 竖屏 (1080×1920)" },
                          { value: "both", label: "横屏 + 竖屏双出" },
                        ]}
                      />
                    </Form.Item>
                  </Col>
                  <Col span={10}>
                    <Form.Item label="主强调色" style={{ marginBottom: 10 }}>
                      <Space size={6} style={{ height: 32 }}>
                        {ACCENT_PRESETS.map((hex) => (
                          <div
                            key={hex}
                            className={`swatch-dot ${accent === hex ? "active" : ""}`}
                            style={{ background: hex }}
                            onClick={() => setAccent(hex)}
                          />
                        ))}
                        <input
                          type="color"
                          value={accent}
                          onChange={(e) => setAccent(e.target.value)}
                          style={{
                            width: 24,
                            height: 24,
                            border: "none",
                            background: "transparent",
                            padding: 0,
                            cursor: "pointer",
                          }}
                        />
                      </Space>
                    </Form.Item>
                  </Col>
                </Row>

                <Card size="small" style={{ background: "#181c23" }}>
                  <Space direction="vertical" size="small" style={{ width: "100%" }}>
                    <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                      <Typography.Text style={{ fontSize: 13 }}>智能粗剪（删静音/口误）</Typography.Text>
                      <Switch size="small" checked={roughCut} onChange={setRoughCut} />
                    </div>
                    <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                      <Typography.Text style={{ fontSize: 13 }}>绿幕抠像（透明背景）</Typography.Text>
                      <Switch size="small" checked={greenScreen} onChange={setGreenScreen} />
                    </div>
                    <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                      <Typography.Text style={{ fontSize: 13 }}>HeyGen 数字人合成</Typography.Text>
                      <Switch size="small" checked={useHeygen} onChange={setUseHeygen} />
                    </div>
                  </Space>
                </Card>
              </Form>

              <div>
                <Button
                  type="primary"
                  size="large"
                  block
                  icon={<ThunderboltOutlined />}
                  loading={analyzing}
                  onClick={handleStartAnalyze}
                >
                  ① 启动预处理 · 粗剪 · AI 分镜
                </Button>
                <div style={{ marginTop: 10 }}>
                  <Progress
                    percent={progress}
                    size="small"
                    status={jobStatus === "error" ? "exception" : jobStatus === "done" ? "success" : "active"}
                  />
                  <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                    {statusMessage}
                  </Typography.Text>
                </div>
              </div>

              <Button
                size="large"
                block
                icon={<PlayCircleOutlined />}
                disabled={!Object.keys(jobData?.storyboards || {}).length}
                loading={rendering}
                onClick={handleStartRender}
                style={{
                  borderColor: "#10b981",
                  color: Object.keys(jobData?.storyboards || {}).length ? "#10b981" : undefined,
                }}
              >
                ② 一键渲染 Remotion 成片
              </Button>
            </Space>
          </Card>

          {/* Right Workspace */}
          <Space direction="vertical" size="middle" style={{ width: "100%", minWidth: 0 }}>
            {/* Top KPI Row */}
            <Row gutter={12}>
              <Col xs={12} sm={6}>
                <Card size="small">
                  <Statistic
                    title="当前任务 ID"
                    value={jobId || "--"}
                    valueStyle={{ fontSize: 16, fontFamily: "JetBrains Mono, monospace" }}
                  />
                </Card>
              </Col>
              <Col xs={12} sm={6}>
                <Card size="small">
                  <Statistic
                    title="粗剪时长压缩"
                    value={cutStatText}
                    valueStyle={{ fontSize: 15, color: "#f5c518", fontFamily: "JetBrains Mono, monospace" }}
                  />
                </Card>
              </Col>
              <Col xs={12} sm={6}>
                <Card size="small">
                  <Statistic
                    title="AI 大脑调用"
                    value={modelCalls.length}
                    suffix="次"
                    valueStyle={{ fontSize: 16 }}
                  />
                </Card>
              </Col>
              <Col xs={12} sm={6}>
                <Card size="small">
                  <Statistic
                    title="分镜场景 / 成片"
                    value={`${currentSb?.scenes?.length || 0} / ${outputEntries.length}`}
                    valueStyle={{ fontSize: 16 }}
                  />
                </Card>
              </Col>
            </Row>

            {/* Focused Tabbed Workspace */}
            <Card size="small">
              <Tabs
                activeKey={activeTab}
                onChange={setActiveTab}
                tabBarExtraContent={
                  <Space>
                    {activeTab === "edl" && (
                      <>
                        <Button
                          size="small"
                          disabled={!edlSegments.length}
                          onClick={() =>
                            setKeepIds((prev) =>
                              prev.size === edlSegments.length
                                ? new Set()
                                : new Set(edlSegments.map((s) => s.id))
                            )
                          }
                        >
                          全选 / 清空
                        </Button>
                        <Button
                          type="primary"
                          size="small"
                          disabled={!jobData?.edl}
                          onClick={handleApplyRecut}
                        >
                          应用勾选重排
                        </Button>
                      </>
                    )}
                    <Button
                      size="small"
                      icon={<FolderOpenOutlined />}
                      disabled={!jobData?.job_dir}
                      onClick={handleOpenOutDir}
                    >
                      打开输出目录
                    </Button>
                  </Space>
                }
                items={[
                  {
                    key: "telemetry",
                    label: `运行监控与模型追踪 (${logs.length})`,
                    children: (
                      <Row gutter={12}>
                        <Col xs={24} lg={11}>
                          <Card
                            size="small"
                            title={
                              <Space>
                                <RobotOutlined style={{ color: "#38bdf8" }} />
                                <span>LLM 调用追踪 ({modelCalls.length})</span>
                              </Space>
                            }
                          >
                            <div className="call-scroll">
                              {modelCalls.length === 0 ? (
                                <Empty
                                  image={Empty.PRESENTED_IMAGE_SIMPLE}
                                  description="启动任务后，实时显示每次调用 Antigravity / ChatGPT Plus / 规则的耗时与返回 JSON"
                                />
                              ) : (
                                <List
                                  size="small"
                                  dataSource={modelCalls}
                                  renderItem={(c) => {
                                    const ok = c.status === "success";
                                    return (
                                      <List.Item style={{ padding: "8px 0" }}>
                                        <Card size="small" style={{ width: "100%", background: "#181c23" }}>
                                          <div
                                            style={{
                                              display: "flex",
                                              justifyContent: "space-between",
                                              alignItems: "center",
                                              gap: 8,
                                            }}
                                          >
                                            <Typography.Text strong style={{ fontSize: 13 }}>
                                              {c.stage}
                                            </Typography.Text>
                                            <Tag color={ok ? "success" : "warning"}>
                                              {c.provider} · {c.model} · {c.duration_ms}ms
                                            </Tag>
                                          </div>
                                          {c.error && (
                                            <Alert
                                              style={{ marginTop: 8 }}
                                              type="warning"
                                              showIcon
                                              message={c.error}
                                            />
                                          )}
                                          <Collapse
                                            ghost
                                            size="small"
                                            style={{ marginTop: 4 }}
                                            items={[
                                              {
                                                key: "res",
                                                label: (
                                                  <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                                                    响应摘要（提示词 {c.prompt_chars} 字符）
                                                  </Typography.Text>
                                                ),
                                                children: (
                                                  <pre
                                                    style={{
                                                      margin: 0,
                                                      whiteSpace: "pre-wrap",
                                                      fontSize: 11,
                                                      color: "#d1d5db",
                                                    }}
                                                  >
                                                    {c.response_preview}
                                                  </pre>
                                                ),
                                              },
                                            ]}
                                          />
                                        </Card>
                                      </List.Item>
                                    );
                                  }}
                                />
                              )}
                            </div>
                          </Card>
                        </Col>

                        <Col xs={24} lg={13}>
                          <Card
                            size="small"
                            title={
                              <Space>
                                <Badge status={analyzing || rendering ? "processing" : "default"} />
                                <span>实时执行控制台 (Live Console)</span>
                              </Space>
                            }
                          >
                            <div className="console-panel">
                              {logs.length === 0 ? (
                                <Typography.Text type="secondary">
                                  等待启动任务...
                                </Typography.Text>
                              ) : (
                                logs.map((entry, idx) => (
                                  <div className="console-row" key={`${entry.ts}-${idx}`}>
                                    <span className="console-ts">{entry.ts}</span>
                                    <Tag
                                      color={tagColorForLevel(entry.level)}
                                      style={{ margin: 0, minWidth: 88, textAlign: "center" }}
                                    >
                                      {entry.tag}
                                    </Tag>
                                    <span style={{ wordBreak: "break-word" }}>{entry.msg}</span>
                                  </div>
                                ))
                              )}
                              <div ref={consoleEndRef} />
                            </div>
                          </Card>
                        </Col>
                      </Row>
                    ),
                  },
                  {
                    key: "edl",
                    label: `粗剪时间轴审核 ${edlSegments.length ? `(${keptCount}/${edlSegments.length})` : ""}`,
                    children: edlSegments.length === 0 ? (
                      <Empty
                        image={Empty.PRESENTED_IMAGE_SIMPLE}
                        description="完成步骤 ① 分析后，这里将列出每句话的时间段与剔除原因"
                      />
                    ) : (
                      <Table<EditSegment>
                        size="small"
                        rowKey="id"
                        pagination={false}
                        scroll={{ y: 390 }}
                        dataSource={edlSegments}
                        columns={[
                          {
                            title: "保留",
                            width: 64,
                            align: "center",
                            render: (_, seg) => (
                              <Checkbox
                                checked={keepIds.has(seg.id)}
                                onChange={(e) => {
                                  setKeepIds((prev) => {
                                    const next = new Set(prev);
                                    if (e.target.checked) next.add(seg.id);
                                    else next.delete(seg.id);
                                    return next;
                                  });
                                }}
                              />
                            ),
                          },
                          {
                            title: "原片时间",
                            width: 120,
                            render: (_, seg) => (
                              <Tag className="mono">
                                {seg.src_start.toFixed(1)}-{seg.src_end.toFixed(1)}s
                              </Tag>
                            ),
                          },
                          {
                            title: "口播内容",
                            dataIndex: "text",
                            render: (text: string, seg) => (
                              <Typography.Text delete={!keepIds.has(seg.id)} type={!keepIds.has(seg.id) ? "secondary" : undefined}>
                                {text}
                              </Typography.Text>
                            ),
                          },
                          {
                            title: "判重/过滤说明",
                            width: 180,
                            render: (_, seg) =>
                              seg.reason ? (
                                <Tag color="error">{seg.reason}</Tag>
                              ) : (
                                <Tag color="success">保留</Tag>
                              ),
                          },
                        ]}
                      />
                    ),
                  },
                  {
                    key: "scenes",
                    label: `AI 导演分镜 ${currentSb ? `(${currentSb.scenes.length})` : ""}`,
                    children: !currentSb ? (
                      <Empty
                        image={Empty.PRESENTED_IMAGE_SIMPLE}
                        description="分镜生成后，可在此微调每段视频的动效组件与标题"
                      />
                    ) : (
                      <Space direction="vertical" size="small" style={{ width: "100%" }}>
                        <Space wrap>
                          {(currentSb.chapters || []).map((ch) => (
                            <Tag color="gold" key={ch.id}>
                              {ch.id} · {ch.title}
                            </Tag>
                          ))}
                        </Space>
                        <Table<SceneItem>
                          size="small"
                          rowKey={(_, idx) => String(idx)}
                          pagination={false}
                          scroll={{ y: 360 }}
                          dataSource={currentSb.scenes}
                          columns={[
                            {
                              title: "时间段",
                              width: 120,
                              render: (_, sc) => (
                                <Tag className="mono">
                                  {sc.start.toFixed(1)}-{sc.end.toFixed(1)}s
                                </Tag>
                              ),
                            },
                            {
                              title: "动效组件类型",
                              width: 240,
                              render: (_, sc, idx) => (
                                <Select
                                  size="small"
                                  style={{ width: "100%" }}
                                  value={sc.type}
                                  onChange={(val) => handleUpdateScene(idx, "type", val)}
                                  options={SCENE_TYPE_OPTIONS}
                                />
                              ),
                            },
                            {
                              title: "卡片主标题 / 文案",
                              render: (_, sc, idx) => (
                                <Input
                                  size="small"
                                  value={sc.title || ""}
                                  onChange={(e) => handleUpdateScene(idx, "title", e.target.value)}
                                />
                              ),
                            },
                          ]}
                        />
                      </Space>
                    ),
                  },
                  {
                    key: "output",
                    label: `成片预览与导出 ${outputEntries.length ? `(${outputEntries.length})` : ""}`,
                    children: outputEntries.length === 0 ? (
                      <Empty
                        image={Empty.PRESENTED_IMAGE_SIMPLE}
                        description="点击左侧「② 一键渲染 Remotion 成片」后，成品视频将显示在此播放与下载"
                      />
                    ) : (
                      <Row gutter={16}>
                        {outputEntries.map(([tagName, fname]) => {
                          const url = `/api/jobs/${jobData?.job_id}/download/${fname}`;
                          return (
                            <Col xs={24} md={12} key={tagName}>
                              <Card
                                size="small"
                                title={
                                  <Space>
                                    <Tag color="gold">{tagName.toUpperCase()}</Tag>
                                    <span>{fname}</span>
                                  </Space>
                                }
                                extra={
                                  <Button
                                    type="primary"
                                    size="small"
                                    icon={<DownloadOutlined />}
                                    href={url}
                                    download={fname}
                                  >
                                    下载成片
                                  </Button>
                                }
                              >
                                <video className="video-player" controls src={url} />
                              </Card>
                            </Col>
                          );
                        })}
                      </Row>
                    ),
                  },
                ]}
              />
            </Card>
          </Space>
        </div>
      </Content>

      <SettingsModal
        open={settingsOpen}
        authStatus={authStatus}
        onClose={() => setSettingsOpen(false)}
        onSaved={refreshEnvAndAuth}
        messageApi={messageApi}
      />
    </Layout>
  );
};
