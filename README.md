# AutoCut · 口播自动化粗剪与 Remotion 动效包装流水线

支持 **真人口播视频** 与 **数字人口播**（绿幕透明通道 / TTS / HeyGen API），通过 **EDL 剪辑决策表 + AI 视觉导演手册 + Remotion React 模板**，全自动输出 **16:9 横屏** 与 **9:16 竖屏** 高包装成片。

## 核心架构

1. **预处理 (`preprocess.py`)**：音频降噪 + `-16 LUFS` 响度归一 + 可选绿幕抠像导出 `yuva420p` 透明 WebM。
2. **词级语音识别 (`transcribe.py`)**：本地 `faster-whisper`（含 Silero VAD）或云端 OpenAI Whisper API。
3. **智能粗剪 (`rough_cut.py`)**：静音压缩（保留自然气口）、语气词过滤、LLM 识别说错重录废片段、切点对齐词边界 + 音频交叉淡化。
4. **AI 导演编排 (`director.py`)**：读取 `config/director_skill.md`，自动分章节、选组件（开场作品墙、身后大字、清单报告、时间轴对比、打字机 Prompt 框、大数字滚动、流程图、通知堆叠、B-roll）、抽取关键词高亮并生成双语字幕。
5. **音效与混音 (`sfx.py`)**：自动合成 UI 转场音效，并支持 BGM `sidechaincompress` 自动避让人声。
6. **Remotion 包装渲染 (`studio/`)**：响应式支持 `AutoCutLandscape (1920x1080)` 与 `AutoCutPortrait (1080x1920)`。

## 快速开始

```bash
# 1. 从实拍口播或已生成的数字人视频，一键粗剪 + 同时输出横屏和竖屏成片
autocut run -i raw.mp4 -o output/demo --aspect both

# 2. 从纯文本口播稿直接驱动 TTS +（可选 --heygen 数字人）+ Remotion 成片
autocut run -s script.txt -o output/avatar_demo --aspect 16:9

# 3. 启动本地可视化工作台界面（浏览器打开操作台）
autocut ui
```

## Windows 桌面程序打包（Electron + NSIS 安装包）

仓库内置完整桌面打包框架（[desktop/](desktop/)）与 GitHub Actions 自动构建（[.github/workflows/build-windows.yml](.github/workflows/build-windows.yml)）：

- **在 Windows 本地一键打包**：在 PowerShell 中执行 `./desktop/scripts/build_win.ps1`，自动完成 Python 后端冻结（PyInstaller）、静态 FFmpeg 下载、Remotion 预打包与 Electron `.exe` 安装包生成（输出至 `desktop/release/`）。
- **云端免配置构建**：推送到 GitHub 后在 Actions 中手动触发 `Build Windows Desktop Installer`，即可直接下载构建好的 Windows `.exe` 安装包。

## 接入 MCP（免单独购买 Claude/OpenAI API Key）

可将本仓库作为 **MCP Server** 挂载到 **Claude Desktop / Claude Code / Codex / Cursor / WorkBuddy** 等客户端，直接用你已有的对话订阅额度来充当"导演"（挑出重录废句、生成分镜 JSON、翻译双语字幕），全程无需额外填写 `ANTHROPIC_API_KEY` 或 `OPENAI_API_KEY`：

```json
{
  "mcpServers": {
    "autocut": {
      "command": "autocut-mcp",
      "args": []
    }
  }
}
```

MCP 暴露的 5 个工具：
- `prepare_media_for_edit`：预处理 + 词级语音识别，返回分段文本给客户端 AI 审核
- `apply_rough_cut_and_get_timeline`：按 AI 挑出的 `drop_ids` 删重录/静音，输出干净口播视频 + 导演规则手册 + Storyboard Schema
- `fetch_broll`：按英文关键词检索 B-roll 空镜
- `render_storyboard`：接收客户端 AI 生成的 Storyboard JSON，自动混音并调用 Remotion 渲染 16:9 / 9:16 成片
- `auto_run_all`：一键全自动托管执行

## 环境变量（按需配置）

| 变量 | 用途 |
|---|---|
| `OPENAI_API_KEY` | 开启云端 LLM 口误删减、智能分镜编排、双语字幕翻译与 TTS |
| `ANTHROPIC_API_KEY` | 使用 Claude 作为导演编排大模型（优先级高于 OpenAI） |
| `HEYGEN_API_KEY` | 启用 `--heygen` 自动生成绿幕数字人视频 |
| `MINIMAX_API_KEY` | 使用 MiniMax 高拟真中文语音合成 |
| `PEXELS_API_KEY` | 自动检索并下载 B-roll 空镜素材 |
