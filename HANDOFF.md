# VideoLab Pro — 项目交接说明 (Handoff Guide)

> **仓库**：`dakuan317-ai/codex`（主分支 `main`）  
> **当前版本**：`v1.4.1`（Windows x64 安装包：`VideoLab-Pro-Setup-1.4.1.exe`）  
> **最后更新**：2026-12-14

---

## 1. 新 Google 账号如何无缝接手

1. 在新 Google 账号中关联 GitHub 仓库 **`dakuan317-ai/codex`**。
2. 新建对话时直接说：
   > 「请先阅读仓库根目录的 `HANDOFF.md`，了解当前 `VideoLab Pro v1.4.1` 的架构与已完成的升级，然后我们继续迭代。」
3. 用户本地运行环境特征（**重要，勿覆盖假设**）：
   - Windows 桌面端安装包（由 `.github/workflows/build-videolab-windows.yml` 自动打包并发布到 GitHub Releases）。
   - 用户当前已配置：**`antigravity_cli` (`agy.exe`)** / **`chatgpt_oauth` (Codex)** + **`Pixabay` Key** + **`fal.ai` Key**（**没有 OpenAI API Key**）。可在「Key/模型」设置里自由切换反重力 `agy` 或 `Codex (ChatGPT Plus OAuth)`；视觉理解优先支持 `agy.exe` 兜底，封面生图与分段抠像优先走 `fal.ai`。

---

## 2. 仓库核心目录结构

- `src/videolab/` — FastAPI 后端与剪辑核心引擎
  - `server.py` — HTTP API（含 `GET /api/videolab/studio/manifest`、`POST /api/videolab/ai/director-rules`、`POST /api/videolab/ai/director-plan`、`POST /api/videolab/cover/generate`、`POST /api/videolab/planning/preview-frame`、`POST /api/videolab/matting/portrait-async`）
  - `ai_pipeline.py` — **AI 大脑中枢**：`build_studio_manifest`（实时盘点 16 组件 schema / 64 贴纸 / 25 音效 / BGM 曲库 / 用户上传素材 / 云端能力）、`draft_director_rules`（Step 3a 自主制定可编辑《本片导演规则》）、`ai_full_director_plan`（Step 3b 按规则与清单直出 `scene_data`，`respect_llm_choices=True` 不再硬编码覆盖 AI 创意）、`call_text_llm_json` / `call_vision_llm_json`（支持反重力 `agy` + `Codex OAuth` + OpenAI 兼容并透出真实报错）、`_materialize_stock_broll_for_table`（Pixabay/Pexels 实拍空镜自动补配与黑帧/损坏视频拦截）
  - `director_pro.py` — `planning_table_to_storyboard`（探测人像源分辨率 `speaker_width/speaker_height`、自动探测 VP9-Alpha、短抠像防黑屏自动救援 + 分段 `speaker_override_src`、干净结尾 CTA 按钮与横屏左右分栏防挡脸）、`generate_viral_cover_png`（`fal-ai/flux/schnell` AI 封面背景 + 全幅人像无 50/50 分割线 + 平衡断行中文大字）
  - `render_bridge.py` — Remotion 渲染桥接（`_ensure_studio_tsconfig` 防打包缺 `tsconfig.json`、硬链接零拷贝素材暂存、单帧预览按需只暂存当前帧镜头、段级 `speaker_override_src` 暂存）
  - `timeline.py` — 7 轨多轨 NLE 引擎（V1↔A1 联动移动/裁剪、防负 `trim_in_sec` 漂移、同轨防重叠、短抠像 V1 自动救援、`alpha_segments`/`director_rules` 无损往返）
  - `settings.py` — 设置管理与连通性测试（支持反重力 `agy` + `chatgpt_oauth` Codex 切换与检测；fal.ai 使用 `POST /storage/auth/token?storage_type=fal-cdn-v3`）
  - `assets_lib.py` — 64 贴纸、25 音效、Pixabay/Pexels 空镜检索（`per_page >= 3`、自动扩词、跳过空 URL）
  - `ui_dist/index.html` — 前端单文件构建产物（由 `npm --prefix videolab-ui run build` 生成）
