"""Local Web UI & Desktop Telemetry Dashboard Backend (FastAPI + SSE)."""

from __future__ import annotations

import asyncio
import json
import os
import queue
import re
import shutil
import sys
import threading
import time
import uuid
import webbrowser
from datetime import datetime
from pathlib import Path
from typing import Any

import uvicorn
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, StreamingResponse
from pydantic import BaseModel

from .avatar import generate_heygen_avatar, render_placeholder_avatar, synthesize_tts
from .codex_oauth import (
    get_codex_status,
    import_local_codex_cli,
    list_codex_models,
    logout_codex,
    start_codex_browser_login,
)
from .config import REPO_ROOT, _resolve_env_path, load_config
from .director import create_storyboard
from .llm_brain import get_brain_availability
from .preprocess import preprocess_media
from .render import render_with_remotion
from .rough_cut import apply_edl_cut, build_edl
from .schema import EDL, ModelCallTrace, Storyboard, WordTimestamp
from .transcribe import transcribe_media

BACKEND_VERSION = "0.2.3"
app = FastAPI(title="AutoCut Studio Telemetry Backend", version=BACKEND_VERSION)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

WEB_DIR = Path(__file__).resolve().parent / "web"
WORKSPACE_ROOT = Path(os.getenv("AUTOCUT_WORKSPACE", str(REPO_ROOT / "output" / "ui_jobs"))).resolve()
WORKSPACE_ROOT.mkdir(parents=True, exist_ok=True)

ENV_KEYS = [
    "AUTOCUT_BRAIN_PROVIDER",
    "AUTOCUT_ANTIGRAVITY_MODEL",
    "AUTOCUT_CODEX_MODEL",
    "OPENAI_API_KEY",
    "OPENAI_BASE_URL",
    "HEYGEN_API_KEY",
    "HEYGEN_AVATAR_ID",
    "HEYGEN_VOICE_ID",
    "MINIMAX_API_KEY",
    "MINIMAX_GROUP_ID",
    "PEXELS_API_KEY",
]


def _default_steps() -> list[dict[str, Any]]:
    return [
        {"id": "preprocess", "label": "音视频预处理", "state": "pending", "elapsed_ms": 0, "detail": ""},
        {"id": "asr", "label": "语音识别 ASR", "state": "pending", "elapsed_ms": 0, "detail": ""},
        {"id": "rough_cut", "label": "智能粗剪 EDL", "state": "pending", "elapsed_ms": 0, "detail": ""},
        {"id": "director", "label": "AI 导演分镜", "state": "pending", "elapsed_ms": 0, "detail": ""},
        {"id": "render", "label": "Remotion 合成", "state": "pending", "elapsed_ms": 0, "detail": ""},
    ]


class JobState:
    def __init__(self, job_id: str, job_dir: Path) -> None:
        self.job_id = job_id
        self.job_dir = job_dir
        self.status = "idle"
        self.progress = 0
        self.message = ""
        self.steps: list[dict[str, Any]] = _default_steps()
        self.logs: list[dict[str, str]] = []
        self.model_calls: list[dict[str, Any]] = []
        self.edl: EDL | None = None
        self.storyboards: dict[str, Storyboard] = {}
        self.outputs: dict[str, str] = {}
        self.error: str = ""
        self.events: queue.Queue[dict[str, Any]] = queue.Queue()
        self._step_started_at: dict[str, float] = {}

    def log(self, tag: str, msg: str, level: str = "info") -> None:
        entry = {
            "ts": datetime.now().strftime("%H:%M:%S"),
            "tag": tag,
            "level": level,
            "msg": msg,
        }
        self.logs.append(entry)
        self.events.put({"type": "log", "entry": entry})

    def set_step(self, step_id: str, state: str, detail: str = "") -> None:
        now = time.perf_counter()
        if state == "running":
            self._step_started_at[step_id] = now
        for st in self.steps:
            if st["id"] == step_id:
                st["state"] = state
                if detail:
                    st["detail"] = detail
                if state in ("done", "error") and step_id in self._step_started_at:
                    st["elapsed_ms"] = int((now - self._step_started_at[step_id]) * 1000)
                break
        self.events.put({"type": "steps", "steps": self.steps})

    def add_model_calls(self, traces: list[ModelCallTrace]) -> None:
        for t in traces:
            d = t.model_dump()
            # Deduplicate identical stage+provider+duration updates
            if not any(
                x["stage"] == d["stage"] and x["provider"] == d["provider"] and x["duration_ms"] == d["duration_ms"]
                for x in self.model_calls
            ):
                self.model_calls.append(d)
                level = "ok" if t.status == "success" else "warn"
                self.log(
                    "LLM",
                    f"{t.stage} → [{t.provider} / {t.model}] {t.status} ({t.duration_ms}ms)"
                    + (f" | 原因: {t.error}" if t.error else ""),
                    level=level,
                )
        self.events.put({"type": "model_calls", "model_calls": self.model_calls})

    def emit(self, status: str, progress: int, message: str) -> None:
        self.status = status
        self.progress = progress
        self.message = message
        self.events.put({
            "type": "status",
            "status": status,
            "progress": progress,
            "message": message,
            "steps": self.steps,
        })


