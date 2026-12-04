"""Local Web UI & Desktop Backend Server (FastAPI + SSE)."""

from __future__ import annotations

import asyncio
import json
import os
import queue
import shutil
import threading
import uuid
import webbrowser
from pathlib import Path
from typing import Any

import uvicorn
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, StreamingResponse
from pydantic import BaseModel

from .avatar import generate_heygen_avatar, render_placeholder_avatar, synthesize_tts
from .config import REPO_ROOT, _resolve_env_path, load_config
from .director import create_storyboard
from .preprocess import preprocess_media
from .render import render_with_remotion
from .rough_cut import apply_edl_cut, build_edl
from .schema import EDL, Storyboard, WordTimestamp
from .transcribe import transcribe_media

app = FastAPI(title="AutoCut Studio Backend", version="0.1.0")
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
    "ANTHROPIC_API_KEY",
    "OPENAI_API_KEY",
    "OPENAI_BASE_URL",
    "HEYGEN_API_KEY",
    "HEYGEN_AVATAR_ID",
    "HEYGEN_VOICE_ID",
    "MINIMAX_API_KEY",
    "MINIMAX_GROUP_ID",
    "PEXELS_API_KEY",
]


class JobState:
    def __init__(self, job_id: str, job_dir: Path) -> None:
        self.job_id = job_id
        self.job_dir = job_dir
        self.status = "idle"
        self.progress = 0
        self.message = ""
        self.edl: EDL | None = None
        self.storyboards: dict[str, Storyboard] = {}
        self.outputs: dict[str, str] = {}
        self.error: str = ""
        self.events: queue.Queue[dict[str, Any]] = queue.Queue()

    def emit(self, status: str, progress: int, message: str, extra: dict[str, Any] | None = None) -> None:
        self.status = status
        self.progress = progress
        self.message = message
        payload = {"status": status, "progress": progress, "message": message}
        if extra:
            payload.update(extra)
        self.events.put(payload)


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


@app.get("/", response_class=HTMLResponse)
def index() -> HTMLResponse:
    html_file = WEB_DIR / "index.html"
    if not html_file.exists():
        raise HTTPException(status_code=404, detail="UI index.html missing")
    return HTMLResponse(html_file.read_text(encoding="utf-8"))


@app.get("/api/health")
def health() -> dict[str, Any]:
    cfg = load_config()
    return {
        "status": "ok",
        "ffmpeg": shutil.which("ffmpeg") or "",
        "chrome": os.getenv("AUTOCUT_CHROMIUM_PATH") or shutil.which("google-chrome") or shutil.which("chrome") or "",
        "workspace": str(WORKSPACE_ROOT),
        "keys_configured": {k: bool(os.getenv(k, "").strip()) for k in ENV_KEYS},
        "default_theme": cfg.get("theme", {}),
    }


def _get_mcp_entry() -> dict[str, Any]:
    import sys
    if getattr(sys, "frozen", False):
        return {"command": sys.executable, "args": ["--mcp"]}
    mcp_cmd = shutil.which("autocut-mcp") or "autocut-mcp"
    return {"command": mcp_cmd, "args": []}


def _mcp_client_targets() -> dict[str, dict[str, Any]]:
    home = Path.home()
    if os.name == "nt":
        appdata = Path(os.getenv("APPDATA") or (home / "AppData" / "Roaming"))
        claude_desktop_cfg = appdata / "Claude" / "claude_desktop_config.json"
    elif os.uname().sysname == "Darwin":
        claude_desktop_cfg = home / "Library" / "Application Support" / "Claude" / "claude_desktop_config.json"
    else:
        claude_desktop_cfg = home / ".config" / "Claude" / "claude_desktop_config.json"

    return {
        "claude_desktop": {"label": "Claude Desktop", "path": claude_desktop_cfg, "format": "json"},
        "cursor": {"label": "Cursor", "path": home / ".cursor" / "mcp.json", "format": "json"},
        "claude_code": {"label": "Claude Code", "path": home / ".claude.json", "format": "json"},
        "codex": {"label": "Codex CLI", "path": home / ".codex" / "config.toml", "format": "toml"},
    }