- `studio/` — Remotion 视频渲染工程（`src/videolab/VideoLabShow.tsx`、`src/components/SpeakerLayer.tsx`、`src/components/CutDeskHud.tsx`、`types.ts`、20+ 商业组件）
- `videolab-ui/` — React + Vite + Tailwind 前端工作台
  - `src/components/PlanningView.tsx` — 对标编排表、Step 3a/3b AI 导演规则与策划、保留 `speaker_has_alpha`、真实大模型报错透出、分段抠像挂载、AI 封面生成、单帧真帧预览
  - `src/components/SettingsModal.tsx` — 支持反重力 `agy` 与 `Codex OAuth` 双引擎选择及连通性检测
  - `src/components/NleWorkspaceView.tsx` — 7 轨多轨编辑器
  - `src/components/SpeakerStageMini.tsx` — 迷你人物机位拖拽画布
- `videolab-desktop/` — Electron Windows 桌面壳（`package.json` 版本号 `1.4.1`、`scripts/build_win.ps1` 含 Windows 实机 `remotion still` 冒烟测试、`src/main.ts` 原生「另存为」弹窗）
- `.github/workflows/build-videolab-windows.yml` — GitHub Actions Windows `.exe` 自动打包并发布 Release
- `tests/test_videolab.py` — 全量回归测试（含 Gate A/B/C 与 `v1.4.0`/`v1.4.1` 回归套件）

> **切勿修改 legacy `desktop/`（AutoCut Studio）目录，也勿引入 `hf-mirror.com`。**

---

## 3. `v1.4.1` 已完成的全部核心修复与升级

1. **修复「AI 制定导演规则」HTTP 500 + 开放反重力 `agy` / `Codex OAuth` 双本机引擎**：
   - 修复 `server.py` 缺失顶层 `StyleRulePack` 导入导致的 Pydantic 500 报错；
   - 修复 `ai_pipeline.py` 传错配置键（`llm` vs `director`）导致本机 `agy` 被跳过的问题；
   - 新增 `chatgpt_oauth`（本机 Codex / ChatGPT Plus OAuth）与 `codex_model` 选项，可在「Key/模型」自由切换反重力 `agy` 或 `Codex` 并一键测连通性；
   - 大模型调用失败时在界面红框透出真实报错，不再静默回退；修复无内容返回却亮假绿灯 `✓ Vision` 的 bug。
2. **修复 `ALPHA_GUARD` 误毁真抠像**：`preflight.py`、`ai_pipeline.py`、`director_pro.py` 与 `PlanningView.tsx` 全链路自动探测并保留 VP9-Alpha 透明通道，不再把已抠好的无背景人物强行降级回带白墙的方框。
3. **竖拍原片入横屏自然构图（绝不再裁嘴/大头贴/卡片糊脸）**：
   - 后端自动探测源人像宽高 `speaker_width/speaker_height` 传给 Remotion `SpeakerLayer.tsx`；
   - 透明抠像全程 `objectFit: contain` 底部自然贴合；无透明通道的竖拍原片进 16:9 横屏全屏采用「柔化氛围背景 + 完整头肩自然比例居中」，画中画采用 3:4 竖框 + `center 34%` 完整保留眉眼口鼻下巴；
   - 16:9 结尾 `OutroCta` 自动与人像左右分栏并做平衡断行，彻底告别大卡片盖脸与单字孤行。
4. **拦截黑屏/损坏外部空镜**：`download_broll_candidate` 下载后校验视频流与采样帧亮度（均值 `< 8` 自动丢弃换下一条），`BrollStage` 自动跳过长空镜开头淡入黑帧。
5. **顶部章节进度条、CTA 按钮与高亮词精修**：修复 `CutDeskHud` 章节条被压成 `02 数...` 的截断 bug；全链路执行 `clean_asr_typos`（修掉 `输品` 等错字）；结尾 CTA 按钮不再截取口播乱码；高亮词拦截单数字与半截词（如 `9`、`甚至能自`）。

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
gh workflow run build-videolab-windows.yml --repo dakuan317-ai/codex -f release_tag=videolab-v1.4.1
```
