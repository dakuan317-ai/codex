"""Standalone VideoLab FastAPI Backend Server.

Exposes clean REST endpoints for all 4 VideoLab pillars:
- Pillar 1: Multi-Track Timeline CRUD, Media Probe, Split Comparison & FFmpeg Export
- Pillar 2: Vibe Motion 4-Texture Studio (HTML live preview + 60fps MP4 render + Shotcraft recipes)
- Pillar 3: Style Cloner, Keyword-Beat Visual Planning Table, Halftone Sticker & Remotion Render
- Pillar 4: Preflight Pitfall Guard (auto-fix) & Keyframe Visual QA Gallery

Note: Frontend UI template will be attached once user approves the selected mature UI template.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import uuid
from pathlib import Path
from typing import Any

import uvicorn
from fastapi import Body, FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse
from pydantic import BaseModel, Field, field_validator

from .assets_lib import (
    VIDEO_TEMPLATES,
    export_sticker_svg,
    generate_procedural_broll,
    get_full_asset_ammunition,
    search_broll_hub,
)
from .audio_fx import generate_pro_sfx_bank, generate_procedural_bgm
from .director_pro import (
    create_halftone_sticker,
    generate_planning_table,
    planning_table_to_storyboard,
)
from .preflight import preflight_planning_table, preflight_project
from .render_bridge import render_videolab_storyboard
from .schema import (
    MotionScene,
    PlanningRow,
    StylePresetId,
    StyleRulePack,
    TimelineProject,
    VisualPlanningTable,
)
from .styles import (
    analyze_reference_video,
    get_style_preset,
    list_shotcraft_recipes,
    list_style_presets,
)
from .timeline import (
    MultiTrackEngine,
    probe_media_real_duration,
    render_multitrack_ffmpeg,
)
from .vibe_motion import build_motion_html, render_vibe_motion
from .video_ingest import ingest_video_to_planning_table
from .visual_qa import audit_video_keyframes

REPO_ROOT = Path(__file__).resolve().parents[2]
VIDEOLAB_ROOT = Path(os.getenv("VIDEOLAB_WORKSPACE", str(REPO_ROOT / "output" / "videolab_workspace"))).resolve()
VIDEOLAB_ROOT.mkdir(parents=True, exist_ok=True)
def _resolve_ui_dist_dir() -> Path:
    local_dir = Path(__file__).resolve().parent / "ui_dist"
    if (local_dir / "index.html").exists():
        return local_dir
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        bundled = Path(meipass) / "videolab" / "ui_dist"
        if (bundled / "index.html").exists():
            return bundled
    return local_dir


UI_DIST_DIR = _resolve_ui_dist_dir()

engine = MultiTrackEngine(VIDEOLAB_ROOT / "projects")

app = FastAPI(title="VideoLab Pro Workbench API", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[],
    allow_origin_regex=r"^https?://(localhost|127\.0\.0\.1)(:\d+)?$",
    allow_methods=["*"],
    allow_headers=["*"],
)


from fastapi.exceptions import RequestValidationError  # noqa: E402
from fastapi.responses import JSONResponse  # noqa: E402


@app.exception_handler(RequestValidationError)
async def _validation_to_403(request, exc: RequestValidationError):
    msgs = [str(e.get("msg", "")) for e in exc.errors()]
    if any("禁止访问" in m or "严格沙箱" in m for m in msgs):
        return JSONResponse(status_code=403, content={"detail": "; ".join(msgs)})
    from fastapi.encoders import jsonable_encoder

    return JSONResponse(status_code=422, content={"detail": jsonable_encoder(exc.errors(), custom_encoder={Exception: str})})


# ---------------- Request Models ----------------


class CreateProjectReq(BaseModel):
    name: str = "VideoLab Project"
    width: int = 1920
    height: int = 1080
    fps: int = 30
    style_preset: StylePresetId = "magazine_collage"
    low_memory_2d_mode: bool = True


class AddClipReq(BaseModel):
    track_id: str = "V1"
    name: str = "Clip"
    source_path: str = ""
    start_sec: float = 0.0
    duration_sec: float | None = None
    trim_in_sec: float = 0.0
    media_type: str = "video"
    x: float = 0.0
    y: float = 0.0
    width: float = 1.0
    height: float = 1.0
    muted: bool = False
    volume: float = 1.0
    label: str = ""
    separate_audio: bool = True

    @field_validator('source_path', mode="before")
    @classmethod
    def _check_paths(cls, v):
        return _validate_path_field(v)


class TransitionReq(BaseModel):
    track_id: str
    clip_a_id: str
    clip_b_id: str
    kind: str = "crossfade"
    duration_frames: int = 8


class SplitCompareReq(BaseModel):
    left_video: str
    right_video: str
    title: str = "原片 vs AI 成片对比"
    left_label: str = "原片 BEFORE"
    right_label: str = "成片 AFTER"
    orientation: str = "horizontal"
    fps: int = 30
    width: int = 1920
    height: int = 1080
    render: bool = True

    @field_validator('left_video', 'right_video', mode="before")
    @classmethod
    def _check_paths(cls, v):
        return _validate_path_field(v)


class VibeMotionReq(BaseModel):
    recipe_id: str = "kinetic_20_wall"
    texture: str = "2d_canvas"
    title: str = "Vibe Motion Studio"
    subtitle: str = "2D Math · 60fps"
    duration_sec: float = 3.0
    fps: int = 60
    width: int = 1280
    height: int = 720
    style_preset: StylePresetId = "magazine_collage"
    low_memory_2d: bool = True
    with_sfx: bool = True
    custom_html: str = ""
    params: dict[str, Any] = Field(default_factory=dict)

    @field_validator('recipe_id', mode="before")
    @classmethod
    def _check_ids(cls, v):
        return _validate_id_field(v)


class StyleAnalyzeReq(BaseModel):
    video_path: str
    preset_hint: StylePresetId = "magazine_collage"

    @field_validator('video_path', mode="before")
    @classmethod
    def _check_paths(cls, v):
        return _validate_path_field(v)


class PlanningBuildReq(BaseModel):
    title: str = ""
    duration_sec: float = 12.0
    aspect: str = "16:9"
    fps: int = 30
    style_preset: StylePresetId = "magazine_collage"
    segments: list[dict[str, Any]] = Field(default_factory=list)
    auto_fix: bool = True


class PlanningRenderReq(BaseModel):
    table: VisualPlanningTable
    segments: list[dict[str, Any]] = Field(default_factory=list)
    speaker_src: str = ""
    speaker_has_alpha: bool = False
    sticker_src: str = ""
    audio_src: str = ""
    bgm_path: str = ""
    auto_enhance_voice: bool = True
    quality_preset: str = "commercial"  # commercial (CRF 17/192k) | preview (CRF 24/128k)
    run_visual_qa: bool = True
    bgm_volume: float | None = None  # None -> use table.bgm_volume; <=0.001 -> BGM off
    sfx_volume: float | None = None


def _resolve_render_media(req: "PlanningRenderReq") -> tuple[str, str, str, str, float, float]:
    """Resolve speaker/sticker/audio/BGM with fallback to media persisted on the planning table,
    so a tab switch in the UI never silently renders a voiceless black-placeholder or drops alpha matting."""
    tbl = req.table
    tbl_spk = getattr(tbl, "speaker_src", "") or ""
    tbl_has_alpha = bool(getattr(tbl, "speaker_has_alpha", False))
    # Never let a stale opaque req.speaker_src overwrite a matted transparent table.speaker_src
    raw_spk = req.speaker_src or tbl_spk
    if tbl_has_alpha and tbl_spk and not req.speaker_has_alpha:
        raw_spk = tbl_spk
    speaker_src = _guard_local_path(raw_spk)
    sticker_src = _guard_local_path(req.sticker_src)
    audio_src = _guard_local_path(req.audio_src or getattr(tbl, "audio_src", "") or "")
    bgm_path = _guard_local_path(req.bgm_path or getattr(tbl, "bgm_path", "") or "")
    bgm_volume = float(req.bgm_volume if req.bgm_volume is not None else getattr(tbl, "bgm_volume", 0.06))
    sfx_volume = float(req.sfx_volume if req.sfx_volume is not None else getattr(tbl, "sfx_volume", 0.90))
    bgm_volume = max(0.0, min(0.5, bgm_volume))
    sfx_volume = max(0.0, min(2.0, sfx_volume))
    return speaker_src, sticker_src, audio_src, bgm_path, bgm_volume, sfx_volume


class StickerReq(BaseModel):
    source_media: str
    accent_hex: str = "#F5C518"
    timestamp_sec: float = 0.5
    alpha_video_path: str = ""

    @field_validator('source_media', 'alpha_video_path', mode="before")
    @classmethod
    def _check_paths(cls, v):
        return _validate_path_field(v)


class VisualQAReq(BaseModel):
    video_path: str
    fps: int = 30

    @field_validator('video_path', mode="before")
    @classmethod
    def _check_paths(cls, v):
        return _validate_path_field(v)


# ---------------- Health, UI Index, Presets & Files ----------------


@app.get("/", response_class=HTMLResponse)
def videolab_index() -> HTMLResponse:
    idx = UI_DIST_DIR / "index.html"
    if not idx.exists():
        return HTMLResponse(
            "<html><body style='background:#0d0e12;color:#e5e7eb;font-family:sans-serif;padding:40px'>"
            "<h2>VideoLab UI 尚未构建</h2><p>请运行 <code>npm run build --prefix videolab-ui</code> 后刷新。</p>"
            "</body></html>",
            status_code=200,
        )
    return HTMLResponse(idx.read_text(encoding="utf-8"))


@app.post("/api/videolab/demo/seed")
def seed_demo_media() -> dict[str, Any]:
    """Generate two real local sample MP4 videos via FFmpeg so users can immediately test
    multi-track editing, split comparison, style cloning, halftone stickers, and Visual QA.
    """
    import subprocess

    demo_dir = VIDEOLAB_ROOT / "demo_media"
    demo_dir.mkdir(parents=True, exist_ok=True)
    left_mp4 = demo_dir / "demo_before.mp4"
    right_mp4 = demo_dir / "demo_after.mp4"

    for path, color, freq in ((left_mp4, "0x1E293B", 330), (right_mp4, "0xF5C518", 520)):
        if not path.exists():
            subprocess.run(
                [
                    "ffmpeg", "-y", "-v", "error",
                    "-f", "lavfi", "-t", "3.0", "-i", "testsrc2=size=1280x720:rate=30",
                    "-f", "lavfi", "-t", "3.0", "-i", f"sine=frequency={freq}:sample_rate=48000",
                    "-vf", f"drawbox=x=60:y=60:w=520:h=260:color={color}@0.88:t=fill",
                    "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", str(path),
                ],
                check=True,
            )

    return {
        "before_video": str(left_mp4),
        "after_video": str(right_mp4),
        "before_url": _files_url(left_mp4.relative_to(VIDEOLAB_ROOT).as_posix()),
        "after_url": _files_url(right_mp4.relative_to(VIDEOLAB_ROOT).as_posix()),
    }


def _detect_browser() -> str:
    try:
        from .render_bridge import _resolve_browser_executable  # type: ignore

        found = _resolve_browser_executable()
        if found:
            return str(found)
    except Exception:
        pass
    for name in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "chrome", "msedge"):
        w = shutil.which(name)
        if w:
            return w
    cands = []
    for env in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA"):
        base = os.environ.get(env)
        if base:
            cands += [
                Path(base) / "Google/Chrome/Application/chrome.exe",
                Path(base) / "Microsoft/Edge/Application/msedge.exe",
            ]
    cands.append(Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"))
    for c in cands:
        if c.is_file():
            return str(c)
    return ""


@app.get("/api/videolab/health")
def health() -> dict[str, Any]:
    from .render_bridge import detect_render_hardware

    return {
        "status": "ok",
        "module": "videolab",
        "workspace": str(VIDEOLAB_ROOT),
        "ffmpeg": shutil.which("ffmpeg") or "",
        "ffprobe": shutil.which("ffprobe") or "",
        "chrome": _detect_browser(),
        "ui_attached": (UI_DIST_DIR / "index.html").exists(),
        "render_hardware": detect_render_hardware("commercial"),
        "neon_alias_cmd": 'echo "alias neon=\'agy --model gemini-4-neon-high --dangerously-skip-permissions\'" >> ~/.zshrc && source ~/.zshrc',
    }


@app.get("/api/videolab/catalog")
def catalog(texture: str | None = None) -> dict[str, Any]:
    return {
        "style_presets": [p.model_dump() for p in list_style_presets()],
        "shotcraft_recipes": [r.model_dump() for r in list_shotcraft_recipes(texture)],
    }


_ALLOWED_UPLOAD_EXTS = {
    ".mp4", ".mov", ".webm", ".mkv", ".avi",
    ".wav", ".mp3", ".m4a", ".aac", ".flac", ".ogg",
    ".png", ".jpg", ".jpeg", ".webp", ".gif", ".svg",
}
_MAX_UPLOAD_BYTES = 500 * 1024 * 1024


@app.post("/api/videolab/upload")
async def upload_media(file: UploadFile = File(...)) -> dict[str, Any]:
    raw_name = Path(file.filename or "media.mp4").name
    ext = Path(raw_name).suffix.lower()
    if ext not in _ALLOWED_UPLOAD_EXTS:
        raise HTTPException(status_code=400, detail=f"不支持的上传文件格式: {ext or '未知'}（仅支持音视频与图片素材）")
    up_dir = VIDEOLAB_ROOT / "uploads"
    up_dir.mkdir(parents=True, exist_ok=True)
    safe_name = f"{uuid.uuid4().hex[:8]}_{raw_name}"
    dest = up_dir / safe_name
    written = await _save_upload_chunked(file, dest)
    probed = None
    try:
        info = probe_media_real_duration(dest)
        probed = info.__dict__
    except Exception:
        probed = None
    return {"path": str(dest), "filename": safe_name, "bytes": written, "probed": probed}


def _guard_local_path(raw_path: str) -> str:
    """Block sensitive system/credential paths & enforce strict sandbox when enabled."""
    from .commercial_ops import assert_safe_local_path

    if not raw_path or not raw_path.strip():
        return raw_path
    cleaned = raw_path.strip().strip('"').strip("'").strip("“”").strip()
    if cleaned.startswith(("http://", "https://", "data:")):
        return cleaned
    return str(assert_safe_local_path(cleaned, VIDEOLAB_ROOT))


def _validate_path_field(v):
    if not isinstance(v, str) or not v.strip():
        return v
    try:
        return _guard_local_path(v)
    except (PermissionError, ValueError) as exc:
        raise ValueError(str(exc))


def _validate_id_field(v):
    if v is None or v == "":
        return v
    if not isinstance(v, str) or ".." in v or not _ID_RE.match(v):
        raise ValueError("非法标识符，仅允许字母数字 _ . -")
    return v


def _files_url(rel: str) -> str:
    from urllib.parse import quote

    return "/api/videolab/files/" + quote(str(rel).replace("\\", "/"), safe="/")


async def _save_upload_chunked(file: UploadFile, dest: Path, max_bytes: int = _MAX_UPLOAD_BYTES) -> int:
    written = 0
    try:
        with open(dest, "wb") as f:
            while chunk := await file.read(1024 * 1024):
                written += len(chunk)
                if written > max_bytes:
                    raise HTTPException(status_code=413, detail=f"上传文件超过 {max_bytes // (1024 * 1024)}MB 上限")
                f.write(chunk)
    except BaseException:
        dest.unlink(missing_ok=True)
        raise
    return written


_SENSITIVE_SUFFIXES = {".json.bak", ".db", ".sqlite", ".sqlite3", ".db-wal", ".db-shm", ".env", ".pem", ".key"}
_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.\-]{0,127}$")


def _is_sensitive_file(target: Path) -> bool:
    name = target.name.lower()
    if name.startswith(".") or name in {"videolab_settings.json", "videolab_ops.db"}:
        return True
    if name.endswith(tuple(_SENSITIVE_SUFFIXES)) or ".env" in name or name.startswith("videolab_settings"):
        return True
    return any(part.startswith(".") for part in target.parts if part not in {"", "/", ".", ".."})


def _valid_id(value: str, what: str = "id") -> str:
    if not isinstance(value, str) or ".." in value or not _ID_RE.match(value):
        raise HTTPException(status_code=400, detail=f"非法 {what}")
    return value


@app.get("/api/videolab/files/{rel_path:path}")
def serve_workspace_file(rel_path: str) -> FileResponse:
    from .commercial_ops import assert_workspace_subpath

    try:
        target = assert_workspace_subpath(rel_path, VIDEOLAB_ROOT)
    except PermissionError:
        raise HTTPException(status_code=403, detail="禁止越界访问工作区以外的文件")
    if _is_sensitive_file(target):
        raise HTTPException(status_code=403, detail="禁止访问敏感配置/数据库文件")
    if not target.exists() or not target.is_file():
        raise HTTPException(status_code=404, detail="File not found")
    return FileResponse(str(target))


_STREAMABLE_MEDIA_EXTS = {
    ".mp4", ".mov", ".webm", ".mkv", ".m4v", ".avi",
    ".wav", ".mp3", ".m4a", ".aac", ".ogg", ".flac",
    ".png", ".jpg", ".jpeg", ".webp", ".gif",
}


def _path_to_media_url(raw_path: str) -> str:
    """Convert any safe local media path to a browser-playable URL (preferring /api/videolab/files/)."""
    from urllib.parse import quote

    if not raw_path or not raw_path.strip():
        return ""
    cleaned = raw_path.strip()
    if cleaned.startswith(("http://", "https://", "/api/videolab/")):
        return cleaned
    try:
        target = Path(cleaned).resolve()
        if not target.exists() or not target.is_file():
            return ""
        root_res = VIDEOLAB_ROOT.resolve()
        try:
            rel = target.relative_to(root_res).as_posix()
            return _files_url(rel)
        except ValueError:
            if target.suffix.lower() in _STREAMABLE_MEDIA_EXTS:
                return f"/api/videolab/media/stream?path={quote(str(target))}"
            return ""
    except Exception:
        return ""


@app.get("/api/videolab/media/stream")
def stream_local_media(path: str) -> FileResponse:
    """Safely stream an approved local video/audio/image file (supports HTTP Range seeking for NLE playback)."""
    try:
        safe = _guard_local_path(path)
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc))
    target = Path(safe).resolve()
    if target.suffix.lower() not in _STREAMABLE_MEDIA_EXTS:
        raise HTTPException(status_code=403, detail="仅允许播放音视频或图片媒体文件")
    if not target.exists() or not target.is_file():
        raise HTTPException(status_code=404, detail="媒体文件不存在")
    return FileResponse(str(target))


# ---------------- Pillar 1: Multi-Track & Split Comparison ----------------


@app.get("/api/videolab/projects")
def list_projects() -> dict[str, Any]:
    items = []
    p_root = VIDEOLAB_ROOT / "projects"
    if p_root.exists():
        for pf in sorted(p_root.glob("*/project.json"), reverse=True):
            try:
                proj = engine.load_project(pf)
                items.append(
                    {
                        "project_id": proj.project_id,
                        "name": proj.name,
                        "fps": proj.fps,
                        "width": proj.width,
                        "height": proj.height,
                        "duration_sec": proj.duration_sec,
                        "style_preset": proj.style_preset,
                    }
                )
            except Exception:
                continue
    return {"projects": items}


@app.post("/api/videolab/projects")
def create_project(req: CreateProjectReq) -> dict[str, Any]:
    proj = engine.create_project(**req.model_dump())
    return proj.model_dump()


@app.get("/api/videolab/projects/{project_id}")
def get_project(project_id: str) -> dict[str, Any]:
    _valid_id(project_id, "project_id")
    try:
        return engine.load_project(project_id).model_dump()
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@app.post("/api/videolab/projects/{project_id}/clips")
def add_project_clip(project_id: str, req: AddClipReq) -> dict[str, Any]:
    _valid_id(project_id, "project_id")
    try:
        proj = engine.load_project(project_id)
        clip = engine.add_clip(
            proj,
            track_id=req.track_id,
            name=req.name,
            source_path=req.source_path,
            start_sec=req.start_sec,
            duration_sec=req.duration_sec,
            trim_in_sec=req.trim_in_sec,
            media_type=req.media_type,
            rect={"x": req.x, "y": req.y, "width": req.width, "height": req.height},
            muted=req.muted,
            volume=req.volume,
            label=req.label,
            separate_audio=req.separate_audio,
        )
        return {"clip": clip.model_dump(), "project": proj.model_dump()}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/api/videolab/projects/{project_id}/transition")
def apply_project_transition(project_id: str, req: TransitionReq) -> dict[str, Any]:
    _valid_id(project_id, "project_id")
    try:
        proj = engine.load_project(project_id)
        res = engine.apply_transition(
            proj,
            track_id=req.track_id,
            clip_a_id=req.clip_a_id,
            clip_b_id=req.clip_b_id,
            kind=req.kind,
            duration_frames=req.duration_frames,
        )
        return {**res, "project": proj.model_dump()}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/api/videolab/projects/{project_id}/preflight")
def preflight_multitrack(project_id: str, auto_fix: bool = True) -> dict[str, Any]:
    _valid_id(project_id, "project_id")
    try:
        proj = engine.load_project(project_id)
        report = preflight_project(proj, auto_fix=auto_fix)
        if auto_fix:
            engine.save_project(proj)
        return {"preflight": report.model_dump(), "project": proj.model_dump()}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/api/videolab/projects/{project_id}/export")
def export_multitrack(project_id: str) -> dict[str, Any]:
    _valid_id(project_id, "project_id")
    try:
        proj = engine.load_project(project_id)
        preflight_project(proj, auto_fix=True)
        out_mp4 = Path(proj.workspace_dir) / "multitrack_export.mp4"
        render_multitrack_ffmpeg(proj, out_mp4)
        rel = out_mp4.relative_to(VIDEOLAB_ROOT).as_posix()
        return {"out_mp4": str(out_mp4), "download_url": _files_url(rel)}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/api/videolab/compare")
def create_comparison(req: SplitCompareReq) -> dict[str, Any]:
    try:
        proj = engine.create_split_comparison(
            left_video=req.left_video,
            right_video=req.right_video,
            title=req.title,
            left_label=req.left_label,
            right_label=req.right_label,
            orientation=req.orientation,
            fps=req.fps,
            width=req.width,
            height=req.height,
        )
        download_url = ""
        out_mp4 = ""
        if req.render:
            out_path = Path(proj.workspace_dir) / "comparison.mp4"
            render_multitrack_ffmpeg(proj, out_path)
            out_mp4 = str(out_path)
            download_url = _files_url(out_path.relative_to(VIDEOLAB_ROOT).as_posix())
        return {"project": proj.model_dump(), "out_mp4": out_mp4, "download_url": download_url}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


# ---------------- Pillar 2: Vibe Motion 4-Texture Lab ----------------


@app.post("/api/videolab/motion/preview", response_class=HTMLResponse)
def preview_vibe_motion(req: VibeMotionReq) -> HTMLResponse:
    preset = get_style_preset(req.style_preset)
    scene = MotionScene(
        id=f"preview_{req.recipe_id}",
        recipe_id=req.recipe_id,
        texture=req.texture,  # type: ignore[arg-type]
        width=req.width,
        height=req.height,
        fps=req.fps,
        duration_sec=req.duration_sec,
        title=req.title,
        subtitle=req.subtitle,
        palette=preset.palette,
        custom_html=req.custom_html,
        params=req.params,
    )
    return HTMLResponse(build_motion_html(scene, low_memory_2d=req.low_memory_2d))


@app.post("/api/videolab/motion/render")
def render_motion_endpoint(req: VibeMotionReq) -> dict[str, Any]:
    preset = get_style_preset(req.style_preset)
    run_id = uuid.uuid4().hex[:8]
    work_dir = VIDEOLAB_ROOT / "motion" / run_id
    out_mp4 = work_dir / f"{req.recipe_id}_{req.fps}fps.mp4"
    scene = MotionScene(
        id=f"vm_{run_id}",
        recipe_id=req.recipe_id,
        texture=req.texture,  # type: ignore[arg-type]
        width=req.width,
        height=req.height,
        fps=req.fps,
        duration_sec=req.duration_sec,
        title=req.title,
        subtitle=req.subtitle,
        palette=preset.palette,
        custom_html=req.custom_html,
        params=req.params,
    )
    res = render_vibe_motion(
        scene,
        out_mp4=out_mp4,
        work_dir=work_dir,
        low_memory_2d=req.low_memory_2d,
        with_sfx=req.with_sfx,
    )
    rel = out_mp4.relative_to(VIDEOLAB_ROOT).as_posix()
    res["download_url"] = _files_url(rel)
    return res


# ---------------- Pillar 3: Style Cloner, Planning Table & Sticker ----------------


@app.post("/api/videolab/style/analyze")
def analyze_style(req: StyleAnalyzeReq) -> dict[str, Any]:
    try:
        pack = analyze_reference_video(req.video_path, preset_hint=req.preset_hint)
        return pack.model_dump()
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/api/videolab/planning/generate")
def build_planning_table(req: PlanningBuildReq) -> dict[str, Any]:
    table = generate_planning_table(
        segments=req.segments,
        duration_sec=req.duration_sec,
        title=req.title,
        aspect=req.aspect,
        fps=req.fps,
        style_preset=req.style_preset,
    )
    report = preflight_planning_table(table, auto_fix=req.auto_fix)
    return {"planning_table": table.model_dump(), "preflight": report.model_dump()}


@app.post("/api/videolab/planning/preflight")
def preflight_planning_endpoint(table: VisualPlanningTable, auto_fix: bool = True) -> dict[str, Any]:
    report = preflight_planning_table(table, auto_fix=auto_fix)
    return {"planning_table": table.model_dump(), "preflight": report.model_dump()}


@app.post("/api/videolab/sticker/halftone")
def generate_sticker_endpoint(req: StickerReq) -> dict[str, Any]:
    try:
        safe_src = _guard_local_path(req.source_media)
        safe_alpha = _guard_local_path(req.alpha_video_path) if req.alpha_video_path else ""
        run_id = uuid.uuid4().hex[:8]
        out_png = VIDEOLAB_ROOT / "stickers" / f"sticker_{run_id}.png"
        create_halftone_sticker(
            safe_src,
            out_png,
            accent_hex=req.accent_hex,
            timestamp_sec=req.timestamp_sec,
            alpha_media=safe_alpha or None,
        )
        rel = out_png.relative_to(VIDEOLAB_ROOT).as_posix()
        return {"sticker_png": str(out_png), "preview_url": _files_url(rel)}
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/api/videolab/planning/render")
def render_from_planning(req: PlanningRenderReq) -> dict[str, Any]:
    try:
        speaker_src, sticker_src, audio_src, bgm_path, bgm_volume, sfx_volume = _resolve_render_media(req)
        run_id = uuid.uuid4().hex[:8]
        work_dir = VIDEOLAB_ROOT / "renders" / run_id
        preflight_rep = preflight_planning_table(req.table, auto_fix=True)
        sb = planning_table_to_storyboard(
            req.table,
            segments=req.segments or None,
            speaker_src=speaker_src,
            speaker_has_alpha=req.speaker_has_alpha,
            sticker_src=sticker_src,
            audio_src=audio_src,
            workspace_dir=VIDEOLAB_ROOT,
        )
        out_mp4 = work_dir / "videolab_final.mp4"
        res = render_videolab_storyboard(
            sb,
            out_mp4=out_mp4,
            work_dir=work_dir,
            bgm_path=bgm_path,
            bgm_volume=bgm_volume,
            sfx_volume=sfx_volume,
            auto_enhance_voice=req.auto_enhance_voice,
            quality_preset=req.quality_preset,
            run_visual_qa=req.run_visual_qa,
        )
        rel = out_mp4.relative_to(VIDEOLAB_ROOT).as_posix()
        res["download_url"] = _files_url(rel)
        res["preflight"] = preflight_rep.model_dump()
        return res
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


# ---------------- Pillar 4: Keyframe Visual QA ----------------


@app.post("/api/videolab/qa/keyframes")
def run_visual_qa(req: VisualQAReq) -> dict[str, Any]:
    try:
        run_id = uuid.uuid4().hex[:8]
        out_dir = VIDEOLAB_ROOT / "qa" / run_id
        report = audit_video_keyframes(req.video_path, out_dir=out_dir, fps=req.fps)
        data = report.model_dump()
        for a in data["audits"]:
            p = Path(a["image_path"])
            if str(p).startswith(str(VIDEOLAB_ROOT)):
                a["preview_url"] = _files_url(p.relative_to(VIDEOLAB_ROOT).as_posix())
        return data
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


# ---------------- Extended Timeline Live Edit (PATCH / Split / Delete / Undo / Redo) ----------------


class ClipUpdateReq(BaseModel):
    track_id: str | None = None
    start_sec: float | None = None
    duration_sec: float | None = None
    trim_in_sec: float | None = None
    x: float | None = None
    y: float | None = None
    width: float | None = None
    height: float | None = None
    muted: bool | None = None
    volume: float | None = None
    label: str | None = None
    name: str | None = None
    text: str | None = None
    title: str | None = None
    metadata: dict[str, Any] | None = None


class TrackUpdateReq(BaseModel):
    muted: bool | None = None
    locked: bool | None = None


class ClipSplitReq(BaseModel):
    split_sec: float


@app.patch("/api/videolab/projects/{project_id}/clips/{clip_id}")
def patch_project_clip(project_id: str, clip_id: str, req: ClipUpdateReq) -> dict[str, Any]:
    _valid_id(project_id, "project_id")
    _valid_id(clip_id, "clip_id")
    try:
        proj = engine.load_project(project_id)
        clip = engine.update_clip(proj, clip_id, req.model_dump(exclude_none=True))
        return {"clip": clip.model_dump(), "project": proj.model_dump()}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.patch("/api/videolab/projects/{project_id}/tracks/{track_id}")
def patch_project_track(project_id: str, track_id: str, req: TrackUpdateReq) -> dict[str, Any]:
    _valid_id(project_id, "project_id")
    _valid_id(track_id, "track_id")
    try:
        proj = engine.load_project(project_id)
        tr = engine.update_track(proj, track_id, muted=req.muted, locked=req.locked)
        return {"track": tr.model_dump(), "project": proj.model_dump()}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/api/videolab/projects/{project_id}/clips/{clip_id}/split")
def split_project_clip(project_id: str, clip_id: str, req: ClipSplitReq) -> dict[str, Any]:
    _valid_id(project_id, "project_id")
    _valid_id(clip_id, "clip_id")
    try:
        proj = engine.load_project(project_id)
        left_c, right_c = engine.split_clip(proj, clip_id, req.split_sec)
        return {"left": left_c.model_dump(), "right": right_c.model_dump(), "project": proj.model_dump()}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.delete("/api/videolab/projects/{project_id}/clips/{clip_id}")
def delete_project_clip(project_id: str, clip_id: str, ripple: bool = False) -> dict[str, Any]:
    _valid_id(project_id, "project_id")
    _valid_id(clip_id, "clip_id")
    try:
        proj = engine.load_project(project_id)
        ok = engine.delete_clip(proj, clip_id, ripple=ripple)
        return {"deleted": ok, "ripple": ripple, "project": proj.model_dump()}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


class ProjectSettingsUpdateRequest(BaseModel):
    name: str | None = None
    width: int | None = Field(default=None, ge=64, le=7680)
    height: int | None = Field(default=None, ge=64, le=7680)
    fps: int | None = Field(default=None, ge=1, le=120)


@app.patch("/api/videolab/projects/{project_id}")
def patch_project_settings(project_id: str, req: ProjectSettingsUpdateRequest) -> dict[str, Any]:
    _valid_id(project_id, "project_id")
    try:
        from .timeline import update_project_settings
    except ImportError:
        raise HTTPException(status_code=501, detail="update_project_settings 尚未实现")
    try:
        proj = update_project_settings(
            engine, project_id, name=req.name, width=req.width, height=req.height, fps=req.fps
        )
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="工程不存在")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {"project": proj.model_dump() if hasattr(proj, "model_dump") else dict(proj)}


@app.post("/api/videolab/projects/{project_id}/undo")
def undo_project(project_id: str) -> dict[str, Any]:
    _valid_id(project_id, "project_id")
    try:
        proj = engine.load_project(project_id)
        restored = engine.undo(proj)
        return {"project": restored.model_dump()}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/api/videolab/projects/{project_id}/redo")
def redo_project(project_id: str) -> dict[str, Any]:
    _valid_id(project_id, "project_id")
    try:
        proj = engine.load_project(project_id)
        restored = engine.redo(proj)
        return {"project": restored.model_dump()}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


# ---------------- Video -> ASR -> Rough Cut -> Beat-Sync Planning Table ----------------


class VideoToPlanningReq(BaseModel):
    video_path: str
    aspect: str = "16:9"
    fps: int = 30
    style_preset: StylePresetId = "magazine_collage"
    bgm_mood: str = "magazine_funk"
    rough_cut: bool = True
    use_llm: bool = False
    fallback_script: str = ""
    enhance_voice: bool = True
    detect_face: bool = True
    matte_portrait: bool = False
    matting_quality: str = "fast"

    @field_validator('video_path', mode="before")
    @classmethod
    def _check_paths(cls, v):
        return _validate_path_field(v)

    @field_validator('bgm_mood', mode="before")
    @classmethod
    def _check_ids(cls, v):
        return _validate_id_field(v)


@app.post("/api/videolab/planning/from-video")
def video_to_planning_endpoint(req: VideoToPlanningReq) -> dict[str, Any]:
    try:
        safe_vpath = _guard_local_path(req.video_path)
        run_id = uuid.uuid4().hex[:8]
        work_dir = VIDEOLAB_ROOT / "ingest" / run_id
        return ingest_video_to_planning_table(
            safe_vpath,
            work_dir,
            aspect=req.aspect,
            fps=req.fps,
            style_preset=req.style_preset,
            bgm_mood=req.bgm_mood,
            rough_cut=req.rough_cut,
            use_llm=req.use_llm,
            fallback_script=req.fallback_script,
            enhance_voice=req.enhance_voice,
            detect_face=req.detect_face,
            matte_portrait=req.matte_portrait,
            matting_quality=req.matting_quality,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/api/videolab/planning/from-video-async")
def video_to_planning_async_endpoint(req: VideoToPlanningReq) -> dict[str, Any]:
    """Run local video ASR + rough cut + initial planning table in a tracked background job with live progress."""
    from .commercial_ops import run_background_job

    try:
        safe_vpath = _guard_local_path(req.video_path)
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc))

    def _task(on_prog: Any) -> dict[str, Any]:
        run_id = uuid.uuid4().hex[:8]
        work_dir = VIDEOLAB_ROOT / "ingest" / run_id
        return ingest_video_to_planning_table(
            safe_vpath,
            work_dir,
            aspect=req.aspect,
            fps=req.fps,
            style_preset=req.style_preset,
            bgm_mood=req.bgm_mood,
            rough_cut=req.rough_cut,
            use_llm=req.use_llm,
            fallback_script=req.fallback_script,
            enhance_voice=req.enhance_voice,
            detect_face=req.detect_face,
            matte_portrait=req.matte_portrait,
            matting_quality=req.matting_quality,
            on_progress=on_prog,
        )

    return run_background_job(
        "video_asr_ingest",
        _task,
        target_id=Path(safe_vpath).name or "video",
        initial_step="1/5 视频 ASR 识别任务已入队...",
        workspace_dir=VIDEOLAB_ROOT,
    )


# ---------------- Rich Asset Ammunition Library (SFX / BGM / Stickers / Textures / B-roll / Templates) ----------------


@app.get("/api/videolab/assets/catalog")
def get_assets_catalog() -> dict[str, Any]:
    return get_full_asset_ammunition()


@app.get("/api/videolab/assets/sfx/{sfx_id}")
def audition_sfx(sfx_id: str) -> FileResponse:
    _valid_id(sfx_id, "sfx_id")
    cached = VIDEOLAB_ROOT / "assets_cache" / "sfx" / f"{sfx_id}.wav"
    if cached.is_file():
        target = cached
    else:
        bank = generate_pro_sfx_bank(VIDEOLAB_ROOT / "assets_cache" / "sfx")
        target = bank.get(sfx_id)
    if not target or not target.exists():
        raise HTTPException(status_code=404, detail=f"未知音效 ID: {sfx_id}")
    return FileResponse(str(target), media_type="audio/wav", filename=f"{sfx_id}.wav")


@app.get("/api/videolab/assets/bgm/{mood}")
def audition_bgm(mood: str, duration_sec: float = 12.0) -> FileResponse:
    _valid_id(mood, "mood")
    out_wav = VIDEOLAB_ROOT / "assets_cache" / "bgm" / f"{mood}_{int(duration_sec)}s.wav"
    if not out_wav.exists():
        generate_procedural_bgm(mood, out_wav, duration_sec=duration_sec)
    return FileResponse(str(out_wav), media_type="audio/wav", filename=out_wav.name)


@app.post("/api/videolab/assets/stickers/{sticker_id}/export")
def export_vector_sticker(sticker_id: str) -> dict[str, str]:
    _valid_id(sticker_id, "sticker_id")
    try:
        out = export_sticker_svg(sticker_id, VIDEOLAB_ROOT / "assets_cache" / "stickers")
        rel = out.relative_to(VIDEOLAB_ROOT).as_posix()
        return {"path": str(out), "url": _files_url(rel)}
    except Exception as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@app.get("/api/videolab/assets/broll/search")
def search_broll_endpoint(query: str = "technology", orientation: str = "landscape", count: int = 6) -> dict[str, Any]:
    items = search_broll_hub(query=query, orientation=orientation, count=count, local_dir=REPO_ROOT / "assets" / "broll")
    return {"query": query, "items": items}


class ProceduralBrollReq(BaseModel):
    theme: str = "tech_grid"  # tech_grid | aurora_wave | magazine_dots
    duration_sec: float = 4.0
    width: int = 1280
    height: int = 720
    fps: int = 30

    @field_validator('theme', mode="before")
    @classmethod
    def _check_ids(cls, v):
        return _validate_id_field(v)


@app.post("/api/videolab/assets/broll/generate")
def generate_broll_endpoint(req: ProceduralBrollReq) -> dict[str, str]:
    run_id = uuid.uuid4().hex[:8]
    out_mp4 = VIDEOLAB_ROOT / "assets_cache" / "broll" / f"broll_{req.theme}_{run_id}.mp4"
    generate_procedural_broll(req.theme, out_mp4, duration_sec=req.duration_sec, width=req.width, height=req.height, fps=req.fps)
    rel = out_mp4.relative_to(VIDEOLAB_ROOT).as_posix()
    return {"path": str(out_mp4), "download_url": _files_url(rel)}


@app.post("/api/videolab/templates/{template_id}/apply")
def apply_video_template(template_id: str) -> dict[str, Any]:
    _valid_id(template_id, "template_id")
    tpl = next((t for t in VIDEO_TEMPLATES if t["id"] == template_id), None)
    if not tpl:
        raise HTTPException(status_code=404, detail=f"未找到整片模板: {template_id}")
    w, h = (1080, 1920) if tpl["aspect"] == "9:16" else (1920, 1080)
    table = VisualPlanningTable(
        title=tpl["name"],
        fps=tpl["fps"],
        width=w,
        height=h,
        duration_sec=tpl["duration_sec"],
        style_preset=tpl["style_preset"],
        bgm_mood=tpl["bgm_mood"],
        rows=[PlanningRow(**r) for r in tpl["rows"]],
    )
    rep = preflight_planning_table(table, auto_fix=True)
    return {"template": tpl["id"], "planning_table": table.model_dump(), "preflight": rep.model_dump()}


# ---------------- Settings & API Key Center + 5-Stage AI Endpoints ----------------

from .ai_pipeline import ai_director_and_auto_broll, polish_subtitles_and_packaging
from .settings import get_masked_settings, load_settings, save_settings, test_settings_connections

# Load persisted keys/settings into process env on module import
load_settings(VIDEOLAB_ROOT)


@app.get("/api/videolab/settings")
def get_videolab_settings() -> dict[str, Any]:
    return get_masked_settings(VIDEOLAB_ROOT)


@app.post("/api/videolab/settings")
def update_videolab_settings(patch: dict[str, Any]) -> dict[str, Any]:
    save_settings(patch, VIDEOLAB_ROOT)
    return get_masked_settings(VIDEOLAB_ROOT)


@app.post("/api/videolab/settings/test")
def test_videolab_settings(overrides: dict[str, Any] | None = Body(default=None)) -> dict[str, Any]:
    return {"results": test_settings_connections(VIDEOLAB_ROOT, overrides=overrides)}


class AutoBrollReq(BaseModel):
    planning_table: VisualPlanningTable
    auto_fetch_broll: bool = True
    director_instruction: str = ""


@app.post("/api/videolab/ai/auto-broll")
def ai_auto_broll_endpoint(req: AutoBrollReq) -> dict[str, Any]:
    settings = load_settings(VIDEOLAB_ROOT)
    table, trace = ai_director_and_auto_broll(
        req.planning_table,
        auto_fetch_broll=req.auto_fetch_broll,
        materialize_broll=True,
        director_instruction=req.director_instruction,
        workspace_dir=VIDEOLAB_ROOT,
        settings=settings,
    )
    rep = preflight_planning_table(table, auto_fix=True)
    return {"planning_table": table.model_dump(), "preflight": rep.model_dump(), "trace": trace}


class UserAssetAnalyzeReq(BaseModel):
    file_path: str

    @field_validator('file_path', mode="before")
    @classmethod
    def _check_paths(cls, v):
        return _validate_path_field(v)


@app.post("/api/videolab/assets/user/analyze")
def analyze_user_asset_endpoint(req: UserAssetAnalyzeReq) -> dict[str, Any]:
    try:
        from .ai_pipeline import analyze_user_media_asset

        safe_p = _guard_local_path(req.file_path)
        settings = load_settings(VIDEOLAB_ROOT)
        return analyze_user_media_asset(safe_p, workspace_dir=VIDEOLAB_ROOT, settings=settings)
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/api/videolab/assets/user/upload-analyze")
async def upload_and_analyze_user_asset(file: UploadFile = File(...)) -> dict[str, Any]:
    try:
        from .ai_pipeline import analyze_user_media_asset

        ext = Path(file.filename or "asset.mp4").suffix.lower()
        if ext not in (".mp4", ".mov", ".webm", ".mkv", ".avi", ".m4v", ".png", ".jpg", ".jpeg", ".webp"):
            raise HTTPException(status_code=400, detail="仅支持上传视频(.mp4/.mov/.webm)或图片(.png/.jpg/.webp)")
        up_dir = VIDEOLAB_ROOT / "user_assets" / "uploads"
        up_dir.mkdir(parents=True, exist_ok=True)
        safe_stem = re.sub(r"[^\w\u4e00-\u9fff\-]+", "_", Path(file.filename or "asset").stem).strip("_")[:40] or "asset"
        dst = up_dir / f"{safe_stem}_{uuid.uuid4().hex[:6]}{ext}"
        size = await _save_upload_chunked(file, dst)
        if size < 32:
            dst.unlink(missing_ok=True)
            raise HTTPException(status_code=400, detail="上传文件内容为空")
        settings = load_settings(VIDEOLAB_ROOT)
        return analyze_user_media_asset(dst, workspace_dir=VIDEOLAB_ROOT, settings=settings)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


class DirectorRulesReq(BaseModel):
    segments: list[dict[str, Any]] = Field(default_factory=list)
    user_assets: list[dict[str, Any]] = Field(default_factory=list)
    planning_table: VisualPlanningTable | None = None
    style_rules: StyleRulePack | None = None
    director_instruction: str = ""


@app.get("/api/videolab/studio/manifest")
def get_studio_manifest_endpoint() -> dict[str, Any]:
    """Return the live Studio Capability & Asset Manifest so frontend & AI Brain share one source of truth."""
    from .ai_pipeline import build_studio_manifest

    settings = load_settings(VIDEOLAB_ROOT)
    return build_studio_manifest(workspace_dir=VIDEOLAB_ROOT, settings=settings)


@app.post("/api/videolab/ai/director-rules")
def ai_director_rules_endpoint(req: DirectorRulesReq) -> dict[str, Any]:
    """Step 3a: AI Brain reads the full polished script + Studio Manifest and drafts editable per-video Director Rules."""
    try:
        from .ai_pipeline import draft_director_rules

        settings = load_settings(VIDEOLAB_ROOT)
        rules, trace = draft_director_rules(
            segments=req.segments or None,
            user_assets=req.user_assets or (req.planning_table.user_assets if req.planning_table else None),
            table=req.planning_table,
            style_rules=req.style_rules,
            director_instruction=req.director_instruction,
            workspace_dir=VIDEOLAB_ROOT,
            settings=settings,
        )
        return {"director_rules": rules, "trace": trace}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


class DirectorPlanReq(BaseModel):
    planning_table: VisualPlanningTable
    segments: list[dict[str, Any]] = Field(default_factory=list)
    user_assets: list[dict[str, Any]] = Field(default_factory=list)
    director_instruction: str = ""
    director_rules: dict[str, Any] = Field(default_factory=dict)
    revise_mode: bool = False
    auto_fetch_broll: bool = True


@app.post("/api/videolab/ai/director-plan")
def ai_director_plan_endpoint(req: DirectorPlanReq) -> dict[str, Any]:
    try:
        from .ai_pipeline import ai_full_director_plan

        settings = load_settings(VIDEOLAB_ROOT)
        table, trace = ai_full_director_plan(
            table=req.planning_table,
            segments=req.segments or None,
            user_assets=req.user_assets or req.planning_table.user_assets,
            director_instruction=req.director_instruction,
            director_rules=req.director_rules or req.planning_table.director_rules or None,
            revise_mode=req.revise_mode,
            auto_fetch_broll=req.auto_fetch_broll,
            workspace_dir=VIDEOLAB_ROOT,
            settings=settings,
        )
        rep = preflight_planning_table(table, auto_fix=True)
        return {"planning_table": table.model_dump(), "preflight": rep.model_dump(), "trace": trace}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


class PlanningToNleReq(BaseModel):
    planning_table: VisualPlanningTable
    speaker_src: str = ""
    audio_src: str = ""
    bgm_path: str = ""

    @field_validator('speaker_src', 'audio_src', 'bgm_path', mode="before")
    @classmethod
    def _check_paths(cls, v):
        return _validate_path_field(v)


@app.post("/api/videolab/planning/to-nle")
def planning_to_nle_endpoint(req: PlanningToNleReq) -> dict[str, Any]:
    try:
        from .timeline import planning_table_to_nle_project

        tbl = req.planning_table
        # Never downgrade a matted transparent speaker back to raw opaque speaker when entering NLE!
        if tbl.speaker_has_alpha and tbl.speaker_src:
            spk_raw = tbl.speaker_src
        else:
            spk_raw = req.speaker_src or tbl.speaker_src or ""
        aud_raw = req.audio_src or tbl.audio_src or ""
        bgm_raw = req.bgm_path or tbl.bgm_path or ""
        safe_spk = _guard_local_path(spk_raw) if spk_raw else ""
        safe_aud = _guard_local_path(aud_raw) if aud_raw else ""
        safe_bgm = _guard_local_path(bgm_raw) if bgm_raw else ""
        proj = planning_table_to_nle_project(
            engine,
            req.planning_table,
            speaker_src=safe_spk,
            audio_src=safe_aud,
            bgm_path=safe_bgm,
        )
        rep = preflight_project(proj, auto_fix=True)
        engine.save_project(proj)
        from .matting import _probe_has_alpha

        # Resolve actual V1/A1/A3 media URLs from the created project so NLE monitor plays both video & audio immediately
        v1_src = safe_spk
        a1_src = safe_aud
        a3_src = safe_bgm
        for tr in proj.tracks:
            if tr.id == "V1" and tr.clips and not v1_src:
                v1_src = tr.clips[0].source_path
            elif tr.id == "A1" and tr.clips and not a1_src:
                a1_src = tr.clips[0].source_path
            elif tr.id == "A3" and tr.clips and not a3_src:
                a3_src = tr.clips[0].source_path
        has_alpha = bool(v1_src and Path(v1_src).exists() and _probe_has_alpha(Path(v1_src)))
        return {
            "project": proj.model_dump(),
            "preflight": rep.model_dump(),
            "speaker_src": v1_src,
            "audio_src": a1_src,
            "bgm_path": a3_src,
            "speaker_url": _path_to_media_url(v1_src),
            "audio_url": _path_to_media_url(a1_src),
            "bgm_url": _path_to_media_url(a3_src),
            "speaker_has_alpha": has_alpha,
        }
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


class PolishPackagingReq(BaseModel):
    segments: list[dict[str, Any]] = Field(default_factory=list)
    topic_hint: str = ""


@app.post("/api/videolab/ai/polish-packaging")
def ai_polish_packaging_endpoint(req: PolishPackagingReq) -> dict[str, Any]:
    settings = load_settings(VIDEOLAB_ROOT)
    return polish_subtitles_and_packaging(req.segments, topic_hint=req.topic_hint, settings=settings)


# ---------------- Portrait Matting ("字在人后"), Dynamic Face Detection & Broadcast Voice ----------------


class PortraitMattingReq(BaseModel):
    video_path: str
    quality: str = "fast"  # fast | high
    engine: str = "auto"  # auto | rembg | mediapipe | onnx | chromakey | soft_portrait
    provider: str = "auto"  # auto | fal_bria | replicate_rvm | custom_http | local
    start_sec: float = 0.0
    end_sec: float = 0.0
    bg_color_hex: str = "0x00FF00"
    max_duration_sec: float = 0.0

    @field_validator('video_path', mode="before")
    @classmethod
    def _check_paths(cls, v):
        return _validate_path_field(v)

    @field_validator("bg_color_hex", mode="before")
    @classmethod
    def _check_hex(cls, v):
        if v in (None, ""):
            return v
        if not isinstance(v, str) or not re.fullmatch(r"(?:0[xX]|#)?[0-9A-Fa-f]{6}", v.strip()):
            raise ValueError("bg_color_hex 必须是 6 位十六进制颜色")
        return v.strip()


@app.post("/api/videolab/matting/portrait")
def matte_portrait_endpoint(req: PortraitMattingReq) -> dict[str, Any]:
    try:
        from .matting import matte_portrait_video

        safe_vp = _guard_local_path(req.video_path)
        run_id = uuid.uuid4().hex[:8]
        out_webm = VIDEOLAB_ROOT / "matting" / f"portrait_{run_id}.webm"
        res = matte_portrait_video(
            safe_vp,
            out_webm,
            quality="high" if req.quality == "high" else "fast",
            engine=req.engine,  # type: ignore[arg-type]
            provider=req.provider,  # type: ignore[arg-type]
            start_sec=req.start_sec,
            end_sec=req.end_sec,
            workspace_dir=VIDEOLAB_ROOT,
            bg_color_hex=req.bg_color_hex,
            max_duration_sec=req.max_duration_sec,
        )
        rel = out_webm.relative_to(VIDEOLAB_ROOT).as_posix()
        res["download_url"] = _files_url(rel)
        res["start_sec"] = float(req.start_sec or 0.0)
        res["end_sec"] = float(req.end_sec or 0.0)
        res["is_partial_segment"] = bool((req.end_sec or 0.0) > (req.start_sec or 0.0) + 0.05)
        return res
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


class WaveformReq(BaseModel):
    media_path: str
    bars: int = 120

    @field_validator('media_path', mode="before")
    @classmethod
    def _check_paths(cls, v):
        return _validate_path_field(v)


@app.post("/api/videolab/media/waveform")
def media_waveform_endpoint(req: WaveformReq) -> dict[str, Any]:
    try:
        from .timeline import extract_audio_waveform

        peaks = extract_audio_waveform(_guard_local_path(req.media_path), bars=req.bars)
        return {"peaks": peaks, "bars": len(peaks)}
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


class MediaPathReq(BaseModel):
    video_path: str

    @field_validator('video_path', mode="before")
    @classmethod
    def _check_paths(cls, v):
        return _validate_path_field(v)


@app.post("/api/videolab/face/detect")
def detect_face_endpoint(req: MediaPathReq) -> dict[str, Any]:
    try:
        from .matting import detect_speaker_face_box

        return detect_speaker_face_box(_guard_local_path(req.video_path))
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


class VoiceEnhanceReq(BaseModel):
    media_path: str
    denoise_nf: float = -25.0
    target_lufs: float = -16.0

    @field_validator('media_path', mode="before")
    @classmethod
    def _check_paths(cls, v):
        return _validate_path_field(v)


@app.post("/api/videolab/audio/enhance-voice")
def enhance_voice_endpoint(req: VoiceEnhanceReq) -> dict[str, Any]:
    try:
        from .audio_fx import enhance_voice_broadcast

        safe_mp = _guard_local_path(req.media_path)
        run_id = uuid.uuid4().hex[:8]
        out_wav = VIDEOLAB_ROOT / "audio_enhanced" / f"voice_{run_id}.wav"
        p = enhance_voice_broadcast(
            safe_mp,
            out_wav,
            denoise_nf=req.denoise_nf,
            target_lufs=req.target_lufs,
        )
        rel = p.relative_to(VIDEOLAB_ROOT).as_posix()
        return {"enhanced_wav": str(p), "download_url": _files_url(rel), "target_lufs": req.target_lufs}
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


# ---------------- Idea -> Script Review -> TTS Audition -> fal.ai Digital Human -> 7-Track NLE Bridge ----------------


@app.get("/api/videolab/skills/installed")
def list_vendor_skills_endpoint() -> dict[str, Any]:
    from .script_studio import list_installed_vendor_skills

    return {"skills": list_installed_vendor_skills()}


@app.get("/api/videolab/script/drafts")
def list_script_drafts_endpoint() -> dict[str, Any]:
    from .script_studio import list_drafts

    return {"drafts": [d.model_dump() for d in list_drafts(VIDEOLAB_ROOT)]}


class ScriptGenerateReq(BaseModel):
    idea: str
    target_duration_sec: int = 45
    persona: str = "干货拆解"
    aspect: str = "9:16"
    reference_copy: str = ""


@app.post("/api/videolab/script/generate")
def generate_script_endpoint(req: ScriptGenerateReq) -> dict[str, Any]:
    try:
        from .script_studio import estimate_production_cost, generate_script_draft

        draft = generate_script_draft(
            req.idea,
            target_duration_sec=req.target_duration_sec,
            persona=req.persona,
            aspect=req.aspect,
            reference_copy=req.reference_copy,
            workspace_dir=VIDEOLAB_ROOT,
        )
        s = load_settings(VIDEOLAB_ROOT)
        cost = estimate_production_cost(draft, tts_provider=s.tts_provider, avatar_provider=s.avatar_provider, workspace_dir=VIDEOLAB_ROOT)
        return {"draft": draft.model_dump(), "cost_estimate": cost}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


class ScriptSegmentsUpdateReq(BaseModel):
    title: str | None = None
    segments: list[dict[str, Any]]


@app.put("/api/videolab/script/{draft_id}/segments")
def update_script_segments_endpoint(draft_id: str, req: ScriptSegmentsUpdateReq) -> dict[str, Any]:
    _valid_id(draft_id, "draft_id")
    try:
        from .script_studio import estimate_production_cost, update_script_segments

        draft = update_script_segments(draft_id, req.segments, title=req.title, workspace_dir=VIDEOLAB_ROOT)
        s = load_settings(VIDEOLAB_ROOT)
        return {
            "draft": draft.model_dump(),
            "cost_estimate": estimate_production_cost(draft, tts_provider=s.tts_provider, avatar_provider=s.avatar_provider, workspace_dir=VIDEOLAB_ROOT),
        }
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


class ScriptPolishReq(BaseModel):
    seg_id: str
    instruction: str = "更口语化、去掉AI书面腔、适合镜头前一口气说完"


@app.post("/api/videolab/script/{draft_id}/polish")
def polish_script_segment_endpoint(draft_id: str, req: ScriptPolishReq) -> dict[str, Any]:
    _valid_id(draft_id, "draft_id")
    try:
        from .script_studio import polish_script_segment

        draft = polish_script_segment(draft_id, req.seg_id, instruction=req.instruction, workspace_dir=VIDEOLAB_ROOT)
        return {"draft": draft.model_dump()}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/api/videolab/script/{draft_id}/proofread")
def proofread_script_endpoint(draft_id: str) -> dict[str, Any]:
    _valid_id(draft_id, "draft_id")
    try:
        from .script_studio import proofread_script_draft

        draft = proofread_script_draft(draft_id, workspace_dir=VIDEOLAB_ROOT)
        return {"draft": draft.model_dump(), "issues": [i.model_dump() for i in draft.proofread_issues]}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


class ScriptApproveReq(BaseModel):
    approved: bool = True


@app.post("/api/videolab/script/{draft_id}/approve")
def approve_script_endpoint(draft_id: str, req: ScriptApproveReq) -> dict[str, Any]:
    _valid_id(draft_id, "draft_id")
    try:
        from .script_studio import approve_script_draft, estimate_production_cost

        draft = approve_script_draft(draft_id, approved=req.approved, workspace_dir=VIDEOLAB_ROOT)
        s = load_settings(VIDEOLAB_ROOT)
        return {
            "draft": draft.model_dump(),
            "cost_estimate": estimate_production_cost(draft, tts_provider=s.tts_provider, avatar_provider=s.avatar_provider, workspace_dir=VIDEOLAB_ROOT),
        }
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


class ScriptCostReq(BaseModel):
    tts_provider: str = "minimax"
    avatar_provider: str = "fal_omnihuman"


@app.post("/api/videolab/script/{draft_id}/estimate-cost")
def estimate_script_cost_endpoint(draft_id: str, req: ScriptCostReq) -> dict[str, Any]:
    _valid_id(draft_id, "draft_id")
    try:
        from .script_studio import estimate_production_cost, load_draft

        draft = load_draft(draft_id, workspace_dir=VIDEOLAB_ROOT)
        return estimate_production_cost(draft, tts_provider=req.tts_provider, avatar_provider=req.avatar_provider, workspace_dir=VIDEOLAB_ROOT)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


class VoiceSynthesizeReq(BaseModel):
    provider: str = "auto"
    voice_id: str = ""
    speed: float = 1.0
    emotion: str = "neutral"


@app.post("/api/videolab/script/{draft_id}/synthesize-voice")
def synthesize_voice_endpoint(draft_id: str, req: VoiceSynthesizeReq) -> dict[str, Any]:
    _valid_id(draft_id, "draft_id")
    try:
        from .voice_studio import synthesize_draft_voice

        res = synthesize_draft_voice(
            draft_id,
            provider=req.provider,
            voice_id=req.voice_id,
            speed=req.speed,
            emotion=req.emotion,
            workspace_dir=VIDEOLAB_ROOT,
        )
        res["audio_url"] = f"/api/videolab/script/{draft_id}/media/audio"
        return res
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


class VoiceCloneReq(BaseModel):
    sample_audio_path: str
    voice_id: str = ""

    @field_validator('sample_audio_path', mode="before")
    @classmethod
    def _check_paths(cls, v):
        return _validate_path_field(v)


@app.post("/api/videolab/voice/clone")
def clone_voice_endpoint(req: VoiceCloneReq) -> dict[str, Any]:
    try:
        from .voice_studio import clone_minimax_voice

        return clone_minimax_voice(
            _guard_local_path(req.sample_audio_path),
            voice_id=req.voice_id,
            workspace_dir=VIDEOLAB_ROOT,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


class SyncPlanningReq(BaseModel):
    existing_table: VisualPlanningTable | None = None


@app.post("/api/videolab/projects/{project_id}/sync-planning")
def sync_project_planning_endpoint(project_id: str, req: SyncPlanningReq | None = None) -> dict[str, Any]:
    _valid_id(project_id, "project_id")
    try:
        from .timeline import sync_project_to_planning_table

        proj = engine.load_project(project_id)
        synced = sync_project_to_planning_table(proj, existing_table=req.existing_table if req else None)
        table = VisualPlanningTable.model_validate(synced["planning_table"])
        rep = preflight_planning_table(table, auto_fix=True)
        synced["planning_table"] = table.model_dump()
        synced["preflight"] = rep.model_dump()
        return synced
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/api/videolab/projects/{project_id}/live-storyboard")
def project_live_storyboard_endpoint(project_id: str, req: SyncPlanningReq | None = None) -> dict[str, Any]:
    """Compile the live 7-track NLE project into the EXACT Remotion VideoLabStoryboard JSON (~3ms, no ffmpeg restitch)
    with all local file paths rewritten to `/api/videolab/media/stream?path=...` for real-time @remotion/player WYSIWYG playback.
    """
    _valid_id(project_id, "project_id")
    try:
        from urllib.parse import quote
        from .timeline import sync_project_to_planning_table

        def _to_stream_url(raw: str) -> str:
            s = str(raw or "").strip()
            if not s:
                return ""
            if s.startswith(("http://", "https://", "data:", "blob:", "/api/")):
                return s
            if Path(s).exists():
                return f"/api/videolab/media/stream?path={quote(s, safe='')}"
            return ""

        proj = engine.load_project(project_id)
        synced = sync_project_to_planning_table(
            proj,
            existing_table=req.existing_table if req else None,
            preview_only=True,
        )
        table = VisualPlanningTable.model_validate(synced["planning_table"])
        v4_tr = next((t for t in proj.tracks if t.id == "V4"), None)
        v4_muted = bool(v4_tr and v4_tr.muted)

        # Pick first real image/svg sticker from V3 if attached
        v3_tr = next((t for t in proj.tracks if t.id == "V3"), None)
        sticker_path = ""
        if v3_tr and not v3_tr.muted:
            for st_cl in v3_tr.clips:
                if not st_cl.muted and st_cl.source_path and Path(st_cl.source_path).exists():
                    sticker_path = st_cl.source_path
                    break

        sb = planning_table_to_storyboard(
            table,
            segments=[] if v4_muted else synced.get("segments"),
            speaker_src=synced.get("speaker_src") or table.speaker_src,
            speaker_has_alpha=bool(synced.get("speaker_has_alpha") or table.speaker_has_alpha),
            sticker_src=sticker_path,
            audio_src="",
            workspace_dir=VIDEOLAB_ROOT,
        )
        sb_dict = sb.model_dump()
        sb_dict["speaker_src"] = _to_stream_url(sb_dict.get("speaker_src", ""))
        sb_dict["raw_speaker_src"] = _to_stream_url(sb_dict.get("raw_speaker_src", ""))
        sb_dict["sticker_src"] = _to_stream_url(sb_dict.get("sticker_src", ""))
        # Audio is driven live by NLE's A1/A2/A3 tracks so <Player> never double-plays voice
        sb_dict["audio_src"] = ""
        if v4_muted:
            sb_dict["subtitles"] = []
        for sc in sb_dict.get("scenes") or []:
            if sc.get("speaker_override_src"):
                sc["speaker_override_src"] = _to_stream_url(sc["speaker_override_src"])
            sc_data = sc.get("data")
            if isinstance(sc_data, dict) and sc_data.get("media_src"):
                sc_data["media_src"] = _to_stream_url(str(sc_data["media_src"]))
        return {"storyboard": sb_dict, "duration_sec": sb.duration_sec}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


class AvatarGenerateReq(BaseModel):
    provider: str = "auto"
    portrait_image: str = ""
    base_video: str = ""
    heygen_avatar_id: str = ""
    green_screen: bool | None = None
    max_chunk_sec: float = 25.0

    @field_validator('portrait_image', 'base_video', mode="before")
    @classmethod
    def _check_paths(cls, v):
        return _validate_path_field(v)


@app.get("/api/videolab/avatars/profiles")
def list_avatar_profiles_endpoint() -> dict[str, Any]:
    from .avatar_studio import list_avatar_profiles

    return {"profiles": list_avatar_profiles(VIDEOLAB_ROOT)}


@app.post("/api/videolab/avatars/profiles")
def save_avatar_profile_endpoint(profile: dict[str, Any]) -> dict[str, Any]:
    from .avatar_studio import list_avatar_profiles, save_avatar_profile

    saved = save_avatar_profile(profile, VIDEOLAB_ROOT)
    return {"profile": saved, "profiles": list_avatar_profiles(VIDEOLAB_ROOT)}


@app.delete("/api/videolab/avatars/profiles/{profile_id}")
def delete_avatar_profile_endpoint(profile_id: str) -> dict[str, Any]:
    _valid_id(profile_id, "profile_id")
    from .avatar_studio import delete_avatar_profile, list_avatar_profiles

    ok = delete_avatar_profile(profile_id, VIDEOLAB_ROOT)
    return {"deleted": ok, "profiles": list_avatar_profiles(VIDEOLAB_ROOT)}


@app.post("/api/videolab/script/{draft_id}/generate-avatar")
def generate_avatar_endpoint(draft_id: str, req: AvatarGenerateReq) -> dict[str, Any]:
    _valid_id(draft_id, "draft_id")
    try:
        from .avatar_studio import generate_digital_human_video
        from .commercial_ops import acquire_avatar_draft_lock, release_avatar_draft_lock

        if not acquire_avatar_draft_lock(draft_id):
            raise HTTPException(status_code=409, detail="该草稿已有数字人任务正在运行，已拦截重复提交防止双倍扣费")
        try:
            res = generate_digital_human_video(
                draft_id,
                provider=req.provider,
                portrait_image=req.portrait_image,
                base_video=req.base_video,
                heygen_avatar_id=req.heygen_avatar_id,
                green_screen=req.green_screen,
                max_chunk_sec=req.max_chunk_sec,
                workspace_dir=VIDEOLAB_ROOT,
            )
        finally:
            release_avatar_draft_lock(draft_id)
        res["avatar_url"] = f"/api/videolab/script/{draft_id}/media/avatar"
        return res
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/api/videolab/script/{draft_id}/generate-avatar-async")
def generate_avatar_async_endpoint(draft_id: str, req: AvatarGenerateReq) -> dict[str, Any]:
    _valid_id(draft_id, "draft_id")
    try:
        from .avatar_studio import start_avatar_job_async

        return start_avatar_job_async(
            draft_id,
            provider=req.provider,
            portrait_image=req.portrait_image,
            base_video=req.base_video,
            heygen_avatar_id=req.heygen_avatar_id,
            green_screen=req.green_screen,
            max_chunk_sec=req.max_chunk_sec,
            workspace_dir=VIDEOLAB_ROOT,
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.get("/api/videolab/script/{draft_id}/avatar-status")
def avatar_job_status_endpoint(draft_id: str) -> dict[str, Any]:
    _valid_id(draft_id, "draft_id")
    try:
        from .avatar_studio import get_avatar_job_status

        return get_avatar_job_status(draft_id, workspace_dir=VIDEOLAB_ROOT)
    except Exception as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@app.post("/api/videolab/script/{draft_id}/avatar-segments/{seg_index}/rerender")
def rerender_avatar_segment_endpoint(draft_id: str, seg_index: int, req: AvatarGenerateReq) -> dict[str, Any]:
    _valid_id(draft_id, "draft_id")
    try:
        from .avatar_studio import rerender_avatar_segment
        from .commercial_ops import acquire_avatar_draft_lock, release_avatar_draft_lock

        if not acquire_avatar_draft_lock(draft_id):
            raise HTTPException(status_code=409, detail="该草稿已有数字人任务正在运行，请稍后再重渲单段")
        try:
            return rerender_avatar_segment(
                draft_id,
                seg_index,
                provider=req.provider,
                portrait_image=req.portrait_image,
                base_video=req.base_video,
                heygen_avatar_id=req.heygen_avatar_id,
                green_screen=req.green_screen,
                workspace_dir=VIDEOLAB_ROOT,
            )
        finally:
            release_avatar_draft_lock(draft_id)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/api/videolab/script/{draft_id}/avatar-cancel")
def cancel_avatar_job_endpoint(draft_id: str) -> dict[str, Any]:
    _valid_id(draft_id, "draft_id")
    try:
        from .avatar_studio import cancel_avatar_job

        return cancel_avatar_job(draft_id, workspace_dir=VIDEOLAB_ROOT)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


class BridgeNleReq(BaseModel):
    style_preset: StylePresetId = "magazine_collage"
    aspect: str = ""


@app.post("/api/videolab/script/{draft_id}/bridge-nle")
def bridge_nle_endpoint(draft_id: str, req: BridgeNleReq) -> dict[str, Any]:
    _valid_id(draft_id, "draft_id")
    try:
        from .avatar_studio import bridge_draft_to_videolab_project

        return bridge_draft_to_videolab_project(
            draft_id,
            projects_root=VIDEOLAB_ROOT / "projects",
            style_preset=req.style_preset,
            aspect=req.aspect,
            workspace_dir=VIDEOLAB_ROOT,
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.get("/api/videolab/script/{draft_id}/media/{kind}")
def stream_draft_media(draft_id: str, kind: str) -> FileResponse:
    _valid_id(draft_id, "draft_id")
    from .script_studio import load_draft

    try:
        draft = load_draft(draft_id, workspace_dir=VIDEOLAB_ROOT)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    if kind == "audio" and draft.audio_path and Path(draft.audio_path).exists():
        return FileResponse(draft.audio_path, media_type="audio/wav", filename=Path(draft.audio_path).name)
    if kind == "avatar" and draft.avatar_video_path and Path(draft.avatar_video_path).exists():
        return FileResponse(draft.avatar_video_path, media_type="video/mp4", filename=Path(draft.avatar_video_path).name)
    raise HTTPException(status_code=404, detail=f"未找到草稿 {draft_id} 的 {kind} 媒体文件")


# ---------------- Commercial Route 1: Unified Async Heavy Jobs, Cost Ledger & Workspace Ops ----------------


@app.post("/api/videolab/planning/render-async")
def render_from_planning_async(req: PlanningRenderReq) -> dict[str, Any]:
    """Run heavy Remotion storyboard rendering in a tracked background job with live frame-level progress."""
    from .commercial_ops import run_background_job

    try:
        speaker_src, sticker_src, audio_src, bgm_path, bgm_volume, sfx_volume = _resolve_render_media(req)
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc))

    def _task(on_prog: Any) -> dict[str, Any]:
        run_id = uuid.uuid4().hex[:8]
        work_dir = VIDEOLAB_ROOT / "renders" / run_id
        on_prog(4, "正在执行 9 条去坑体检...")
        eff_alpha = bool(req.speaker_has_alpha or req.table.speaker_has_alpha)
        if eff_alpha:
            req.table.speaker_has_alpha = True
        if speaker_src and not req.table.speaker_src:
            req.table.speaker_src = speaker_src
        preflight_rep = preflight_planning_table(req.table, auto_fix=True)
        sb = planning_table_to_storyboard(
            req.table,
            segments=req.segments or None,
            speaker_src=speaker_src,
            speaker_has_alpha=eff_alpha,
            sticker_src=sticker_src,
            audio_src=audio_src,
            workspace_dir=VIDEOLAB_ROOT,
        )
        out_mp4 = work_dir / "videolab_final.mp4"
        res = render_videolab_storyboard(
            sb,
            out_mp4=out_mp4,
            work_dir=work_dir,
            bgm_path=bgm_path,
            bgm_volume=bgm_volume,
            sfx_volume=sfx_volume,
            auto_enhance_voice=req.auto_enhance_voice,
            quality_preset=req.quality_preset,
            run_visual_qa=req.run_visual_qa,
            on_progress=on_prog,
        )
        rel = out_mp4.relative_to(VIDEOLAB_ROOT).as_posix()
        res["download_url"] = _files_url(rel)
        res["preflight"] = preflight_rep.model_dump()
        return res

    return run_background_job(
        "remotion_render",
        _task,
        target_id=req.table.title or "storyboard",
        initial_step="Remotion 终渲任务已入队...",
        workspace_dir=VIDEOLAB_ROOT,
    )


class PreviewFrameReq(BaseModel):
    table: VisualPlanningTable
    row_id: int = 1
    speaker_src: str = ""
    speaker_has_alpha: bool = False
    sticker_src: str = ""


@app.post("/api/videolab/planning/preview-frame")
def preview_planning_frame(req: PreviewFrameReq) -> dict[str, Any]:
    """Render a fast WYSIWYG single PNG frame of any Planning Table row via `remotion still`."""
    from .render_bridge import render_videolab_still

    try:
        eff_alpha = bool(req.speaker_has_alpha or req.table.speaker_has_alpha)
        raw_spk = (
            req.table.speaker_src
            if (req.table.speaker_has_alpha and req.table.speaker_src and not req.speaker_has_alpha)
            else (req.speaker_src or req.table.speaker_src or "")
        )
        speaker_src = _guard_local_path(raw_spk)
        sticker_src = _guard_local_path(req.sticker_src)
        sb = planning_table_to_storyboard(
            req.table,
            speaker_src=speaker_src,
            speaker_has_alpha=eff_alpha,
            sticker_src=sticker_src,
            workspace_dir=VIDEOLAB_ROOT,
        )
        # Resolve exact snapped scene from sb.scenes matching req.row_id so preview frame NEVER lands on adjacent scene!
        row_idx = next((i for i, r in enumerate(req.table.rows) if r.row_id == req.row_id), 0)
        target_scene = sb.scenes[row_idx] if 0 <= row_idx < len(sb.scenes) else (sb.scenes[0] if sb.scenes else None)
        target_row = req.table.rows[row_idx] if 0 <= row_idx < len(req.table.rows) else None
        if target_scene:
            sc_s = float(target_scene.start)
            sc_e = float(target_scene.end)
            trig_t = float(target_row.trigger_time) if target_row else sc_s
            if sc_s + 0.1 < trig_t + 0.25 < sc_e - 0.1:
                mid_t = trig_t + 0.25
            else:
                mid_t = sc_s + (sc_e - sc_s) * 0.5
            min_f = int(round(sc_s * sb.fps))
            max_f = max(min_f, int(round(sc_e * sb.fps)) - 1)
            frame_idx = max(min_f, min(max_f, int(round(mid_t * sb.fps))))
        else:
            frame_idx = 18
        run_id = uuid.uuid4().hex[:8]
        work_dir = VIDEOLAB_ROOT / "previews" / run_id
        out_png = work_dir / f"row_{req.row_id}.png"
        res = render_videolab_still(sb, out_png=out_png, frame_index=frame_idx, work_dir=work_dir)
        rel = out_png.relative_to(VIDEOLAB_ROOT).as_posix()
        res["preview_url"] = _files_url(rel)
        res["row_id"] = req.row_id
        return res
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


class CoverGenerateReq(BaseModel):
    title: str
    subtitle: str = ""
    aspect: str = "9:16"  # 9:16 (抖音) | 3:4 (小红书) | 16:9 (B站/YouTube)
    portrait_media: str = ""
    badge_text: str = "干货实测"
    style_preset: StylePresetId = "magazine_collage"
    author_tag: str = ""
    mode: str = "auto"  # auto | ai_bg_composite | ai_direct | local_editorial
    ai_prompt: str = ""

    @field_validator('portrait_media', mode="before")
    @classmethod
    def _check_paths(cls, v):
        return _validate_path_field(v)


@app.post("/api/videolab/cover/generate")
def generate_cover_endpoint(req: CoverGenerateReq) -> dict[str, Any]:
    """One-click viral AI cover PNG generator (9:16 Douyin / 3:4 Xiaohongshu / 16:9 Bilibili)."""
    from .director_pro import generate_viral_cover_png

    try:
        safe_portrait = _guard_local_path(req.portrait_media) if req.portrait_media else ""
        cfg = load_settings(VIDEOLAB_ROOT)
        run_id = uuid.uuid4().hex[:8]
        out_png = VIDEOLAB_ROOT / "covers" / f"cover_{req.aspect.replace(':', 'x')}_{run_id}.png"
        res = generate_viral_cover_png(
            req.title,
            req.subtitle,
            out_png=out_png,
            aspect=req.aspect,
            portrait_media=safe_portrait or None,
            badge_text=req.badge_text,
            style_preset=req.style_preset,
            author_tag=req.author_tag or cfg.brand_author_tag,
            mode=req.mode,
            ai_prompt=req.ai_prompt,
            workspace_dir=VIDEOLAB_ROOT,
        )
        rel = out_png.relative_to(VIDEOLAB_ROOT).as_posix()
        res["download_url"] = _files_url(rel)
        res["preview_url"] = _files_url(rel)
        return res
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/api/videolab/planning/render-dual-async")
def render_dual_aspect_async(req: PlanningRenderReq) -> dict[str, Any]:
    """One-click Dual-Aspect commercial export: renders BOTH 9:16 Portrait (Douyin/XHS) and 16:9 Landscape (Bilibili/YouTube)."""
    from .commercial_ops import run_background_job

    try:
        speaker_src, sticker_src, audio_src, bgm_path, bgm_volume, sfx_volume = _resolve_render_media(req)
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc))

    eff_alpha = bool(req.speaker_has_alpha or req.table.speaker_has_alpha)

    def _adapt_table(src_tbl: VisualPlanningTable, w: int, h: int) -> VisualPlanningTable:
        t_copy = src_tbl.model_copy(deep=True)
        t_copy.width = w
        t_copy.height = h
        if eff_alpha:
            t_copy.speaker_has_alpha = True
        if speaker_src and not t_copy.speaker_src:
            t_copy.speaker_src = speaker_src
        is_p = h > w
        for r in t_copy.rows:
            if r.speaker_layout not in ("fullscreen", "hidden"):
                r.speaker_layout = "pip_bottom_left"
                if not is_p and r.speaker_x > 40.0:
                    r.speaker_x = 18.0
                    r.speaker_y = min(64.0, r.speaker_y)
        return t_copy

    def _task(on_prog: Any) -> dict[str, Any]:
        run_id = uuid.uuid4().hex[:8]
        base_dir = VIDEOLAB_ROOT / "renders" / f"dual_{run_id}"
        outputs: dict[str, Any] = {}

        # 1. Portrait 9:16 (0% -> 50%)
        on_prog(4, "一鱼两吃 [1/2]：正在编译 9:16 竖屏抖音/小红书版...")
        tbl_p = _adapt_table(req.table, 1080, 1920)
        preflight_planning_table(tbl_p, auto_fix=True)
        sb_p = planning_table_to_storyboard(
            tbl_p,
            segments=req.segments or None,
            speaker_src=speaker_src,
            speaker_has_alpha=eff_alpha,
            sticker_src=sticker_src,
            audio_src=audio_src,
            workspace_dir=VIDEOLAB_ROOT,
        )
        out_p = base_dir / "portrait_9x16.mp4"
        res_p = render_videolab_storyboard(
            sb_p,
            out_mp4=out_p,
            work_dir=base_dir / "work_9x16",
            bgm_path=bgm_path,
            bgm_volume=bgm_volume,
            sfx_volume=sfx_volume,
            auto_enhance_voice=req.auto_enhance_voice,
            quality_preset=req.quality_preset,
            run_visual_qa=req.run_visual_qa,
            on_progress=lambda pct, msg: on_prog(min(49, int(pct * 0.48)), f"[9:16 竖屏] {msg}"),
        )
        res_p["download_url"] = _files_url(out_p.relative_to(VIDEOLAB_ROOT).as_posix())
        outputs["portrait"] = res_p

        # 2. Landscape 16:9 (50% -> 100%)
        on_prog(52, "一鱼两吃 [2/2]：正在编译 16:9 横屏 B站/YouTube 版...")
        tbl_l = _adapt_table(req.table, 1920, 1080)
        preflight_planning_table(tbl_l, auto_fix=True)
        sb_l = planning_table_to_storyboard(
            tbl_l,
            segments=req.segments or None,
            speaker_src=speaker_src,
            speaker_has_alpha=eff_alpha,
            sticker_src=sticker_src,
            audio_src=audio_src,
            workspace_dir=VIDEOLAB_ROOT,
        )
        out_l = base_dir / "landscape_16x9.mp4"
        res_l = render_videolab_storyboard(
            sb_l,
            out_mp4=out_l,
            work_dir=base_dir / "work_16x9",
            bgm_path=bgm_path,
            bgm_volume=bgm_volume,
            sfx_volume=sfx_volume,
            auto_enhance_voice=req.auto_enhance_voice,
            quality_preset=req.quality_preset,
            run_visual_qa=req.run_visual_qa,
            on_progress=lambda pct, msg: on_prog(min(99, 50 + int(pct * 0.49)), f"[16:9 横屏] {msg}"),
        )
        res_l["download_url"] = _files_url(out_l.relative_to(VIDEOLAB_ROOT).as_posix())
        outputs["landscape"] = res_l

        on_prog(100, "9:16 竖屏 + 16:9 横屏双版商业成片均已渲染完成！")
        return {
            "out_mp4": res_p["out_mp4"],
            "download_url": res_p["download_url"],
            "portrait": res_p,
            "landscape": res_l,
            "visual_qa": res_p.get("visual_qa"),
        }

    return run_background_job(
        "remotion_dual_render",
        _task,
        target_id=f"{req.table.title or 'storyboard'} (9:16+16:9)",
        initial_step="一鱼两吃双比例渲染任务已入队...",
        workspace_dir=VIDEOLAB_ROOT,
    )


@app.get("/api/videolab/bgm/list")
def list_bgm_library() -> dict[str, Any]:
    """List uploaded real commercial BGM audio tracks alongside procedural moods."""
    from .audio_fx import BGM_CATALOG

    bgm_dir = VIDEOLAB_ROOT / "bgm_library"
    bgm_dir.mkdir(parents=True, exist_ok=True)
    custom_tracks: list[dict[str, Any]] = []
    for p in sorted(bgm_dir.iterdir(), key=lambda x: x.stat().st_mtime, reverse=True):
        if not p.is_file() or p.suffix.lower() not in (".mp3", ".wav", ".m4a", ".ogg", ".flac", ".aac"):
            continue
        rel = p.relative_to(VIDEOLAB_ROOT).as_posix()
        custom_tracks.append(
            {
                "id": p.stem,
                "name": p.name,
                "path": str(p),
                "url": _files_url(rel),
                "size_kb": round(p.stat().st_size / 1024.0, 1),
                "source": "custom",
            }
        )
    return {"custom_bgm": custom_tracks, "procedural_bgm": BGM_CATALOG}


@app.post("/api/videolab/bgm/upload")
async def upload_bgm_track(file: UploadFile = File(...)) -> dict[str, Any]:
    """Upload a real licensed MP3/WAV/M4A BGM track to replace procedural synth BGM."""
    ext = Path(file.filename or "track.mp3").suffix.lower()
    if ext not in (".mp3", ".wav", ".m4a", ".ogg", ".flac", ".aac"):
        raise HTTPException(status_code=400, detail="仅支持上传 MP3 / WAV / M4A / OGG / FLAC / AAC 音频文件")
    bgm_dir = VIDEOLAB_ROOT / "bgm_library"
    bgm_dir.mkdir(parents=True, exist_ok=True)
    safe_stem = re.sub(r"[^\w\u4e00-\u9fff\-]+", "_", Path(file.filename or "bgm").stem).strip("_")[:40] or "bgm"
    out_file = bgm_dir / f"{safe_stem}_{uuid.uuid4().hex[:6]}{ext}"
    size_bytes = await _save_upload_chunked(file, out_file, 200 * 1024 * 1024)
    if size_bytes < 64:
        out_file.unlink(missing_ok=True)
        raise HTTPException(status_code=400, detail="上传的音频文件内容为空")
    dur = 0.0
    try:
        dur = round(probe_media_real_duration(out_file).duration, 2)
    except Exception:
        dur = 0.0
    rel = out_file.relative_to(VIDEOLAB_ROOT).as_posix()
    return {
        "id": out_file.stem,
        "name": out_file.name,
        "path": str(out_file),
        "url": _files_url(rel),
        "duration_sec": dur,
        "size_kb": round(size_bytes / 1024.0, 1),
        "source": "custom",
    }


@app.delete("/api/videolab/bgm/{bgm_id}")
def delete_bgm_track(bgm_id: str) -> dict[str, Any]:
    """Remove a single user-uploaded BGM track from the persistent library (explicit user action only)."""
    _valid_id(bgm_id, "bgm_id")
    if not bgm_id or "/" in bgm_id or "\\" in bgm_id or ".." in bgm_id:
        raise HTTPException(status_code=400, detail="非法的 BGM 标识")
    bgm_dir = (VIDEOLAB_ROOT / "bgm_library").resolve()
    for p in bgm_dir.glob("*") if bgm_dir.exists() else []:
        if p.is_file() and p.stem == bgm_id and p.resolve().parent == bgm_dir:
            p.unlink()
            return {"deleted": True, "id": bgm_id, "name": p.name}
    raise HTTPException(status_code=404, detail="未找到该 BGM 曲目")


@app.post("/api/videolab/matting/portrait-async")
def matte_portrait_async(req: PortraitMattingReq) -> dict[str, Any]:
    """Run cloud/local portrait matting asynchronously so reverse proxies never 504 timeout."""
    from .commercial_ops import run_background_job
    from .matting import matte_portrait_video

    try:
        safe_vpath = _guard_local_path(req.video_path)
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc))

    def _task(on_prog: Any) -> dict[str, Any]:
        run_id = uuid.uuid4().hex[:8]
        out_webm = VIDEOLAB_ROOT / "matting" / f"portrait_{run_id}.webm"
        on_prog(10, f"正在启动人像透明抠像 ({req.provider})...")
        res = matte_portrait_video(
            safe_vpath,
            out_webm,
            quality="high" if req.quality == "high" else "fast",
            engine=req.engine,  # type: ignore[arg-type]
            provider=req.provider,  # type: ignore[arg-type]
            start_sec=req.start_sec,
            end_sec=req.end_sec,
            workspace_dir=VIDEOLAB_ROOT,
            bg_color_hex=req.bg_color_hex,
            max_duration_sec=req.max_duration_sec,
            on_progress=on_prog,
        )
        from .matting import _probe_has_alpha

        rel = out_webm.relative_to(VIDEOLAB_ROOT).as_posix()
        res["download_url"] = _files_url(rel)
        res["has_real_alpha"] = bool(out_webm.exists() and _probe_has_alpha(out_webm))
        res["start_sec"] = float(req.start_sec or 0.0)
        res["end_sec"] = float(req.end_sec or 0.0)
        res["is_partial_segment"] = bool((req.end_sec or 0.0) > (req.start_sec or 0.0) + 0.05)
        preview_png = VIDEOLAB_ROOT / "matting" / f"portrait_{run_id}_preview.png"
        try:
            subprocess.run(
                [
                    "ffmpeg", "-y", "-v", "error",
                    "-c:v", "libvpx-vp9", "-i", str(out_webm),
                    "-frames:v", "1", "-vf", "scale=360:-2",
                    str(preview_png),
                ],
                check=False,
                creationflags=(getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0),
            )
            if preview_png.exists() and preview_png.stat().st_size > 200:
                res["preview_url"] = _files_url(preview_png.relative_to(VIDEOLAB_ROOT).as_posix())
        except Exception:
            pass
        on_prog(100, "人像透明抠像完成")
        return res

    return run_background_job(
        "portrait_matting",
        _task,
        target_id=Path(safe_vpath).name,
        initial_step="人像抠像任务已入队...",
        workspace_dir=VIDEOLAB_ROOT,
    )


@app.post("/api/videolab/projects/{project_id}/export-async")
def export_multitrack_async(project_id: str) -> dict[str, Any]:
    """Run multi-track FFmpeg WYSIWYG export asynchronously with progress tracking."""
    _valid_id(project_id, "project_id")
    from .commercial_ops import run_background_job

    def _task(on_prog: Any) -> dict[str, Any]:
        on_prog(12, "正在加载多轨工程并执行避坑体检...")
        proj = engine.load_project(project_id)
        preflight_project(proj, auto_fix=True)
        out_mp4 = Path(proj.workspace_dir) / "multitrack_export.mp4"
        on_prog(35, "正在通过 FFmpeg 合成多轨画面 + ASS 字幕/贴纸 + 48kHz 混音...")
        render_multitrack_ffmpeg(proj, out_mp4)
        rel = out_mp4.relative_to(VIDEOLAB_ROOT).as_posix()
        on_prog(100, "多轨成片导出完成")
        return {"out_mp4": str(out_mp4), "download_url": _files_url(rel)}

    return run_background_job(
        "multitrack_export",
        _task,
        target_id=project_id,
        initial_step="多轨导出任务已入队...",
        workspace_dir=VIDEOLAB_ROOT,
    )


@app.get("/api/videolab/jobs")
def list_background_jobs(limit: int = 25) -> dict[str, Any]:
    from .commercial_ops import list_jobs

    return {"jobs": list_jobs(limit=limit, workspace_dir=VIDEOLAB_ROOT)}


@app.get("/api/videolab/jobs/{job_id}")
def get_background_job(job_id: str) -> dict[str, Any]:
    _valid_id(job_id, "job_id")
    from .commercial_ops import get_job

    job = get_job(job_id, workspace_dir=VIDEOLAB_ROOT)
    if not job:
        raise HTTPException(status_code=404, detail=f"未找到后台任务: {job_id}")
    return job


@app.post("/api/videolab/jobs/{job_id}/cancel")
def cancel_background_job(job_id: str) -> dict[str, Any]:
    _valid_id(job_id, "job_id")
    from .commercial_ops import request_cancel_job

    job = request_cancel_job(job_id, workspace_dir=VIDEOLAB_ROOT)
    if not job:
        raise HTTPException(status_code=404, detail=f"未找到后台任务: {job_id}")
    return job


@app.get("/api/videolab/ops/ledger")
def get_ops_cost_ledger(limit: int = 25) -> dict[str, Any]:
    from .commercial_ops import get_cost_ledger_summary

    s = load_settings(VIDEOLAB_ROOT)
    return get_cost_ledger_summary(
        daily_budget_usd=s.daily_budget_usd,
        max_single_job_usd=s.max_single_job_usd,
        limit=limit,
        workspace_dir=VIDEOLAB_ROOT,
    )


@app.get("/api/videolab/ops/storage")
def get_ops_storage() -> dict[str, Any]:
    from .commercial_ops import inspect_workspace_storage

    return inspect_workspace_storage(VIDEOLAB_ROOT)


class CleanupReq(BaseModel):
    max_age_hours: float = 168.0
    include_uploads: bool = False


@app.post("/api/videolab/ops/cleanup")
def run_ops_cleanup(req: CleanupReq) -> dict[str, Any]:
    from .commercial_ops import cleanup_workspace_storage

    return cleanup_workspace_storage(
        VIDEOLAB_ROOT,
        max_age_hours=req.max_age_hours,
        include_uploads=req.include_uploads,
    )


@app.post("/api/videolab/ops/recover")
def run_ops_recover() -> dict[str, Any]:
    from .commercial_ops import recover_stale_jobs

    return recover_stale_jobs(VIDEOLAB_ROOT)


@app.get("/api/videolab/codex/status")
def get_videolab_codex_status() -> dict[str, Any]:
    from autocut.codex_oauth import get_codex_status

    return get_codex_status()


@app.post("/api/videolab/codex/login/start")
def start_videolab_codex_login() -> dict[str, Any]:
    from autocut.codex_oauth import start_codex_browser_login

    try:
        res = start_codex_browser_login(open_browser=True)
        return {"ok": True, **res}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"启动 ChatGPT Plus OAuth 登录失败：{exc}") from exc


@app.post("/api/videolab/codex/import-cli")
def import_videolab_codex_cli() -> dict[str, Any]:
    from autocut.codex_oauth import import_local_codex_cli

    try:
        st = import_local_codex_cli()
        return {"ok": True, **st}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/videolab/codex/logout")
def logout_videolab_codex() -> dict[str, Any]:
    from autocut.codex_oauth import get_codex_status, logout_codex

    logout_codex()
    return {"ok": True, **get_codex_status()}


def serve_videolab(host: str = "127.0.0.1", port: int = 7861) -> None:
    from .commercial_ops import recover_stale_jobs

    recover_stale_jobs(VIDEOLAB_ROOT)
    uvicorn.run(app, host=host, port=port, log_level="info")