JOBS: dict[str, JobState] = {}


class AnalyzeRequest(BaseModel):
    mode: str = "video"  # video | script
    input_video: str = ""
    script_text: str = ""
    aspect: str = "16:9"
    title: str = ""
    accent: str = "#F5C518"
    green_screen: bool = False
    use_heygen: bool = False
    rough_cut: bool = True


class RecutRequest(BaseModel):
    keep_ids: list[int]
    aspect: str = "16:9"
    title: str = ""
    accent: str = "#F5C518"


class RenderRequest(BaseModel):
    aspect: str = "16:9"
    storyboard: dict[str, Any] | None = None


class SettingsUpdate(BaseModel):
    values: dict[str, str]


class BrainConfigUpdate(BaseModel):
    provider: str = "auto"
    antigravity_model: str = ""
    codex_model: str = "gpt-5.3-codex"


class McpInstallRequest(BaseModel):
    clients: list[str]


def _apply_env_overrides_to_cfg(cfg: dict[str, Any]) -> dict[str, Any]:
    brain = os.getenv("AUTOCUT_BRAIN_PROVIDER", "").strip()
    agy_model = os.getenv("AUTOCUT_ANTIGRAVITY_MODEL", "").strip()
    codex_model = os.getenv("AUTOCUT_CODEX_MODEL", "").strip()
    dir_cfg = dict(cfg.get("director", {}))
    if brain:
        dir_cfg["provider"] = brain
    if agy_model:
        dir_cfg["antigravity_model"] = agy_model
    if codex_model:
        dir_cfg["codex_model"] = "gpt-5.3-codex" if codex_model == "gpt-5.2-codex" else codex_model
    elif dir_cfg.get("codex_model") == "gpt-5.2-codex":
        dir_cfg["codex_model"] = "gpt-5.3-codex"
    return {**cfg, "director": dir_cfg}


def _persist_env_values(updates: dict[str, str]) -> Path:
    env_path = _resolve_env_path()
    env_path.parent.mkdir(parents=True, exist_ok=True)
    existing: dict[str, str] = {}
    if env_path.exists():
        for line in env_path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                existing[k.strip()] = v.strip()

    for k, v in updates.items():
        if k in ENV_KEYS and "..." not in v and v != "****":
            existing[k] = v.strip()
            os.environ[k] = v.strip()

    lines = [f"{k}={existing.get(k, '')}" for k in ENV_KEYS]
    env_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return env_path


def _get_mcp_entry() -> dict[str, Any]:
    if getattr(sys, "frozen", False):
        return {"command": sys.executable, "args": ["--mcp"]}
    mcp_cmd = shutil.which("autocut-mcp") or "autocut-mcp"
    return {"command": mcp_cmd, "args": []}


def _mcp_client_targets() -> dict[str, dict[str, Any]]:
    home = Path.home()
    return {
        "antigravity": {
            "label": "Antigravity (IDE / App / CLI)",
            "path": home / ".gemini" / "config" / "mcp_config.json",
            "format": "json",
        },
        "codex": {
            "label": "Codex CLI",
            "path": home / ".codex" / "config.toml",
            "format": "toml",
        },
        "cursor": {
            "label": "Cursor",
            "path": home / ".cursor" / "mcp.json",
            "format": "json",
        },
    }


