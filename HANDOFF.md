# VideoLab Pro — 项目云端交接说明 (Handoff Guide)

> **GitHub 仓库**：`https://github.com/dakuan317-ai/codex`（主分支 `main`）  
> **当前最新发布版本**：**`v1.4.4`**（commit `b62325d`，Windows x64 安装包：`VideoLab-Pro-Setup-1.4.4.exe`）  
> **GitHub Release 直链**：`https://github.com/dakuan317-ai/codex/releases/download/videolab-v1.4.4/VideoLab-Pro-Setup-1.4.4.exe`  
> **Google Drive 镜像**：`https://drive.google.com/file/d/1rn36qwDEqHzrTBwRFVy8rc0bzSrXM2pB/view`  
> **最后更新**：2026-12-14

---

## 1. 新 Google 账号如何无缝接手

1. 在新 Google 账号中关联 GitHub 仓库 **`dakuan317-ai/codex`**（并按需授权 Google Drive 插件用于上传/同步安装包和成片）。
2. 新建对话时直接发这段开场白：
   > 「请先完整阅读仓库根目录的 `HANDOFF.md`，了解当前 `VideoLab Pro v1.4.4` 的架构、用户环境配置、红线约束与近期已完成升级，然后我们继续迭代。」

---

## 2. 用户本机环境与核心协作规范（重要，勿覆盖假设）

### 2.1 本机运行环境与已配凭证
- **客户端形态**：Windows 10/11 x64 Electron 桌面端安装包（由 `.github/workflows/build-videolab-windows.yml` 自动构建，内置 PyInstaller 后端 + FFmpeg + 本地 RVM ONNX 抠像模型 + 离线 Remotion Studio & 便携 Node）。
- **已配置模型与外部 API（没有 OpenAI API Key）**：
  - **文本 / 视觉大脑**：本机反重力 CLI **`antigravity_cli` (`agy.exe`)** 与 **`chatgpt_oauth` (Codex / ChatGPT Plus OAuth)** 双引擎自由切换：
    - `agy.exe`：`agy_model` 默认留空走本机默认模型，支持 `>2500` 字符走 stdin 防 Windows 命令行截断、150s 超时、失败自动回退原生默认模型；视觉理解也支持 `agy.exe` 兜底。
    - `Codex`：自动复用本机 `~/.codex/auth.json`，且在「Key / 模型」设置弹窗支持一键浏览器 OAuth 登录、重新导入和退出（写入 `logged_out` 墓碑防反复重导）。
  - **实拍空镜**：**Pixabay API Key**（已配置；支持 Pexels/Pixabay 自动搜索下载，并带有黑帧/损坏视频拦截）。
  - **封面生图 & 云端分段抠像**：**fal.ai API Key**（已配置；Flux 封面生图 + Bria 3.0 抠像）。

### 2.2 不可触碰的工程红线与交付规范
- **严禁修改 legacy `desktop/` 目录**（那是旧版 AutoCut Studio，与 `videolab-desktop/` 无关）。
- **严禁引入 `hf-mirror.com`**。
- **尊重用户协作节奏**：当用户说「先讨论 / 不落地 / 先汇报 / 别干活」时，只做分析汇报，绝对不改代码。
- **产品设计核心理念**：**AI 大脑中枢优先（AI Brain-First）**——让大模型基于工作台实时能力清单（Studio Manifest）先通读全篇口播、自主制定《本片导演规则》给用户审阅，再无损落地到 Remotion；Python 只保留物理安全与事实护栏（如禁止无真实数字时编造柱状图、禁止黑屏/损坏空镜），不写死僵化创意规则。
- **每次发版必须走完整交付链路**：
  1. `studio` TS 校验 + `videolab-ui` 单文件构建 + `pytest` 回归全绿；
  2. `videolab-desktop/package.json` 递增版本号 + 推送 `main`；
  3. 触发 `gh workflow run build-videolab-windows.yml --repo dakuan317-ai/codex -f release_tag=videolab-vX.Y.Z` 并等待通过；
  4. 拉取 Release `.exe` 后用独立命令 `gdrive mutate upload ... --json` 同步到 Google Drive，清理 `/tmp/`；
  5. 向用户同时交付 **GitHub Release 直链 + Google Drive 镜像链接** 及对应 `UserFacing: true` `.url.json` 卡片。