@app.get("/api/settings")
def get_settings() -> dict[str, Any]:
    load_config()
    masked: dict[str, str] = {}
    for k in ENV_KEYS:
        val = os.getenv(k, "").strip()
        if not val:
            masked[k] = ""
        elif "BASE_URL" in k or "ID" in k:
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
        "claude_cli": bool(shutil.which("claude.cmd") or shutil.which("claude")),
    }


class McpInstallRequest(BaseModel):
    clients: list[str]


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
            # TOML format for Codex (~/.codex/config.toml)
            import re
            existing = cfg_path.read_text(encoding="utf-8") if cfg_path.exists() else ""
            # Remove existing [mcp_servers.autocut] block if present
            cleaned = re.sub(r"(?ms)^\[mcp_servers\.autocut\]\s*\n.*?(?=^\[|\Z)", "", existing).rstrip()
            cmd_escaped = entry["command"].replace("\\", "\\\\")
            args_toml = json.dumps(entry["args"])
            block = f'\n\n[mcp_servers.autocut]\ncommand = "{cmd_escaped}"\nargs = {args_toml}\n'
            cfg_path.write_text((cleaned + block).lstrip("\n"), encoding="utf-8")

        results.append({"id": cid, "label": info["label"], "path": str(cfg_path)})

    return {"installed": results}


@app.post("/api/settings")
def save_settings(req: SettingsUpdate) -> dict[str, Any]:
    env_path = _resolve_env_path()
    env_path.parent.mkdir(parents=True, exist_ok=True)
    existing: dict[str, str] = {}
    if env_path.exists():
        for line in env_path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                existing[k.strip()] = v.strip()

    for k, v in req.values.items():
        if k in ENV_KEYS and v and "..." not in v and v != "****":
            existing[k] = v.strip()
            os.environ[k] = v.strip()

    lines = [f"{k}={existing.get(k, '')}" for k in ENV_KEYS]
    env_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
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
            cfg = load_config()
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
                    job.emit("running", 12, "正在调用 HeyGen 生成绿幕数字人视频...")
                    raw_vid = work_dir / "digital_human.mp4"
                    generate_heygen_avatar(script_text=req.script_text.strip(), out_video=raw_vid, cfg=cfg)
                else:
                    job.emit("running", 10, "正在合成高清口播配音 (TTS)...")
                    tts_mp3 = synthesize_tts(req.script_text.strip(), work_dir / "tts.mp3", cfg)
                    raw_vid = render_placeholder_avatar(tts_mp3, work_dir / "avatar_preview.mp4")
                input_vid = str(raw_vid)
            elif not input_vid or not Path(input_vid).exists():
                raise ValueError("请选择有效的本地口播或数字人视频文件")

            job.emit("running", 25, "正在做音频降噪、-16 LUFS 响度统一与预处理...")
            prep = preprocess_media(input_vid, work_dir, cfg)
            info = prep["info"]

            job.emit("running", 45, "正在进行词级语音识别 (Whisper + VAD)...")
            transcript = transcribe_media(prep["audio_16k"], cfg)

            job.emit("running", 65, "正在执行智能粗剪（去静音/语气词/口误重录）...")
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
            edl = apply_edl_cut(edl, work_dir / "cuts", cfg)
            job.edl = edl
            (job_dir / "edl.json").write_text(edl.model_dump_json(indent=2), encoding="utf-8")

            job.emit("running", 85, "AI 导演正在编排章节、动效卡片与双语字幕...")
            aspects = ["16:9", "9:16"] if req.aspect == "both" else [req.aspect]
            for asp in aspects:
                tag = "portrait" if asp == "9:16" else "landscape"
                sb = create_storyboard(edl, cfg, aspect=asp, title_hint=req.title, assets_dir=work_dir)
                job.storyboards[tag] = sb
                (job_dir / f"storyboard_{tag}.json").write_text(sb.model_dump_json(indent=2), encoding="utf-8")

            job.emit("analyzed", 100, "粗剪与分镜生成完成，可在下方微调或直接渲染成片")
        except Exception as exc:
            job.error = str(exc)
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

    cfg = load_config()
    cfg["theme"] = {**cfg.get("theme", {}), "accent": req.accent}
    keep_set = set(req.keep_ids)
    edl = job.edl.model_copy(deep=True)
    for s in edl.segments:
        s.keep = s.id in keep_set
        if not s.keep and not s.reason:
            s.reason = "人工取消勾选"

    keep_pause = float(cfg.get("rough_cut", {}).get("keep_pause_sec", 0.12))
    min_silence = float(cfg.get("rough_cut", {}).get("min_silence_sec", 0.38))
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

    aspects = ["16:9", "9:16"] if req.aspect == "both" else [req.aspect]
    for asp in aspects:
        tag = "portrait" if asp == "9:16" else "landscape"
        sb = create_storyboard(edl, cfg, aspect=asp, title_hint=req.title, assets_dir=job.job_dir / "work")
        job.storyboards[tag] = sb
        (job.job_dir / f"storyboard_{tag}.json").write_text(sb.model_dump_json(indent=2), encoding="utf-8")

    return {"edl": edl.model_dump(), "storyboards": {k: v.model_dump() for k, v in job.storyboards.items()}}