@app.get("/", response_class=HTMLResponse)
def index() -> HTMLResponse:
    html_file = WEB_DIR / "index.html"
    if not html_file.exists():
        raise HTTPException(status_code=404, detail="UI index.html missing")
    return HTMLResponse(html_file.read_text(encoding="utf-8"))


@app.get("/api/health")
def health() -> dict[str, Any]:
    cfg = _apply_env_overrides_to_cfg(load_config())
    brains = get_brain_availability()
    return {
        "status": "ok",
        "version": BACKEND_VERSION,
        "ffmpeg": shutil.which("ffmpeg") or "",
        "chrome": os.getenv("AUTOCUT_CHROMIUM_PATH") or shutil.which("google-chrome") or shutil.which("chrome") or "",
        "workspace": str(WORKSPACE_ROOT),
        "brains": brains,
        "director_provider": cfg.get("director", {}).get("provider", "auto"),
        "keys_configured": {k: bool(os.getenv(k, "").strip()) for k in ENV_KEYS},
        "default_theme": cfg.get("theme", {}),
    }


@app.get("/api/auth/status")
def auth_status() -> dict[str, Any]:
    cfg = _apply_env_overrides_to_cfg(load_config())
    dir_cfg = cfg.get("director", {})
    brains = get_brain_availability()
    codex_models = list_codex_models() if brains.get("chatgpt_oauth", {}).get("logged_in") else []
    return {
        "brains": brains,
        "selected_provider": dir_cfg.get("provider", "auto"),
        "antigravity_model": dir_cfg.get("antigravity_model", ""),
        "codex_model": dir_cfg.get("codex_model", "gpt-5.3-codex"),
        "codex_models": codex_models,
    }


@app.post("/api/auth/chatgpt/login")
def chatgpt_login() -> dict[str, str]:
    return start_codex_browser_login(open_browser=True)


@app.post("/api/auth/chatgpt/import")
def chatgpt_import() -> dict[str, Any]:
    try:
        return import_local_codex_cli()
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/api/auth/chatgpt/logout")
def chatgpt_logout() -> dict[str, Any]:
    logout_codex()
    return get_codex_status()


@app.post("/api/auth/brain")
def update_brain(req: BrainConfigUpdate) -> dict[str, Any]:
    env_path = _persist_env_values({
        "AUTOCUT_BRAIN_PROVIDER": req.provider,
        "AUTOCUT_ANTIGRAVITY_MODEL": req.antigravity_model,
        "AUTOCUT_CODEX_MODEL": req.codex_model,
    })
    return {"saved": True, "env_file": str(env_path), "provider": req.provider}


@app.get("/api/settings")
def get_settings() -> dict[str, Any]:
    cfg = _apply_env_overrides_to_cfg(load_config())
    masked: dict[str, str] = {}
    for k in ENV_KEYS:
        val = os.getenv(k, "").strip()
        if not val:
            masked[k] = ""
        elif "KEY" not in k:
            masked[k] = val
        elif len(val) > 8:
            masked[k] = val[:4] + "..." + val[-4:]
        else:
            masked[k] = "****"

    entry = _get_mcp_entry()
    targets = _mcp_client_targets()
    clients = [
        {
            "id": cid,
            "label": info["label"],
            "path": str(info["path"]),
            "exists": info["path"].parent.exists(),
        }
        for cid, info in targets.items()
    ]
    return {
        "values": masked,
        "mcp_config": {"mcpServers": {"autocut": entry}},
        "mcp_clients": clients,
        "brains": get_brain_availability(),
        "director": cfg.get("director", {}),
    }