---

## 3. 仓库核心架构与文件职责

```text
dakuan317-ai/codex/
├── HANDOFF.md                             # 本交接文档
├── src/
│   ├── videolab/                          # FastAPI 后端 & AI 导演 / 多轨 / 渲染核心引擎
│   │   ├── server.py                      # 全部 HTTP 接口（live-storyboard、AI 导演、Codex OAuth、异步任务、媒体流）
│   │   ├── ai_pipeline.py                 # AI 大脑中枢（Studio Manifest、Step 3a 导演规则、Step 3b 全文策划、空镜物化）
│   │   ├── director_pro.py                # 编排表↔Remotion 分镜编译（5大组件协议归一化、字幕断句、章节短标、AI 封面）
│   │   ├── timeline.py                    # 7 轨多轨 NLE 引擎（V1~V4 + A1~A3，含 preview_only=True 毫秒级实时编译）
│   │   ├── preflight.py                   # 9 条去坑体检 & 自动修复（含真实 VP9/分段 Alpha 探测保护）
│   │   ├── matting.py                     # 本地 RVM ONNX + 云端 fal.ai/Replicate 人像抠像与真 Alpha 探测
│   │   ├── render_bridge.py               # Remotion 静帧预览 & 全片渲染桥接（含 -16 LUFS 母带、BGM 侧链闪避）
│   │   ├── settings.py                    # 配置持久化与真实连通性探活（agy JSON 往返、Codex、fal.ai 官方鉴权）
│   │   ├── commercial_ops.py              # 后台任务追踪、成本熔断、一键全量临时缓存清理
│   │   └── ui_dist/index.html             # 前端单文件构建产物（内嵌 @remotion/player + VideoLabShow）
│   └── autocut/                           # 统一大模型底层路由
│       ├── llm_brain.py                   # 多引擎文本/视觉调用（agy CLI stdin/timeout/fallback、Codex、OpenAI/Gemini 等）
│       └── codex_oauth.py                 # ChatGPT Plus Codex OAuth 浏览器登录 & ~/.codex/auth.json 自动复用
├── studio/                                # Remotion 视频合成工程（与 NLE 监视器共享同一套组件！）
│   └── src/
│       ├── videolab/VideoLabShow.tsx      # 核心主合成（22 套动效组件 + 分层人像 + HUD + 双语字幕）
│       ├── components/SpeakerLayer.tsx    # 人像层（全屏/竖屏背景氛围填充/PiP/透明抠像无框前景）
│       ├── components/BrollStage.tsx      # 录屏/截图/实拍空镜舞台（支持 /api/videolab/media/stream 图片识别）
│       ├── components/ChecklistCard.tsx   # 清单卡（双向兼容 string[] 与对象数组）
│       ├── components/CutDeskHud.tsx      # 顶部章节进度胶囊 & 暗色毛玻璃时间码
│       └── utils/media.ts                 # 媒体路径解析（同时兼容 staticFile、http 与 /api/ 流地址）
├── videolab-ui/                           # React 18 + Vite + Tailwind 前端工作台
│   ├── vite.config.ts                     # 复用 ../studio/node_modules/@remotion/player & remotion，单 React 实例去重
│   └── src/
│       ├── api.ts                         # 全量后端 API 封装（含 getLiveStoryboard）
│       └── components/
│           ├── PlanningView.tsx           # 对标编排表主界面（含 resolveEffectiveAlpha 防覆盖真相源）
│           ├── NleWorkspaceView.tsx       # 7 轨多轨剪辑工作台（内嵌 RemotionMonitor 实时所见即所得）
│           ├── RemotionMonitor.tsx        # @remotion/player 实时合成监视器（与播放头/A1-A3 音轨双向同步）
│           └── SettingsModal.tsx          # Key/模型设置（agy / Codex OAuth / Pixabay / fal.ai / 缓存清理）
├── videolab-desktop/                      # Electron Windows 桌面壳（当前版本 1.4.4）
│   ├── package.json
│   └── scripts/build_win.ps1              # Windows 一键打包（Step 1b 先装 studio 依赖供 UI 构建共享，再打包后端与 Remotion）
├── .github/workflows/
│   └── build-videolab-windows.yml         # Windows Installer (.exe) 自动 CI 构建与 GitHub Release 发布
└── tests/
    ├── test_videolab.py                   # 全量回归测试（含 test_v140 ~ test_v144）
    └── test_pipeline.py                   # 核心管线回归测试
```

