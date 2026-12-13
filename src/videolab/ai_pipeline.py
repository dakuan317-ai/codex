"""5-Stage Toggleable LLM & Multimodal Vision Director Pipeline for VideoLab Pro.

Stages (every stage falls back cleanly to deterministic local rules when disabled or offline):
1. Semantic Rough Cut (去 NG 重录、口癖废词、挑出最强前 3 秒钩子)
2. AI Director Planning + B-roll English Query & Pexels/Pixabay Auto-Fetch
3. Multimodal Reference Video Style Breakdown (6-frame contact sheet -> Vision LLM rules)
4. Multimodal Visual QA Review (keyframe PNG screenshots -> Vision LLM layout/occlusion check)
5. Subtitle Proper-Noun Polish + Viral Cover Titles & Social Copy Packaging
"""

from __future__ import annotations

import base64
import json
import os
import re
import subprocess
import tempfile
from pathlib import Path
from typing import Any

import httpx
from PIL import Image

from .assets_lib import search_broll_hub
from .schema import StyleRulePack, VisualPlanningTable, VisualQAReport
from .settings import VideoLabSettings, load_settings


# ---------------- Unified Text & Vision LLM Callers ----------------



def _sanitize_sfx(value: Any, default: str = "none") -> str:
    """Whitelist LLM-provided sfx against schema.SfxKind; invalid -> default."""
    from typing import get_args

    from .schema import SfxKind

    v = str(value or "").strip().lower()
    return v if v in get_args(SfxKind) else default


def _extract_json(text: str) -> dict[str, Any]:
    raw = re.sub(r"<think>.*?</think>", "", str(text or ""), flags=re.S | re.I).strip()
    if raw.startswith("```"):
        raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw, flags=re.S).strip()
    decoder = json.JSONDecoder()
    # Try decoding the first valid JSON dict object via balanced brace scanning
    for idx, ch in enumerate(raw):
        if ch != "{":
            continue
        try:
            obj, _ = decoder.raw_decode(raw, idx)
            if isinstance(obj, dict):
                return obj
        except json.JSONDecodeError:
            continue
    raise ValueError("模型未返回有效 JSON 对象")


def call_text_llm_json(
    stage: str,
    prompt: str,
    settings: VideoLabSettings | None = None,
) -> tuple[dict[str, Any] | None, dict[str, Any]]:
    """Invoke text LLM via configured provider (OpenAI-compatible API / Antigravity CLI / ChatGPT OAuth)."""
    cfg = settings or load_settings()
    if cfg.llm_provider == "rules_only":
        return None, {"stage": stage, "provider": "rules_only", "status": "skipped_by_setting"}

    # 1. Explicit OpenAI-compatible API (or auto when OPENAI_API_KEY is configured and agy not forced)
    if cfg.llm_provider == "openai_api" and cfg.openai_api_key.strip():
        return _call_openai_compat(stage, prompt, cfg, images=None)

    # 2. Try unified autocut brain (Antigravity CLI -> ChatGPT OAuth -> OpenAI API)
    if cfg.llm_provider in ("auto", "antigravity_cli"):
        try:
            from autocut.config import load_config
            from autocut.llm_brain import call_json_brain

            ac_cfg = load_config()
            if cfg.llm_provider == "antigravity_cli":
                ac_cfg = {**ac_cfg, "llm": {**ac_cfg.get("llm", {}), "provider": "antigravity_cli", "model": cfg.agy_model}}
            parsed, trace = call_json_brain(stage=stage, prompt=prompt, cfg=ac_cfg)
            if parsed:
                return parsed, trace.model_dump()
        except Exception:
            pass

    # 3. Direct OpenAI-compatible API fallback when key is present
    if cfg.openai_api_key.strip():
        return _call_openai_compat(stage, prompt, cfg, images=None)

    return None, {"stage": stage, "provider": "rules_fallback", "status": "fallback", "note": "未配置大模型 Key/CLI，已自动回退本地规则引擎"}


def call_vision_llm_json(
    stage: str,
    prompt: str,
    image_paths: list[str | Path],
    settings: VideoLabSettings | None = None,
) -> tuple[dict[str, Any] | None, dict[str, Any]]:
    """Invoke multimodal vision LLM with base64-encoded PNG/JPEG images (OpenAI-compatible vision API)."""
    cfg = settings or load_settings()
    if cfg.llm_provider == "rules_only":
        return None, {"stage": stage, "provider": "rules_only", "status": "skipped_by_setting"}
    valid_imgs = [Path(p) for p in image_paths if p and Path(p).exists()]
    if not valid_imgs:
        return None, {"stage": stage, "provider": "rules_fallback", "status": "no_images"}
    if not cfg.openai_api_key.strip():
        return None, {"stage": stage, "provider": "rules_fallback", "status": "fallback", "note": "未配置 OpenAI 兼容 API Key（请点右上角「Key/模型」填写 API Key 和视觉模型名）"}
    parsed, trace = _call_openai_compat(stage, prompt, cfg, images=valid_imgs[:4])
    if parsed is None:
        # If configured vision_model failed (e.g. default gemini-2.5-flash not on user's proxy) and llm_model differs, retry once with llm_model
        v_mod = (cfg.vision_model or "").strip()
        t_mod = (cfg.llm_model or "").strip()
        if t_mod and t_mod != v_mod:
            alt_cfg = cfg.model_copy(update={"vision_model": t_mod})
            parsed2, trace2 = _call_openai_compat(stage, prompt, alt_cfg, images=valid_imgs[:4])
            if parsed2 is not None:
                trace2["fallback_from_vision_model"] = v_mod
                return parsed2, trace2
    return parsed, trace


def _call_openai_compat(
    stage: str,
    prompt: str,
    cfg: VideoLabSettings,
    images: list[Path] | None,
) -> tuple[dict[str, Any] | None, dict[str, Any]]:
    base = (cfg.openai_base_url.strip() or "https://api.openai.com/v1").rstrip("/")
    if base.endswith("/chat/completions"):
        base = base[: -len("/chat/completions")].rstrip("/")
    model = (cfg.vision_model if images else cfg.llm_model) or "gpt-4o-mini"
    content: Any
    if images:
        parts: list[dict[str, Any]] = [{"type": "text", "text": prompt}]
        for img_p in images:
            b64 = base64.b64encode(img_p.read_bytes()).decode("ascii")
            mime = "image/jpeg" if img_p.suffix.lower() in (".jpg", ".jpeg") else "image/png"
            parts.append({"type": "image_url", "image_url": {"url": f"data:{mime};base64,{b64}"}})
        content = parts
    else:
        content = prompt

    try:
        resp = httpx.post(
            f"{base}/chat/completions",
            headers={"Authorization": f"Bearer {cfg.openai_api_key.strip()}", "Content-Type": "application/json"},
            json={
                "model": model,
                "messages": [
                    {"role": "system", "content": "你是专业短视频剪辑导演，请严格返回合法 JSON，不要附带多余解释。"},
                    {"role": "user", "content": content},
                ],
                "temperature": 0.3,
            },
            timeout=45,
        )
        resp.raise_for_status()
        body = resp.json()
        txt = body["choices"][0]["message"]["content"]
        parsed = _extract_json(txt)
        return parsed, {"stage": stage, "provider": "openai_compat", "model": model, "status": "ok"}
    except Exception as exc:
        return None, {"stage": stage, "provider": "openai_compat", "model": model, "status": "fallback", "error": str(exc)}


# ---------------- Stage 1: Semantic Rough Cut (去 NG / 废词 / 钩子) ----------------

_FILLER_RE = re.compile(r"^(?:(?:呃+|嗯+|啊+|那个+|就是说?|然后呢?|我重说一遍|重来|卡一下|等一下)[，。、,\.\s]*)+$")