@app.post("/api/jobs/{job_id}/render")
def start_render(job_id: str, req: RenderRequest) -> dict[str, str]:
    job = JOBS.get(job_id)
    if not job or not job.storyboards:
        raise HTTPException(status_code=404, detail="Storyboard not ready")

    def worker() -> None:
        try:
            cfg = load_config()
            aspects = ["16:9", "9:16"] if req.aspect == "both" else [req.aspect]
            total_targets = len(aspects)
            for idx, asp in enumerate(aspects):
                tag = "portrait" if asp == "9:16" else "landscape"
                sb = job.storyboards.get(tag)
                if req.storyboard and len(aspects) == 1:
                    sb = Storyboard(**req.storyboard)
                    job.storyboards[tag] = sb
                if not sb:
                    continue

                out_mp4 = job.job_dir / f"final_{tag}.mp4"

                def _cb(pct: int, msg: str, base: int = idx) -> None:
                    overall = int((base * 100 + pct) / total_targets)
                    job.emit("rendering", overall, f"[{tag}] {msg}")

                job.emit("rendering", int(idx * 100 / total_targets), f"开始混音并启动 Remotion 渲染 ({tag})...")
                render_with_remotion(sb, out_mp4, job.job_dir / "work" / f"render_{tag}", cfg, on_progress=_cb)
                job.outputs[tag] = str(out_mp4)

            job.emit("done", 100, "成片渲染完成！")
        except Exception as exc:
            job.error = str(exc)
            job.emit("error", 0, f"渲染失败：{exc}")

    threading.Thread(target=worker, daemon=True).start()
    return {"started": "true"}


@app.get("/api/jobs/{job_id}/events")
async def stream_events(job_id: str) -> StreamingResponse:
    job = JOBS.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")

    async def gen():
        yield f"data: {json.dumps({'status': job.status, 'progress': job.progress, 'message': job.message})}\n\n"
        while True:
            try:
                ev = job.events.get_nowait()
                yield f"data: {json.dumps(ev, ensure_ascii=False)}\n\n"
                if ev.get("status") in {"analyzed", "done", "error"}:
                    if ev.get("status") in {"done", "error"}:
                        break
            except queue.Empty:
                await asyncio.sleep(0.35)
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
