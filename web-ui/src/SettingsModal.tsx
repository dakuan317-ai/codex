import React, { useEffect, useRef, useState } from "react";
import {
  Alert,
  Button,
  Card,
  Checkbox,
  Collapse,
  Form,
  Input,
  Modal,
  Select,
  Space,
  Tag,
  Typography,
} from "antd";
import type { MessageInstance } from "antd/es/message/interface";
import {
  ApiOutlined,
  CheckCircleOutlined,
  CopyOutlined,
  LoginOutlined,
  LogoutOutlined,
  RobotOutlined,
  SyncOutlined,
} from "@ant-design/icons";
import type { AuthStatusResponse, SettingsResponse } from "./types";

interface SettingsModalProps {
  open: boolean;
  authStatus: AuthStatusResponse | null;
  onClose: () => void;
  onSaved: () => Promise<void>;
  messageApi: MessageInstance;
}

const SKIP_ENV_KEYS = new Set([
  "AUTOCUT_BRAIN_PROVIDER",
  "AUTOCUT_ANTIGRAVITY_MODEL",
  "AUTOCUT_CODEX_MODEL",
]);

const AGY_INSTALL_CMD = "irm https://antigravity.google/cli/install.ps1 | iex";

export const SettingsModal: React.FC<SettingsModalProps> = ({
  open,
  authStatus,
  onClose,
  onSaved,
  messageApi,
}) => {
  const [settings, setSettings] = useState<SettingsResponse | null>(null);
  const [provider, setProvider] = useState<string>("auto");
  const [codexModel, setCodexModel] = useState<string>("gpt-5.3-codex");
  const [agyModel, setAgyModel] = useState<string>("");
  const [envValues, setEnvValues] = useState<Record<string, string>>({});
  const [selectedClients, setSelectedClients] = useState<string[]>([]);
  const [saving, setSaving] = useState(false);
  const [loginBusy, setLoginBusy] = useState(false);
  const [localAuth, setLocalAuth] = useState<AuthStatusResponse | null>(authStatus);
  const pollTimer = useRef<number | null>(null);

  useEffect(() => {
    setLocalAuth(authStatus);
  }, [authStatus]);

  useEffect(() => {
    if (!open) {
      if (pollTimer.current) {
        window.clearInterval(pollTimer.current);
        pollTimer.current = null;
      }
      return;
    }
    void loadModalData();
  }, [open]);

  async function loadModalData() {
    try {
      const [sRes, aRes] = await Promise.all([
        fetch("/api/settings"),
        fetch("/api/auth/status"),
      ]);
      const sData: SettingsResponse = await sRes.json();
      const aData: AuthStatusResponse = await aRes.json();
      setSettings(sData);
      setLocalAuth(aData);
      setProvider(aData.selected_provider || "auto");
      const rawCodex = aData.codex_model || "gpt-5.3-codex";
      setCodexModel(rawCodex === "gpt-5.2-codex" ? "gpt-5.3-codex" : rawCodex);
      setAgyModel(aData.antigravity_model || "");
      const filtered: Record<string, string> = {};
      Object.entries(sData.values || {}).forEach(([k, v]) => {
        if (!SKIP_ENV_KEYS.has(k)) filtered[k] = v;
      });
      setEnvValues(filtered);
      setSelectedClients(
        (sData.mcp_clients || []).filter((c) => c.exists).map((c) => c.id)
      );
    } catch (err) {
      messageApi.error(`加载设置失败：${String(err)}`);
    }
  }

  async function handleGptLogin() {
    setLoginBusy(true);
    try {
      const res = await fetch("/api/auth/chatgpt/login", { method: "POST" });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        throw new Error(data.detail || `HTTP ${res.status}`);
      }
      messageApi.info("已打开浏览器，请使用 ChatGPT Plus 账号完成授权...");
      if (pollTimer.current) window.clearInterval(pollTimer.current);
      let ticks = 0;
      pollTimer.current = window.setInterval(async () => {
        ticks += 1;
        const aData: AuthStatusResponse = await fetch("/api/auth/status").then((r) =>
          r.json()
        );
        setLocalAuth(aData);
        if (aData.brains?.chatgpt_oauth?.logged_in) {
          if (pollTimer.current) window.clearInterval(pollTimer.current);
          pollTimer.current = null;
          setLoginBusy(false);
          messageApi.success("ChatGPT Plus 授权成功");
          await onSaved();
        } else if (ticks > 90) {
          if (pollTimer.current) window.clearInterval(pollTimer.current);
          pollTimer.current = null;
          setLoginBusy(false);
        }
      }, 1800);
    } catch (err) {
      setLoginBusy(false);
      messageApi.error(`无法启动浏览器登录：${err instanceof Error ? err.message : String(err)}`);
    }
  }

  async function handleImportCodex() {
    try {
      const res = await fetch("/api/auth/chatgpt/import", { method: "POST" });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        throw new Error(data.detail || "未找到 ~/.codex/auth.json");
      }
      messageApi.success("已成功导入本机 Codex CLI 登录态");
      await loadModalData();
      await onSaved();
    } catch (err) {
      messageApi.warning(err instanceof Error ? err.message : String(err));
    }
  }

  async function handleLogoutGpt() {
    await fetch("/api/auth/chatgpt/logout", { method: "POST" });
    messageApi.info("已退出 ChatGPT Plus 授权");
    await loadModalData();
    await onSaved();
  }

  async function handleInstallMcp(clients: string[]) {
    if (!clients.length) {
      messageApi.warning("请至少勾选一个 MCP 客户端");
      return;
    }
    const res = await fetch("/api/mcp/install", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ clients }),
    });
    const data = await res.json();
    if (!res.ok) {
      messageApi.error(data.detail || "写入失败");
      return;
    }
    messageApi.success(`已写入 MCP 配置：${(data.installed || []).map((i: { label: string }) => i.label).join("、")}`);
    await loadModalData();
  }

  async function handleCopyText(text: string, tip: string) {
    await navigator.clipboard.writeText(text);
    messageApi.success(tip);
  }

  async function handleSaveAll() {
    setSaving(true);
    try {
      await fetch("/api/auth/brain", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          provider,
          antigravity_model: agyModel.trim(),
          codex_model: codexModel.trim() || "gpt-5.3-codex",
        }),
      });
      await fetch("/api/settings", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ values: envValues }),
      });
      await onSaved();
      messageApi.success("设置已保存");
      onClose();
    } catch (err) {
      messageApi.error(`保存失败：${String(err)}`);
    } finally {
      setSaving(false);
    }
  }

  const agy = localAuth?.brains?.antigravity_cli;
  const gpt = localAuth?.brains?.chatgpt_oauth;

  return (
    <Modal
      open={open}
      onCancel={onClose}
      width={780}
      title={
        <Space>
          <RobotOutlined style={{ color: "#f5c518" }} />
          <span>AI 引擎授权与桌面端设置</span>
        </Space>
      }
      footer={[
        <Button key="cancel" onClick={onClose}>
          取消
        </Button>,
        <Button key="save" type="primary" loading={saving} onClick={handleSaveAll}>
          保存全部设置
        </Button>,
      ]}
    >
      <Space direction="vertical" size="middle" style={{ width: "100%", marginTop: 8 }}>
        {/* 1. Antigravity */}
        <Card
          size="small"
          title={
            <Space>
              <Tag color="gold">首选推荐</Tag>
              <span>1. Google Antigravity CLI (替代 Anthropic)</span>
            </Space>
          }
          extra={
            <Space>
              {!agy?.available && (
                <Button
                  size="small"
                  icon={<CopyOutlined />}
                  onClick={() => handleCopyText(AGY_INSTALL_CMD, "已复制 Windows PowerShell 安装命令")}
                >
                  复制 CLI 安装命令
                </Button>
              )}
              <Button
                size="small"
                icon={<ApiOutlined />}
                onClick={() => handleInstallMcp(["antigravity"])}
              >
                一键接入 MCP
              </Button>
            </Space>
          }
        >
          <Alert
            showIcon
            type={agy?.available ? "success" : "warning"}
            message={
              agy?.available
                ? `已检测到本机 agy 命令：${agy.path}`
                : "未检测到本机 agy CLI 命令"
            }
            description={
              agy?.available
                ? "AutoCut 将优先通过本机 agy 执行口误判重与导演分镜。"
                : `仅安装 Antigravity IDE 桌面端可能不含独立 CLI。请在 PowerShell 运行：${AGY_INSTALL_CMD}，登录一次 Google 账号后重启本软件即可。`
            }
          />
        </Card>

        {/* 2. ChatGPT Plus OAuth */}
        <Card
          size="small"
          title={
            <Space>
              <Tag color="blue">Plus 账号直连</Tag>
              <span>2. ChatGPT Plus OAuth 登录 (Hermes 同款)</span>
            </Space>
          }
          extra={
            <Space>
              <Button
                type="primary"
                size="small"
                icon={<LoginOutlined />}
                loading={loginBusy}
                onClick={handleGptLogin}
              >
                {gpt?.logged_in ? "重新授权" : "浏览器登录 ChatGPT"}
              </Button>
              <Button size="small" icon={<SyncOutlined />} onClick={handleImportCodex}>
                导入本机 Codex
              </Button>
              {gpt?.logged_in && (
                <Button size="small" danger icon={<LogoutOutlined />} onClick={handleLogoutGpt}>
                  退出
                </Button>
              )}
            </Space>
          }
        >
          <Alert
            showIcon
            type={gpt?.logged_in ? "success" : "info"}
            icon={gpt?.logged_in ? <CheckCircleOutlined /> : undefined}
            message={
              gpt?.logged_in
                ? `已授权：${gpt.email || "ChatGPT Plus"}${gpt.plan ? ` · ${gpt.plan}` : ""}（来源：${gpt.source || "oauth"}）`
                : "未登录 ChatGPT Plus 账号"
            }
            description="无需 API Key，授权后直接调用 ChatGPT Plus Codex 配额，默认使用 gpt-5.3-codex 并支持自动回退可用模型。"
          />
        </Card>

        {/* 3. Routing strategy */}
        <Card size="small" title="3. AI 大脑调度策略">
          <Form layout="vertical" size="middle">
            <div style={{ display: "grid", gridTemplateColumns: "1.6fr 1fr 1fr", gap: 12 }}>
              <Form.Item label="优先使用的引擎" style={{ marginBottom: 0 }}>
                <Select
                  value={provider}
                  onChange={setProvider}
                  options={[
                    {
                      value: "auto",
                      label: "自动路由（Antigravity → ChatGPT Plus → API → 本地规则）",
                    },
                    { value: "antigravity", label: "仅 Antigravity (agy CLI)" },
                    { value: "chatgpt_oauth", label: "仅 ChatGPT Plus (OAuth)" },
                    { value: "openai_api", label: "仅自定义 OpenAI 兼容 API" },
                    { value: "rules", label: "纯本地离线规则（0 外部调用）" },
                  ]}
                />
              </Form.Item>
              <Form.Item label="Codex 模型名" style={{ marginBottom: 0 }}>
                <Select
                  showSearch
                  value={codexModel}
                  onChange={setCodexModel}
                  options={Array.from(
                    new Set([
                      ...(localAuth?.codex_models || []),
                      "gpt-5.3-codex",
                      "gpt-5.4",
                      "gpt-5.4-mini",
                      "gpt-5.6-sol",
                      "gpt-5.1-codex",
                      codexModel,
                    ].filter(Boolean))
                  ).map((m) => ({
                    value: m,
                    label: localAuth?.codex_models?.includes(m) ? `${m} (账号可用)` : m,
                  }))}
                />
              </Form.Item>
              <Form.Item label="Antigravity 模型（留空默认）" style={{ marginBottom: 0 }}>
                <Input
                  value={agyModel}
                  onChange={(e) => setAgyModel(e.target.value)}
                  placeholder="例如 gemini-3.8-flash-high"
                />
              </Form.Item>
            </div>
          </Form>
        </Card>

        {/* 4. Advanced MCP & API keys */}
        <Collapse
          size="small"
          items={[
            {
              key: "adv",
              label: "高级选项：其他 MCP 客户端配置与可选付费 API Key (HeyGen / Pexels / OpenAI)",
              children: (
                <Space direction="vertical" size="middle" style={{ width: "100%" }}>
                  <div>
                    <Typography.Text type="secondary" style={{ display: "block", marginBottom: 8 }}>
                      一键写入桌面端 MCP 客户端配置：
                    </Typography.Text>
                    <Space wrap>
                      <Checkbox.Group
                        value={selectedClients}
                        onChange={(vals) => setSelectedClients(vals as string[])}
                        options={(settings?.mcp_clients || []).map((c) => ({
                          label: `${c.label}${c.exists ? " (已检测到)" : ""}`,
                          value: c.id,
                        }))}
                      />
                      <Button size="small" onClick={() => handleInstallMcp(selectedClients)}>
                        写入勾选配置
                      </Button>
                      <Button
                        size="small"
                        icon={<CopyOutlined />}
                        onClick={() =>
                          handleCopyText(
                            JSON.stringify(settings?.mcp_config || {}, null, 2),
                            "已复制 MCP JSON"
                          )
                        }
                      >
                        复制 JSON
                      </Button>
                    </Space>
                  </div>

                  <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 10 }}>
                    {Object.entries(envValues).map(([k, v]) => (
                      <div key={k}>
                        <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                          {k}
                        </Typography.Text>
                        {k.includes("KEY") ? (
                          <Input.Password
                            size="small"
                            value={v}
                            placeholder="未配置"
                            onChange={(e) =>
                              setEnvValues((prev) => ({ ...prev, [k]: e.target.value }))
                            }
                          />
                        ) : (
                          <Input
                            size="small"
                            value={v}
                            placeholder="未配置"
                            onChange={(e) =>
                              setEnvValues((prev) => ({ ...prev, [k]: e.target.value }))
                            }
                          />
                        )}
                      </div>
                    ))}
                  </div>
                </Space>
              ),
            },
          ]}
        />
      </Space>
    </Modal>
  );
};
