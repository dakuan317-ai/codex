import React, { useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  Copy,
  Eye,
  ShieldCheck,
  Terminal,
  XCircle,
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
import type { HealthInfo, PreflightReport, VisualQAReport } from "../types";
import { videolabApi } from "../api";

interface Props {
  preflight: PreflightReport | null;
  preflightBusy?: boolean;
  preflightUpdatedAt?: string;
  scannedRowCount?: number;
  videoFps?: number;
  qaReport: VisualQAReport | null;
  onQaReportChange: (r: VisualQAReport) => void;
  onRunPreflight: () => void | Promise<void>;
  lastRenderedPath: string;
  health: HealthInfo | null;
  onToast: (msg: string) => void;
}

const NINE_RULES = [
  { id: "FRAME_ALIGN", title: "整数帧对齐", desc: "杜绝 1 帧错位与转场 Nothing ends where this clip starts" },
  { id: "DURATION_BOUND", title: "真实时长钳制", desc: "ffprobe 实测长度，防止同轨后续片段被吞" },
  { id: "NORM_COORDS", title: "比例坐标保护", desc: "[-0.5, 0.5] 比例坐标校验，防画面跑出屏幕变黑" },
  { id: "AUDIO_SEPARATION", title: "人声音轨抽离", desc: "多视频混排时抽离纯净人声到 A1 轨防丢块" },
  { id: "KEYWORD_BEAT_SYNC", title: "关键词毫秒卡点", desc: "卡在关键词吐字瞬间，而非系统性早一拍的句首" },
  { id: "AB_ALTERNATION", title: "A/B-roll 交替防呆", desc: "自动打断连续超过 2 个同类型镜头（用口播呼吸或板书打断）" },
  { id: "STATIC_DURATION", title: "防静态超 6.5s", desc: "单镜头超 6.5s 无动态运镜时自动补加 110% 推镜微动态" },
  { id: "SAFE_ZONE_FACE", title: "人脸安全区避让", desc: "贴纸与组件锁定胸前/角落，严禁遮挡面部" },
  { id: "LOW_MEM_2D", title: "8GB 低内存 2D 保护", desc: "限制真 WebGL 3D 画布数量，改用 2D 数学投影" },
];

export const VisualQAView: React.FC<Props> = ({
  preflight,
  preflightBusy = false,
  preflightUpdatedAt = "",
  scannedRowCount = 0,
  videoFps = 30,
  qaReport,
  onQaReportChange,
  onRunPreflight,
  lastRenderedPath,
  health,
  onToast,
}) => {
  const [targetVideo, setTargetVideo] = useState(lastRenderedPath);
  React.useEffect(() => {
    if (lastRenderedPath) setTargetVideo(lastRenderedPath);
  }, [lastRenderedPath]);
  const [auditing, setAuditing] = useState(false);

  const handleAudit = async () => {
    const path = targetVideo.trim() || lastRenderedPath;
    if (!path) {
      onToast("请先渲染一条成片，或输入本地 MP4 路径");
      return;
    }
    setAuditing(true);
    try {
      const effectiveFps = Number.isFinite(videoFps) && videoFps > 0 ? Math.round(videoFps) : 30;
      const rep = await videolabApi.runVisualQA(path, effectiveFps);
      onQaReportChange(rep);
      onToast(rep.summary);
    } catch (e) {
      onToast(`视觉 QA 失败：${String(e)}`);
    } finally {
      setAuditing(false);
    }
  };

  const copyText = async (txt: string, label: string) => {
    try {
      if (navigator.clipboard && typeof navigator.clipboard.writeText === "function") {
        await navigator.clipboard.writeText(txt);
        onToast(`已复制 ${label}`);
        return;
      }
      const ta = document.createElement("textarea");
      ta.value = txt;
      ta.style.position = "fixed";
      ta.style.opacity = "0";
      document.body.appendChild(ta);
      ta.select();
      const ok = document.execCommand("copy");
      document.body.removeChild(ta);
      if (ok) {
        onToast(`已复制 ${label}`);
      } else {
        onToast(`复制 ${label} 失败：浏览器拒绝剪贴板权限，请手动选中复制`);
      }
    } catch {
      onToast(`复制 ${label} 失败：无法访问系统剪贴板，请手动选中复制`);
    }
  };

  const neonCmd =
    health?.neon_alias_cmd ||
    'echo "alias neon=\'agy --model gemini-4-neon-high --dangerously-skip-permissions\'" >> ~/.zshrc && source ~/.zshrc';

  const mcpSnippet = JSON.stringify(
    { mcpServers: { videolab: { command: "videolab-mcp", args: [] } } },
    null,
    2
  );

  const audioIssues = qaReport?.audio_issues || [];

  return (
    <div className="h-full overflow-y-auto bg-bg p-5 space-y-4">
      {/* Top KPI Row */}
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <Card className="bg-bg-1 border-border py-3.5 gap-1.5">
          <CardHeader className="px-4 pb-0 flex flex-row items-center justify-between">
            <CardDescription className="text-xs text-fg-3">去坑体检总分</CardDescription>
            <ShieldCheck className="h-4 w-4 text-accent" />
          </CardHeader>
          <CardContent className="px-4">
            <div className="text-2xl font-bold font-mono text-fg">
              {preflight ? preflight.score : "待检"}
              {preflight && <span className="text-sm text-fg-3 font-normal"> / 100</span>}
            </div>
          </CardContent>
        </Card>

        <Card className="bg-bg-1 border-border py-3.5 gap-1.5">
          <CardHeader className="px-4 pb-0 flex flex-row items-center justify-between">
            <CardDescription className="text-xs text-fg-3">自动修复踩坑项</CardDescription>
            <Badge variant={preflight ? "default" : "secondary"}>{preflight?.fixed_count ?? 0} 项</Badge>
          </CardHeader>
          <CardContent className="px-4">
            <div className="text-2xl font-bold font-mono text-fg">
              {preflight ? preflight.error_count : "--"}
              <span className="text-sm text-fg-3 font-normal"> 阻断错误</span>
            </div>
          </CardContent>
        </Card>

        <Card className="bg-bg-1 border-border py-3.5 gap-1.5">
          <CardHeader className="px-4 pb-0 flex flex-row items-center justify-between">
            <CardDescription className="text-xs text-fg-3">音画视觉 QA</CardDescription>
            <Badge variant={qaReport ? (qaReport.passed ? "default" : "destructive") : "secondary"}>
              {qaReport
                ? qaReport.passed
                  ? "全部通过"
                  : qaReport.failed_frames > 0
                    ? `${qaReport.failed_frames} 帧异常`
                    : `${audioIssues.length} 音频异常`
                : "待抽检"}
            </Badge>
          </CardHeader>
          <CardContent className="px-4">
            <div className="text-2xl font-bold font-mono text-fg">
              {qaReport ? `${qaReport.total_frames - qaReport.failed_frames}/${qaReport.total_frames}` : "--"}
              <span className="text-sm text-fg-3 font-normal"> 关键帧</span>
            </div>
          </CardContent>
        </Card>

        <Card className="bg-bg-1 border-border py-3.5 gap-1.5">
          <CardHeader className="px-4 pb-0 flex flex-row items-center justify-between">
            <CardDescription className="text-xs text-fg-3">内置去坑规则数</CardDescription>
            <Badge variant="outline">9 Rules</Badge>
          </CardHeader>
          <CardContent className="px-4">
            <div className="text-2xl font-bold font-mono text-fg">
              9<span className="text-sm text-fg-3 font-normal"> 条全覆盖</span>
            </div>
          </CardContent>
        </Card>
      </div>

      {/* Keyframe Visual QA Gallery */}
      <Card className="bg-bg-1 border-border py-4 gap-3">
        <CardHeader className="px-4 pb-0 flex flex-row flex-wrap items-center justify-between gap-2">
          <div>
            <CardTitle className="text-sm flex items-center gap-2 text-fg">
              <Eye className="h-4 w-4 text-accent" />
              关键帧视觉 & 音频 QA 自检廊 (0.6s 首屏 / 卡点 / 黑边 / 空白帧 / 响度检测)
            </CardTitle>
            <CardDescription className="text-xs text-fg-3">
              自动抽检成片关键帧与音轨响度（当前按 {videoFps || 30}fps 采样），识别纯色空白帧、黑屏、黑边与静音/爆音异常
            </CardDescription>
          </div>
          <div className="flex items-center gap-2">
            <Input
              value={targetVideo}
              onChange={(e) => setTargetVideo(e.target.value)}
              placeholder={lastRenderedPath || "输入待检 MP4 路径..."}
              className="h-8 w-64 bg-bg-2 border-border text-xs"
            />
            <Button size="sm" onClick={handleAudit} disabled={auditing}>
              {auditing ? "抽检中..." : "立即抽检关键帧"}
            </Button>
          </div>
        </CardHeader>
        <CardContent className="px-4 space-y-3">
          {qaReport && (qaReport.audio_present !== undefined || qaReport.mean_volume_db != null || audioIssues.length > 0) && (
            <div
              className={`rounded-md border px-3 py-2 text-xs space-y-1 ${
                audioIssues.length > 0 || qaReport.audio_present === false
                  ? "border-rose-500/50 bg-rose-500/10 text-rose-200"
                  : "border-emerald-500/40 bg-emerald-500/10 text-emerald-200"
              }`}
            >
              <div className="flex flex-wrap items-center justify-between gap-2 font-mono text-[11px]">
                <span className="font-semibold">
                  {audioIssues.length > 0 || qaReport.audio_present === false
                    ? "⚠️ 音频质检告警"
                    : "🔊 音频质检正常"}
                </span>
                <div className="flex flex-wrap items-center gap-3">
                  <span>音轨：{qaReport.audio_present === false ? "缺失" : "正常"}</span>
                  {typeof qaReport.mean_volume_db === "number" && (
                    <span>平均响度：{qaReport.mean_volume_db.toFixed(1)} dB</span>
                  )}
                  {typeof qaReport.duration_sec === "number" && (
                    <span>成片时长：{qaReport.duration_sec.toFixed(2)}s</span>
                  )}
                </div>
              </div>
              {audioIssues.length > 0 && (
                <div className="text-[11px] text-rose-300">
                  异常明细：{audioIssues.join("；")}
                </div>
              )}
            </div>
          )}

          {!qaReport ? (
            <div className="rounded-lg border border-dashed border-border bg-bg-2/40 py-8 text-center text-xs text-fg-3">
              在「多轨剪辑 / Vibe Motion / 对标编排表」导出任意 MP4，或输入视频路径点击「立即抽检关键帧」即可生成视觉 QA 截图廊。
            </div>
          ) : (
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
              {qaReport.audits.map((a) => {
                const ok = a.issues.length === 0;
                return (
                  <div
                    key={`${a.scene_id}-${a.frame_index}`}
                    className="overflow-hidden rounded-lg border border-border bg-bg-2"
                  >
                    {a.preview_url && (
                      <img
                        src={a.preview_url}
                        alt={a.label}
                        className="aspect-video w-full object-cover bg-black"
                      />
                    )}
                    <div className="p-2.5 space-y-1.5">
                      <div className="flex items-center justify-between gap-1">
                        <span className="text-xs font-medium text-fg truncate">{a.label}</span>
                        <Badge variant={ok ? "default" : "destructive"} className="text-[10px]">
                          {ok ? "PASS" : "FAIL"}
                        </Badge>
                      </div>
                      <div className="flex justify-between font-mono text-[10px] text-fg-3">
                        <span>@{a.timestamp.toFixed(2)}s (F{a.frame_index})</span>
                        <span>亮度 {a.mean_luma} · σ{a.luma_std}</span>
                      </div>
                      {a.issues.length > 0 && (
                        <div className="text-[11px] text-rose-400">{a.issues.join("；")}</div>
                      )}
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </CardContent>
      </Card>

      {/* Preflight Audit Table */}
      <Card className="bg-bg-1 border-border py-4 gap-3">
        <CardHeader className="px-4 pb-0 flex flex-row flex-wrap items-center justify-between gap-2">
          <div>
            <CardTitle className="text-sm text-fg flex items-center gap-2 flex-wrap">
              <span>去坑体检与自动修复记录 (9 条核心防踩坑守卫)</span>
              {preflightUpdatedAt && (
                <Badge variant="outline" className="font-mono text-[10px] text-emerald-300 border-emerald-500/40">
                  上次体检 {preflightUpdatedAt} · 已扫描 {scannedRowCount} 镜头
                </Badge>
              )}
            </CardTitle>
            <CardDescription className="text-xs text-fg-3">
              渲染前确定性检查与一键自动纠偏，每条规则的修复结果与具体镜头编号均在此实时可见
            </CardDescription>
          </div>
          <Button size="sm" variant="outline" disabled={preflightBusy} onClick={() => void onRunPreflight()}>
            <ShieldCheck className="h-3.5 w-3.5" />
            {preflightBusy ? "体检修复中..." : "重新执行体检"}
          </Button>
        </CardHeader>
        <CardContent className="px-4 space-y-3">
          {preflight && (
            <div
              className={`rounded-md border px-3 py-2 text-xs flex flex-wrap items-center justify-between gap-2 ${
                preflight.score >= 90
                  ? "border-emerald-500/40 bg-emerald-500/10 text-emerald-200"
                  : "border-amber-500/40 bg-amber-500/10 text-amber-200"
              }`}
            >
              <span>
                本次体检得分 <strong>{preflight.score}/100</strong> · 自动修复 <strong>{preflight.fixed_count}</strong> 项 ·
                未修复警告 <strong>{preflight.issues.filter((x) => !x.fixed).length}</strong> 项
              </span>
              {preflight.fixed_count === 0 && preflight.issues.length === 0 && (
                <span className="text-[11px] text-emerald-300">全部 9 项指标均健康，无需改动任何镜头</span>
              )}
            </div>
          )}
          <Table>
            <TableHeader>
              <TableRow className="border-border hover:bg-transparent">
                <TableHead className="w-40 text-fg-3">规则 ID</TableHead>
                <TableHead className="w-36 text-fg-3">去坑说明</TableHead>
                <TableHead className="w-28 text-fg-3">状态</TableHead>
                <TableHead className="text-fg-3">最近诊断与修复详情</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {NINE_RULES.map((rule) => {
                const hits = (preflight?.issues || []).filter((x) => x.rule_id === rule.id);
                const hasErr = hits.some((x) => x.severity === "error" && !x.fixed);
                const hasWarn = hits.some((x) => x.severity === "warning" && !x.fixed);
                const fixed = hits.some((x) => x.fixed);
                return (
                  <TableRow key={rule.id} className="border-border hover:bg-bg-2/50">
                    <TableCell className="font-mono text-xs text-fg">{rule.id}</TableCell>
                    <TableCell className="text-xs font-medium text-fg-2">{rule.title}</TableCell>
                    <TableCell>
                      {!preflight ? (
                        <Badge variant="outline" className="text-fg-3">
                          待体检
                        </Badge>
                      ) : hasErr ? (
                        <Badge variant="destructive" className="gap-1">
                          <XCircle className="h-3 w-3" /> 需处理
                        </Badge>
                      ) : hasWarn ? (
                        <Badge variant="secondary" className="gap-1 text-amber-300">
                          <AlertTriangle className="h-3 w-3" /> 提醒
                        </Badge>
                      ) : fixed ? (
                        <Badge variant="secondary" className="gap-1 text-emerald-300 border border-emerald-500/40">
                          <CheckCircle2 className="h-3 w-3" /> 已自动修复
                        </Badge>
                      ) : (
                        <Badge variant="default" className="gap-1">
                          <CheckCircle2 className="h-3 w-3" /> 正常
                        </Badge>
                      )}
                    </TableCell>
                    <TableCell className="text-xs text-fg-3 whitespace-normal">
                      {hits.length > 0 ? hits.map((h) => `[${h.target_id}] ${h.message}`).join(" | ") : rule.desc}
                    </TableCell>
                  </TableRow>
                );
              })}
            </TableBody>
          </Table>
        </CardContent>
      </Card>

      {/* Neon CLI & MCP Quick Setup */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <Card className="bg-bg-1 border-border py-4 gap-2.5">
          <CardHeader className="px-4 pb-0 flex flex-row items-center justify-between">
            <CardTitle className="text-sm flex items-center gap-2 text-fg">
              <Terminal className="h-4 w-4 text-accent" />
              Antigravity Neon CLI 一键启动别名
            </CardTitle>
            <Button size="sm" variant="ghost" onClick={() => copyText(neonCmd, "Neon 别名命令")}>
              <Copy className="h-3.5 w-3.5" /> 复制
            </Button>
          </CardHeader>
          <CardContent className="px-4">
            <pre className="overflow-x-auto rounded-md border border-border bg-bg-2 p-2.5 font-mono text-[11px] text-fg-2">
              {neonCmd}
            </pre>
          </CardContent>
        </Card>

        <Card className="bg-bg-1 border-border py-4 gap-2.5">
          <CardHeader className="px-4 pb-0 flex flex-row items-center justify-between">
            <CardTitle className="text-sm flex items-center gap-2 text-fg">
              <Terminal className="h-4 w-4 text-accent" />
              VideoLab MCP Server 配置 (11 工具)
            </CardTitle>
            <Button size="sm" variant="ghost" onClick={() => copyText(mcpSnippet, "MCP JSON")}>
              <Copy className="h-3.5 w-3.5" /> 复制
            </Button>
          </CardHeader>
          <CardContent className="px-4">
            <pre className="overflow-x-auto rounded-md border border-border bg-bg-2 p-2.5 font-mono text-[11px] text-fg-2">
              {mcpSnippet}
            </pre>
          </CardContent>
        </Card>
      </div>
    </div>
  );
};
