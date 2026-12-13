"""Digital Human Avatar Studio (fal.ai Primary + HeyGen Secondary + VideoLab 7-Track Bridge).

Primary cloud route: fal.ai (reusing FAL_KEY from Section D):
- `fal_omnihuman`: ByteDance OmniHuman (`fal-ai/bytedance/omnihuman`) — single portrait photo + auditioned WAV -> lifelike talking head
- `fal_lipsync`:   Sync Labs v2 (`fal-ai/sync-lipsync/v2`) — base presenter video + auditioned WAV -> crisp lip-sync
Secondary cloud route:
- `heygen`:        HeyGen v2/v3 Presenter API (optional green-screen `#00FF00` for zero-cost BehindHead matting)
Zero-cost offline fallback:
- `local_demo`:    Deterministic FFmpeg studio presenter MP4 (with optional green-screen backdrop) synced to the real WAV

Includes `bridge_draft_to_videolab_project()` to inject the generated Digital Human MP4 (V1),
pristine dry vocal WAV (A1), and aligned subtitles/beats (V2/V3/V4/A2/A3 + VisualPlanningTable)
straight into VideoLab's 7-track NLE workbench.
"""

from __future__ import annotations

import base64
import json
import mimetypes
import os
import shutil
import subprocess
import threading
import time
import uuid
from pathlib import Path
from typing import Any

import httpx

from .audio_fx import generate_pro_sfx_bank, generate_procedural_bgm
from .schema import PlanningRow, StylePresetId, VisualPlanningTable
from .script_studio import _ROLE_COMPONENTS, ScriptDraft, load_draft, save_draft
from .settings import load_settings
from .timeline import MultiTrackEngine, probe_media_real_duration


def _avatar_out_dir(workspace_dir: str | Path | None = None) -> Path:
    if workspace_dir:
        base = Path(workspace_dir).resolve()
    else:
        repo_root = Path(__file__).resolve().parents[2]
        base = Path(os.getenv("VIDEOLAB_WORKSPACE", str(repo_root / "output" / "videolab_workspace"))).resolve()
    d = base / "avatar_outputs"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _upload_to_fal_storage(file_path: Path, content_type: str, fal_key: str) -> str:
    """Upload a local image/audio/video asset to fal REST storage, falling back to base64 data URI."""
    raw = file_path.read_bytes()
    headers = {"Authorization": f"Key {fal_key}"}
    try:
        init_r = httpx.post(
            "https://rest.alpha.fal.ai/storage/upload/initiate",
            headers={**headers, "Content-Type": "application/json"},
            json={"file_name": file_path.name, "content_type": content_type},
            timeout=20.0,
        )
        init_r.raise_for_status()
        up = init_r.json()
        put_r = httpx.put(up["upload_url"], content=raw, headers={"Content-Type": content_type}, timeout=90.0)
        put_r.raise_for_status()
        return str(up["file_url"])
    except Exception:
        b64 = base64.b64encode(raw).decode("ascii")
        return f"data:{content_type};base64,{b64}"


def _download_binary(url: str, dst: Path, timeout: float = 180.0) -> Path:
    with httpx.stream("GET", url, timeout=timeout, follow_redirects=True) as r:
        r.raise_for_status()
        with dst.open("wb") as fh:
            for chunk in r.iter_bytes():
                fh.write(chunk)
    return dst


_AV_CTX = threading.local()


def _guess_mime(path: str | Path, default: str) -> str:
    mt, _ = mimetypes.guess_type(str(path))
    return mt or default


def _check_avatar_canceled() -> None:
    jid = getattr(_AV_CTX, "job_id", "")
    if not jid:
        return
    from .commercial_ops import JobCanceledError, is_job_cancel_requested

    if is_job_cancel_requested(jid, getattr(_AV_CTX, "workspace_dir", None)):
        raise JobCanceledError("用户已取消数字人任务")


def _poll_fal_queue(job: dict[str, Any], headers: dict[str, str], max_wait_sec: float = 240.0) -> dict[str, Any]:
    """Poll a fal.ai queue job until COMPLETED and return final response JSON."""
    if (job.get("video") or {}).get("url") or job.get("video_url"):
        return job
    status_url = job.get("status_url")
    response_url = job.get("response_url")
    if not status_url:
        return job
    deadline = time.time() + max_wait_sec
    while time.time() < deadline:
        _check_avatar_canceled()
        st = httpx.get(status_url, headers=headers, timeout=20.0)
        st.raise_for_status()
        sdata = st.json()
        state = str(sdata.get("status", "")).upper()
        if state == "COMPLETED":
            res_r = httpx.get(response_url or status_url.replace("/status", ""), headers=headers, timeout=30.0)
            res_r.raise_for_status()
            return res_r.json()
        if state in ("FAILED", "ERROR", "CANCELED"):
            raise RuntimeError(f"fal.ai 数字人任务失败: {sdata}")
        time.sleep(2.5)
    raise TimeoutError("fal.ai 数字人渲染超时")


def _generate_via_fal_avatar(
    audio_path: Path,
    out_mp4: Path,
    *,
    fal_key: str,
    mode: str = "fal_omnihuman",
    model_id: str = "fal-ai/bytedance/omnihuman",
    portrait_image_url_or_path: str = "",
    base_video_url_or_path: str = "",
) -> dict[str, Any]:
    """Generate a talking-head digital human video via fal.ai (OmniHuman or Sync Labs Lip-Sync)."""
    headers = {"Authorization": f"Key {fal_key.strip()}", "Content-Type": "application/json"}
    audio_url = _upload_to_fal_storage(audio_path, "audio/wav", fal_key.strip())

    if mode == "fal_lipsync":
        endpoint = model_id if "sync" in model_id else "fal-ai/sync-lipsync/v3"
        if not base_video_url_or_path:
            raise ValueError("fal.ai Sync Labs 唇形同步需要提供一段数字人参考底片路径或 URL")
        vid_in = (
            base_video_url_or_path
            if base_video_url_or_path.startswith("http")
            else _upload_to_fal_storage(Path(base_video_url_or_path), _guess_mime(base_video_url_or_path, "video/mp4"), fal_key.strip())
        )
        payload = {"video_url": vid_in, "audio_url": audio_url, "sync_mode": "cut_off"}
    else:
        endpoint = model_id or "fal-ai/bytedance/omnihuman"
        if not portrait_image_url_or_path:
            raise ValueError("fal.ai OmniHuman 数字人需要提供 1 张半身正脸参考图路径或 URL")
        img_in = (
            portrait_image_url_or_path
            if portrait_image_url_or_path.startswith("http")
            else _upload_to_fal_storage(Path(portrait_image_url_or_path), _guess_mime(portrait_image_url_or_path, "image/png"), fal_key.strip())
        )
        payload = {"image_url": img_in, "audio_url": audio_url}

    submit = httpx.post(f"https://queue.fal.run/{endpoint.lstrip('/')}", headers=headers, json=payload, timeout=30.0)
    submit.raise_for_status()
    result = _poll_fal_queue(submit.json(), {"Authorization": f"Key {fal_key.strip()}"})
    video_url = (result.get("video") or {}).get("url") or result.get("video_url")
    if not video_url:
        raise RuntimeError(f"fal.ai 数字人未返回视频链接: {result}")
    _download_binary(video_url, out_mp4)
    return {"provider": mode, "model": endpoint, "remote_url": video_url}