def semantic_rough_cut_segments(
    segments: list[dict[str, Any]],
    settings: VideoLabSettings | None = None,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Stage 1: Remove NG retakes & filler-only segments, identify strongest hook segment."""
    cfg = settings or load_settings()
    if not cfg.enable_semantic_rough_cut or len(segments) <= 1:
        return segments, {"stage": "Stage 1 语义去NG粗剪", "removed_count": 0, "hook_segment_id": segments[0].get("id", 0) if segments else 0, "provider": "disabled_or_short"}

    # Try LLM first
    listing = "\n".join(
        f"[{i}] ({float(s.get('out_start', 0)):.2f}s-{float(s.get('out_end', 0)):.2f}s) {s.get('text', '')}"
        for i, s in enumerate(segments)
    )
    prompt = (
        "你是口播粗剪导演。请分析以下口播分段，找出应该删掉的废段（如说错重录的前一遍 NG、纯语气词「呃/那个」、无效重复），"
        "并推荐 1 条最适合做前 3 秒黄金钩子的索引。\n"
        '严格返回 JSON：{"drop_indices": [0], "hook_index": 1, "reasons": {"0": "重录NG"}}\n\n'
        + listing
    )
    parsed, trace = call_text_llm_json("Stage 1 语义去NG粗剪", prompt, cfg)
    drop_set: set[int] = set()
    hook_idx = 0
    reasons: dict[str, str] = {}

    if parsed and isinstance(parsed.get("drop_indices"), list):
        for idx in parsed["drop_indices"]:
            if isinstance(idx, int) and 0 <= idx < len(segments):
                drop_set.add(idx)
        if isinstance(parsed.get("hook_index"), int) and 0 <= parsed["hook_index"] < len(segments):
            hook_idx = parsed["hook_index"]
        raw_reasons = parsed.get("reasons")
        if isinstance(raw_reasons, dict):
            reasons = {str(k): str(v) for k, v in raw_reasons.items()}
    else:
        # Deterministic local NG/filler heuristic fallback
        for i, seg in enumerate(segments):
            txt = str(seg.get("text", "")).strip()
            if _FILLER_RE.match(txt) or "重说一遍" in txt or "重来" in txt:
                drop_set.add(i)
                reasons[str(i)] = "本地规则检测为口癖/重录 NG"
            elif i + 1 < len(segments):
                nxt = str(segments[i + 1].get("text", "")).strip()
                if len(txt) >= 6 and nxt.startswith(txt[:6]) and len(nxt) >= len(txt):
                    drop_set.add(i)
                    reasons[str(i)] = "与下一句高度重复，保留更顺畅的后一遍"

    # Never drop everything
    if len(drop_set) >= len(segments):
        drop_set.clear()

    kept: list[dict[str, Any]] = []
    remapped_hook = 0
    for orig_i, seg in enumerate(segments):
        if orig_i in drop_set:
            continue
        if orig_i == hook_idx:
            remapped_hook = len(kept)
        kept.append(seg)
    return kept, {
        **trace,
        "removed_count": len(drop_set),
        "dropped_indices": sorted(drop_set),
        "hook_index": remapped_hook,
        "reasons": reasons,
    }


# ---------------- Stage 2: AI Director + Auto Pexels/Pixabay B-roll ----------------

_CN_TO_EN_BROLL = [
    (("手剪", "剪辑", "时间轴", "视频"), "video editing studio timeline"),
    (("代码", "终端", "命令行", "程序", "AI", "模型"), "coding laptop neon workspace"),
    (("数据", "增长", "翻倍", "曲线", "效率", "赚钱"), "analytics growth chart business"),
    (("吐槽", "痛点", "踩坑", "割韭菜", "避坑"), "stressed office worker laptop"),
    (("发布会", "产品", "科技", "3D", "动效"), "minimalist futuristic tech studio"),
    (("手机", "竖屏", "抖音", "小红书", "评论"), "smartphone social media creator"),
]


def _infer_broll_query(text: str) -> str:
    for kws, en_q in _CN_TO_EN_BROLL:
        if any(k in text for k in kws):
            return en_q
    return "modern creative workspace desk"


def download_broll_candidate(
    candidate: dict[str, Any],
    cache_dir: str | Path,
) -> Path | None:
    """Download/resolve a real Pexels/Pixabay/local B-roll candidate into local cache for Remotion rendering."""
    import hashlib

    local_p = str(candidate.get("local_path") or "").strip()
    if local_p and Path(local_p).exists():
        return Path(local_p).resolve()

    dl_url = str(candidate.get("download_url") or "").strip()
    if not dl_url or not dl_url.startswith(("http://", "https://")):
        return None

    cdir = Path(cache_dir).resolve()
    cdir.mkdir(parents=True, exist_ok=True)
    ext = ".jpg" if candidate.get("media_type") == "image" else ".mp4"
    url_hash = hashlib.sha1(dl_url.encode("utf-8")).hexdigest()[:12]
    out_file = cdir / f"broll_{candidate.get('source', 'stock')}_{url_hash}{ext}"
    if out_file.exists() and out_file.stat().st_size > 1024:
        return out_file

    try:
        with httpx.stream("GET", dl_url, timeout=45.0, follow_redirects=True) as resp:
            resp.raise_for_status()
            with out_file.open("wb") as fh:
                for chunk in resp.iter_bytes():
                    fh.write(chunk)
        if out_file.exists() and out_file.stat().st_size > 1024:
            return out_file
    except Exception:
        out_file.unlink(missing_ok=True)
    return None


_SPEAKER_CAM_PRESETS: dict[str, dict[str, Any]] = {
    "full_center": {
        "speaker_layout": "fullscreen",
        "speaker_shape": "full",
        "speaker_x": 50.0,
        "speaker_y": 50.0,
        "speaker_scale": 1.02,
        "speaker_outline": False,
        "punch_in": False,
    },
    "closeup_punch": {
        "speaker_layout": "fullscreen",
        "speaker_shape": "full",
        "speaker_x": 50.0,
        "speaker_y": 48.0,
        "speaker_scale": 1.12,
        "speaker_outline": False,
        "punch_in": True,
    },
    "cutout_hero": {
        "speaker_layout": "fullscreen",
        "speaker_shape": "cutout",
        "speaker_x": 50.0,
        "speaker_y": 58.0,
        "speaker_scale": 1.0,
        "speaker_outline": True,
        "punch_in": False,
    },
    "cutout_corner": {
        "speaker_layout": "pip_bottom_left",
        "speaker_shape": "cutout",
        "speaker_x": 70.0,
        "speaker_y": 66.0,
        "speaker_scale": 0.64,
        "speaker_outline": True,
        "punch_in": False,
    },
    "circle_br": {
        "speaker_layout": "pip_bottom_left",
        "speaker_shape": "circle",
        "speaker_x": 76.0,
        "speaker_y": 64.0,
        "speaker_scale": 0.34,
        "speaker_outline": True,
        "punch_in": False,
    },
    "circle_center": {
        "speaker_layout": "pip_bottom_left",
        "speaker_shape": "circle",
        "speaker_x": 50.0,
        "speaker_y": 64.0,
        "speaker_scale": 0.38,
        "speaker_outline": True,
        "punch_in": False,
    },
    "hidden": {
        "speaker_layout": "hidden",
        "speaker_shape": "full",
        "speaker_x": 50.0,
        "speaker_y": 50.0,
        "speaker_scale": 1.0,
        "speaker_outline": False,
        "punch_in": False,
    },
}

_VALID_AI_COMPONENTS = {
    "clean_talk",
    "typewriter_board",
    "behind_head",
    "broll_stage",
    "vs_split",
    "chart_reveal",
    "stat_counter",
    "diagram_flow",
    "torn_paper_gallery",
    "chat_bubble_flow",
    "code_diff_terminal",
    "chapter_impact",
    "checklist",
    "spotlight_focus",
    "magazine_collage",
    "halftone_sticker",
    "kinetic_wall",
    "opener_wall",
    "timeline",
    "prompt_box",
    "notify_stack",
    "outro_cta",
}

_VALID_DISPLAY_STYLES = {"fullscreen", "tech_window", "tilt_3d", "spotlight_zoom", "gallery_cards"}
# Match genuine quantitative metrics (e.g. 90%, 10倍, 3小时, 19秒), NOT model/resolution tokens like GPT-4o, 1080p, v1.3!
_HAS_REAL_NUMBER_RE = re.compile(
    r"(?<![A-Za-z0-9._-])\d+(?:\.\d+)?\s*(?:%|％|倍|万|亿|千|元|块|美元|小时|分钟|秒|天|周|个月|年|套|种|条|步|帧|次|名|人|fps|LUFS|x|X)(?![A-Za-z0-9])"
)


def _apply_cam_preset(row: Any, preset_key: str, *, has_alpha: bool, is_portrait: bool) -> None:
    """Apply a named cinematography camera preset to a PlanningRow, respecting alpha availability and aspect safe zones."""
    key = preset_key if preset_key in _SPEAKER_CAM_PRESETS else "full_center"
    if key == "cutout_corner" and not has_alpha:
        key = "circle_br"
    elif key == "cutout_hero" and not has_alpha:
        # Never keep speaker_shape='cutout' when opaque video has no alpha channel (even for behind_head!)
        key = "full_center"
    spec = _SPEAKER_CAM_PRESETS[key]
    row.speaker_layout = spec["speaker_layout"]
    row.speaker_shape = spec["speaker_shape"]
    if is_portrait:
        row.speaker_x = spec["speaker_x"]
        row.speaker_y = spec["speaker_y"]
    else:
        # On 16:9 widescreen, keep PiP on left (x=18) so cards sit cleanly on right without collision or right-edge clip
        if key in ("cutout_corner", "circle_br"):
            row.speaker_x = 18.0
        else:
            row.speaker_x = spec["speaker_x"]
        row.speaker_y = min(64.0, spec["speaker_y"])
    row.speaker_scale = spec["speaker_scale"]
    row.speaker_outline = spec["speaker_outline"]
    row.data["punch_in"] = bool(spec["punch_in"])
    row.roll_type = "A-roll" if row.component_type in ("clean_talk", "behind_head") else "B-roll"


def _apply_viral_cinematography_pass(
    table: VisualPlanningTable,
    *,
    llm_presets: dict[int, str] | None = None,
    llm_sfx: dict[int, str] | None = None,
    respect_explicit_layout: bool = False,
) -> dict[str, int]:
    """Enforce commercial talking-head rhythm, frameless alpha cutout, zero hallucinated charts, and restrained SFX."""
    rows = table.rows
    if not rows:
        return {"clean_talk_count": 0, "camera_directed_rows": 0}

    is_portrait = table.height > table.width
    has_alpha = bool(table.speaker_has_alpha)
    llm_presets = llm_presets or {}
    llm_sfx = llm_sfx or {}
    total = len(rows)
    mag_count = 0
    clean_count = 0
    prev_comp = ""
    clean_alt = 0

    for idx, r in enumerate(rows):
        comp = str(r.component_type or "clean_talk")
        spoken = f"{r.title} {r.subtitle}"

        # Never hallucinate fake chart bars / stat numbers when spoken text contains no real digits!
        if comp in ("chart_reveal", "stat_counter") and not _HAS_REAL_NUMBER_RE.search(spoken):
            comp = "typewriter_board" if idx % 2 == 0 else "spotlight_focus"

        # Enforce hook / breathing / outro structure on fresh full-table plans
        if total >= 4 and not respect_explicit_layout:
            if idx == 0 and comp in ("magazine_collage", "clean_talk", "opener_wall"):
                comp = "behind_head"
            elif idx == 1 and comp not in ("clean_talk", "broll_stage"):
                comp = "clean_talk"
            elif idx == total - 1 and total >= 5 and comp not in ("outro_cta", "broll_stage"):
                comp = "outro_cta"

        # Strict anti-spam cap: max 2 magazine_collage stamps per video
        if comp == "magazine_collage":
            mag_count += 1
            if mag_count > 2:
                comp = "typewriter_board" if idx % 2 == 0 else "clean_talk"

        # Prevent back-to-back identical heavy cards
        if idx >= 2 and comp == prev_comp and comp not in ("clean_talk", "broll_stage"):
            comp = "clean_talk"

        # Guarantee ~33%+ clean_talk breathing shots on longer videos (>= 6 shots) unless user asset is placed here
        if (
            total >= 6
            and not respect_explicit_layout
            and 2 <= idx < total - 1
            and not r.data.get("user_asset_id")
            and comp not in ("vs_split", "chart_reveal", "broll_stage", "behind_head", "outro_cta")
        ):
            if clean_count < max(2, int(round((idx + 1) * 0.34))):
                comp = "clean_talk"

        r.component_type = comp  # type: ignore[assignment]
        prev_comp = comp

        chosen_cam = llm_presets.get(r.row_id, "")
        if comp == "clean_talk":
            clean_count += 1
            if chosen_cam not in ("full_center", "closeup_punch"):
                chosen_cam = "closeup_punch" if (idx == 1 or clean_alt % 2 == 1) else "full_center"
            clean_alt += 1
            r.sfx = "none"
            r.transition_in = "cut"  # type: ignore[assignment]
        elif comp == "behind_head":
            chosen_cam = "cutout_hero"
            if not r.data.get("backdrop_word") and not r.data.get("big_text"):
                bw = (r.trigger_word or r.title or "AI全自动")[:6]
                r.data["backdrop_word"] = bw
                r.data["big_text"] = bw
            if r.row_id not in llm_sfx:
                r.sfx = "whoosh"
        elif comp == "typewriter_board":
            if chosen_cam not in ("circle_br", "cutout_corner", "hidden"):
                chosen_cam = "cutout_corner" if has_alpha else "circle_br"
            if r.row_id not in llm_sfx:
                r.sfx = "keyboard"
        elif comp == "broll_stage":
            if chosen_cam not in ("circle_br", "cutout_corner", "hidden"):
                # Keep the speaker on screen (lip-sync + no dead empty half) unless the AI explicitly chose hidden
                chosen_cam = "cutout_corner" if has_alpha else "circle_br"
            if r.row_id not in llm_sfx:
                r.sfx = "whoosh"
        elif comp in ("vs_split", "chart_reveal", "stat_counter", "diagram_flow", "checklist", "code_diff_terminal"):
            if chosen_cam not in ("cutout_corner", "circle_br", "hidden"):
                chosen_cam = "cutout_corner" if has_alpha else "circle_br"
            if r.row_id not in llm_sfx:
                r.sfx = "slam" if comp == "vs_split" else "tick"
        elif comp in ("magazine_collage", "chapter_impact"):
            if chosen_cam not in ("cutout_hero", "cutout_corner", "hidden"):
                chosen_cam = "cutout_hero" if has_alpha else "hidden"
            if r.row_id not in llm_sfx:
                r.sfx = "stamp_thud"
        elif comp == "outro_cta":
            chosen_cam = "cutout_hero" if has_alpha else "circle_center"
            if r.row_id not in llm_sfx:
                r.sfx = "chime"
        else:
            if not chosen_cam:
                chosen_cam = "cutout_corner" if has_alpha else "circle_br"

        _apply_cam_preset(r, chosen_cam, has_alpha=has_alpha, is_portrait=is_portrait)

        if is_portrait and r.speaker_layout == "split":
            _apply_cam_preset(r, "cutout_corner" if has_alpha else "circle_br", has_alpha=has_alpha, is_portrait=True)

        if comp != "clean_talk" and r.row_id in llm_sfx:
            r.sfx = llm_sfx[r.row_id]

    return {"clean_talk_count": clean_count, "camera_directed_rows": total}


def analyze_user_media_asset(
    file_path: str | Path,
    *,
    workspace_dir: str | Path | None = None,
    settings: VideoLabSettings | None = None,
) -> dict[str, Any]:
    """Inspect a user-uploaded screen recording (.mp4/.mov) or screenshot (.png/.jpg) with Vision LLM
    so the AI Director understands what feature/UI it shows, where it fits in the script, and which
    motion packaging style (`tech_window` / `tilt_3d` / `spotlight_zoom` / `gallery_cards`) looks best.
    """
    import hashlib
    from .timeline import probe_media_real_duration

    cfg = settings or load_settings(workspace_dir)
    src = Path(file_path).resolve()
    if not src.exists():
        raise FileNotFoundError(f"专属素材文件不存在: {file_path}")

    ws = (
        Path(workspace_dir).resolve()
        if workspace_dir
        else Path(os.getenv("VIDEOLAB_WORKSPACE", str(Path(__file__).resolve().parents[2] / "output" / "videolab_workspace"))).resolve()
    )
    thumb_dir = ws / "user_assets"
    thumb_dir.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha1(f"{src}:{src.stat().st_size}:{int(src.stat().st_mtime)}".encode("utf-8")).hexdigest()[:10]
    asset_id = f"ua_{digest}"
    ext = src.suffix.lower()
    is_image = ext in (".png", ".jpg", ".jpeg", ".webp")
    media_type = "image" if is_image else "video"

    duration_sec = 4.0
    width, height = 1920, 1080
    thumb_jpg = thumb_dir / f"{asset_id}_thumb.jpg"
    vision_img_path = thumb_jpg
    cf = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0

    if is_image:
        im = Image.open(src).convert("RGB")
        width, height = im.size
        im_copy = im.copy()
        im_copy.thumbnail((960, 960))
        im_copy.save(thumb_jpg, format="JPEG", quality=86)
    else:
        try:
            info = probe_media_real_duration(src)
            duration_sec = round(max(0.5, info.duration), 2)
            width, height = info.width, info.height
        except Exception:
            pass
        # Extract thumbnail at 25% + 3-frame contact sheet for Vision understanding
        t_mid = min(max(0.2, duration_sec * 0.25), max(0.2, duration_sec - 0.1))
        subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-ss", f"{t_mid:.2f}", "-i", str(src), "-frames:v", "1", "-vf", "scale=720:-2", str(thumb_jpg)],
            stdin=subprocess.DEVNULL,
            creationflags=cf,
            check=False,
        )
        sheet_jpg = thumb_dir / f"{asset_id}_sheet.jpg"
        frames: list[Image.Image] = []
        with tempfile.TemporaryDirectory(prefix="vl_ua_") as td:
            for frac in (0.18, 0.50, 0.82):
                ts = max(0.0, min(duration_sec - 0.05, duration_sec * frac))
                fp = Path(td) / f"f_{int(frac * 100)}.jpg"
                subprocess.run(
                    ["ffmpeg", "-y", "-v", "error", "-ss", f"{ts:.2f}", "-i", str(src), "-frames:v", "1", "-vf", "scale=480:-2", str(fp)],
                    stdin=subprocess.DEVNULL,
                    creationflags=cf,
                    check=False,
                )
                if fp.exists():
                    frames.append(Image.open(fp).convert("RGB"))
            if frames:
                fw, fh = frames[0].size
                sheet = Image.new("RGB", (fw * len(frames), fh), (10, 12, 18))
                for idx_f, fim in enumerate(frames):
                    sheet.paste(fim.resize((fw, fh)), (idx_f * fw, 0))
                sheet.save(sheet_jpg, format="JPEG", quality=84)
                vision_img_path = sheet_jpg
                if not thumb_jpg.exists():
                    frames[0].save(thumb_jpg, format="JPEG", quality=84)

    default_style = "tilt_3d" if is_image else "tech_window"
    stem_clean = re.sub(r"[_\-]+", " ", src.stem).strip()[:24] or "专属实拍素材"
    # Without vision, never burn raw camera/screenshot filenames (e.g. "IMG 2034", "ui 01 planni") into the badge
    has_cjk_name = bool(re.search(r"[\u4e00-\u9fff]", stem_clean))
    label = stem_clean[:12] if has_cjk_name else ("界面实录" if is_image else "实操录屏")
    summary = f"{'界面截图' if is_image else f'屏幕录制/实拍视频({duration_sec:.1f}s)'}：{stem_clean}"
    suggested_style = default_style
    keywords: list[str] = [stem_clean]
    vision_used = False
    vision_trace: dict[str, Any] = {"status": "fallback"}

    if vision_img_path.exists():
        v_prompt = (
            f"你是商业短视频 AI 视觉导演。用户上传了一段自己的{'图片/界面截图' if is_image else '屏幕录制/实拍视频三帧拼图'}（文件名：{src.name}）。\n"
            "请准确看图识别这个画面展示的具体内容/软件界面/功能模块，并选出最炫酷的包装动效：\n"
            "- tech_window：Mac 暗色科技演示窗口 + 缓慢推镜（最适合软件操作录屏/网页/代码界面）\n"
            "- tilt_3d：Apple/Linear 风格 3D 斜角透视悬浮卡片 + 扫光（最适合单张精美 UI 截图/成品展示）\n"
            "- spotlight_zoom：局部聚光灯 1.3x 放大聚焦（适合突出按钮/核心数据/局部细节）\n"
            "- gallery_cards：多层错落杂志拼贴画廊（适合案例图/对比展示）\n"
            "- fullscreen：全屏干净播放（适合实拍人物/风景/全屏演示）\n"
            '严格返回 JSON：{"label": "4-10字中文短名", "summary": "18-45字清晰描述画面展示了什么功能或内容", "suggested_style": "tech_window", "keywords": ["关键词1", "关键词2", "关键词3"]}'
        )
        parsed, vtrace = call_vision_llm_json("专属素材多模态看图理解", v_prompt, [vision_img_path], cfg)
        vision_trace = vtrace
        if parsed:
            vision_used = True
            if parsed.get("label") or parsed.get("badge_text"):
                label = str(parsed.get("label") or parsed.get("badge_text")).strip()[:14]
            if parsed.get("summary"):
                summary = str(parsed["summary"]).strip()[:90]
            st = str(parsed.get("suggested_style") or "").strip()
            if st in _VALID_DISPLAY_STYLES:
                suggested_style = st
            if isinstance(parsed.get("keywords"), list):
                keywords = [str(k).strip()[:16] for k in parsed["keywords"] if str(k).strip()][:5]

    rel_thumb = ""
    if thumb_jpg.exists():
        try:
            rel_thumb = f"/api/videolab/files/{thumb_jpg.relative_to(ws).as_posix()}"
        except Exception:
            rel_thumb = ""

    return {
        "asset_id": asset_id,
        "path": str(src),
        "file_path": str(src),
        "filename": src.name,
        "media_type": media_type,
        "kind": media_type,
        "duration_sec": duration_sec,
        "width": width,
        "height": height,
        "preview_url": rel_thumb,
        "thumbnail_url": rel_thumb,
        "label": label,
        "badge_text": label,
        "summary": summary,
        "suggested_style": suggested_style,
        "recommended_style": suggested_style,
        "keywords": keywords,
        "tags": keywords,
        "vision_used": vision_used,
        "vision_error": "" if vision_used else str(vision_trace.get("error") or vision_trace.get("note") or ""),
        "provider": str(vision_trace.get("provider") or ("vision" if vision_used else "local")),
        "vision_trace": vision_trace,
    }


def _match_user_asset_heuristic(text: str, user_assets: list[dict[str, Any]], used_ids: set[str]) -> dict[str, Any] | None:
    """Lightweight deterministic fallback matcher when LLM didn't assign a user asset."""
    best: tuple[int, dict[str, Any]] | None = None
    low = text.lower()
    for ua in user_assets:
        aid = str(ua.get("asset_id") or "")
        if not aid or aid in used_ids:
            continue
        score = 0
        for tok in list(ua.get("keywords") or []) + [str(ua.get("label") or ""), str(ua.get("summary") or ""), str(ua.get("filename") or "")]:
            for sub in re.findall(r"[\u4e00-\u9fff]{2,4}|[a-z0-9]{2,}", str(tok).lower()):
                if sub in low:
                    score += 2
        if score > 0 and (best is None or score > best[0]):
            best = (score, ua)
    return best[1] if best else None


def ai_full_director_plan(
    *,
    table: VisualPlanningTable,
    segments: list[dict[str, Any]] | None = None,
    user_assets: list[dict[str, Any]] | None = None,
    director_instruction: str = "",
    revise_mode: bool = False,
    auto_fetch_broll: bool = True,
    workspace_dir: str | Path | None = None,
    settings: VideoLabSettings | None = None,
) -> tuple[VisualPlanningTable, dict[str, Any]]:
    """True Full-Transcript AI Director (Gate 3):
    - Full mode (`revise_mode=False`): Reads the ENTIRE timestamped spoken script + user uploaded assets
      (with Vision summaries) + optional user instruction, plans global narrative arc & authentic chapters,
      groups sentences into natural semantic beats, places user recordings/screenshots at exact timestamps
      with cinematic display styles (`tech_window`/`tilt_3d`/`spotlight_zoom`/`gallery_cards`), sets camera
      presets & restrained SFX, and explains each shot in `director_note`.
    - Revision mode (`revise_mode=True`): Applies targeted natural-language feedback to an existing table,
      preserving untouched approved shots and returning `changed_row_ids` for UI diff highlight & undo.
    """
    from .director_pro import build_structured_scene_data, find_keyword_beat
    from .timeline import snap_time_to_frame

    cfg = settings or load_settings(workspace_dir)
    assets_list = list(user_assets if user_assets is not None else (table.user_assets or []))
    table.user_assets = assets_list
    assets_by_id = {str(a.get("asset_id")): a for a in assets_list if a.get("asset_id")}

    fps = max(1, int(table.fps or 30))
    is_portrait = table.height > table.width
    has_alpha = bool(table.speaker_has_alpha)

    asset_block = (
        "\n【用户上传的本片专属实拍/录屏/截图素材池（必须优先安排进对应口播时间点！）】：\n"
        + "\n".join(
            f"- id={a.get('asset_id')} | 类型={a.get('media_type')} | 时长={a.get('duration_sec', 4)}s | 名称={a.get('label') or a.get('filename')} | AI看图理解={a.get('summary')} | 推荐动效={a.get('suggested_style', 'tech_window')}"
            for a in assets_list
        )
        if assets_list
        else "\n【用户专属素材池】：暂无（可按需配英文 broll_query 去 Pexels/Pixabay 拉取）"
    )
    instr_block = f"\n【制片人特别要求（最高优先级，务必遵守！）】：{director_instruction.strip()}\n" if director_instruction.strip() else ""

    trace: dict[str, Any] = {
        "stage": "AI 导演局部修改" if revise_mode else "AI 导演全文通读策划与分镜",
        "provider": "rules_fallback",
        "changed_row_ids": [],
        "user_assets_placed": 0,
        "broll_downloaded_rows": 0,
    }

    # ---------------- Mode B: Targeted Revision on Existing Table ----------------
    if revise_mode and table.rows:
        row_lines = [
            f"Row {r.row_id} [{r.start:.2f}-{r.end:.2f}s] role={r.narrative_role or '-'} comp={r.component_type} "
            f"cam={r.speaker_shape}@{int(r.speaker_x)},{int(r.speaker_y)}({r.speaker_scale:.2f}x) sfx={r.sfx} "
            f"asset={r.data.get('user_asset_id', '-')} style={r.data.get('display_style', '-')} "
            f"title={r.title} sub={r.subtitle}"
            for r in table.rows
        ]
        prompt = (
            "你是百万粉顶级商业口播视频导演。制片人审看了当前《视觉编排表》，提出了明确的修改意见。\n"
            "【核心原则】：只修改制片人提到的相关行（其余已经审定的行原样保留、不要返回）！\n"
            f"{instr_block}{asset_block}\n\n"
            "当前编排表：\n" + "\n".join(row_lines) + "\n\n"
            "可选 component_type：clean_talk, typewriter_board, behind_head, broll_stage, vs_split, chart_reveal(仅当口播有真实数字!), stat_counter(仅当有数字!), diagram_flow, torn_paper_gallery, chat_bubble_flow, code_diff_terminal, chapter_impact, checklist, spotlight_focus, magazine_collage(全片最多2次), outro_cta\n"
            "可选 speaker_preset：full_center | closeup_punch | cutout_hero | cutout_corner | circle_br | circle_center | hidden\n"
            "可选 display_style（放录屏/截图时）：tech_window | tilt_3d | spotlight_zoom | gallery_cards | fullscreen\n"
            '严格返回 JSON：{"director_plan_summary": "本轮调整说明", "chapters": ["可选更新章节"], "updates": [{"row_id": 5, "narrative_role": "呼吸留白", "director_note": "按要求改为纯净特写", "title": "完整6-12字标题", "trigger_word": "2-4字重音词", "component_type": "clean_talk", "speaker_preset": "closeup_punch", "sfx": "none", "user_asset_id": "", "display_style": "tech_window", "backdrop_word": ""}]}'
        )
        parsed, llm_trace = call_text_llm_json("AI 导演局部修改", prompt, cfg)
        trace.update(llm_trace)
        changed_ids: list[int] = []
        llm_presets: dict[int, str] = {}
        llm_sfx: dict[int, str] = {}
        if parsed:
            if parsed.get("director_plan_summary"):
                table.director_plan_summary = str(parsed["director_plan_summary"]).strip()[:260]
            if isinstance(parsed.get("chapters"), list) and len(parsed["chapters"]) >= 2:
                table.chapters = [str(c).strip()[:10] for c in parsed["chapters"] if str(c).strip()][:5]
            by_id: dict[int, dict[str, Any]] = {}
            for u in (parsed.get("updates") or []):
                if isinstance(u, dict) and "row_id" in u:
                    try:
                        by_id[int(u["row_id"])] = u
                    except (ValueError, TypeError):
                        continue
            for r in table.rows:
                upd = by_id.get(r.row_id)
                if not upd:
                    continue
                changed_ids.append(r.row_id)
                if upd.get("narrative_role"):
                    r.narrative_role = str(upd["narrative_role"]).strip()[:14]
                if upd.get("director_note"):
                    r.director_note = str(upd["director_note"]).strip()[:60]
                if upd.get("title"):
                    r.title = str(upd["title"]).strip()[:20]
                tw = str(upd.get("trigger_word") or "").strip()
                if 2 <= len(tw) <= 8:
                    r.trigger_word = tw
                    r_words = r.data.get("words") if isinstance(r.data.get("words"), list) else []
                    _, new_tt, new_sn = find_keyword_beat(r.subtitle or r.title, r.start, r.end, r_words, fps=fps)
                    # Try direct match on chosen trigger_word inside word timestamps
                    for w in r_words:
                        wt = str(w.get("word") or "").strip()
                        if wt and (wt in tw or tw in wt):
                            new_tt = snap_time_to_frame(max(r.start, min(r.end, float(w.get("start", r.start)))), fps)
                            new_sn = True
                            break
                    r.trigger_time = new_tt
                    r.auto_snapped = new_sn
                comp = str(upd.get("component_type") or "").strip()
                if comp in _VALID_AI_COMPONENTS:
                    r.component_type = comp  # type: ignore[assignment]
                sp = str(upd.get("speaker_preset") or "").strip()
                if sp in _SPEAKER_CAM_PRESETS:
                    llm_presets[r.row_id] = sp
                    _apply_cam_preset(r, sp, has_alpha=has_alpha, is_portrait=is_portrait)
                sx = _sanitize_sfx(upd.get("sfx"), "")
                if sx:
                    r.sfx = sx  # type: ignore[assignment]
                    llm_sfx[r.row_id] = sx
                if upd.get("backdrop_word"):
                    bw = str(upd["backdrop_word"]).strip()[:8]
                    r.data["backdrop_word"] = bw
                    r.data["big_text"] = bw
                if "user_asset_id" in upd:
                    ua_id = str(upd.get("user_asset_id") or "").strip()
                    if not ua_id:
                        # Explicitly allow revise_mode to detach old asset & media_src
                        r.data.pop("user_asset_id", None)
                        r.data.pop("media_src", None)
                        r.data.pop("badge_text", None)
                    elif ua_id in assets_by_id:
                        ua = assets_by_id[ua_id]
                        ua_path = str(ua.get("path") or ua.get("file_path") or "")
                        if ua_path:
                            r.component_type = "broll_stage"
                            r.data["user_asset_id"] = ua_id
                            r.data["media_src"] = ua_path
                            r.data["media_duration_sec"] = float(ua.get("duration_sec") or 4.0)
                            r.data["badge_text"] = str(ua.get("badge_text") or ua.get("label") or "LIVE DEMO")[:16]
                            ds = str(upd.get("display_style") or ua.get("recommended_style") or ua.get("suggested_style") or "tech_window").strip()
                            r.data["display_style"] = ds if ds in _VALID_DISPLAY_STYLES else "tech_window"
                elif upd.get("display_style") in _VALID_DISPLAY_STYLES:
                    r.data["display_style"] = str(upd["display_style"])
                # Refresh structured scene data cleanly while keeping media/user asset fields
                fresh = build_structured_scene_data(
                    r.component_type,
                    r.subtitle or r.title,
                    r.title,
                    r.trigger_word,
                    r.row_id - 1,
                    topic_title=table.title,
                    role=r.narrative_role,
                    words=r.data.get("words") if isinstance(r.data.get("words"), list) else None,
                )
                r.data = {**fresh, **{k: v for k, v in r.data.items() if k in ("media_src", "media_duration_sec", "user_asset_id", "display_style", "badge_text", "focus_x", "focus_y", "broll_query", "backdrop_word", "big_text", "words", "punch_in")}}
        trace["changed_row_ids"] = changed_ids
        return table, trace

    # ---------------- Mode A: Full-Transcript Global Director Plan ----------------
    norm_segs: list[dict[str, Any]] = []
    if segments:
        for i, s in enumerate(segments):
            s0 = float(s.get("out_start", s.get("start", 0.0)))
            s1 = float(s.get("out_end", s.get("end", s0 + 2.0)))
            txt = str(s.get("text", "")).strip()
            if not txt:
                continue
            norm_segs.append(
                {
                    "id": i + 1,
                    "start": snap_time_to_frame(s0, fps),
                    "end": snap_time_to_frame(max(s0 + 0.3, s1), fps),
                    "text": txt,
                    "words": list(s.get("words") or []),
                }
            )
    elif table.rows:
        for i, r in enumerate(table.rows):
            norm_segs.append(
                {
                    "id": i + 1,
                    "start": r.start,
                    "end": r.end,
                    "text": r.subtitle or r.title,
                    "words": list(r.data.get("words") or []),
                }
            )

    llm_scenes: list[dict[str, Any]] | None = None
    if norm_segs and cfg.enable_ai_director_broll:
        seg_text_block = "\n".join(
            f"[S{s['id']}] ({s['start']:.2f}s–{s['end']:.2f}s): {s['text']}" for s in norm_segs
        )
        prompt = (
            "你是百万粉顶级商业口播视频总导演（对标 Devin Jatho / Iman Gadzhi / 小Lin说 / Apple 发布会质感）。\n"
            "请先【通读下面整篇口播逐句稿】，理解全片逻辑，再按“美观炫酷 + 松紧呼吸感”一次性输出全片《导演策划案 + 视觉编排表》！\n\n"
            "【绝对铁律（违反即不合格）】：\n"
            "1. 自主语义合句切镜：将语义连贯的连续句子合并成一个 3–6 秒的完整镜头（用 seg_ids 连续覆盖全部句子 S1..SN，绝不遗漏、绝不交叉、绝不把一句话拦腰截断！）。\n"
            "2. 严禁瞎编数据：只有当口播里明确提到真实数字/倍数/百分比时才允许用 chart_reveal 或 stat_counter；没提数字严禁使用柱状图！\n"
            "3. 拒绝半截标题与烂关键词：title 必须是 6–12 字完整有网感的短句（绝不截成半截词）；trigger_word 必须是该镜头口播原文里真实的 2–4 字核心重音词（绝不出现“到的这条”“全在一个”这种乱截词）。\n"
            "4. 高级松紧节奏：0–4s 首镜用 behind_head（大字在人后景深）抓眼球；第 2 镜用 clean_talk（纯净特写呼吸）；全片保持 35%–40% 的 clean_talk 呼吸镜（sfx='none'，transition_in='cut'）；magazine_collage 红章全片最多 1–2 次；结尾用 outro_cta。\n"
            "5. 专属素材自动落位 + 炫酷包装：用户上传的录屏/截图必须精准放到讲到该功能的镜头，设 component_type='broll_stage'、填入对应 user_asset_id，并根据画面特点选最炫酷的 display_style（tech_window 科技窗推镜 / tilt_3d 3D斜角悬浮扫光 / spotlight_zoom 局部聚光灯放大 / gallery_cards 杂志拼贴 / fullscreen）！\n"
            "6. 人物机位：有抠像时优先用 cutout_hero / cutout_corner（无黑框融入画面）；放录屏/卡片时用 cutout_corner / circle_br / hidden；绝不用 50/50 死分屏！\n"
            "7. 真实章节：输出 3–5 个贴合本片真实结构的中文短章节名（每名 2–5 字）。\n"
            "8. 合法音效 sfx 仅限以下白名单：none | pop | whoosh | swoosh_deep | tick | chime | slam | stamp_thud | paper_rip | glitch | riser | shutter | keyboard | notification | sparkle | error_buzz | countdown_beep | boom_sub | laser_zap | camera_flash | coin_ping | scratch_dj | heartbeat | typing_burst | alarm_blip。\n"
            "9. 顺手精校 ASR 错别字：口播稿可能含同音错别字（如 漆口→气口、好秒→毫秒、多鬼→多轨、输品/横品→竖屏/横屏、单粘成→单帧成片、啥等→傻等、脚板→脚本、字坐在人后面→字放在人后面）。请为每个镜头输出 corrected_subtitle（仅修正错别字与标点，绝不删改原意或增减话术，保证与原口型和时间戳严格同步）！\n"
            f"{asset_block}{instr_block}\n\n"
            "完整口播逐句稿：\n" + seg_text_block + "\n\n"
            "严格返回 JSON：\n"
            '{"title": "全片主标题(8-14字)", "director_plan_summary": "60-120字全片导演策划摘要（说明叙事结构、呼吸感比例、用户素材落位安排）", "chapters": ["痛点钩子", "核心方案", "实拍演示", "总结关注"], '
            '"scenes": [{"seg_ids": [1], "narrative_role": "黄金钩子", "director_note": "15-30字导演意图说明", "title": "完整网感标题", "corrected_subtitle": "纠偏错别字后的完整口播字幕", "trigger_word": "2-4字重音词", "component_type": "behind_head", "speaker_preset": "cutout_hero", "sfx": "whoosh", "transition_in": "zoom_punch", "backdrop_word": "AI有多牛", "user_asset_id": "", "display_style": "tech_window", "broll_query": "2-4 english words"}]}'
        )
        parsed, llm_trace = call_text_llm_json("Stage 2 AI全文通读导演策划", prompt, cfg)
        trace.update(llm_trace)
        if parsed and isinstance(parsed.get("scenes"), list) and len(parsed["scenes"]) >= 1:
            if parsed.get("title"):
                table.title = str(parsed["title"]).strip()[:24]
            if parsed.get("director_plan_summary"):
                table.director_plan_summary = str(parsed["director_plan_summary"]).strip()[:260]
            if isinstance(parsed.get("chapters"), list) and len(parsed["chapters"]) >= 2:
                table.chapters = [str(c).strip()[:10] for c in parsed["chapters"] if str(c).strip()][:5]
            llm_scenes = parsed["scenes"]

    def _clean_asr_typos(raw_s: str) -> str:
        from .asr_typos import clean_asr_typos

        return clean_asr_typos(raw_s)

    llm_presets: dict[int, str] = {}
    llm_sfx: dict[int, str] = {}
    used_asset_ids: set[str] = set()

    if llm_scenes and norm_segs:
        # Build millisecond-accurate, gapless PlanningRows from AI's seg_ids groupings!
        from .schema import PlanningRow

        seg_by_id = {s["id"]: s for s in norm_segs}
        covered: set[int] = set()
        # First collect valid scene groups with their natural start times, then fill any skipped middle seg_ids in-place!
        raw_groups: list[tuple[list[dict[str, Any]], dict[str, Any]]] = []
        for sc in llm_scenes:
            if not isinstance(sc, dict):
                continue
            raw_ids = sc.get("seg_ids") or []
            picked = []
            for x in raw_ids:
                try:
                    sid = int(str(x).lstrip("Ss"))
                except Exception:
                    continue
                if sid in seg_by_id and sid not in covered:
                    picked.append(seg_by_id[sid])
                    covered.add(sid)
            if not picked:
                continue
            picked.sort(key=lambda z: z["start"])
            raw_groups.append((picked, sc))

        # Re-insert any skipped segments in chronological order (middle skips become clean_talk, trailing become outro_cta)
        uncovered = [s for s in norm_segs if s["id"] not in covered]
        if uncovered:
            uncovered.sort(key=lambda z: z["start"])
            # Group contiguous uncovered segments into chronological runs
            runs: list[list[dict[str, Any]]] = [[uncovered[0]]]
            for seg in uncovered[1:]:
                if seg["id"] == runs[-1][-1]["id"] + 1:
                    runs[-1].append(seg)
                else:
                    runs.append([seg])
            max_id = max(s["id"] for s in norm_segs)
            for run in runs:
                is_tail = run[-1]["id"] == max_id and bool(raw_groups)
                raw_groups.append(
                    (
                        run,
                        {
                            "component_type": "outro_cta" if is_tail else "clean_talk",
                            "narrative_role": "总结关注" if is_tail else "衔接口播",
                            "director_note": "无缝承接尾段口播并引导关注" if is_tail else "自动补齐遗漏口播段落",
                            "sfx": "chime" if is_tail else "none",
                            "transition_in": "crossfade" if is_tail else "cut",
                        },
                    )
                )

        raw_groups.sort(key=lambda g: g[0][0]["start"])

        new_rows: list[PlanningRow] = []
        row_idx = 0
        for grp_i, (picked, sc) in enumerate(raw_groups):
            row_idx += 1
            # Force first scene start == 0.0 and consecutive scenes gapless
            s_t = 0.0 if not new_rows else new_rows[-1].end
            e_t = max(s_t + 0.5, picked[-1]["end"])
            raw_joined = "。".join(p["text"].rstrip("。！？!? ") for p in picked) + "。"
            ai_sub = str(sc.get("corrected_subtitle") or sc.get("subtitle") or "").strip()
            # Accept AI's corrected_subtitle if length stays close to spoken transcript (prevents hallucinated rewrites)
            if ai_sub and (0.65 * len(raw_joined) <= len(ai_sub) <= 1.35 * len(raw_joined)):
                full_txt = _clean_asr_typos(ai_sub)
            else:
                full_txt = _clean_asr_typos(raw_joined)
            win_words: list[dict[str, Any]] = []
            for p in picked:
                win_words.extend(p.get("words") or [])

            ai_tw = _clean_asr_typos(str(sc.get("trigger_word") or "").strip())
            fallback_tw, trig_time, snapped = find_keyword_beat(full_txt, s_t, e_t, win_words, fps=fps)
            trig_word = ai_tw if (2 <= len(ai_tw) <= 8 and ai_tw in full_txt) else (ai_tw if 2 <= len(ai_tw) <= 6 else fallback_tw)
            if trig_word != fallback_tw:
                # Recompute trigger_time to align precisely with AI's chosen trigger_word!
                matched_w = False
                for w in win_words:
                    wt = str(w.get("word") or "").strip()
                    if wt and (wt in trig_word or trig_word in wt):
                        trig_time = snap_time_to_frame(max(s_t, min(e_t, float(w.get("start", s_t)))), fps)
                        snapped = True
                        matched_w = True
                        break
                if not matched_w and trig_word in full_txt:
                    pos_ratio = full_txt.find(trig_word) / max(1, len(full_txt))
                    trig_time = snap_time_to_frame(s_t + (e_t - s_t) * pos_ratio, fps)
                    snapped = False

            comp = str(sc.get("component_type") or "clean_talk").strip()
            if comp not in _VALID_AI_COMPONENTS:
                comp = "clean_talk"

            title = _clean_asr_typos(str(sc.get("title") or full_txt[:12]).strip())[:20]
            role = str(sc.get("narrative_role") or "").strip()[:14]
            note = str(sc.get("director_note") or "").strip()[:70]
            trans = str(sc.get("transition_in") or "cut").strip()
            if trans not in ("cut", "crossfade", "wipe_left", "zoom_punch", "slam", "glitch"):
                trans = "cut"
            sfx = _sanitize_sfx(sc.get("sfx"), "none")

            data = build_structured_scene_data(
                comp,  # type: ignore[arg-type]
                full_txt,
                title,
                trig_word,
                row_idx - 1,
                topic_title=table.title,
                role=role,
                words=win_words or None,
            )
            if sc.get("broll_query"):
                data["broll_query"] = str(sc["broll_query"]).strip()[:64]
            if sc.get("backdrop_word"):
                bw = str(sc["backdrop_word"]).strip()[:8]
                data["backdrop_word"] = bw
                data["big_text"] = bw

            ua_id = str(sc.get("user_asset_id") or "").strip()
            if ua_id and ua_id in assets_by_id:
                ua = assets_by_id[ua_id]
                ua_path = str(ua.get("path") or ua.get("file_path") or "")
                if ua_path:
                    used_asset_ids.add(ua_id)
                    comp = "broll_stage"
                    data["user_asset_id"] = ua_id
                    data["media_src"] = ua_path
                    data["media_duration_sec"] = float(ua.get("duration_sec") or 4.0)
                    data["badge_text"] = str(ua.get("badge_text") or ua.get("label") or "LIVE DEMO")[:16]
                    ds = str(sc.get("display_style") or ua.get("recommended_style") or ua.get("suggested_style") or "tech_window").strip()
                    data["display_style"] = ds if ds in _VALID_DISPLAY_STYLES else "tech_window"
                    data["caption"] = title

            sp = str(sc.get("speaker_preset") or "").strip()
            if sp in _SPEAKER_CAM_PRESETS:
                llm_presets[row_idx] = sp
            if sfx and sfx != "none":
                llm_sfx[row_idx] = sfx

            new_rows.append(
                PlanningRow(
                    row_id=row_idx,
                    start=snap_time_to_frame(s_t, fps),
                    end=snap_time_to_frame(e_t, fps),
                    trigger_word=trig_word,
                    trigger_time=trig_time,
                    roll_type="A-roll" if comp in ("clean_talk", "behind_head") else "B-roll",
                    component_type=comp,  # type: ignore[arg-type]
                    texture="spring_ui",
                    title=title,
                    subtitle=full_txt[:140],
                    visual_action=note or f"AI 导演编排：{comp}",
                    sticker_text=trig_word[:6] if comp in ("magazine_collage", "halftone_sticker") else "",
                    sfx=sfx,  # type: ignore[arg-type]
                    transition_in=trans,  # type: ignore[arg-type]
                    auto_snapped=snapped,
                    narrative_role=role,
                    director_note=note,
                    data=data,
                )
            )

        if new_rows:
            table.rows = new_rows
            table.duration_sec = max(table.duration_sec, new_rows[-1].end)
    else:
        for r in table.rows:
            r.subtitle = _clean_asr_typos(r.subtitle)
            r.title = _clean_asr_typos(r.title)
            r.trigger_word = _clean_asr_typos(r.trigger_word)

    # Heuristic placement for any uploaded user assets not yet placed (so even offline/fallback places them!)
    if assets_list:
        for idx, r in enumerate(table.rows):
            if r.data.get("user_asset_id"):
                continue
            if idx == 0 or idx == len(table.rows) - 1:
                continue
            matched_ua = _match_user_asset_heuristic(f"{r.title} {r.subtitle}", assets_list, used_asset_ids)
            if matched_ua:
                aid = str(matched_ua["asset_id"])
                used_asset_ids.add(aid)
                r.component_type = "broll_stage"
                r.data["user_asset_id"] = aid
                r.data["media_src"] = str(matched_ua.get("path") or matched_ua.get("file_path") or "")
                r.data["media_duration_sec"] = float(matched_ua.get("duration_sec") or 4.0)
                r.data["badge_text"] = str(matched_ua.get("badge_text") or matched_ua.get("label") or "LIVE DEMO")[:16]
                r.data["display_style"] = str(matched_ua.get("recommended_style") or matched_ua.get("suggested_style") or "tech_window")
                r.data["caption"] = r.title
                if not r.director_note:
                    r.director_note = f"自动匹配你的专属素材「{matched_ua.get('label') or matched_ua.get('filename')}」并以 {r.data['display_style']} 动效呈现"

        # Uploaded assets the heuristic could not match (e.g. no vision key + generic filename) are still
        # placed: spread them evenly over middle beats so the user's recordings/screenshots are never dropped.
        leftover = [ua for ua in assets_list if str(ua.get("asset_id")) not in used_asset_ids]
        free_rows = [
            r for i, r in enumerate(table.rows)
            if 0 < i < len(table.rows) - 1 and not r.data.get("user_asset_id") and r.component_type not in ("behind_head", "outro_cta")
        ]
        if leftover and not free_rows:
            free_rows = [r for r in table.rows[1:] if not r.data.get("user_asset_id") and r.component_type != "outro_cta"]
        if leftover and free_rows:
            step = max(1, len(free_rows) // len(leftover))
            for k, ua in enumerate(leftover):
                pos = min(len(free_rows) - 1, k * step + step // 2)
                r = free_rows[pos]
                if r.data.get("user_asset_id"):
                    continue
                aid = str(ua["asset_id"])
                used_asset_ids.add(aid)
                r.component_type = "broll_stage"
                r.data["user_asset_id"] = aid
                r.data["media_src"] = str(ua.get("path") or ua.get("file_path") or "")
                r.data["media_duration_sec"] = float(ua.get("duration_sec") or 4.0)
                r.data["badge_text"] = str(ua.get("badge_text") or ua.get("label") or "LIVE DEMO")[:16]
                r.data["display_style"] = str(ua.get("recommended_style") or ua.get("suggested_style") or "tech_window")
                r.data["caption"] = r.title
                if not r.director_note:
                    r.director_note = f"按顺序落位你的专属素材「{ua.get('label') or ua.get('filename')}」并以 {r.data['display_style']} 动效呈现"

    # Apply deterministic viral cinematography guardrails (kills 50/50 split, enforces breathing rhythm & frameless alpha!)
    cam_stats = _apply_viral_cinematography_pass(table, llm_presets=llm_presets, llm_sfx=llm_sfx)
    trace.update(cam_stats)
    trace["llm_used"] = bool(llm_scenes)
    trace["user_assets_placed"] = len(used_asset_ids)
    trace["changed_row_ids"] = [r.row_id for r in table.rows]

    if not table.director_plan_summary:
        table.director_plan_summary = (
            f"全片共 {len(table.rows)} 个语义镜头，含 {cam_stats['clean_talk_count']} 个纯净口播呼吸镜"
            + (f"，已自动落位 {len(used_asset_ids)} 段你的专属录屏/截图素材" if used_asset_ids else "")
            + "；已自动锁定高级机位运镜与克制音效。"
        )

    # Fetch Pexels/Pixabay B-roll ONLY for non-user-asset broll_stage / visual slots
    orientation = "portrait" if is_portrait else "landscape"
    cache_dir = (
        Path(workspace_dir).resolve() / "broll_cache"
        if workspace_dir
        else Path(os.getenv("VIDEOLAB_WORKSPACE", str(Path(__file__).resolve().parents[2] / "output" / "videolab_workspace"))).resolve() / "broll_cache"
    )
    matched = 0
    downloaded = 0
    for r in table.rows:
        if r.data.get("user_asset_id") and r.data.get("media_src"):
            continue
        q = str(r.data.get("broll_query") or _infer_broll_query(f"{r.title} {r.subtitle}"))
        r.data["broll_query"] = q
        if auto_fetch_broll and r.component_type == "broll_stage" and not r.data.get("media_src"):
            items = search_broll_hub(q, orientation=orientation, count=2)
            if items:
                r.data["broll_candidates"] = items
                matched += 1
                real_cand = next(
                    (it for it in items if it.get("source") in ("local", "pexels", "pixabay") and (it.get("local_path") or it.get("download_url"))),
                    None,
                )
                if real_cand:
                    local_media = download_broll_candidate(real_cand, cache_dir)
                    if local_media and local_media.exists():
                        r.data["media_src"] = str(local_media)
                        r.data["broll_source"] = str(real_cand.get("source", "stock"))
                        r.data["caption"] = r.title
                        if real_cand.get("duration"):
                            r.data["media_duration_sec"] = float(real_cand["duration"])
                        downloaded += 1

    trace["broll_matched_rows"] = matched
    trace["broll_downloaded_rows"] = downloaded
    return table, trace


def ai_director_and_auto_broll(
    table: VisualPlanningTable,
    *,
    auto_fetch_broll: bool = True,
    materialize_broll: bool = True,
    director_instruction: str = "",
    workspace_dir: str | Path | None = None,
    settings: VideoLabSettings | None = None,
) -> tuple[VisualPlanningTable, dict[str, Any]]:
    """Backwards-compatible Stage 2 entry point: delegates to full cinematography + B-roll materialization."""
    tbl, trace = ai_full_director_plan(
        table=table,
        segments=None,
        user_assets=table.user_assets,
        director_instruction=director_instruction,
        revise_mode=False,
        auto_fetch_broll=auto_fetch_broll and materialize_broll,
        workspace_dir=workspace_dir,
        settings=settings,
    )
    # Also populate broll_candidates & stock downloads on any remaining B-roll rows for backwards-compatible tests
    if auto_fetch_broll:
        orientation = "portrait" if tbl.height > tbl.width else "landscape"
        cache_dir = (
            Path(workspace_dir).resolve() / "broll_cache"
            if workspace_dir
            else Path(os.getenv("VIDEOLAB_WORKSPACE", str(Path(__file__).resolve().parents[2] / "output" / "videolab_workspace"))).resolve() / "broll_cache"
        )
        matched = int(trace.get("broll_matched_rows", 0))
        downloaded = int(trace.get("broll_downloaded_rows", 0))
        slots = 0
        is_portrait = tbl.height > tbl.width
        has_alpha = bool(tbl.speaker_has_alpha)
        for r in tbl.rows:
            if r.data.get("media_src"):
                continue
            # Never attach heavy B-roll media onto clean_talk / typography / chart / split scenes!
            if r.component_type not in ("broll_stage", "torn_paper_gallery", "spotlight_focus") and r.roll_type != "B-roll":
                continue
            if r.component_type in (
                "clean_talk",
                "behind_head",
                "typewriter_board",
                "vs_split",
                "chart_reveal",
                "stat_counter",
                "diagram_flow",
                "chat_bubble_flow",
                "code_diff_terminal",
                "chapter_impact",
                "checklist",
                "outro_cta",
            ):
                continue
            q = str(r.data.get("broll_query") or _infer_broll_query(f"{r.title} {r.subtitle}"))
            r.data["broll_query"] = q
            items = search_broll_hub(q, orientation=orientation, count=2)
            if items:
                r.data["broll_candidates"] = items
                matched += 1
                if materialize_broll and (r.component_type == "broll_stage" or slots % 2 == 0):
                    real_cand = next(
                        (it for it in items if it.get("source") in ("local", "pexels", "pixabay") and (it.get("local_path") or it.get("download_url"))),
                        None,
                    )
                    if real_cand:
                        local_media = download_broll_candidate(real_cand, cache_dir)
                        if local_media and local_media.exists():
                            r.data["media_src"] = str(local_media)
                            r.data["broll_source"] = str(real_cand.get("source", "stock"))
                            r.data["query"] = q
                            r.data["caption"] = r.title
                            if real_cand.get("duration"):
                                r.data["media_duration_sec"] = float(real_cand["duration"])
                            downloaded += 1
                            if r.component_type != "broll_stage":
                                r.component_type = "broll_stage"
                                _apply_cam_preset(
                                    r,
                                    "cutout_corner" if has_alpha else "circle_br",
                                    has_alpha=has_alpha,
                                    is_portrait=is_portrait,
                                )
                            slots += 1
        trace["broll_matched_rows"] = matched
        trace["broll_downloaded_rows"] = downloaded
    return tbl, trace


# ---------------- Stage 3: Multimodal Reference Style Breakdown ----------------


def _build_contact_sheet(video_path: Path, out_jpg: Path, cols: int = 3, rows: int = 2) -> Path | None:
    """Extract 6 evenly-spaced frames across the ENTIRE reference video duration and stitch into a 3x2 contact sheet."""
    total_shots = cols * rows
    try:
        from .timeline import probe_media_real_duration

        dur = max(1.0, float(probe_media_real_duration(video_path).duration or 6.0))
    except Exception:
        dur = 6.0
    with tempfile.TemporaryDirectory(prefix="vl_sheet_") as td:
        tdir = Path(td)
        frames: list[Image.Image] = []
        for idx in range(total_shots):
            ratio = (idx + 0.5) / float(total_shots)
            ts = max(0.1, min(max(0.1, dur - 0.15), dur * ratio))
            out_f = tdir / f"f_{idx}.jpg"
            subprocess.run(
                ["ffmpeg", "-y", "-ss", f"{ts:.2f}", "-i", str(video_path), "-frames:v", "1", "-vf", "scale=420:-1", str(out_f)],
                capture_output=True,
                check=False,
            )
            if out_f.exists():
                frames.append(Image.open(out_f).convert("RGB"))
        if not frames:
            return None
        w, h = frames[0].size
        sheet = Image.new("RGB", (w * cols, h * rows), (12, 14, 18))
        for i, im in enumerate(frames[:total_shots]):
            sheet.paste(im.resize((w, h)), ((i % cols) * w, (i // cols) * h))
        sheet.save(out_jpg, quality=85)
        return out_jpg


def multimodal_enhance_style_rules(
    video_path: str | Path,
    rules_pack: StyleRulePack,
    settings: VideoLabSettings | None = None,
) -> tuple[StyleRulePack, dict[str, Any]]:
    """Stage 3: Send 6-frame contact sheet of reference video to Vision LLM to extract deep editorial style rules."""
    cfg = settings or load_settings()
    if not cfg.enable_multimodal_style:
        return rules_pack, {"stage": "Stage 3 多模态对标拆解", "status": "disabled_by_setting"}
    vp = Path(video_path)
    if not vp.exists():
        return rules_pack, {"stage": "Stage 3 多模态对标拆解", "status": "no_video"}

    with tempfile.TemporaryDirectory(prefix="vl_style_vis_") as td:
        sheet = _build_contact_sheet(vp, Path(td) / "sheet.jpg")
        if not sheet:
            return rules_pack, {"stage": "Stage 3 多模态对标拆解", "status": "sheet_failed"}
        prompt = (
            "你是顶级商业短视频视觉导演。这是一条对标参考视频的 6 帧关键画面拼图。\n"
            "请总结它的审美基因（字号层级、留白比例、贴纸习惯、A/B-roll 节奏），给出 3-5 条可直接执行的中文视觉规则。\n"
            '严格返回 JSON：{"rules": ["规则1", "规则2", "规则3"], "typography_note": "排版总结"}'
        )
        parsed, trace = call_vision_llm_json("Stage 3 多模态对标拆解", prompt, [sheet], cfg)
        if parsed and isinstance(parsed.get("rules"), list):
            for r in parsed["rules"][:5]:
                s_rule = f"[Vision AI] {str(r).strip()}"
                if s_rule not in rules_pack.rules:
                    rules_pack.rules.append(s_rule)
        return rules_pack, trace


# ---------------- Stage 4: Multimodal Visual QA Review ----------------


def multimodal_review_visual_qa(
    report: VisualQAReport,
    settings: VideoLabSettings | None = None,
) -> tuple[VisualQAReport, dict[str, Any]]:
    """Stage 4: Send rendered keyframe PNGs to Vision LLM to check face occlusion, typography overflow & contrast."""
    cfg = settings or load_settings()
    if not cfg.enable_multimodal_qa:
        return report, {"stage": "Stage 4 多模态看图审片QA", "status": "disabled_by_setting"}
    imgs = [a.image_path for a in report.audits if a.image_path and Path(a.image_path).exists()][:4]
    if not imgs:
        return report, {"stage": "Stage 4 多模态看图审片QA", "status": "no_images"}

    prompt = (
        "你是严格的视频视觉质检员。请检查这几张刚渲染出来的关键帧截图，重点排查：\n"
        "1) 文字有没有超出画布、重叠或换行极丑\n"
        "2) 贴纸或卡片有没有遮挡说话人面部核心区\n"
        "3) 文字与背景对比度是否清晰\n"
        '严格返回 JSON：{"passed": true, "score": 95, "issues": [], "suggestions": ["建议1"]}'
    )
    parsed, trace = call_vision_llm_json("Stage 4 多模态看图审片QA", prompt, imgs, cfg)
    if parsed:
        ai_issues = [str(x) for x in (parsed.get("issues") or []) if str(x).strip()]
        if ai_issues and report.audits:
            report.audits[0].issues.extend([f"[Vision QA] {x}" for x in ai_issues[:3]])
        if parsed.get("passed") is False or (isinstance(parsed.get("score"), (int, float)) and float(parsed["score"]) < 65):
            report.passed = False
            if report.audits:
                report.audits[0].passed = False
        sugg = parsed.get("suggestions") or []
        if sugg:
            report.summary += f" ｜ Vision AI 复审：{'; '.join(str(x) for x in sugg[:2])}"
    return report, trace


# ---------------- Stage 5: Subtitle Proper-Noun Polish + Cover/Social Packaging ----------------

_COMMON_FIXES = {
    "瑞莫神": "Remotion",
    "反重力": "Antigravity",
    "吉米尼": "Gemini",
    "克劳德": "Claude",
    "派森": "Python",
    "爱抚爱抚": "FFmpeg",
}


def polish_subtitles_and_packaging(
    segments: list[dict[str, Any]],
    topic_hint: str = "",
    settings: VideoLabSettings | None = None,
) -> dict[str, Any]:
    """Stage 5: Correct Whisper proper-noun typos without altering timestamps + generate 3 viral covers & social copy."""
    cfg = settings or load_settings()
    polished = [dict(s) for s in segments]

    if cfg.enable_subtitle_polish_copy and polished:
        script_lines = "\n".join(f"[{i}] {s.get('text', '')}" for i, s in enumerate(polished))
        prompt = (
            "你是短视频字幕精校专家与爆款运营。请完成两件事：\n"
            "1) 仅修正以下口播字幕中的同音错别字和英文专有名词（如 Antigravity/Remotion/FFmpeg/Gemini/Claude/Cursor），严格保持原句长度与顺序不变。\n"
            "2) 基于整篇口播，生成 3 个高点击率封面大字（6-12字）、一段适合抖音/小红书/B站的发布文案、5 个精准话题标签。\n"
            '严格返回 JSON：{"corrected": {"0": "修正后文本"}, "cover_titles": ["封面1","封面2","封面3"], "social_caption": "发布文案", "hashtags": ["#AI剪辑","#效率工具"]}\n\n'
            + script_lines
        )
        parsed, trace = call_text_llm_json("Stage 5 字幕精校+封面文案", prompt, cfg)
        if parsed:
            corr = parsed.get("corrected")
            if isinstance(corr, dict):
                for k, v in corr.items():
                    try:
                        idx = int(k)
                        if 0 <= idx < len(polished) and str(v).strip():
                            polished[idx]["text"] = str(v).strip()
                    except Exception:
                        pass
            return {
                "segments": polished,
                "cover_titles": [str(x) for x in (parsed.get("cover_titles") or [])[:3]] or _fallback_covers(polished, topic_hint),
                "social_caption": str(parsed.get("social_caption") or _fallback_caption(polished, topic_hint)),
                "hashtags": [str(x) for x in (parsed.get("hashtags") or [])[:6]] or ["#AI剪辑", "#口播干货", "#效率工具", "#VideoLab"],
                "trace": trace,
            }

    # Deterministic fallback polish + packaging
    for seg in polished:
        txt = str(seg.get("text", ""))
        for bad, good in _COMMON_FIXES.items():
            txt = txt.replace(bad, good)
        seg["text"] = txt
    return {
        "segments": polished,
        "cover_titles": _fallback_covers(polished, topic_hint),
        "social_caption": _fallback_caption(polished, topic_hint),
        "hashtags": ["#AI自动剪辑", "#口播视频", "#商业杂志风", "#效率工具", "#自媒体干货"],
        "trace": {"stage": "Stage 5 字幕精校+封面文案", "provider": "rules_fallback", "status": "fallback"},
    }


def _fallback_covers(segments: list[dict[str, Any]], topic_hint: str) -> list[str]:
    lead = (topic_hint or (segments[0].get("text", "") if segments else "AI全自动口播剪辑")).strip()[:12]
    return [
        f"别再手剪了！{lead[:8]}",
        "3小时缩到19秒的剪辑秘密",
        "实测零踩坑：AI导演工作台",
    ]


def _fallback_caption(segments: list[dict[str, Any]], topic_hint: str) -> str:
    joined = " ".join(str(s.get("text", "")) for s in segments[:3]).strip()[:90]
    return f"{topic_hint or 'AI 自动剪辑实测'}：{joined}。全套 7 轨避坑 + 毫秒卡点编排表，建议点赞收藏慢慢看！"