@app.post("/api/mcp/install")
def install_mcp_clients(req: McpInstallRequest) -> dict[str, Any]:
    entry = _get_mcp_entry()
    targets = _mcp_client_targets()
    results: list[dict[str, str]] = []

    for cid in req.clients:
        info = targets.get(cid)
        if not info:
            continue
        cfg_path: Path = info["path"]
        cfg_path.parent.mkdir(parents=True, exist_ok=True)
        if info["format"] == "json":
            data: dict[str, Any] = {}
            if cfg_path.exists():
                try:
                    data = json.loads(cfg_path.read_text(encoding="utf-8") or "{}")
                except Exception:
                    data = {}
            servers = data.setdefault("mcpServers", {})
            servers["autocut"] = entry
            cfg_path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        else:
            existing = cfg_path.read_text(encoding="utf-8") if cfg_path.exists() else ""
            cleaned = re.sub(r"(?ms)^\[mcp_servers\.autocut\]\s*\n.*?(?=^\[|\Z)", "", existing).rstrip()
            cmd_escaped = entry["command"].replace("\\", "\\\\")
            args_toml = json.dumps(entry["args"])
            block = f'\n\n[mcp_servers.autocut]\ncommand = "{cmd_escaped}"\nargs = {args_toml}\n'
            cfg_path.write_text((cleaned + block).lstrip("\n"), encoding="utf-8")

        results.append({"id": cid, "label": info["label"], "path": str(cfg_path)})

    return {"installed": results}


@app.post("/api/settings")
def save_settings(req: SettingsUpdate) -> dict[str, Any]:
    env_path = _persist_env_values(req.values)
    return {"saved": True, "env_file": str(env_path)}


@app.post("/api/upload")
async def upload_video(file: UploadFile = File(...)) -> dict[str, str]:
    up_dir = WORKSPACE_ROOT / "_uploads"
    up_dir.mkdir(parents=True, exist_ok=True)
    safe_name = f"{uuid.uuid4().hex[:8]}_{Path(file.filename or 'input.mp4').name}"
    dest = up_dir / safe_name
    with open(dest, "wb") as f:
        while chunk := await file.read(1024 * 1024):
            f.write(chunk)
    return {"path": str(dest)}