def _upload_heygen_audio_asset(audio_path: Path, api_key: str) -> str:
    """Upload a local WAV audio chunk to HeyGen Asset API and return audio_asset_id."""
    resp = httpx.post(
        "https://upload.heygen.com/v1/asset",
        headers={"X-Api-Key": api_key.strip(), "Content-Type": "audio/wav"},
        content=audio_path.read_bytes(),
        timeout=60.0,
    )
    resp.raise_for_status()
    data = resp.json().get("data") or {}
    asset_id = str(data.get("id") or data.get("asset_id") or "")
    if not asset_id:
        raise RuntimeError(f"HeyGen 音频上传未返回 asset_id: {resp.text[:200]}")
    return asset_id


def _generate_via_heygen(
    draft: ScriptDraft,
    out_mp4: Path,
    *,
    api_key: str,
    avatar_id: str,
    audio_path: Path | None = None,
    chunk_text: str = "",
    green_screen: bool = True,
) -> dict[str, Any]:
    """Generate a talking-head video via HeyGen API v2 using exact auditioned WAV audio (with 9:16 / 16:9 support)."""
    headers = {"X-Api-Key": api_key.strip(), "Content-Type": "application/json"}
    voice_cfg: dict[str, Any]
    voice_mode = "audio_asset"
    if audio_path and audio_path.exists():
        try:
            asset_id = _upload_heygen_audio_asset(audio_path, api_key)
            voice_cfg = {"type": "audio", "audio_asset_id": asset_id}
        except Exception:
            voice_mode = "text_fallback"
            fallback_txt = (chunk_text or " ".join(s.text.strip() for s in draft.segments)).strip()
            voice_cfg = {"type": "text", "input_text": fallback_txt}
    else:
        voice_mode = "text"
        fallback_txt = (chunk_text or " ".join(s.text.strip() for s in draft.segments)).strip()
        voice_cfg = {"type": "text", "input_text": fallback_txt}

    bg = {"type": "color", "value": "#00FF00"} if green_screen else {"type": "color", "value": "#0F172A"}
    dim = {"width": 1080, "height": 1920} if getattr(draft, "aspect", "9:16") == "9:16" else {"width": 1920, "height": 1080}
    body = {
        "video_inputs": [
            {
                "character": {"type": "avatar", "avatar_id": avatar_id.strip() or "Kristin_public_3_20240108", "avatar_style": "normal"},
                "voice": voice_cfg,
                "background": bg,
            }
        ],
        "dimension": dim,
    }
    resp = httpx.post("https://api.heygen.com/v2/video/generate", headers=headers, json=body, timeout=30.0)
    resp.raise_for_status()
    vid_id = (resp.json().get("data") or {}).get("video_id")
    if not vid_id:
        raise RuntimeError(f"HeyGen 未返回 video_id: {resp.text[:240]}")

    deadline = time.time() + 240.0
    video_url = ""
    while time.time() < deadline:
        st = httpx.get(f"https://api.heygen.com/v1/video_status.get?video_id={vid_id}", headers=headers, timeout=20.0)
        st.raise_for_status()
        sdata = st.json().get("data") or {}
        if sdata.get("status") == "completed" and sdata.get("video_url"):
            video_url = str(sdata["video_url"])
            break
        if sdata.get("status") == "failed":
            raise RuntimeError(f"HeyGen 渲染失败: {sdata}")
        time.sleep(3.0)
    if not video_url:
        raise TimeoutError("HeyGen 数字人渲染超时")
    _download_binary(video_url, out_mp4)
    return {
        "provider": "heygen",
        "video_id": vid_id,
        "remote_url": video_url,
        "green_screen": green_screen,
        "voice_mode": voice_mode,
        "dimension": dim,
    }


def _generate_local_demo_avatar(
    audio_path: Path,
    out_mp4: Path,
    *,
    green_screen: bool = True,
    duration_sec: float = 6.0,
    aspect: str = "9:16",
) -> dict[str, Any]:
    """Generate a clean zero-cost studio talking-head placeholder MP4 synced to the real WAV audio (9:16 or 16:9)."""
    bg_hex = "0x00FF00" if green_screen else "0x0F172A"
    if aspect == "9:16":
        size = "360x640"
        vf = (
            "drawbox=x=80:y=360:w=200:h=260:color=0x1E293B@1.0:t=fill,"
            "drawbox=x=120:y=165:w=120:h=160:color=0xE8B49A@1.0:t=fill,"
            "drawbox=x=160:y=275:w=40:h=12:color=0x9F1239@1.0:t=fill"
        )
    else:
        size = "640x360"
        vf = (
            "drawbox=x=230:y=220:w=180:h=140:color=0x1E293B@1.0:t=fill,"
            "drawbox=x=265:y=70:w=110:h=130:color=0xE8B49A@1.0:t=fill,"
            "drawbox=x=300:y=158:w=40:h=10:color=0x9F1239@1.0:t=fill"
        )
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-t",
            f"{max(1.5, duration_sec):.2f}",
            "-i",
            f"color=c={bg_hex}:s={size}:r=30",
            "-i",
            str(audio_path),
            "-vf",
            vf,
            "-shortest",
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            str(out_mp4),
        ],
        check=True,
    )
    return {"provider": "local_demo", "green_screen": green_screen, "note": "本地零费用数字人演练底片（支持直接绿幕抠像与 7 轨测试）"}


# ---------------- Reusable Digital Human Avatar Profile Library ----------------


def _profiles_path(workspace_dir: str | Path | None = None) -> Path:
    if workspace_dir:
        base = Path(workspace_dir).resolve()
    else:
        repo_root = Path(__file__).resolve().parents[2]
        base = Path(os.getenv("VIDEOLAB_WORKSPACE", str(repo_root / "output" / "videolab_workspace"))).resolve()
    base.mkdir(parents=True, exist_ok=True)
    return base / "avatar_profiles.json"


def list_avatar_profiles(workspace_dir: str | Path | None = None) -> list[dict[str, Any]]:
    p = _profiles_path(workspace_dir)
    if not p.exists():
        return []
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except Exception:
        return []


def save_avatar_profile(profile: dict[str, Any], workspace_dir: str | Path | None = None) -> dict[str, Any]:
    profiles = list_avatar_profiles(workspace_dir)
    pid = str(profile.get("profile_id") or f"avp_{uuid.uuid4().hex[:8]}")
    item = {
        "profile_id": pid,
        "name": str(profile.get("name") or "我的数字人分身").strip(),
        "provider": str(profile.get("provider") or "fal_omnihuman"),
        "portrait_image": str(profile.get("portrait_image") or "").strip(),
        "base_video": str(profile.get("base_video") or "").strip(),
        "heygen_avatar_id": str(profile.get("heygen_avatar_id") or "").strip(),
        "voice_id": str(profile.get("voice_id") or "").strip(),
        "green_screen": bool(profile.get("green_screen", True)),
        "updated_at": int(time.time()),
    }
    profiles = [x for x in profiles if x.get("profile_id") != pid]
    profiles.insert(0, item)
    _profiles_path(workspace_dir).write_text(json.dumps(profiles, ensure_ascii=False, indent=2), encoding="utf-8")
    return item


