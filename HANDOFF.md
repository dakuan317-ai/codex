# VideoLab Pro — 项目交接说明 (Handoff Guide)

> **仓库**：`dakuan317-ai/codex`（主分支 `main`）  
> **当前版本**：`v1.4.2`（Windows x64 安装包：`VideoLab-Pro-Setup-1.4.2.exe`）  
> **最后更新**：2026-12-14

---

## 1. 新 Google 账号如何无缝接手

1. 在新 Google 账号中关联 GitHub 仓库 **`dakuan317-ai/codex`**。
2. 新建对话时直接说：
   > 「请先阅读仓库根目录的 `HANDOFF.md`，了解当前 `VideoLab Pro v1.4.2` 的架构与已完成的升级，然后我们继续迭代。」
3. 用户本地运行环境特征（**重要，勿覆盖假设**）：
   - Windows 桌面端安装包（由 `.github/workflows/build-videolab-windows.yml` 自动打包并发布到 GitHub Releases）。
   - 用户当前已配置：**`antigravity_cli` (`agy.exe`)** / **`chatgpt_oauth` (Codex)** + **`Pixabay` Key** + **`fal.ai` Key**（**没有 OpenAI API Key**）。可在「Key/模型」设置里自由切换反重力 `agy`（默认留空走本机默认模型）或 `Codex (ChatGPT Plus OAuth)`（支持浏览器一键登录与自动复用 `~/.codex/auth.json`）；视觉理解优先支持 `agy.exe` 兜底，封面生图与分段抠像优先走 `fal.ai`。

---

## 2. 仓库核心目录结构

- `src/videolab/` — FastAPI 后端与剪辑核心引擎
  - `server.py` — HTTP API（含 `GET /api/videolab/studio/manifest`、`POST /api/videolab/ai/director-rules`、`POST /api/videolab/ai/director-plan`、`POST /api/videolab/cover/generate`、`POST /api/videolab/planning/preview-frame`、`POST /api/videolab/matting/portrait-async`、`GET/POST /api/videolab/codex/*`）
  - `ai_pipeline.py` — **AI 大脑中枢**：`build_studio_manifest`、`draft_director_rules`（Step 3a 精简 Manifest 提速 3 倍）、`ai_full_director_plan`（Step 3b 按规则与清单直出 `scene_data`）、`call_text_llm_json` / `call_vision_llm_json`、`_materialize_stock_broll_for_table`（黑帧/损坏空镜拦截）
  - `director_pro.py` — `planning_table_to_storyboard`（探测人像源分辨率 `speaker_width/speaker_height`、自动探测 VP9-Alpha、短抠像防黑屏自动救援、干净结尾 CTA 与横屏左右分栏防挡脸）、`generate_viral_cover_png`
  - `render_bridge.py` — Remotion 渲染桥接（`_ensure_studio_tsconfig`、硬链接零拷贝、按需单帧暂存）
  - `timeline.py` — 7 轨多轨 NLE 引擎
  - `settings.py` — 设置管理与真实连通性探活（`agy` 实测 JSON 往返、Codex OAuth 检测、fal.ai 官方鉴权）
  - `commercial_ops.py` — 成本熔断与缓存清理（支持 `max_age_hours=0` 一键清全部临时缓存且保留草稿/原素材/BGM）
  - `ui_dist/index.html` — 前端单文件构建产物（由 `npm --prefix videolab-ui run build` 生成）
- `src/autocut/` — 统一大模型路由（`llm_brain.py` 含 `agy` 150s 超时保护、默认模型回退、实时探活 `probe_antigravity_cli`；`codex_oauth.py` 含 `~/.codex/auth.json` 自动复用与浏览器 PKCE OAuth 登录）
- `studio/` — Remotion 视频渲染工程
- `videolab-ui/` — React + Vite + Tailwind 前端工作台
- `videolab-desktop/` — Electron Windows 桌面壳（`package.json` 版本号 `1.4.2`）
- `.github/workflows/build-videolab-windows.yml` — GitHub Actions Windows `.exe` 自动打包并发布 Release
- `tests/test_videolab.py` — 全量回归测试（含 `v1.4.0`/`v1.4.1`/`v1.4.2` 回归套件）

> **切勿修改 legacy `desktop/`（AutoCut Studio）目录，也勿引入 `hf-mirror.com`。**

---

## 3. `v1.4.2` 新增修复（接续 `v1.4.1`）

1. **彻底修复本机 `agy.exe` 60 秒超时与满屏红字**：
   - [`_call_antigravity_cli`](file:///home/antigravity/dakuan317-ai/codex/src/autocut/llm_brain.py#L206) 超时放宽至 150s，长 prompt（`>2500` 字）优先走 stdin，自定义模型失败/超时自动回退本机 `agy` 默认模型，且不再把 5000 字 prompt 原文吐到报错框；
   - `agy_model` 默认改为留空（走本机 `agy` 默认模型，避免被写死的 `gemini-4-neon-high` 拖慢或报错）；
   - Step 3a「AI 制定导演规则」改用精简 Manifest（减少 65% token，速度提升约 3 倍）；
   - 「一键测试连通性」改为对 `agy.exe` 执行真实 JSON 探活（[`probe_antigravity_cli`](file:///home/antigravity/dakuan317-ai/codex/src/autocut/llm_brain.py#L282)），彻底消除假绿灯。
2. **彻底打通本机 Codex (ChatGPT Plus OAuth)**：
   - [`_load_tokens()`](file:///home/antigravity/dakuan317-ai/codex/src/autocut/codex_oauth.py#L88) 自动读取并复用本机 `~/.codex/auth.json`；
   - 新增 `/api/videolab/codex/{status,login/start,import-cli,logout}` 接口，并在「Key/模型 → B 区」提供 **「🔑 浏览器登录 ChatGPT Plus」**（登录后自动轮询变绿）与 **「📥 导入 ~/.codex」** 按钮。
3. **新增「🗑️ 清理全部缓存」+ 报错框限高滚动**：
   - F 区支持一键清理全部临时渲染/预览/抠像缓存（`max_age_hours=0`，安全保留草稿、原素材与自定义 BGM），立即释放 8GB+ 空间；
   - 报错红框限制最大高度并支持滚动，不再占满整屏。

---

## 4. 常用开发与发版命令

```bash
# 1. 检查 Remotion Studio TypeScript
./studio/node_modules/.bin/tsc -p studio/tsconfig.json --noEmit

# 2. 编译前端 UI（自动写入 src/videolab/ui_dist/index.html）
npm --prefix videolab-ui run build

# 3. 运行全量后端与回归测试
python3 -m pytest tests -q

# 4. 触发 Windows 安装包云端打包与 Release 发布
gh workflow run build-videolab-windows.yml --repo dakuan317-ai/codex -f release_tag=videolab-v1.4.2
```
