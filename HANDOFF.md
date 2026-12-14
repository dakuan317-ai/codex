# VideoLab Pro — 项目交接说明 (Handoff Guide)

> **仓库**：`dakuan317-ai/codex`（主分支 `main`）  
> **当前版本**：`v1.4.0`（Windows x64 安装包：`VideoLab-Pro-Setup-1.4.0.exe`）  
> **最后更新**：2026-12-13

---

## 1. 新 Google 账号如何无缝接手

1. 在新 Google 账号中关联 GitHub 仓库 **`dakuan317-ai/codex`**。
2. 新建对话时直接说：
   > 「请先阅读仓库根目录的 `HANDOFF.md`，了解当前 `VideoLab Pro v1.4.0` 的架构与已完成的升级，然后我们继续迭代。」
3. 用户本地运行环境特征（**重要，勿覆盖假设**）：
   - Windows 桌面端安装包（由 `.github/workflows/build-videolab-windows.yml` 自动打包并发布到 GitHub Releases）。
   - 用户当前已配置：**`antigravity_cli` (`agy.exe`)** + **`Pixabay` Key** + **`fal.ai` Key**（**没有 OpenAI API Key**）。因此视觉理解优先支持 `agy.exe` 兜底，封面生图与分段抠像优先走 `fal.ai`。

---

## 2. 仓库核心目录结构

- `src/videolab/` — FastAPI 后端与剪辑核心引擎
  - `server.py` — HTTP API（含 `GET /api/videolab/studio/manifest`、`POST /api/videolab/ai/director-rules`、`POST /api/videolab/ai/director-plan`、`POST /api/videolab/cover/generate`、`POST /api/videolab/planning/preview-frame`、`POST /api/videolab/matting/portrait-async`）
  - `ai_pipeline.py` — **AI 大脑中枢**：`build_studio_manifest`（实时盘点 16 组件 schema / 64 贴纸 / 25 音效 / BGM 曲库 / 用户上传素材 / 云端能力）、`draft_director_rules`（Step 3a 自主制定可编辑《本片导演规则》）、`ai_full_director_plan`（Step 3b 按规则与清单直出 `scene_data`，`respect_llm_choices=True` 不再硬编码覆盖 AI 创意）、`call_vision_llm_json`（含 `agy.exe` 本地读图兜底）、`_materialize_stock_broll_for_table`（Pixabay/Pexels 实拍空镜自动补配与去重）
  - `director_pro.py` — `planning_table_to_storyboard`（含短抠像防黑屏自动救援 + 分段 `speaker_override_src`）、`generate_viral_cover_png`（`fal-ai/flux/schnell` AI 封面背景 + 全幅人像无 50/50 分割线 + 平衡断行中文大字）
  - `render_bridge.py` — Remotion 渲染桥接（`_ensure_studio_tsconfig` 防打包缺 `tsconfig.json`、硬链接零拷贝素材暂存、单帧预览按需只暂存当前帧镜头、段级 `speaker_override_src` 暂存）
  - `timeline.py` — 7 轨多轨 NLE 引擎（V1↔A1 联动移动/裁剪、防负 `trim_in_sec` 漂移、同轨防重叠、短抠像 V1 自动救援、`alpha_segments`/`director_rules` 无损往返）
  - `settings.py` — 设置管理与连通性测试（fal.ai 使用 `POST /storage/auth/token?storage_type=fal-cdn-v3`）
  - `assets_lib.py` — 64 贴纸、25 音效、Pixabay/Pexels 空镜检索（`per_page >= 3`、自动扩词、跳过空 URL）
  - `ui_dist/index.html` — 前端单文件构建产物（由 `npm --prefix videolab-ui run build` 生成）
- `studio/` — Remotion 视频渲染工程（`src/videolab/VideoLabShow.tsx`、`types.ts`、20+ 商业组件）
- `videolab-ui/` — React + Vite + Tailwind 前端工作台
  - `src/components/PlanningView.tsx` — 对标编排表、Step 3a/3b AI 导演规则与策划、分段抠像挂载、AI 封面生成、单帧真帧预览（支持上一镜/下一镜切换）、字幕精校全量同步
  - `src/components/NleWorkspaceView.tsx` — 7 轨多轨编辑器（监视器 V1/V2/V3/V4 双向点击选中与直接拖拽、移除红色假浮框、横屏防裁脸、V3 真贴纸渲染、A2 实时音效试听、智能切分、轨道锁定 🔒、Inspector 时间/音量/质感/自动保存坐标）
  - `src/components/SpeakerStageMini.tsx` — 迷你人物机位拖拽画布
- `videolab-desktop/` — Electron Windows 桌面壳（`package.json` 版本号、`scripts/build_win.ps1` 含 Windows 实机 `remotion still` 冒烟测试、`src/main.ts` 原生「另存为」弹窗）
- `.github/workflows/build-videolab-windows.yml` — GitHub Actions Windows `.exe` 自动打包并发布 Release
- `tests/test_videolab.py` — 全量回归测试（含 Gate A/B/C 与 `v1.4.0` 回归套件）

> **切勿修改 legacy `desktop/`（AutoCut Studio）目录，也勿引入 `hf-mirror.com`。**

---

## 3. `v1.4.0` 已完成的全部核心升级

1. **修复 Windows 打包版 Remotion 预览/渲染 1 秒闪退**：`build_win.ps1` 打包复制 `tsconfig.json` + 运行时 `_ensure_studio_tsconfig` 双保险 + Windows CI 实机 `remotion still` 冒烟测试 + 硬链接零拷贝加速预览。
2. **修复 fal.ai 连通性测试 HTTP 404**：改为官方鉴权接口 `POST https://rest.alpha.fal.ai/storage/auth/token?storage_type=fal-cdn-v3`。
3. **修复「补配外部空镜头」不生效**：修复 Pixabay `per_page=2 -> HTTP 400`、窄词自动扩词、过滤空 URL、中段空镜自动升级并去重。
4. **落地「AI 大脑优先 + Studio Manifest 实时清单」架构**：
   - 新增「🧠 AI 制定导演规则」（Step 3a），AI 通读精校字幕 + 实时能力清单，自主生成可编辑《本片导演规则》；
   - Step 3b 按规则直出组件级 `scene_data`，Python 不再硬覆盖 AI 创意决策，只保留物理安全底线；
   - 新增 `agy.exe` 本地视觉读图兜底；修复字幕精校回写 `ingestedSegments` 与编排表并支持表内直接改字幕。
5. **修复分段抠像导致后段黑屏（6s 抠像覆盖 102s 视频）**：分段抠像改为挂在 `alpha_segments` / `speaker_override_src`，不覆盖完整原片；且在 `director_pro.py` 与 `timeline.py` 均加入自动救援。
6. **AI 爆款封面升级 + 原生另存为弹窗**：接入 `fal-ai/flux/schnell`（AI 背景+人像合成 / AI 纯视觉直出 / 本地全幅电影级排版），彻底消除 50/50 丑分割线；Electron 弹出原生 Windows「另存为」对话框并新增「📂 打开所在文件夹」。
7. **多轨时间轴全面重构**：移除监视器红色假浮框，实现监视器 V1–V4 点击选中并自动滚动定位轨道 + 直接拖拽缩放、横屏竖视频防裁脸、V3 真贴纸预览、A2 实时试听、智能切分、轨道锁定与真实 Inspector 控制。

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
gh workflow run build-videolab-windows.yml --repo dakuan317-ai/codex -f release_tag=videolab-v1.4.0
```