@app.post("/api/jobs/analyze")
def start_analyze(req: AnalyzeRequest) -> dict[str, str]:
    job_id = uuid.uuid4().hex[:10]
    job_dir = WORKSPACE_ROOT / job_id
    job_dir.mkdir(parents=True, exist_ok=True)
    job = JobState(job_id, job_dir)
    JOBS[job_id] = job

    def worker() -> None:
        try:
            cfg = _apply_env_overrides_to_cfg(load_config())
            cfg = {
                **cfg,
                "theme": {**cfg.get("theme", {}), "accent": req.accent},
                "preprocess": {
                    **cfg.get("preprocess", {}),
                    "chroma_key": {**cfg.get("preprocess", {}).get("chroma_key", {}), "enabled": req.green_screen},
                },
                "rough_cut": {**cfg.get("rough_cut", {}), "enabled": req.rough_cut},
            }
            work_dir = job_dir / "work"
            work_dir.mkdir(parents=True, exist_ok=True)
            job.log("SYSTEM", f"AutoCut Backend v{BACKEND_VERSION} 启动流水线")

            # Step 1: Preprocess
            job.set_step("preprocess", "running", "准备素材")
            job.emit("running", 8, "步骤 1/4：音视频预处理与响度归一...")
            input_vid = req.input_video.strip()
            is_digital = False
            if req.mode == "script":
                if not req.script_text.strip():
                    raise ValueError("请输入口播文稿")
                is_digital = True
                cfg["asr"] = {
                    **cfg.get("asr", {}),
                    "initial_prompt": f"{cfg.get('asr', {}).get('initial_prompt', '')} {req.script_text[:240]}".strip(),
                }
                if req.use_heygen:
                    job.log("AVATAR", "调用 HeyGen API 生成绿幕数字人视频...")
                    raw_vid = work_dir / "digital_human.mp4"
                    generate_heygen_avatar(script_text=req.script_text.strip(), out_video=raw_vid, cfg=cfg)
                else:
                    job.log("TTS", f"使用 {cfg.get('avatar', {}).get('tts_provider', 'edge')} 合成口播配音...")
                    tts_mp3 = synthesize_tts(req.script_text.strip(), work_dir / "tts.mp3", cfg)
                    raw_vid = render_placeholder_avatar(tts_mp3, work_dir / "avatar_preview.mp4")
                input_vid = str(raw_vid)
            elif not input_vid or not Path(input_vid).exists():
                raise ValueError("请选择有效的本地口播或数字人视频文件")

            job.log("PREPROCESS", f"降噪 + -16 LUFS 响度统一：{Path(input_vid).name}")
            prep = preprocess_media(input_vid, work_dir, cfg)
            info = prep["info"]
            job.set_step("preprocess", "done", f"{info.duration:.1f}s · {info.width}×{info.height}")
            job.log("PREPROCESS", f"完成预处理，源时长 {info.duration:.2f}s，绿幕抠像={'开启' if prep['has_alpha'] else '关闭'}", level="ok")

            # Step 2: ASR
            job.set_step("asr", "running", "Whisper 识别中")
            job.emit("running", 32, "步骤 2/4：语音识别与词级时间戳对齐...")
            job.log("ASR", f"加载 faster-whisper ({cfg.get('asr', {}).get('model_size', 'small')}) 进行词级对齐...")
            transcript = transcribe_media(prep["audio_16k"], cfg)
            job.set_step("asr", "done", f"{len(transcript)} 句")
            job.log("ASR", f"识别完成：共 {len(transcript)} 个语义句段", level="ok")

            # Step 3: Rough Cut
            job.set_step("rough_cut", "running", "口误/静音分析中")
            job.emit("running", 58, "步骤 3/4：智能粗剪（删静音 / 语气词 / 口误判重）...")
            brains_now = get_brain_availability()
            dir_prov = str(cfg.get("director", {}).get("provider", "auto")).strip()
            if dir_prov == "auto":
                if brains_now.get("antigravity_cli", {}).get("available"):
                    active_hint = f"Antigravity ({brains_now['antigravity_cli'].get('path', 'agy')})"
                elif brains_now.get("chatgpt_oauth", {}).get("logged_in"):
                    job.log("LLM", "自动路由：未检测到 agy CLI，已跳过 Antigravity，改用 ChatGPT Plus (Codex)", level="warn")
                    active_hint = f"ChatGPT Plus ({cfg.get('director', {}).get('codex_model', 'gpt-5.3-codex')})"
                elif brains_now.get("openai_api", {}).get("available"):
                    active_hint = f"OpenAI API ({cfg.get('director', {}).get('openai_model', 'gpt-4o-mini')})"
                else:
                    active_hint = "本地规则引擎"
            else:
                active_hint = dir_prov
            job.log("LLM", f"正在调用 {active_hint} 进行口误重录判重...")
            edl = build_edl(
                source_video=prep["video"],
                transcript=transcript,
                duration_src=info.duration,
                width=info.width,
                height=info.height,
                fps=info.fps,
                cfg=cfg,
                is_digital_human=is_digital,
                has_alpha=prep["has_alpha"],
                alpha_video=prep["alpha_video"],
            )
            job.add_model_calls(edl.model_calls)
            kept_cnt = sum(1 for s in edl.segments if s.keep)
            drop_cnt = len(edl.segments) - kept_cnt
            job.log("ROUGH_CUT", f"裁剪拼接干净口播视频（保留 {kept_cnt} 句，剔除 {drop_cnt} 句）...")
            edl = apply_edl_cut(edl, work_dir / "cuts", cfg)
            job.edl = edl
            (job_dir / "edl.json").write_text(edl.model_dump_json(indent=2), encoding="utf-8")
            job.set_step("rough_cut", "done", f"{edl.duration_src:.1f}s → {edl.duration_out:.1f}s")
            job.log("ROUGH_CUT", f"粗剪完成：{edl.duration_src:.2f}s → {edl.duration_out:.2f}s", level="ok")

            # Step 4: AI Director
            job.set_step("director", "running", "编排分镜卡片中")
            job.emit("running", 80, "步骤 4/4：AI 导演编排章节、组件与双语字幕...")
            aspects = ["16:9", "9:16"] if req.aspect == "both" else [req.aspect]
            for asp in aspects:
                tag = "portrait" if asp == "9:16" else "landscape"
                job.log("LLM", f"正在调用 {active_hint} 生成 {asp} 导演分镜...")
                sb = create_storyboard(edl, cfg, aspect=asp, title_hint=req.title, assets_dir=work_dir)
                job.storyboards[tag] = sb
                job.add_model_calls([t for t in sb.model_calls if "导演编排" in t.stage])
                (job_dir / f"storyboard_{tag}.json").write_text(sb.model_dump_json(indent=2), encoding="utf-8")
                job.log("DIRECTOR", f"已生成 {asp} 分镜：{len(sb.chapters)} 章节 / {len(sb.scenes)} 场景 / {len(sb.subtitles)} 字幕", level="ok")

            first_sb = next(iter(job.storyboards.values()))
            job.set_step("director", "done", f"{len(first_sb.scenes)} 场景")
            job.emit("analyzed", 100, "分析与分镜编排完成！可审核微调或直接点击渲染成片")
        except Exception as exc:
            job.error = str(exc)
            for st in job.steps:
                if st["state"] == "running":
                    st["state"] = "error"
            job.log("ERROR", str(exc), level="error")
            job.emit("error", 0, f"处理失败：{exc}")

    threading.Thread(target=worker, daemon=True).start()
    return {"job_id": job_id}