---

## 4. `v1.4.0` → `v1.4.4` 完整演进与已解决核心问题

### `v1.4.0`（`c3ff892`）— AI 大脑中枢 + Studio Manifest + fal.ai 封面
- 建立「工作台实时能力清单（Studio Manifest）」+ 两步式导演流：**Step 3a** AI 自主制定《本片导演规则》供用户审阅 → **Step 3b** AI 严格按规则执行并直出组件 `scene_data`。
- 接入 fal.ai Flux AI 封面生图（彻底告别旧版五五分屏封面）与分段抠像自动救援。

### `v1.4.1`（`ac5ca88`）— 双本地引擎 + 抠像护栏 + 竖片横放构图
- 修复 `/api/videolab/ai/director-rules` HTTP 500；开放 `antigravity_cli` (`agy`) 与 `chatgpt_oauth` (`Codex`) 双引擎切换。
- 修复 `ALPHA_GUARD` 误杀真 VP9-Alpha 透明人像；修复竖屏口播素材在 16:9 横屏被放大裁切的问题（改用氛围模糊底+自然居中/3:4 PiP/左右并排 `outro_cta`）；新增黑帧/损坏空镜自动拒收。

### `v1.4.2`（`bf4798a`）— `agy.exe` 稳定性 + Codex OAuth 登录 + 缓存清理
- 解决 `agy.exe` 60s 超时与超长参数转储：延长至 150s、`>2500` 字符走 stdin、`agy_model` 默认留空并支持自动回退默认模型、精简 Step 3a Manifest 提速约 3 倍、`probe_antigravity_cli` 真实 JSON 探活。
- 自动复用 `~/.codex/auth.json`，新增 Codex 浏览器 OAuth 登录/导入/登出接口与 UI；新增「一键清理全部临时缓存（`max_age_hours=0`）」。

### `v1.4.3`（`f108139`）— 多轨剪辑监视器 100% 所见即所得
- 彻底替换旧版多轨手绘 HTML 占位监视器：通过 `RemotionMonitor.tsx` 直接内嵌真实 `@remotion/player` 运行 `VideoLabShow.tsx`，实现 **编排表预览 ≡ 多轨监视器 ≡ 最终导出 MP4 像素级一致**。
- 新增 `POST /api/videolab/projects/{id}/live-storyboard`（配合 `sync_project_to_planning_table(..., preview_only=True)` 毫秒级编译，清空 `audio_src` 由多轨 A1/A2/A3 驱动避免重音）。
- 支持 V1/V2/V4 静音实时生效、选中 V2 片段在右侧 Inspector 实时切换动效组件（`component_type`）与人像机位（`speaker_layout`）；修复 `BrollStage` / `HalftoneStickerOverlay` 对 `/api/videolab/media/stream?path=...` 的图片识别。

### `v1.4.4`（`b62325d`，当前最新版）— 根治抠像覆盖 + 消灭白板空卡片 + 9:16 竖屏精修
1. **彻底根治「抠像并排入编排表后被重新覆盖」**：
   - 前端 `PlanningView.tsx` 引入统一真相源 `resolveEffectiveAlpha`，修掉终渲/双比例终渲/单帧预览/导入多轨（`handleImportToNle` 原先优先传 `rawCleanSpeaker` 洗白抠像）/AI 规则与全文策划/AI 配空镜/`bridgedMedia` 同步的全部覆盖漏洞；全片与分段抠像均显示绿色锁定状态并支持一键重挂载。
   - 后端 `server.py` 与 `ai_pipeline.py` 实现按行识别并迁移分段透明层（`_attach_alpha_segments_to_rows` / `_row_has_effective_alpha`），确保分段抠像在 AI 重排与终渲中不再被降级成原画圆角框。
