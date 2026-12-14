# VideoLab Pro — 项目交接说明 (Handoff Guide)

> **仓库**：`dakuan317-ai/codex`（主分支 `main`）  
> **当前版本**：`v1.4.3`（Windows x64 安装包：`VideoLab-Pro-Setup-1.4.3.exe`）  
> **最后更新**：2026-12-14

---

## 1. 新 Google 账号如何无缝接手

1. 在新 Google 账号中关联 GitHub 仓库 **`dakuan317-ai/codex`**。
2. 新建对话时直接说：
   > 「请先阅读仓库根目录的 `HANDOFF.md`，了解当前 `VideoLab Pro v1.4.3` 的架构与已完成的升级，然后我们继续迭代。」
3. 用户本地运行环境特征（**重要，勿覆盖假设**）：
   - Windows 桌面端安装包（由 `.github/workflows/build-videolab-windows.yml` 自动打包并发布到 GitHub Releases）。
   - 用户当前已配置：**`antigravity_cli` (`agy.exe`)** / **`chatgpt_oauth` (Codex)** + **`Pixabay` Key** + **`fal.ai` Key**（**没有 OpenAI API Key**）。可在「Key/模型」设置里自由切换反重力 `agy`（默认留空走本机默认模型）或 `Codex (ChatGPT Plus OAuth)`（支持浏览器一键登录与自动复用 `~/.codex/auth.json`）；视觉理解优先支持 `agy.exe` 兜底，封面生图与分段抠像优先走 `fal.ai`。

---

## 2. 仓库核心目录结构

- `src/videolab/` — FastAPI 后端与剪辑核心引擎
  - `server.py` — HTTP API（含 `/api/videolab/projects/{id}/live-storyboard` 毫秒级实时 Remotion 分镜编译、`/api/videolab/codex/*`、`/api/videolab/ai/director-rules`、`/api/videolab/ai/director-plan`）
  - `ai_pipeline.py` — **AI 大脑中枢**：`build_studio_manifest`、`draft_director_rules`（Step 3a 精简 Manifest 提速 3 倍）、`ai_full_director_plan`、`_materialize_stock_broll_for_table`（黑帧/损坏空镜拦截）
  - `director_pro.py` — `planning_table_to_storyboard`、`generate_viral_cover_png`
  - `render_bridge.py` — Remotion 渲染桥接
  - `timeline.py` — 7 轨多轨 NLE 引擎（含 `preview_only=True` 实时轨道同步与 V1/V2/V4 静音实时联动）
  - `settings.py` — 设置管理与真实连通性探活（`agy` 实测 JSON 往返、Codex OAuth 检测、fal.ai 官方鉴权）
  - `commercial_ops.py` — 成本熔断与一键全量临时缓存清理
  - `ui_dist/index.html` — 前端单文件构建产物（内嵌 `@remotion/player` + `VideoLabShow`）
- `src/autocut/` — 统一大模型路由（`llm_brain.py`、`codex_oauth.py`）
- `studio/` — Remotion 视频渲染工程（与多轨监视器共享同一套 `VideoLabShow.tsx` 与 22 个动效组件）
- `videolab-ui/` — React + Vite + Tailwind 前端工作台（`RemotionMonitor.tsx` + `NleWorkspaceView.tsx` 实时所见即所得监视器）
- `videolab-desktop/` — Electron Windows 桌面壳（`package.json` 版本号 `1.4.3`）
- `.github/workflows/build-videolab-windows.yml` — GitHub Actions Windows `.exe` 自动打包并发布 Release
- `tests/test_videolab.py` — 全量回归测试（含 `v1.4.0`–`v1.4.3` 回归套件）

> **切勿修改 legacy `desktop/`（AutoCut Studio）目录，也勿引入 `hf-mirror.com`。**

---

## 3. `v1.4.3` 核心升级（多轨监视器 100% 所见即所得）

1. **彻底重构多轨剪辑监视器 — 内嵌真实 `@remotion/player` (`VideoLabShow`)**：
   - 替换掉原先手画的假占位小黑条/黄方块，改为在 [`RemotionMonitor.tsx`](file:///home/antigravity/dakuan317-ai/codex/videolab-ui/src/components/RemotionMonitor.tsx) 中直接运行与最终导出完全同一套 [`VideoLabShow.tsx`](file:///home/antigravity/dakuan317-ai/codex/studio/src/videolab/VideoLabShow.tsx) 组件；
   - 新增毫秒级 [`POST /api/videolab/projects/{id}/live-storyboard`](file:///home/antigravity/dakuan317-ai/codex/src/videolab/server.py#L1722) 接口（跳过耗时的 ffmpeg 重拼，直接复用 `planning_table_to_storyboard` 并转成 `/api/videolab/media/stream` 流地址），确保 **对标编排表预览 ≡ 多轨监视器 ≡ 最终导出 MP4 像素级 100% 一致**；
   - 支持播放/暂停、拖动时间轴、轨道静音（V1/V2/V4）、修改字幕/标题、切换 16:9↔9:16 实时刷新，并在右侧 Inspector 新增 **V2 动效组件切换 & 人像机位切换**，改完即刻在监视器看到真效果。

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
gh workflow run build-videolab-windows.yml --repo dakuan317-ai/codex -f release_tag=videolab-v1.4.3
```