def delete_avatar_profile(profile_id: str, workspace_dir: str | Path | None = None) -> bool:
    profiles = list_avatar_profiles(workspace_dir)
    next_list = [x for x in profiles if x.get("profile_id") != profile_id]
    if len(next_list) == len(profiles):
        return False
    _profiles_path(workspace_dir).write_text(json.dumps(next_list, ensure_ascii=False, indent=2), encoding="utf-8")
    return True


# ---------------- Long-Audio Auto-Slicing (>25s) & Seamless FFmpeg Stitching ----------------


def _slice_audio_wav(src_wav: Path, dst_wav: Path, start_sec: float, duration_sec: float) -> Path:
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-v",
            "error",
            "-ss",
            f"{max(0.0, start_sec):.3f}",
            "-t",
            f"{max(0.4, duration_sec):.3f}",
            "-i",
            str(src_wav),
            "-ar",
            "48000",
            "-ac",
            "2",
            "-c:a",
            "pcm_s16le",
            str(dst_wav),
        ],
        check=True,
    )
    return dst_wav


def _plan_audio_chunks(audio_dur: float, max_chunk_sec: float = 25.0) -> list[tuple[float, float]]:
    """Split long audio (>max_chunk_sec) into safe <=max_chunk_sec chunks so fal.ai OmniHuman never truncates or drifts."""
    max_chunk = max(2.0, float(max_chunk_sec))
    if audio_dur <= max_chunk + 0.25:
        return [(0.0, round(audio_dur, 2))]
    chunks: list[tuple[float, float]] = []
    cur = 0.0
    while cur < audio_dur - 0.15:
        end = min(audio_dur, cur + max_chunk)
        # Avoid tiny tail chunk < 2s by merging into previous
        if audio_dur - end < 2.0 and end < audio_dur:
            end = audio_dur
        chunks.append((round(cur, 2), round(end, 2)))
        cur = end
    return chunks