2. **修齐 5 大组件数据协议（彻底消灭白板空卡片）**：
   - 修复 `_STUDIO_COMPONENT_CATALOG` 引导 AI 输出的字段与 Remotion 组件 props 不一致的问题（`director_pro.py` + Remotion 组件双端兜底）：
     - `checklist`：`string[]` → `{num, text, highlight}[]`（彻底消灭 `00:54`/`01:17` 空灰条白卡）；
     - `diagram_flow`：`steps[]` → `nodes[{label, title}]`；
     - `typewriter_board`：`headline/body` → `header/lines`；
     - `stat_counter`：`metric_value/metric_label` → `value/suffix/unit`；
     - `torn_paper_gallery`：`cards: string[]` → `{tag, title, note}[]`。
3. **9:16 竖屏质感全面升级**：
   - 放大 9:16 卡片区（`height: 930`）与录屏展示舞台（`1018×760`），提升 `SpotlightFocus` 子要点入场速度与对比度，优化竖屏抠像半身与小窗比例；
   - `CutDeskHud` 无作者标时不占左侧空间、竖屏章节胶囊加宽至 `720px`、右上角时间码增加暗色毛玻璃底衬防浅色背景发灰；AI 章节名约束为 2–5 字去编号短标，消除 `...` 截断；
   - 字幕断句禁止连词/助词（`和/与/及/的/了`等）挂在行尾。

---

## 5. 后续待验证与迭代方向（供新会话参考）

1. **请用户用 `v1.4.4` 实测验收**：
   - 在 Windows 安装 `VideoLab-Pro-Setup-1.4.4.exe` 后，实测：① 抠像（全片本地 RVM 或云端分段）→ 应用到编排表 → 点 AI 导演/进出多轨时间轴 → 最终导出，确认透明人像和「字在人后」全程不丢失；② 多轨监视器是否与预览和成片完全一致；③ `checklist` / `diagram_flow` / `SpotlightFocus` / 顶部章节条在 9:16 竖屏中的最终观感。
2. **可继续深挖的画质升级方向**（视 `v1.4.4` 实测反馈推进）：
   - 9:16 展示 16:9 录屏时增加可选「核心区域智能裁切放大（Focus Zoom）」开关，让复杂软件 UI 文字在手机端更清晰；
   - 语义说到“实拍空镜”类镜头时，在 AI 导演与 `_materialize_stock_broll_for_table` 中自动优先为其分配真实 Pixabay/Pexels 空镜片段；
   - 结合 `v1.4.3` 的 `@remotion/player` 多轨监视器，进一步支持在监视器上直接拖拽人像位置/缩放并写回 V2 轨道属性。

---

## 6. 常用开发、测试与发版命令

```bash
# 1. 检查 Remotion Studio TypeScript
./studio/node_modules/.bin/tsc -p studio/tsconfig.json --noEmit

# 2. 编译前端 UI（自动写入 src/videolab/ui_dist/index.html）
npm --prefix videolab-ui run build

# 3. 运行核心回归测试
python3 -m pytest tests/test_videolab.py -k "test_v144 or test_v143 or test_v142 or test_v141" -v
python3 -m pytest tests/test_pipeline.py -q

# 4. 触发 Windows 安装包云端打包与 Release 发布
gh workflow run build-videolab-windows.yml --repo dakuan317-ai/codex -f release_tag=videolab-v1.4.4

# 5. 同步安装包至 Google Drive（在 gh run watch 完成后独立执行）
gdrive mutate upload /tmp/release/VideoLab-Pro-Setup-1.4.4.exe --json
```