@app.get("/api/jobs/{job_id}")
def get_job(job_id: str) -> dict[str, Any]:
    job = JOBS.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return {
        "job_id": job.job_id,
        "status": job.status,
        "progress": job.progress,
        "message": job.message,
        "error": job.error,
        "steps": job.steps,
        "logs": job.logs,
        "model_calls": job.model_calls,
        "edl": job.edl.model_dump() if job.edl else None,
        "storyboards": {k: v.model_dump() for k, v in job.storyboards.items()},
        "outputs": {k: Path(v).name for k, v in job.outputs.items()},
        "job_dir": str(job.job_dir),
    }


@app.post("/api/jobs/{job_id}/recut")
def recut_job(job_id: str, req: RecutRequest) -> dict[str, Any]:
    job = JOBS.get(job_id)
    if not job or not job.edl:
        raise HTTPException(status_code=404, detail="Job or EDL not found")

    cfg = _apply_env_overrides_to_cfg(load_config())
    cfg["theme"] = {**cfg.get("theme", {}), "accent": req.accent}
    keep_set = set(req.keep_ids)
    edl = job.edl.model_copy(deep=True)
    for s in edl.segments:
        s.keep = s.id in keep_set
        if not s.keep and not s.reason:
            s.reason = "人工取消勾选"

    keep_pause = float(cfg.get("rough_cut", {}).get("keep_pause_sec", 0.12))
    out_cursor = 0.0
    prev_kept = None
    for s in edl.segments:
        if not s.keep:
            continue
        if prev_kept is not None:
            gap = s.src_start - prev_kept.src_end
            out_cursor += min(gap, keep_pause) if gap > 0 else 0.0
        dur = s.src_end - s.src_start
        s.out_start = round(out_cursor, 3)
        s.out_end = round(out_cursor + dur, 3)
        s.words = [
            WordTimestamp(
                word=w.word,
                start=round(min(max(0.0, w.start - s.src_start) + s.out_start, s.out_end), 3),
                end=round(min(max(0.02, w.end - s.src_start) + s.out_start, s.out_end), 3),
                probability=w.probability,
            )
            for w in s.words
        ]
        out_cursor = s.out_end
        prev_kept = s

    edl.duration_out = round(out_cursor, 3)
    edl = apply_edl_cut(edl, job.job_dir / "work" / "cuts", cfg)
    job.edl = edl
    (job.job_dir / "edl.json").write_text(edl.model_dump_json(indent=2), encoding="utf-8")
    job.set_step("rough_cut", "done", f"人工重排 → {edl.duration_out:.1f}s")
    job.log("ROUGH_CUT", f"按人工勾选重排时间轴，新时长 {edl.duration_out:.2f}s", level="ok")

    aspects = ["16:9", "9:16"] if req.aspect == "both" else [req.aspect]
    for asp in aspects:
        tag = "portrait" if asp == "9:16" else "landscape"
        sb = create_storyboard(edl, cfg, aspect=asp, title_hint=req.title, assets_dir=job.job_dir / "work")
        job.storyboards[tag] = sb
        job.add_model_calls([t for t in sb.model_calls if "导演编排" in t.stage])
        (job.job_dir / f"storyboard_{tag}.json").write_text(sb.model_dump_json(indent=2), encoding="utf-8")

    return {
        "edl": edl.model_dump(),
        "storyboards": {k: v.model_dump() for k, v in job.storyboards.items()},
        "model_calls": job.model_calls,
        "steps": job.steps,
    }