def _concat_avatar_segments(segment_mp4s: list[Path], out_mp4: Path) -> Path:
    """Seamlessly stitch rendered avatar chunks into a uniform CFR 30fps / SAR 1:1 / 48kHz stereo MP4.
    Normalizes each chunk via filter_complex so minor cloud provider resolution/fps variations never glitch or drift.
    """
    if len(segment_mp4s) == 1:
        shutil.copy2(segment_mp4s[0], out_mp4)
        return out_mp4

    first_info = probe_media_real_duration(segment_mp4s[0])
    target_w = max(2, (int(first_info.width or 720) // 2) * 2)
    target_h = max(2, (int(first_info.height or 1280) // 2) * 2)

    inputs: list[str] = []
    fparts: list[str] = []
    concat_in: list[str] = []
    for idx, seg_p in enumerate(segment_mp4s):
        inputs.extend(["-i", str(seg_p.resolve())])
        fparts.append(
            f"[{idx}:v]scale={target_w}:{target_h}:force_original_aspect_ratio=decrease,"
            f"pad={target_w}:{target_h}:(ow-iw)/2:(oh-ih)/2,setsar=1,fps=30,format=yuv420p[v{idx}]"
        )
        fparts.append(
            f"[{idx}:a]aformat=sample_rates=48000:channel_layouts=stereo,asetpts=PTS-STARTPTS[a{idx}]"
        )
        concat_in.append(f"[v{idx}][a{idx}]")

    n = len(segment_mp4s)
    fparts.append(f"{''.join(concat_in)}concat=n={n}:v=1:a=1[vout][aout]")

    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-v",
            "error",
            *inputs,
            "-filter_complex",
            ";".join(fparts),
            "-map",
            "[vout]",
            "-map",
            "[aout]",
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-pix_fmt",
            "yuv420p",
            "-r",
            "30",
            "-c:a",
            "aac",
            "-ar",
            "48000",
            "-ac",
            "2",
            str(out_mp4),
        ],
        check=True,
    )
    return out_mp4


def _slice_chunk_text(draft: ScriptDraft, start_sec: float, end_sec: float) -> str:
    """Return spoken clauses overlapping [start_sec, end_sec] so text fallback never repeats the entire script."""
    matched: list[str] = []
    for item in draft.word_timestamps or []:
        s = float(item.get("start", 0.0))
        e = float(item.get("end", 0.0))
        mid = (s + e) / 2.0
        if start_sec <= mid <= end_sec + 0.05:
            txt = str(item.get("text", "")).strip()
            if txt:
                matched.append(txt)
    if matched:
        return "，".join(matched)
    return " ".join(s.text.strip() for s in draft.segments)


def _render_single_avatar_chunk(
    chunk_wav: Path,
    chunk_mp4: Path,
    *,
    draft: ScriptDraft,
    chosen: str,
    s: Any,
    portrait_image: str,
    base_video: str,
    heygen_avatar_id: str,
    use_green: bool,
    chunk_dur: float,
    chunk_text: str = "",
) -> tuple[dict[str, Any], str]:
    fallback_reason = ""
    aspect = getattr(draft, "aspect", "9:16")
    if chosen in ("fal_omnihuman", "fal_lipsync"):
        if s.fal_api_key.strip() and (portrait_image.strip() or base_video.strip()):
            try:
                mdl = s.fal_lipsync_model if chosen == "fal_lipsync" else s.fal_avatar_model
                meta = _generate_via_fal_avatar(
                    chunk_wav,
                    chunk_mp4,
                    fal_key=s.fal_api_key,
                    mode=chosen,
                    model_id=mdl,
                    portrait_image_url_or_path=portrait_image.strip(),
                    base_video_url_or_path=base_video.strip(),
                )
                return meta, ""
            except Exception as exc:
                fallback_reason = f"fal.ai 数字人调用失败，已平滑回退本地演练底片：{exc}"
                return _generate_local_demo_avatar(chunk_wav, chunk_mp4, green_screen=use_green, duration_sec=chunk_dur, aspect=aspect), fallback_reason
        missing = "FAL_KEY" if not s.fal_api_key.strip() else "参考人像照/底片"
        fallback_reason = f"未提供 {missing}，已生成本地演练数字人底片（填入后自动切 fal.ai 云端真身）"
        return _generate_local_demo_avatar(chunk_wav, chunk_mp4, green_screen=use_green, duration_sec=chunk_dur, aspect=aspect), fallback_reason
    if chosen == "heygen":
        if s.heygen_api_key.strip():
            try:
                meta = _generate_via_heygen(
                    draft,
                    chunk_mp4,
                    api_key=s.heygen_api_key,
                    avatar_id=heygen_avatar_id or s.heygen_avatar_id,
                    audio_path=chunk_wav,
                    chunk_text=chunk_text,
                    green_screen=use_green,
                )
                return meta, ""
            except Exception as exc:
                fallback_reason = f"HeyGen 调用失败，已平滑回退本地演练底片：{exc}"
                return _generate_local_demo_avatar(chunk_wav, chunk_mp4, green_screen=use_green, duration_sec=chunk_dur, aspect=aspect), fallback_reason
        fallback_reason = "未配置 HEYGEN_API_KEY，已生成本地演练数字人底片"
        return _generate_local_demo_avatar(chunk_wav, chunk_mp4, green_screen=use_green, duration_sec=chunk_dur, aspect=aspect), fallback_reason
    return _generate_local_demo_avatar(chunk_wav, chunk_mp4, green_screen=use_green, duration_sec=chunk_dur, aspect=aspect), ""


def _estimate_avatar_usd(provider: str, duration_sec: float) -> float:
    rates = {"fal_omnihuman": 0.05, "fal_lipsync": 0.03, "heygen": 0.08}
    return round(max(0.0, float(duration_sec)) * rates.get(provider, 0.0), 4)


def generate_digital_human_video(
    draft_id: str,
    *,
    provider: str = "auto",
    portrait_image: str = "",
    base_video: str = "",
    heygen_avatar_id: str = "",
    green_screen: bool | None = None,
    max_chunk_sec: float = 25.0,
    job_id: str = "",
    workspace_dir: str | Path | None = None,
) -> dict[str, Any]:
    """Generate Digital Human talking-head video with budget guard, automatic >25s chunk slicing, cancellation & cost ledger."""
    from .commercial_ops import (
        enforce_budget_guard,
        is_job_cancel_requested,
        record_cost_entry,
        update_job,
    )

    draft = load_draft(draft_id, workspace_dir=workspace_dir)
    if draft.status == "draft":
        raise ValueError("口播稿尚未终审通过，禁止启动数字人渲染（请先点「终审锁稿」）")
    if not draft.audio_path or not Path(draft.audio_path).exists():
        raise ValueError("请先完成第 3 步「合成干声并试听」，确认语音满意后再生成数字人")

    s = load_settings(workspace_dir)
    use_green = s.avatar_green_screen if green_screen is None else bool(green_screen)
    chosen = s.avatar_provider if provider == "auto" else provider
    out_dir = _avatar_out_dir(workspace_dir)
    out_mp4 = out_dir / f"{draft.draft_id}_avatar_v{draft.version}.mp4"
    audio_path = Path(draft.audio_path)
    audio_dur = max(1.5, draft.audio_duration_sec or probe_media_real_duration(audio_path).duration)

    est_usd = _estimate_avatar_usd(chosen, audio_dur)
    will_hit_cloud = (
        (chosen in ("fal_omnihuman", "fal_lipsync") and bool(s.fal_api_key.strip()) and bool(portrait_image.strip() or base_video.strip()))
        or (chosen == "heygen" and bool(s.heygen_api_key.strip()))
    )
    if will_hit_cloud and est_usd > 0:
        enforce_budget_guard(
            est_usd,
            daily_budget_usd=s.daily_budget_usd,
            max_single_job_usd=s.max_single_job_usd,
            workspace_dir=workspace_dir,
        )

    chunks = _plan_audio_chunks(audio_dur, max_chunk_sec=max_chunk_sec)
    jid = job_id or f"avjob_{uuid.uuid4().hex[:8]}"
    _AV_CTX.job_id = jid
    _AV_CTX.workspace_dir = workspace_dir
    try:
        return _generate_digital_human_core(
            draft, s, chosen, use_green, out_dir, out_mp4, audio_path, audio_dur, est_usd, chunks, jid,
            portrait_image, base_video, heygen_avatar_id, max_chunk_sec, workspace_dir,
        )
    except Exception as exc:
        if type(exc).__name__ != "JobCanceledError":
            try:
                cur = load_draft(draft_id, workspace_dir=workspace_dir)
                if cur.status == "avatar_rendering":
                    cur.status = "tts_ready"
                    cur.avatar_job = {**(cur.avatar_job or {}), "status": "failed", "error": str(exc), "current_step": f"渲染失败：{exc}"}
                    save_draft(cur, workspace_dir=workspace_dir)
            except Exception:
                pass
        raise
    finally:
        _AV_CTX.job_id = ""
        _AV_CTX.workspace_dir = None


def _generate_digital_human_core(
    draft, s, chosen, use_green, out_dir, out_mp4, audio_path, audio_dur, est_usd, chunks, jid,
    portrait_image, base_video, heygen_avatar_id, max_chunk_sec, workspace_dir,
) -> dict[str, Any]:
    from .commercial_ops import is_job_cancel_requested, record_cost_entry, update_job


    draft.status = "avatar_rendering"
    draft.avatar_job = {
        "job_id": jid,
        "status": "running",
        "provider": chosen,
        "progress": 10,
        "seg_done": 0,
        "seg_total": len(chunks),
        "current_step": f"正在准备 {len(chunks)} 段数字人驱动任务（单段≤{int(max_chunk_sec)}s 防嘴型漂移）",
        "started_at": int(time.time()),
        "portrait_image": portrait_image.strip(),
        "base_video": base_video.strip(),
        "heygen_avatar_id": heygen_avatar_id.strip(),
        "green_screen": use_green,
    }
    save_draft(draft, workspace_dir=workspace_dir)

    rendered_segments: list[dict[str, Any]] = []
    chunk_mp4s: list[Path] = []
    last_meta: dict[str, Any] = {}
    fallback_reason = ""

    for idx, (c_start, c_end) in enumerate(chunks):
        if is_job_cancel_requested(jid, workspace_dir=workspace_dir):
            draft.status = "tts_ready"
            draft.avatar_job.update({"status": "canceled", "current_step": f"任务已在第 {idx + 1}/{len(chunks)} 段前取消，未继续扣费"})
            save_draft(draft, workspace_dir=workspace_dir)
            update_job(jid, status="canceled", step=draft.avatar_job["current_step"], workspace_dir=workspace_dir)
            return {"draft": draft.model_dump(), "status": "canceled", "segment_count": len(rendered_segments)}

        c_dur = max(0.5, round(c_end - c_start, 2))
        c_text = _slice_chunk_text(draft, c_start, c_end)
        chunk_wav = audio_path if len(chunks) == 1 else _slice_audio_wav(
            audio_path, out_dir / f"{draft.draft_id}_chunk_{idx}.wav", c_start, c_dur
        )
        chunk_mp4 = out_dir / f"{draft.draft_id}_chunk_{idx}_v{draft.version}.mp4"
        pct = min(90, 15 + int((idx / max(1, len(chunks))) * 70))
        step_msg = f"正在驱动第 {idx + 1}/{len(chunks)} 段 ({c_start:.1f}s–{c_end:.1f}s)..."
        draft.avatar_job.update({"progress": pct, "seg_done": idx, "current_step": step_msg})
        save_draft(draft, workspace_dir=workspace_dir)
        update_job(jid, progress=pct, step=step_msg, workspace_dir=workspace_dir)

        meta, fb = _render_single_avatar_chunk(
            chunk_wav,
            chunk_mp4,
            draft=draft,
            chosen=chosen,
            s=s,
            portrait_image=portrait_image,
            base_video=base_video,
            heygen_avatar_id=heygen_avatar_id,
            use_green=use_green,
            chunk_dur=c_dur,
            chunk_text=c_text,
        )
        last_meta = meta
        if fb and not fallback_reason:
            fallback_reason = fb
        chunk_mp4s.append(chunk_mp4)
        rendered_segments.append(
            {
                "seg_index": idx,
                "start": c_start,
                "end": c_end,
                "duration_sec": c_dur,
                "chunk_text": c_text,
                "audio_path": str(chunk_wav),
                "video_path": str(chunk_mp4),
                "provider": str(meta.get("provider", chosen)),
                "status": "completed",
            }
        )

    draft.avatar_job.update({"progress": 94, "seg_done": len(chunks), "current_step": "正在无损拼接各段数字人成片..."})
    save_draft(draft, workspace_dir=workspace_dir)
    update_job(jid, progress=94, step="正在无损拼接各段数字人成片...", workspace_dir=workspace_dir)
    _concat_avatar_segments(chunk_mp4s, out_mp4)

    vinfo = probe_media_real_duration(out_mp4)
    draft.avatar_video_path = str(out_mp4)
    draft.avatar_provider = str(last_meta.get("provider", chosen))
    draft.avatar_green_screen = use_green
    draft.avatar_segments = rendered_segments
    draft.status = "avatar_ready"
    draft.avatar_job = {
        **draft.avatar_job,
        "status": "completed",
        "provider": draft.avatar_provider,
        "progress": 100,
        "seg_done": len(chunks),
        "seg_total": len(chunks),
        "current_step": f"已完成全部 {len(chunks)} 段渲染与拼接 ({round(vinfo.duration, 2)}s)",
        "duration_sec": round(vinfo.duration, 2),
        "fallback_reason": fallback_reason,
    }
    if draft.avatar_provider.startswith("fal") and "fal-ugc" not in draft.skills_used:
        draft.skills_used.append("fal-ugc")
    elif draft.avatar_provider == "heygen" and "heygen-video" not in draft.skills_used:
        draft.skills_used.append("heygen-video")
    save_draft(draft, workspace_dir=workspace_dir)

    actual_usd = _estimate_avatar_usd(draft.avatar_provider, vinfo.duration) if draft.avatar_provider != "local_demo" else 0.0
    record_cost_entry(
        provider=draft.avatar_provider,
        operation="avatar_generate",
        est_usd=est_usd,
        actual_usd=actual_usd,
        duration_sec=vinfo.duration,
        draft_id=draft.draft_id,
        note=f"{len(chunks)} chunks · {getattr(draft, 'aspect', '9:16')}",
        workspace_dir=workspace_dir,
    )
    update_job(jid, status="completed", progress=100, step=draft.avatar_job["current_step"], workspace_dir=workspace_dir)

    return {
        "draft": draft.model_dump(),
        "avatar_video_path": str(out_mp4),
        "duration_sec": round(vinfo.duration, 2),
        "provider_used": draft.avatar_provider,
        "green_screen": use_green,
        "segment_count": len(rendered_segments),
        "avatar_segments": rendered_segments,
        "meta": last_meta,
        "fallback_reason": fallback_reason,
    }


def start_avatar_job_async(
    draft_id: str,
    *,
    provider: str = "auto",
    portrait_image: str = "",
    base_video: str = "",
    heygen_avatar_id: str = "",
    green_screen: bool | None = None,
    max_chunk_sec: float = 25.0,
    workspace_dir: str | Path | None = None,
) -> dict[str, Any]:
    """Launch Digital Human generation in a tracked, idempotent background worker (prevents double-spend)."""
    from .commercial_ops import (
        acquire_avatar_draft_lock,
        create_job,
        ensure_recovered_once,
        release_avatar_draft_lock,
        update_job,
    )

    ensure_recovered_once(workspace_dir)
    draft = load_draft(draft_id, workspace_dir=workspace_dir)
    if draft.status == "draft":
        raise ValueError("口播稿尚未终审通过，禁止启动数字人渲染（请先点「终审锁稿」）")
    if not draft.audio_path or not Path(draft.audio_path).exists():
        raise ValueError("请先完成第 3 步「合成干声并试听」，确认语音满意后再生成数字人")

    # Anti-double-spend idempotency lock: never spawn two parallel paid jobs for the same draft!
    if not acquire_avatar_draft_lock(draft_id):
        existing_jid = str((draft.avatar_job or {}).get("job_id") or "")
        return {
            "job_id": existing_jid,
            "status": "running",
            "already_running": True,
            "message": "该草稿已有数字人任务正在后台运行中，已自动拦截重复提交防止双倍扣费",
            "draft": draft.model_dump(),
        }

    jid = f"avjob_{uuid.uuid4().hex[:8]}"
    try:
        create_job(kind="avatar", target_id=draft_id, step="任务已提交后台队列，正在启动数字人驱动...", workspace_dir=workspace_dir, job_id=jid)
    except BaseException:
        release_avatar_draft_lock(draft_id)
        raise

    draft.status = "avatar_rendering"
    draft.avatar_job = {
        "job_id": jid,
        "status": "running",
        "provider": provider,
        "progress": 5,
        "seg_done": 0,
        "seg_total": 1,
        "current_step": "任务已提交后台队列，正在启动数字人驱动...",
        "started_at": int(time.time()),
    }
    try:
        save_draft(draft, workspace_dir=workspace_dir)
    except BaseException:
        release_avatar_draft_lock(draft_id)
        raise

    def _worker() -> None:
        try:
            generate_digital_human_video(
                draft_id,
                provider=provider,
                portrait_image=portrait_image,
                base_video=base_video,
                heygen_avatar_id=heygen_avatar_id,
                green_screen=green_screen,
                max_chunk_sec=max_chunk_sec,
                job_id=jid,
                workspace_dir=workspace_dir,
            )
        except Exception as exc:
            update_job(jid, status="failed", error=str(exc), step=f"渲染失败：{exc}", workspace_dir=workspace_dir)
            try:
                cur = load_draft(draft_id, workspace_dir=workspace_dir)
                cur.status = "tts_ready"
                cur.avatar_job = {
                    **cur.avatar_job,
                    "job_id": jid,
                    "status": "failed",
                    "error": str(exc),
                    "current_step": f"渲染失败：{exc}",
                }
                save_draft(cur, workspace_dir=workspace_dir)
            except Exception:
                pass
        finally:
            release_avatar_draft_lock(draft_id)

    t = threading.Thread(target=_worker, name=f"videolab-{jid}", daemon=True)
    try:
        t.start()
    except BaseException:
        release_avatar_draft_lock(draft_id)
        raise
    return {"job_id": jid, "status": "running", "already_running": False, "draft": draft.model_dump()}


def cancel_avatar_job(draft_id: str, workspace_dir: str | Path | None = None) -> dict[str, Any]:
    """Request safe cancellation of an active avatar job (stops before next chunk to save credits)."""
    from .commercial_ops import is_avatar_draft_running, request_cancel_job

    draft = load_draft(draft_id, workspace_dir=workspace_dir)
    jid = str((draft.avatar_job or {}).get("job_id") or "")
    if jid:
        request_cancel_job(jid, workspace_dir=workspace_dir)
    if not is_avatar_draft_running(draft_id) and draft.status == "avatar_rendering":
        draft.status = "tts_ready"
        draft.avatar_job = {**draft.avatar_job, "status": "canceled", "current_step": "任务已取消并释放锁"}
        save_draft(draft, workspace_dir=workspace_dir)
    return {"draft_id": draft_id, "job_id": jid, "cancel_requested": True, "draft": draft.model_dump()}


def get_avatar_job_status(draft_id: str, workspace_dir: str | Path | None = None) -> dict[str, Any]:
    """Read persisted async Digital Human job progress (survives browser refresh & recovers stale restart locks)."""
    from .commercial_ops import ensure_recovered_once

    ensure_recovered_once(workspace_dir)
    draft = load_draft(draft_id, workspace_dir=workspace_dir)
    job = draft.avatar_job or {}
    return {
        "draft_id": draft.draft_id,
        "job_id": str(job.get("job_id") or ""),
        "draft_status": draft.status,
        "status": job.get("status", "completed" if draft.avatar_video_path else "idle"),
        "progress": int(job.get("progress", 100 if draft.avatar_video_path else 0)),
        "seg_done": int(job.get("seg_done", len(draft.avatar_segments))),
        "seg_total": int(job.get("seg_total", max(1, len(draft.avatar_segments)))),
        "current_step": str(job.get("current_step", "")),
        "error": str(job.get("error", "")),
        "fallback_reason": str(job.get("fallback_reason", "")),
        "avatar_url": f"/api/videolab/script/{draft_id}/media/avatar" if draft.avatar_video_path else "",
        "avatar_segments": draft.avatar_segments,
        "draft": draft.model_dump(),
    }


def rerender_avatar_segment(
    draft_id: str,
    seg_index: int,
    *,
    provider: str = "auto",
    portrait_image: str = "",
    base_video: str = "",
    heygen_avatar_id: str = "",
    green_screen: bool | None = None,
    workspace_dir: str | Path | None = None,
) -> dict[str, Any]:
    """Re-render ONLY a single avatar chunk (e.g., if lip-sync glitched) and re-stitch master MP4 without re-billing other chunks."""
    draft = load_draft(draft_id, workspace_dir=workspace_dir)
    if not draft.avatar_segments or seg_index < 0 or seg_index >= len(draft.avatar_segments):
        raise ValueError(f"找不到数字人分段索引: {seg_index}")

    s = load_settings(workspace_dir)
    seg = draft.avatar_segments[seg_index]
    chunk_wav = Path(seg["audio_path"])
    if not chunk_wav.exists():
        raise FileNotFoundError(f"分段音频不存在: {chunk_wav}")

    out_dir = _avatar_out_dir(workspace_dir)
    use_green = draft.avatar_green_screen if green_screen is None else bool(green_screen)
    chosen = (draft.avatar_provider or s.avatar_provider) if provider == "auto" else provider
    p_img = portrait_image or str(draft.avatar_job.get("portrait_image", ""))
    b_vid = base_video or str(draft.avatar_job.get("base_video", ""))
    hg_id = heygen_avatar_id or str(draft.avatar_job.get("heygen_avatar_id", ""))

    new_chunk_mp4 = out_dir / f"{draft.draft_id}_chunk_{seg_index}_retry_{int(time.time())}.mp4"
    from .commercial_ops import enforce_budget_guard, record_cost_entry

    seg_dur = float(seg.get("duration_sec", 5.0))
    seg_est = _estimate_avatar_usd(chosen, seg_dur)
    cloud = (chosen in ("fal_omnihuman", "fal_lipsync") and bool(s.fal_api_key.strip())) or (chosen == "heygen" and bool(s.heygen_api_key.strip()))
    if cloud and seg_est > 0:
        enforce_budget_guard(seg_est, daily_budget_usd=s.daily_budget_usd, max_single_job_usd=s.max_single_job_usd, workspace_dir=workspace_dir)
    meta, fb = _render_single_avatar_chunk(
        chunk_wav,
        new_chunk_mp4,
        draft=draft,
        chosen=chosen,
        s=s,
        portrait_image=p_img,
        base_video=b_vid,
        heygen_avatar_id=hg_id,
        use_green=use_green,
        chunk_dur=float(seg.get("duration_sec", 5.0)),
        chunk_text=str(seg.get("chunk_text", "")),
    )
    if cloud and seg_est > 0:
        record_cost_entry(
            provider=str(meta.get("provider", chosen)), operation="avatar_rerender_segment", est_usd=seg_est,
            actual_usd=seg_est if str(meta.get("provider", chosen)) != "local_demo" else 0.0,
            duration_sec=seg_dur, draft_id=draft.draft_id, note=f"segment {seg_index}", workspace_dir=workspace_dir,
        )
    seg["video_path"] = str(new_chunk_mp4)
    seg["provider"] = str(meta.get("provider", chosen))
    seg["rerendered_at"] = int(time.time())

    out_mp4 = out_dir / f"{draft.draft_id}_avatar_v{draft.version}.mp4"
    _concat_avatar_segments([Path(x["video_path"]) for x in draft.avatar_segments], out_mp4)
    vinfo = probe_media_real_duration(out_mp4)
    draft.avatar_video_path = str(out_mp4)
    draft.avatar_job = {
        **draft.avatar_job,
        "status": "completed",
        "progress": 100,
        "current_step": f"已单段重跑第 {seg_index + 1} 段并重新无损拼接 ({round(vinfo.duration, 2)}s)",
        "fallback_reason": fb,
    }
    save_draft(draft, workspace_dir=workspace_dir)
    return {
        "draft": draft.model_dump(),
        "seg_index": seg_index,
        "avatar_video_path": str(out_mp4),
        "avatar_url": f"/api/videolab/script/{draft_id}/media/avatar",
        "fallback_reason": fb,
    }


def bridge_draft_to_videolab_project(
    draft_id: str,
    *,
    projects_root: str | Path,
    style_preset: StylePresetId = "magazine_collage",
    aspect: str = "",
    workspace_dir: str | Path | None = None,
) -> dict[str, Any]:
    """One-click bridge: inject Digital Human MP4 (V1), clean TTS WAV (A1), true VP9-Alpha matte (for green-screen),
    and aligned script beats into VideoLab 7-Track NLE with full 9:16 vertical / 16:9 landscape support.
    """
    from .matting import _normalize_to_vp9_alpha, _probe_has_alpha

    draft = load_draft(draft_id, workspace_dir=workspace_dir)
    if not draft.avatar_video_path or not Path(draft.avatar_video_path).exists():
        raise ValueError("尚未生成数字人口播视频，请先完成第 4 步")

    eff_aspect = aspect if aspect in ("9:16", "16:9") else getattr(draft, "aspect", "9:16")
    proj_w, proj_h = (1080, 1920) if eff_aspect == "9:16" else (1920, 1080)

    avatar_mp4 = Path(draft.avatar_video_path)
    audio_wav = Path(draft.audio_path) if draft.audio_path and Path(draft.audio_path).exists() else None
    vinfo = probe_media_real_duration(avatar_mp4)
    total_dur = max(2.0, vinfo.duration)

    # P0-1: Ensure true alpha channel (VP9-Alpha WebM) — NEVER set speaker_has_alpha=True on an opaque MP4!
    alpha_video_path = ""
    has_real_alpha = False
    needs_cloud_matting = False
    if _probe_has_alpha(avatar_mp4):
        alpha_video_path = str(avatar_mp4)
        has_real_alpha = True
    elif draft.avatar_green_screen and draft.avatar_provider in ("heygen", "local_demo"):
        alpha_webm = avatar_mp4.with_name(f"{avatar_mp4.stem}_alpha.webm")
        try:
            _normalize_to_vp9_alpha(avatar_mp4, alpha_webm, bg_color_hex="0x00FF00")
            if alpha_webm.exists() and _probe_has_alpha(alpha_webm):
                alpha_video_path = str(alpha_webm)
                has_real_alpha = True
        except Exception:
            has_real_alpha = False
            needs_cloud_matting = True
    else:
        # fal_omnihuman / fal_lipsync preserve reference portrait backdrop unless matted
        needs_cloud_matting = True

    eng = MultiTrackEngine(projects_root)
    proj = eng.create_project(
        name=draft.title or draft.idea[:28],
        width=proj_w,
        height=proj_h,
        fps=30,
        style_preset=style_preset,
    )

    # 1. V1: Digital Human presenter video (muted=True when clean A1 dry vocal is present)
    eng.add_clip(
        proj,
        "V1",
        name=f"数字人口播 ({draft.avatar_provider})",
        media_type="video",
        source_path=str(avatar_mp4),
        start_sec=0.0,
        duration_sec=total_dur,
        muted=bool(audio_wav),
        metadata={
            "avatar_provider": draft.avatar_provider,
            "green_screen": draft.avatar_green_screen,
            "alpha_video_path": alpha_video_path,
            "has_real_alpha": has_real_alpha,
        },
    )

    # 2. A1: Pristine dry vocal WAV directly from audited TTS step
    if audio_wav:
        eng.add_clip(
            proj,
            "A1",
            name=f"定版干声 ({draft.audio_provider})",
            media_type="audio",
            source_path=str(audio_wav),
            start_sec=0.0,
            duration_sec=total_dur,
            volume=1.0,
        )

    # 3. Compile approved segments -> PlanningRows + V2/V3/V4/A2 clips
    from .director_pro import build_structured_scene_data

    weights = [max(1.0, s.est_duration_sec or 2.0) for s in draft.segments]
    total_w = sum(weights) or 1.0
    cursor = 0.0
    rows: list[PlanningRow] = []
    is_portrait = proj_h > proj_w
    all_tags = [s.keyword for s in draft.segments if s.keyword][:4]

    # Collect 25s avatar chunk seam timestamps so we automatically cover splice boundaries
    seam_times = [
        float(av_s.get("end", 0.0))
        for av_s in (draft.avatar_segments or [])[:-1]
        if float(av_s.get("end", 0.0)) > 0.5
    ]

    # Pre-index word_timestamps for real millisecond alignment
    wts = [w for w in (draft.word_timestamps or []) if isinstance(w, dict)]
    wt_cursor = 0

    sfx_dir = Path(proj.workspace_dir) / "sfx"
    sfx_dir.mkdir(exist_ok=True)
    sfx_bank = generate_pro_sfx_bank(sfx_dir)
    pop_wav = sfx_bank.get("pop") or next(iter(sfx_bank.values()))

    for idx, (seg, w) in enumerate(zip(draft.segments, weights)):
        seg_dur = total_dur * (w / total_w)
        fallback_s0 = round(cursor, 2)
        fallback_s1 = round(total_dur if idx == len(draft.segments) - 1 else min(total_dur, cursor + seg_dur), 2)

        # Align segment boundaries & keyword trigger_time against real word_timestamps when available
        matched_wts: list[dict[str, Any]] = []
        if wts:
            # Exact segment-level alignment when TTS emitted 1 timestamp entry per segment
            if len(wts) == len(draft.segments):
                matched_wts = [wts[idx]]
            else:
                seg_clean = seg.text.replace(" ", "")
                acc = ""
                scan = wt_cursor
                while scan < len(wts) and len(acc) < max(4, int(len(seg_clean) * 0.85)):
                    tok = str(wts[scan].get("word") or wts[scan].get("text") or "").strip()
                    matched_wts.append(wts[scan])
                    acc += tok.replace(" ", "")
                    scan += 1
                if matched_wts:
                    wt_cursor = scan

        if matched_wts:
            s0 = round(max(0.0, float(matched_wts[0].get("start", fallback_s0))), 2)
            s1 = round(min(total_dur, float(matched_wts[-1].get("end", fallback_s1))), 2)
            if s1 <= s0 + 0.25:
                s0, s1 = fallback_s0, fallback_s1
            if idx == len(draft.segments) - 1 and abs(total_dur - s1) < 1.2:
                s1 = round(total_dur, 2)
        else:
            s0, s1 = fallback_s0, fallback_s1

        # Locate exact millisecond trigger_time for seg.keyword
        kw = (seg.keyword or "").strip()
        trigger_t = round(s0 + min(0.55, (s1 - s0) * 0.28), 2)
        if kw and matched_wts:
            found_kw = False
            for m in matched_wts:
                mtok = str(m.get("word") or m.get("text") or "")
                if kw in mtok:
                    ms0 = float(m.get("start", s0))
                    ms1 = float(m.get("end", s1))
                    pos = mtok.find(kw)
                    frac = pos / max(1, len(mtok))
                    trigger_t = round(min(s1 - 0.1, max(s0, ms0 + (ms1 - ms0) * frac)), 2)
                    found_kw = True
                    break
            if not found_kw and seg.text and kw in seg.text:
                frac = seg.text.find(kw) / max(1, len(seg.text))
                trigger_t = round(min(s1 - 0.1, max(s0, s0 + (s1 - s0) * frac)), 2)
        elif kw and seg.text and kw in seg.text:
            frac = seg.text.find(kw) / max(1, len(seg.text))
            trigger_t = round(min(s1 - 0.1, max(s0, s0 + (s1 - s0) * frac)), 2)

        # Build word-level timing array for kinetic subtitles
        seg_words: list[dict[str, Any]] = []
        if len(matched_wts) > 1:
            for m in matched_wts:
                wtxt = str(m.get("word") or m.get("text") or "").strip()
                if wtxt:
                    seg_words.append(
                        {
                            "word": wtxt,
                            "start": round(float(m.get("start", s0)), 3),
                            "end": round(float(m.get("end", s1)), 3),
                        }
                    )

        comp = _ROLE_COMPONENTS.get(seg.role, "chapter_impact")
        if seg.role == "cta":
            comp = "outro_cta"
        roll_type = "A-roll" if seg.role in ("hook", "cta") else ("Split" if comp == "vs_split" else "B-roll")
        if comp in ("chapter_impact",):
            layout = "hidden"
        elif seg.role == "hook" or comp == "behind_head":
            layout = "fullscreen"
        elif is_portrait:
            layout = "split"
        else:
            layout = "pip_bottom_left"

        # Seam coverage: detect if this scene touches a 25s avatar chunk splice boundary
        seam_hit = any((s0 - 0.6) <= st <= (s1 + 0.35) for st in seam_times)
        if seam_hit and layout == "fullscreen":
            layout = "split" if is_portrait else "pip_bottom_left"

        row_title = f"{seg.label} · {seg.keyword or draft.title[:10]}" if seg.keyword else (seg.label or draft.title[:16])
        row_data = build_structured_scene_data(
            comp,  # type: ignore[arg-type]
            seg.text,
            row_title,
            seg.keyword or seg.label,
            idx,
            topic_title=draft.title or draft.idea[:18],
            role=seg.role,
            visual_cue=seg.visual_cue or seg.label,
            tags=all_tags,
            words=seg_words or None,
        )
        row_data["label"] = seg.label
        row_data["green_screen"] = draft.avatar_green_screen
        if seam_hit:
            row_data["seam_cover"] = True
            row_data["punch_in"] = True
        elif idx % 2 == 1:
            row_data["punch_in"] = True

        spk_shape = (
            ("cutout" if has_real_alpha else "full")
            if layout == "fullscreen"
            else ("cutout" if has_real_alpha else "rounded")
        )
        rows.append(
            PlanningRow(
                row_id=idx + 1,
                start=s0,
                end=s1,
                trigger_word=seg.keyword or seg.label,
                trigger_time=trigger_t,
                roll_type=roll_type,  # type: ignore[arg-type]
                component_type=comp,  # type: ignore[arg-type]
                speaker_layout=layout,  # type: ignore[arg-type]
                speaker_shape=spk_shape,  # type: ignore[arg-type]
                title=row_title,
                subtitle=seg.text,
                visual_action=seg.visual_cue or seg.label,
                sticker_text=seg.keyword or seg.label,
                sfx="slam" if idx % 2 == 0 else "pop",
                transition_in="zoom_punch" if seam_hit else ("slam" if idx == 0 else "zoom_punch"),
                auto_snapped=True,
                data=row_data,
            )
        )

        # V2 motion / scene overlay
        eng.add_clip(
            proj,
            "V2",
            name=f"{comp} · {seg.keyword or seg.label}",
            media_type="motion",
            start_sec=s0,
            duration_sec=max(0.5, s1 - s0),
            rect={"x": 0.0, "y": -0.22 if is_portrait else 0.0, "width": 0.92 if is_portrait else 0.74, "height": 0.44 if is_portrait else 0.56},
            metadata={"component_type": comp, "title": seg.keyword or seg.label, "subtitle": seg.text, "visual_cue": seg.visual_cue},
        )
        # V3 sticker in chest-right safe zone (never occludes centered speaker face)
        eng.add_clip(
            proj,
            "V3",
            name=f"红章 · {seg.keyword or seg.label}",
            media_type="sticker",
            start_sec=trigger_t,
            duration_sec=min(2.2, max(0.6, s1 - trigger_t)),
            rect={"x": 0.28, "y": 0.22, "width": 0.22, "height": 0.14},
            metadata={"anchor": "chest_right", "text": seg.keyword or seg.label},
        )
        # A2 beat SFX
        eng.add_clip(
            proj,
            "A2",
            name=f"卡点音效 · {seg.keyword or seg.label}",
            media_type="audio",
            source_path=str(pop_wav),
            start_sec=trigger_t,
            duration_sec=0.35,
            volume=0.85,
        )
        cursor = s1

    # 4. V4: Sentence-level aligned subtitles from rows (avoids 0.4s per-word collision drift!)
    for r in rows:
        sub_txt = (r.subtitle or "").strip()
        if not sub_txt:
            continue
        eng.add_clip(
            proj,
            "V4",
            name=sub_txt[:30],
            media_type="title",
            start_sec=float(r.start),
            duration_sec=max(0.2, float(r.end) - float(r.start)),
            rect={"x": 0.0, "y": 0.30 if is_portrait else 0.38, "width": 0.85, "height": 0.12},
            metadata={"text": sub_txt, "kind": "subtitle", "row_id": r.row_id},
        )

    # 5. A3: Auto-ducked procedural BGM
    bgm_wav = generate_procedural_bgm("lofi_focus", Path(proj.workspace_dir) / "bgm_auto.wav", duration_sec=total_dur)
    eng.add_clip(
        proj,
        "A3",
        name="自动避让 BGM (Sidechain -14dB)",
        media_type="audio",
        source_path=str(bgm_wav),
        start_sec=0.0,
        duration_sec=total_dur,
        volume=0.22,
        allow_loop=True,
        metadata={"bgm_mood": "lofi_focus", "loop": True},
    )

    eng.save_project(proj)
    table = VisualPlanningTable(
        title=draft.title or draft.idea[:24],
        fps=30,
        width=proj_w,
        height=proj_h,
        duration_sec=round(total_dur, 2),
        style_preset=style_preset,
        speaker_has_alpha=has_real_alpha,
        speaker_src=alpha_video_path or str(avatar_mp4),
        raw_speaker_src=str(avatar_mp4),
        audio_src=str(audio_wav) if audio_wav else "",
        bgm_mood="lofi_focus",
        rows=rows,
    )

    draft.imported_project_id = proj.project_id
    draft.status = "nle_imported"
    save_draft(draft, workspace_dir=workspace_dir)

    return {
        "project": proj.model_dump(),
        "planning_table": table.model_dump(),
        "draft": draft.model_dump(),
        "bridged_media": {
            "draft_id": draft.draft_id,
            "avatar_url": f"/api/videolab/script/{draft.draft_id}/media/avatar",
            "audio_url": f"/api/videolab/script/{draft.draft_id}/media/audio" if audio_wav else "",
            "avatar_video_path": str(avatar_mp4),
            "alpha_video_path": alpha_video_path,
            "has_real_alpha": has_real_alpha,
            "needs_cloud_matting": needs_cloud_matting,
            "audio_path": str(audio_wav) if audio_wav else "",
            "green_screen": draft.avatar_green_screen,
            "waveform": draft.audio_waveform or [],
        },
    }