@app.post("/api/jobs/{job_id}/render")
def start_render(job_id: str, req: RenderRequest) -> dict[str, str]:
    job = JOBS.get(job_id)
    if not job or not job.storyboards:
        raise HTTPException(status_code=404, detail="Storyboard not ready")

    def worker() -> None:
        try:
            cfg = _apply_env_overrides_to_cfg(load_config())
            aspects = ["16:9", "9:16"] if req.aspect == "both" else [req.aspect]
            total_targets = len(aspects)
            job.set_step("render", "running", "混音与准备 Remotion")
            for idx, asp in enumerate(aspects):
                tag = "portrait" if asp == "9:16" else "landscape"
                sb = job.storyboards.get(tag)
                if req.storyboard and len(aspects) == 1:
                    sb = Storyboard(**req.storyboard)
                    job.storyboards[tag] = sb
                if not sb:
                    continue

                out_mp4 = job.job_dir / f"final_{tag}.mp4"
                last_logged_pct = [-10]

                def _cb(pct: int, msg: str, base: int = idx, tag_name: str = tag, prev: list[int] = last_logged_pct) -> None:
                    overall = int((base * 100 + pct) / total_targets)
                    job.set_step("render", "running", f"{tag_name} {pct}%")
                    job.emit("rendering", overall, f"[{tag_name}] {msg}")
                    if pct - prev[0] >= 10 or pct == 100:
                        prev[0] = pct
                        job.log("REMOTION", f"[{tag_name}] {msg}")

                job.log("SFX", f"合成 UI 转场音效与混音 ({tag})...")
                job.emit("rendering", int(idx * 100 / total_targets), f"启动 Remotion 渲染 ({tag})...")
                render_with_remotion(sb, out_mp4, job.job_dir / "work" / f"render_{tag}", cfg, on_progress=_cb)
                job.outputs[tag] = str(out_mp4)
                job.log("REMOTION", f"输出成片：{out_mp4.name}", level="ok")

            job.set_step("render", "done", f"{len(job.outputs)} 个成片")
            job.emit("done", 100, "成片渲染全部完成！")
        except Exception as exc:
            job.error = str(exc)
            job.set_step("render", "error", "失败")
            job.log("ERROR", f"渲染失败：{exc}", level="error")
            job.emit("error", 0, f"渲染失败：{exc}")

    threading.Thread(target=worker, daemon=True).start()
    return {"started": "true"}


@app.get("/api/jobs/{job_id}/events")
async def stream_events(job_id: str) -> StreamingResponse:
    job = JOBS.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")

    async def gen():
        yield f"data: {json.dumps({'type': 'status', 'status': job.status, 'progress': job.progress, 'message': job.message, 'steps': job.steps}, ensure_ascii=False)}\n\n"
        while True:
            try:
                ev = job.events.get_nowait()
                yield f"data: {json.dumps(ev, ensure_ascii=False)}\n\n"
                if ev.get("type") == "status" and ev.get("status") in {"analyzed", "done", "error"}:
                    if ev.get("status") in {"done", "error"}:
                        break
            except queue.Empty:
                await asyncio.sleep(0.25)
                yield ": keepalive\n\n"

    return StreamingResponse(gen(), media_type="text/event-stream")


@app.get("/api/jobs/{job_id}/download/{filename}")
def download_output(job_id: str, filename: str) -> FileResponse:
    job = JOBS.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    target = (job.job_dir / filename).resolve()
    if not target.exists() or target.parent != job.job_dir.resolve():
        raise HTTPException(status_code=404, detail="Output file not found")
    return FileResponse(path=str(target), filename=filename, media_type="video/mp4")


def serve_ui(host: str = "127.0.0.1", port: int = 7860, open_browser: bool = True) -> None:
    if open_browser:
        threading.Timer(1.2, lambda: webbrowser.open(f"http://{host}:{port}")).start()
    uvicorn.run(app, host=host, port=port, log_level="warning")
