"""Video Portrait Matting ("字在人后" Alpha Layer) & Dynamic Face Safe-Zone Detection.

Supports BOTH Cloud GPU Matting APIs (for hair-level accuracy on laptops without a local GPU)
and CPU-friendly local fallbacks:
Cloud Providers (configured in Settings Center):
1. fal_bria      — fal.ai Bria VRMBG 3.0 (~$0.0033/s, talking-head tuned)
2. replicate_rvm — Replicate Robust Video Matting (RVM)
3. custom_http   — Any self-hosted or 3rd-party HTTP matting endpoint (returns transparent WebM/MOV,
                   grayscale alpha matte, or green-screen MP4; auto-normalized to VP9-Alpha)
Segment-Only Cost Saver:
- Pass `start_sec` / `end_sec` or use `matte_behind_head_segments()` to only upload the 10-15s
  of `BehindHead` segments rather than the entire video, cutting API cost & latency by 75%+.
Local Fallbacks (zero-lock-in):
1. mediapipe / rembg / local ONNX portrait segmentation
2. FFmpeg chromakey (green/blue studio backdrop)
3. Built-in zero-dependency soft foreground portrait matte + temporal EMA smoothing -> VP9-Alpha
"""

from __future__ import annotations

import base64
import json
import os
import re
import shutil
import subprocess

_SUBPROC_FLAGS = getattr(subprocess, 'CREATE_NO_WINDOW', 0) if os.name == 'nt' else 0
import tempfile
import time
from pathlib import Path
from typing import Any, Literal

import httpx
import numpy as np
from PIL import Image, ImageFilter

from .settings import load_settings
from .timeline import probe_media_real_duration

MattingQuality = Literal["fast", "high"]
MattingEngine = Literal["auto", "rembg", "mediapipe", "onnx", "chromakey", "soft_portrait"]
MattingProvider = Literal["auto", "fal_bria", "replicate_rvm", "custom_http", "local"]


def _probe_has_alpha(video_path: Path) -> bool:
    """Return True if ffprobe detects an alpha pixel format or WebM alpha_mode=1 tag."""
    try:
        res = subprocess.run(
            [
                "ffprobe",
                "-v",
                "error",
                "-select_streams",
                "v:0",
                "-show_entries",
                "stream=pix_fmt:stream_tags=alpha_mode",
                "-of",
                "json",
                str(video_path),
            ],
            capture_output=True,
            text=True,
            check=True,
            creationflags=_SUBPROC_FLAGS,
        )
        streams = json.loads(res.stdout or "{}").get("streams") or []
        if not streams:
            return False
        st = streams[0]
        pix = str(st.get("pix_fmt", "")).lower()
        tags_ci = {str(k).lower(): str(v) for k, v in (st.get("tags") or {}).items()}
        alpha_tag = tags_ci.get("alpha_mode", "")
        return alpha_tag == "1" or any(tok in pix for tok in ("yuva", "rgba", "argb", "bgra", "abgr", "gbra"))
    except Exception:
        return False


def _normalize_hex_color(value: str, default: str = "0x00FF00") -> str:
    """Validate a 6-digit hex colour (with optional #/0x prefix) -> ffmpeg '0xRRGGBB'. Prevents filter injection."""
    v = str(value or "").strip()
    m = re.fullmatch(r"(?:#|0[xX])?([0-9A-Fa-f]{6})", v)
    if not m:
        if not v:
            return default
        raise ValueError("bg_color_hex 必须是 6 位十六进制颜色（如 #00FF00）")
    return "0x" + m.group(1).upper()


def _probe_display_size(path: Path, fallback_w: int, fallback_h: int) -> tuple[int, int]:
    """Return display (rotation-aware) width/height, e.g. portrait iPhone MOV with rotate=-90 metadata."""
    try:
        res = subprocess.run(
            ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_streams", "-of", "json", str(path)],
            capture_output=True, text=True, check=True, timeout=30, creationflags=_SUBPROC_FLAGS,
        )
        st = (json.loads(res.stdout or "{}").get("streams") or [{}])[0]
        w, h = int(st.get("width") or 0), int(st.get("height") or 0)
        if w <= 0 or h <= 0:
            return fallback_w, fallback_h
        rot = 0.0
        try:
            rot = float((st.get("tags") or {}).get("rotate", 0) or 0)
        except (TypeError, ValueError):
            rot = 0.0
        for sd in st.get("side_data_list") or []:
            if isinstance(sd, dict) and "rotation" in sd:
                try:
                    rot = float(sd["rotation"])
                except (TypeError, ValueError):
                    pass
        if int(round(abs(rot))) % 180 == 90:
            w, h = h, w
        return w, h
    except Exception:
        return fallback_w, fallback_h


def _slice_segment(src: Path, dst: Path, start_sec: float, end_sec: float) -> Path:
    """Slice [start_sec, end_sec] into an MP4 segment so cloud matting only bills the required window."""
    dur = max(0.2, float(end_sec) - max(0.0, float(start_sec)))
    cmd = [
        "ffmpeg",
        "-y",
        "-v",
        "error",
        "-ss",
        f"{max(0.0, start_sec):.3f}",
        "-t",
        f"{dur:.3f}",
        "-i",
        str(src),
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        "20",
        "-pix_fmt",
        "yuv420p",
        "-an",
        str(dst),
    ]
    subprocess.run(cmd, check=True, creationflags=_SUBPROC_FLAGS)
    return dst


def _normalize_to_vp9_alpha(
    cloud_output: Path,
    out_webm: Path,
    *,
    orig_clip: Path | None = None,
    mode: str = "auto",
    bg_color_hex: str = "0x00FF00",
) -> Path:
    """Normalize any cloud matting output (transparent WebM/MOV, grayscale matte, or green-screen MP4)
    into a standard Remotion-compatible WebM VP9-Alpha (`alpha_mode=1`) file.
    """
    out_webm.parent.mkdir(parents=True, exist_ok=True)
    detected_alpha = _probe_has_alpha(cloud_output)

    if mode == "matte" and orig_clip and orig_clip.exists():
        # Combine original RGB clip with returned grayscale matte video via alphamerge
        cmd = [
            "ffmpeg",
            "-y",
            "-v",
            "error",
            "-i",
            str(orig_clip),
            "-i",
            str(cloud_output),
            "-filter_complex",
            "[0:v]format=rgba[fg];[1:v]format=gray[m];[fg][m]alphamerge,format=yuva420p[out]",
            "-map",
            "[out]",
            "-an",
            "-c:v",
            "libvpx-vp9",
            "-pix_fmt",
            "yuva420p",
            "-deadline",
            "realtime",
            "-cpu-used",
            "6",
            "-auto-alt-ref",
            "0",
            str(out_webm),
        ]
        subprocess.run(cmd, check=True, creationflags=_SUBPROC_FLAGS)
        return out_webm

    if detected_alpha or mode == "alpha":
        if cloud_output.suffix.lower() == ".webm" and detected_alpha:
            shutil.copy2(cloud_output, out_webm)
            return out_webm
        cmd = [
            "ffmpeg",
            "-y",
            "-v",
            "error",
            "-i",
            str(cloud_output),
            "-an",
            "-c:v",
            "libvpx-vp9",
            "-pix_fmt",
            "yuva420p",
            "-deadline",
            "realtime",
            "-cpu-used",
            "6",
            "-auto-alt-ref",
            "0",
            str(out_webm),
        ]
        subprocess.run(cmd, check=True, creationflags=_SUBPROC_FLAGS)
        return out_webm

    # Opaque fallback (e.g. green-screen MP4 from cloud API): chromakey -> VP9-Alpha
    color = _normalize_hex_color(bg_color_hex)
    cmd = [
        "ffmpeg",
        "-y",
        "-v",
        "error",
        "-i",
        str(cloud_output),
        "-vf",
        f"format=rgba,chromakey={color}:0.26:0.08",
        "-an",
        "-c:v",
        "libvpx-vp9",
        "-pix_fmt",
        "yuva420p",
        "-deadline",
        "realtime",
        "-cpu-used",
        "6",
        "-auto-alt-ref",
        "0",
        str(out_webm),
    ]
    subprocess.run(cmd, check=True, creationflags=_SUBPROC_FLAGS)
    return out_webm


def _download_file(url: str, dst: Path, timeout: float = 120.0) -> Path:
    with httpx.stream("GET", url, timeout=timeout, follow_redirects=True) as r:
        r.raise_for_status()
        with dst.open("wb") as fh:
            for chunk in r.iter_bytes():
                fh.write(chunk)
    return dst


def _matte_via_fal_bria(clip_path: Path, out_webm: Path, fal_key: str) -> dict[str, Any]:
    """Call fal.ai Bria VRMBG 3.0 video background removal API and normalize to VP9-Alpha."""
    headers = {"Authorization": f"Key {fal_key}"}
    raw_bytes = clip_path.read_bytes()
    video_input: str

    # Upload via fal REST storage if possible; otherwise base64 data URI for compact slices
    try:
        init_r = httpx.post(
            "https://rest.alpha.fal.ai/storage/upload/initiate",
            headers={**headers, "Content-Type": "application/json"},
            json={"file_name": clip_path.name, "content_type": "video/mp4"},
            timeout=20.0,
        )
        init_r.raise_for_status()
        up = init_r.json()
        upload_url = up["upload_url"]
        file_url = up["file_url"]
        put_r = httpx.put(upload_url, content=raw_bytes, headers={"Content-Type": "video/mp4"}, timeout=90.0)
        put_r.raise_for_status()
        video_input = file_url
    except Exception:
        b64 = base64.b64encode(raw_bytes).decode("ascii")
        video_input = f"data:video/mp4;base64,{b64}"

    submit = httpx.post(
        "https://queue.fal.run/bria/video/background-removal/v3",
        headers={**headers, "Content-Type": "application/json"},
        json={"video_url": video_input, "output_container_and_codec": "webm_vp9"},
        timeout=30.0,
    )
    submit.raise_for_status()
    job = submit.json()

    # Handle synchronous response or async queue polling
    result_data = job
    status_url = job.get("status_url")
    response_url = job.get("response_url")
    if status_url and not (job.get("video") or {}).get("url"):
        from .commercial_ops import JobCanceledError, is_current_job_canceled

        deadline = time.time() + 180.0
        while time.time() < deadline:
            if is_current_job_canceled():
                raise JobCanceledError("用户已取消云端抠像")
            st = httpx.get(status_url, headers=headers, timeout=20.0)
            st.raise_for_status()
            sdata = st.json()
            state = str(sdata.get("status", "")).upper()
            if state == "COMPLETED":
                res_r = httpx.get(response_url or status_url.replace("/status", ""), headers=headers, timeout=30.0)
                res_r.raise_for_status()
                result_data = res_r.json()
                break
            if state in ("FAILED", "ERROR", "CANCELED"):
                raise RuntimeError(f"fal.ai Bria 任务失败: {sdata}")
            time.sleep(2.0)

    out_url = (result_data.get("video") or {}).get("url") or result_data.get("video_url")
    if not out_url:
        raise RuntimeError(f"fal.ai 未返回视频链接: {result_data}")

    with tempfile.TemporaryDirectory(prefix="vl_fal_") as td:
        dl = _download_file(out_url, Path(td) / "fal_out.webm")
        _normalize_to_vp9_alpha(dl, out_webm, orig_clip=clip_path)

    return {"provider": "fal_bria", "model": "bria/video/background-removal/v3", "remote_url": out_url}


def _matte_via_replicate_rvm(clip_path: Path, out_webm: Path, token: str) -> dict[str, Any]:
    """Call Replicate Robust Video Matting (RVM) API and normalize output to VP9-Alpha."""
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
    b64 = base64.b64encode(clip_path.read_bytes()).decode("ascii")
    data_uri = f"data:video/mp4;base64,{b64}"

    pred_r = httpx.post(
        "https://api.replicate.com/v1/models/arielreplicate/robust_video_matting/predictions",
        headers=headers,
        json={"input": {"input_video": data_uri, "output_type": "alpha-mask"}},
        timeout=30.0,
    )
    pred_r.raise_for_status()
    pred = pred_r.json()
    poll_url = (pred.get("urls") or {}).get("get")
    deadline = time.time() + 180.0
    from .commercial_ops import JobCanceledError, is_current_job_canceled

    while pred.get("status") not in ("succeeded", "failed", "canceled") and poll_url and time.time() < deadline:
        if is_current_job_canceled():
            raise JobCanceledError("用户已取消云端抠像")
        time.sleep(2.0)
        pr = httpx.get(poll_url, headers={"Authorization": f"Bearer {token}"}, timeout=20.0)
        pr.raise_for_status()
        pred = pr.json()

    if pred.get("status") != "succeeded":
        raise RuntimeError(f"Replicate RVM 任务失败: {pred.get('error') or pred.get('status')}")
    out = pred.get("output")
    out_url = out[0] if isinstance(out, list) and out else (out if isinstance(out, str) else "")
    if not out_url:
        raise RuntimeError(f"Replicate RVM 未返回输出链接: {pred}")

    with tempfile.TemporaryDirectory(prefix="vl_rep_") as td:
        dl = _download_file(out_url, Path(td) / "rvm_alpha.mp4")
        mode = "alpha" if _probe_has_alpha(dl) else "matte"
        _normalize_to_vp9_alpha(dl, out_webm, orig_clip=clip_path, mode=mode)

    return {"provider": "replicate_rvm", "model": "arielreplicate/robust_video_matting", "remote_url": out_url}


def _matte_via_custom_http(clip_path: Path, out_webm: Path, endpoint_url: str, api_key: str = "") -> dict[str, Any]:
    """Call a user-supplied HTTP video matting endpoint (supports direct binary video or JSON URL)."""
    headers: dict[str, str] = {}
    if api_key.strip():
        headers["Authorization"] = f"Bearer {api_key.strip()}"

    with clip_path.open("rb") as fh:
        resp = httpx.post(
            endpoint_url.strip(),
            headers=headers,
            files={"video": (clip_path.name, fh, "video/mp4")},
            data={"output_format": "webm_alpha"},
            timeout=180.0,
        )
    resp.raise_for_status()
    ctype = (resp.headers.get("content-type") or "").lower()

    with tempfile.TemporaryDirectory(prefix="vl_cust_") as td:
        tdir = Path(td)
        if "application/json" in ctype:
            payload = resp.json()
            url = payload.get("alpha_video_url") or payload.get("video_url") or payload.get("url")
            mode = str(payload.get("mode", "auto"))
            if not url:
                raise RuntimeError(f"自定义抠像端点 JSON 未包含 video_url: {payload}")
            ext = ".webm" if ".webm" in url.lower() else ".mp4"
            dl = _download_file(url, tdir / f"custom_out{ext}")
            _normalize_to_vp9_alpha(dl, out_webm, orig_clip=clip_path, mode=mode)
            return {"provider": "custom_http", "endpoint": endpoint_url, "remote_url": url}

        # Direct binary video response
        ext = ".webm" if "webm" in ctype else ".mp4"
        dl = tdir / f"custom_bin{ext}"
        dl.write_bytes(resp.content)
        _normalize_to_vp9_alpha(dl, out_webm, orig_clip=clip_path)
        return {"provider": "custom_http", "endpoint": endpoint_url, "bytes": len(resp.content)}


def _resolve_cloud_provider(requested: MattingProvider, workspace_dir: str | Path | None = None) -> tuple[str, dict[str, str]]:
    """Resolve which cloud matting provider (or 'local') should run based on request + saved settings."""
    s = load_settings(workspace_dir)
    mode = s.matting_provider if requested == "auto" else requested
    if mode == "local":
        return "local", {}

    if mode == "fal_bria":
        return ("fal_bria", {"fal_key": s.fal_api_key.strip()}) if s.fal_api_key.strip() else ("local", {"reason": "未配置 FAL_KEY，已自动回退本地"})
    if mode == "replicate_rvm":
        return ("replicate_rvm", {"token": s.replicate_api_token.strip()}) if s.replicate_api_token.strip() else ("local", {"reason": "未配置 REPLICATE_API_TOKEN，已自动回退本地"})
    if mode == "custom_http":
        return ("custom_http", {"url": s.matting_custom_url.strip(), "key": s.matting_custom_key.strip()}) if s.matting_custom_url.strip() else ("local", {"reason": "未配置自定义抠像 URL，已自动回退本地"})

    # Auto priority: fal_bria -> replicate_rvm -> custom_http -> local
    if s.fal_api_key.strip():
        return "fal_bria", {"fal_key": s.fal_api_key.strip()}
    if s.replicate_api_token.strip():
        return "replicate_rvm", {"token": s.replicate_api_token.strip()}
    if s.matting_custom_url.strip():
        return "custom_http", {"url": s.matting_custom_url.strip(), "key": s.matting_custom_key.strip()}
    return "local", {}


def _resolve_rvm_onnx_path() -> Path | None:
    """Locate bundled or local Robust Video Matting (rvm_mobilenetv3_fp32.onnx) model for zero-key hair-level matting."""
    candidates: list[Path] = []
    env_p = os.getenv("VIDEOLAB_MATTING_ONNX", "").strip()
    if env_p:
        candidates.append(Path(env_p))
    ws = os.getenv("VIDEOLAB_WORKSPACE", "").strip()
    if ws:
        candidates.append(Path(ws) / "models" / "rvm_mobilenetv3_fp32.onnx")
    try:
        repo_root = Path(__file__).resolve().parents[2]
        candidates.append(repo_root / "models" / "rvm_mobilenetv3_fp32.onnx")
        candidates.append(repo_root / "videolab-desktop" / "resources" / "models" / "rvm_mobilenetv3_fp32.onnx")
    except Exception:
        pass
    for c in candidates:
        if c.exists() and c.stat().st_size > 1_000_000:
            return c
    return None


def _detect_available_matting_engine(requested: MattingEngine = "auto") -> str:
    if requested != "auto":
        return requested
    # 1. Prefer bundled Robust Video Matting (RVM) ONNX — zero flicker, hair-level temporal matting, zero cloud cost!
    if _resolve_rvm_onnx_path() is not None:
        try:
            import onnxruntime  # noqa: F401

            return "onnx"
        except Exception:
            pass
    try:
        import mediapipe  # noqa: F401

        return "mediapipe"
    except Exception:
        pass
    try:
        import rembg  # noqa: F401

        return "rembg"
    except Exception:
        pass
    return "soft_portrait"


def _compute_soft_portrait_alpha(rgb: np.ndarray, bg_model: np.ndarray | None = None) -> tuple[np.ndarray, np.ndarray]:
    """Zero-dependency CPU portrait foreground matte using border-sampled background distance + center-lower prior."""
    h, w, _ = rgb.shape
    arr = rgb.astype(np.float32)

    # Sample top, left, right border strips as background reference
    bw = max(4, w // 18)
    bh = max(4, h // 18)
    border_pixels = np.concatenate(
        [
            arr[:bh, :, :].reshape(-1, 3),
            arr[:, :bw, :].reshape(-1, 3),
            arr[:, w - bw :, :].reshape(-1, 3),
        ],
        axis=0,
    )
    bg_med = np.median(border_pixels, axis=0)
    if bg_model is not None:
        bg_med = 0.7 * bg_model + 0.3 * bg_med

    # Color distance from background border median
    dist = np.linalg.norm(arr - bg_med[None, None, :], axis=2) / 255.0

    # Soft human head-and-shoulders spatial prior (centered horizontally, anchored at bottom)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    nx = (xx / max(1, w - 1) - 0.5) / 0.34
    ny = (yy / max(1, h - 1) - 0.62) / 0.54
    torso_prior = np.clip(1.22 - np.sqrt(nx * nx + ny * ny), 0.0, 1.0)

    # Head oval boost in upper-center
    hx = (xx / max(1, w - 1) - 0.5) / 0.16
    hy = (yy / max(1, h - 1) - 0.30) / 0.20
    head_prior = np.clip(1.15 - np.sqrt(hx * hx + hy * hy), 0.0, 1.0)
    spatial_prior = np.maximum(torso_prior, head_prior)

    # Combine color separation with portrait prior
    score = 0.62 * np.clip((dist - 0.08) / 0.24, 0.0, 1.0) + 0.58 * spatial_prior
    mask = np.clip((score - 0.34) / 0.28, 0.0, 1.0)
    mask_u8 = (mask * 255.0).astype(np.uint8)
    feathered = np.array(Image.fromarray(mask_u8, mode="L").filter(ImageFilter.GaussianBlur(radius=2.2)), dtype=np.uint8)
    return feathered, bg_med


def _segment_frame_with_engine(
    rgb: np.ndarray,
    engine: str,
    state: dict[str, Any],
) -> np.ndarray:
    """Return HxW uint8 alpha matte for a single RGB frame.

    On first engine failure, latches ``state["downgrade"]`` (onnx: CPU retry first, then soft_portrait)
    so errors are not repeated per frame and the caller can report the engine truly used.
    """
    engine = state.get("downgrade") or engine
    if engine == "mediapipe":
        try:
            if "mp_seg" not in state:
                import mediapipe as mp

                state["mp_seg"] = mp.solutions.selfie_segmentation.SelfieSegmentation(model_selection=1)
            res = state["mp_seg"].process(rgb)
            if res and res.segmentation_mask is not None:
                m = np.clip((res.segmentation_mask - 0.15) / 0.70, 0.0, 1.0)
                return (m * 255.0).astype(np.uint8)
        except Exception as exc:
            state["downgrade"] = "soft_portrait"
            state["downgrade_reason"] = f"mediapipe: {exc}"

    if engine == "rembg":
        try:
            from rembg import remove

            pil_rgba = remove(Image.fromarray(rgb, mode="RGB"))
            return np.array(pil_rgba.convert("RGBA"))[:, :, 3]
        except Exception as exc:
            state["downgrade"] = "soft_portrait"
            state["downgrade_reason"] = f"rembg: {exc}"

    if engine == "onnx":
        try:
            if "ort_sess" not in state:
                import onnxruntime as ort

                model_path = _resolve_rvm_onnx_path()
                if not model_path:
                    raise FileNotFoundError("RVM ONNX model not found")
                avail = ort.get_available_providers()
                provs = [p for p in ("CUDAExecutionProvider", "DmlExecutionProvider", "CPUExecutionProvider") if p in avail] or ["CPUExecutionProvider"]
                if state.get("onnx_cpu_only"):
                    provs = ["CPUExecutionProvider"]
                state["ort_sess"] = ort.InferenceSession(str(model_path), providers=provs)
                input_names = [i.name for i in state["ort_sess"].get_inputs()]
                state["is_rvm"] = "r1i" in input_names and "downsample_ratio" in input_names
                if state["is_rvm"]:
                    z = np.zeros((1, 1, 1, 1), dtype=np.float32)
                    state["rvm_rec"] = [z, z, z, z]

            sess = state["ort_sess"]
            h, w, _ = rgb.shape
            if state.get("is_rvm"):
                # Recurrent Robust Video Matting (hair-level, temporal zero-flicker!)
                # Official RVM recommendation: keep backbone side ~320-480px for crisp hair + 2.5x faster CPU speed
                src = (rgb.astype(np.float32) / 255.0).transpose(2, 0, 1)[None, ...]
                target_backbone = 480.0 if max(h, w) >= 900 else 320.0
                ds_ratio = np.array([min(0.6, max(0.25, target_backbone / max(h, w)))], dtype=np.float32)
                r1, r2, r3, r4 = state["rvm_rec"]
                _, pha, r1o, r2o, r3o, r4o = sess.run(
                    None,
                    {
                        "src": src,
                        "r1i": r1,
                        "r2i": r2,
                        "r3i": r3,
                        "r4i": r4,
                        "downsample_ratio": ds_ratio,
                    },
                )
                state["rvm_rec"] = [r1o, r2o, r3o, r4o]
                alpha = np.clip(np.squeeze(pha), 0.0, 1.0)
                return (alpha * 255.0).astype(np.uint8)

            inp_name = sess.get_inputs()[0].name
            im = Image.fromarray(rgb).resize((320, 320))
            x = (np.array(im, dtype=np.float32) / 255.0).transpose(2, 0, 1)[None, ...]
            out = sess.run(None, {inp_name: x})[0]
            pred = np.squeeze(out)
            pred = (pred - pred.min()) / max(1e-6, (pred.max() - pred.min()))
            m_img = Image.fromarray((np.clip(pred, 0.0, 1.0) * 255).astype(np.uint8)).resize((w, h))
            return np.array(m_img, dtype=np.uint8)
        except Exception as exc:
            if not state.get("onnx_cpu_only"):
                # Retry once on CPU (GPU/DirectML providers can fail at run time)
                state["onnx_cpu_only"] = True
                for k in ("ort_sess", "is_rvm", "rvm_rec"):
                    state.pop(k, None)
                return _segment_frame_with_engine(rgb, "onnx", state)
            state["downgrade"] = "soft_portrait"
            state["downgrade_reason"] = f"onnx: {exc}"

    alpha, bg_med = _compute_soft_portrait_alpha(rgb, state.get("bg_med"))
    state["bg_med"] = bg_med
    return alpha


def matte_portrait_video(
    video_path: str | Path,
    out_webm: str | Path,
    *,
    quality: MattingQuality = "fast",
    engine: MattingEngine = "auto",
    provider: MattingProvider = "auto",
    start_sec: float = 0.0,
    end_sec: float = 0.0,
    workspace_dir: str | Path | None = None,
    bg_color_hex: str = "0x00FF00",
    similarity: float = 0.25,
    blend: float = 0.08,
    max_duration_sec: float = 0.0,
    on_progress: Any | None = None,
) -> dict[str, Any]:
    """Generate a transparent-background WebM (VP9 + yuva420p) portrait video for '字在人后' compositing.

    Supports cloud GPU matting (`fal_bria`, `replicate_rvm`, `custom_http`) with automatic local fallback,
    plus segment-only slicing (`start_sec`..`end_sec`) to save 75%+ API cost & time.
    """
    def _prog(pct: int, step: str) -> None:
        if on_progress is not None:
            try:
                on_progress(pct, step)
            except Exception:
                pass

    src = Path(video_path).resolve()
    if not src.exists():
        raise FileNotFoundError(f"抠像输入视频不存在: {video_path}")
    out_path = Path(out_webm).resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)

    full_info = probe_media_real_duration(src)
    full_dur = max(0.2, full_info.duration)
    use_slice = end_sec > start_sec and (start_sec > 0.0 or end_sec < full_dur - 0.05)

    with tempfile.TemporaryDirectory(prefix="vl_slice_") as slice_td:
        work_src = src
        sliced_segment: list[float] | None = None
        billed_dur = full_dur
        if use_slice:
            s0 = max(0.0, min(start_sec, full_dur - 0.2))
            s1 = max(s0 + 0.2, min(end_sec, full_dur))
            work_src = _slice_segment(src, Path(slice_td) / "segment.mp4", s0, s1)
            sliced_segment = [round(s0, 2), round(s1, 2)]
            billed_dur = round(s1 - s0, 2)

        cost_saved_pct = round(max(0.0, (1.0 - billed_dur / full_dur) * 100.0), 1) if use_slice else 0.0

        # 1. Try Cloud GPU Matting Provider first when configured
        resolved_provider, creds = _resolve_cloud_provider(provider, workspace_dir=workspace_dir)
        fallback_reason = creds.get("reason", "")
        if resolved_provider != "local":
            _prog(20, f"正在调用云端抠像 ({resolved_provider})...")
            try:
                if resolved_provider == "fal_bria":
                    cloud_meta = _matte_via_fal_bria(work_src, out_path, creds["fal_key"])
                elif resolved_provider == "replicate_rvm":
                    cloud_meta = _matte_via_replicate_rvm(work_src, out_path, creds["token"])
                else:
                    cloud_meta = _matte_via_custom_http(work_src, out_path, creds["url"], creds.get("key", ""))
                out_info = probe_media_real_duration(out_path)
                _prog(100, "云端透明人像抠像完成")
                return {
                    "alpha_video": str(out_path),
                    "engine_used": resolved_provider,
                    "cloud_provider": resolved_provider,
                    "cloud_meta": cloud_meta,
                    "quality": quality,
                    "width": out_info.width,
                    "height": out_info.height,
                    "fps": int(round(out_info.fps or full_info.fps or 30)),
                    "has_alpha": True,
                    "frame_count": int(round(out_info.duration * (out_info.fps or 30))),
                    "sliced_segment": sliced_segment,
                    "billed_duration_sec": billed_dur,
                    "cost_saved_pct": cost_saved_pct,
                }
            except Exception as exc:
                fallback_reason = f"云端抠像 ({resolved_provider}) 调用失败，已平滑回退本地引擎：{exc}"

        # 2. Local CPU Matting Path (mediapipe / rembg / onnx / chromakey / zero-dep soft_portrait)
        info = probe_media_real_duration(work_src)
        chosen_engine = _detect_available_matting_engine(engine)

        disp_w, disp_h = _probe_display_size(work_src, info.width, info.height)
        src_w, src_h = max(180, disp_w), max(180, disp_h)
        is_portrait = src_h > src_w
        if quality == "fast":
            target_fps = min(15, max(10, int(round(info.fps / 2)) or 15))
            max_short = 360
        else:
            target_fps = min(30, max(15, int(round(info.fps)) or 30))
            max_short = 720

        short_side = min(src_w, src_h)
        scale_ratio = min(1.0, max_short / float(short_side))
        out_w = max(64, int(round(src_w * scale_ratio / 2.0)) * 2)
        out_h = max(64, int(round(src_h * scale_ratio / 2.0)) * 2)
        if is_portrait and out_w > out_h:
            out_w, out_h = out_h, out_w

        dur_args = ["-t", f"{max_duration_sec:.2f}"] if max_duration_sec > 0 else []
        est_dur = min(info.duration, max_duration_sec) if max_duration_sec > 0 else info.duration
        est_frames = max(1, int(round(max(0.2, est_dur) * target_fps)))
        cf = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0

        if chosen_engine == "chromakey":
            color = _normalize_hex_color(bg_color_hex)
            vf = f"fps={target_fps},scale={out_w}:{out_h},format=rgba,chromakey={color}:{similarity:.2f}:{blend:.2f}"
            cmd = [
                "ffmpeg",
                "-y",
                "-v",
                "error",
                *dur_args,
                "-i",
                str(work_src),
                "-vf",
                vf,
                "-an",
                "-c:v",
                "libvpx-vp9",
                "-pix_fmt",
                "yuva420p",
                "-deadline",
                "realtime",
                "-cpu-used",
                "6",
                "-auto-alt-ref",
                "0",
                str(out_path),
            ]
            subprocess.run(cmd, check=True, stdin=subprocess.DEVNULL, creationflags=cf)
            _prog(100, "绿幕色键透明人像完成")
            return {
                "alpha_video": str(out_path),
                "engine_used": "chromakey",
                "cloud_provider": "local",
                "fallback_reason": fallback_reason,
                "quality": quality,
                "width": out_w,
                "height": out_h,
                "fps": target_fps,
                "has_alpha": True,
                "frame_count": est_frames,
                "sliced_segment": sliced_segment,
                "billed_duration_sec": billed_dur,
                "cost_saved_pct": cost_saved_pct,
            }

        # Frame-streaming pipe: FFmpeg decode raw RGB24 -> Python alpha matting + temporal smoothing -> FFmpeg encode VP9-Alpha
        dec_cmd = [
            "ffmpeg",
            "-v",
            "error",
            *dur_args,
            "-i",
            str(work_src),
            "-vf",
            f"fps={target_fps},scale={out_w}:{out_h}",
            "-f",
            "rawvideo",
            "-pix_fmt",
            "rgb24",
            "-",
        ]
        enc_cmd = [
            "ffmpeg",
            "-y",
            "-v",
            "error",
            "-f",
            "rawvideo",
            "-pix_fmt",
            "rgba",
            "-s",
            f"{out_w}x{out_h}",
            "-r",
            str(target_fps),
            "-i",
            "-",
            "-c:v",
            "libvpx-vp9",
            "-pix_fmt",
            "yuva420p",
            "-deadline",
            "realtime",
            "-cpu-used",
            "6",
            "-b:v",
            "1800k",
            "-auto-alt-ref",
            "0",
            str(out_path),
        ]

        from .commercial_ops import (
            JobCanceledError,
            is_current_job_canceled,
            register_job_process,
            unregister_job_process,
        )

        dec = subprocess.Popen(dec_cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, creationflags=cf)
        enc = subprocess.Popen(enc_cmd, stdin=subprocess.PIPE, creationflags=cf)
        register_job_process(dec)
        register_job_process(enc)
        frame_bytes = out_w * out_h * 3
        frame_count = 0
        prev_alpha: np.ndarray | None = None
        state: dict[str, Any] = {}
        engine_label = "本地 RVM 发丝抠像" if chosen_engine == "onnx" else f"本地抠像 ({chosen_engine})"
        _prog(12, f"{engine_label}准备中 ({out_w}×{out_h} · 约 {est_frames} 帧)...")
        was_canceled = False

        try:
            assert dec.stdout is not None and enc.stdin is not None
            while True:
                if frame_count % 5 == 0 and is_current_job_canceled():
                    was_canceled = True
                    raise JobCanceledError("用户已取消人像抠像")
                raw = dec.stdout.read(frame_bytes)
                if len(raw) < frame_bytes:
                    break
                rgb = np.frombuffer(raw, dtype=np.uint8).reshape((out_h, out_w, 3))
                alpha = _segment_frame_with_engine(rgb, chosen_engine, state)
                if state.get("downgrade") and state["downgrade"] != chosen_engine and not state.get("_reported"):
                    state["_reported"] = True
                    fallback_reason = (fallback_reason + "; " if fallback_reason else "") + f"本地抠像引擎 {chosen_engine} 失败，已降级 {state['downgrade']}: {state.get('downgrade_reason', '')}"
                if prev_alpha is not None:
                    alpha = (0.72 * alpha.astype(np.float32) + 0.28 * prev_alpha.astype(np.float32)).astype(np.uint8)
                prev_alpha = alpha
                rgba = np.dstack([rgb, alpha])
                enc.stdin.write(rgba.tobytes())
                frame_count += 1
                if frame_count == 1 or frame_count % 15 == 0:
                    pct = 12 + int(round(min(1.0, frame_count / max(1, est_frames)) * 84))
                    _prog(min(96, pct), f"{engine_label} ({frame_count}/{est_frames} 帧)...")
        finally:
            unregister_job_process(dec)
            unregister_job_process(enc)
            if was_canceled:
                for pr in (dec, enc):
                    try:
                        pr.terminate()
                    except Exception:
                        pass
            if dec.stdout:
                dec.stdout.close()
            if enc.stdin:
                enc.stdin.close()
            dec_rc = dec.wait()
            enc_rc = enc.wait()
            if "mp_seg" in state:
                try:
                    state["mp_seg"].close()
                except Exception:
                    pass
            if not was_canceled and enc_rc != 0:
                raise RuntimeError(f"VP9-Alpha 抠像视频编码失败 (exit={enc_rc})")
            if not was_canceled and dec_rc != 0:
                raise RuntimeError(f"抠像源视频解码失败 (ffmpeg exit={dec_rc})，输出可能被截断")
            if not was_canceled and frame_count == 0:
                raise RuntimeError("抠像未解出任何视频帧，请检查源视频")
        _prog(100, f"{engine_label}完成 ({frame_count} 帧)")

        return {
            "alpha_video": str(out_path),
            "engine_used": state.get("downgrade") or chosen_engine,
            "cloud_provider": "local",
            "fallback_reason": fallback_reason,
            "quality": quality,
            "width": out_w,
            "height": out_h,
            "fps": target_fps,
            "has_alpha": True,
            "frame_count": frame_count,
            "sliced_segment": sliced_segment,
            "billed_duration_sec": billed_dur,
            "cost_saved_pct": cost_saved_pct,
        }


def matte_behind_head_segments(
    video_path: str | Path,
    rows: list[dict[str, Any]],
    out_dir: str | Path,
    *,
    provider: MattingProvider = "auto",
    quality: MattingQuality = "fast",
    workspace_dir: str | Path | None = None,
) -> dict[str, Any]:
    """Cost-saving segment matting: slice & matte ONLY BehindHead / chapter_impact segments."""
    src = Path(video_path).resolve()
    out_root = Path(out_dir).resolve()
    out_root.mkdir(parents=True, exist_ok=True)
    full_dur = max(0.2, probe_media_real_duration(src).duration)

    target_rows = [
        r for r in rows if str(r.get("component_type", "")) in ("behind_head", "chapter_impact", "magazine_collage")
    ]
    if not target_rows:
        target_rows = [{"row_id": "hook", "start": 0.0, "end": min(4.0, full_dur)}]

    segments_out: list[dict[str, Any]] = []
    total_billed = 0.0
    for idx, r in enumerate(target_rows[:4]):
        s0 = max(0.0, float(r.get("start", 0.0)))
        s1 = min(full_dur, max(s0 + 0.5, float(r.get("end", s0 + 3.0))))
        seg_file = out_root / f"behind_head_seg_{idx + 1}.webm"
        res = matte_portrait_video(
            src,
            seg_file,
            quality=quality,
            provider=provider,
            start_sec=s0,
            end_sec=s1,
            workspace_dir=workspace_dir,
        )
        total_billed += float(res.get("billed_duration_sec", s1 - s0))
        segments_out.append({"row_id": r.get("row_id", f"seg_{idx + 1}"), "start": s0, "end": s1, **res})

    return {
        "segments": segments_out,
        "segment_count": len(segments_out),
        "full_duration_sec": round(full_dur, 2),
        "total_billed_sec": round(total_billed, 2),
        "cost_saved_pct": round(max(0.0, (1.0 - total_billed / full_dur) * 100.0), 1),
    }


def detect_speaker_face_box(video_path: str | Path, sample_count: int = 3) -> dict[str, Any]:
    """Detect the speaker's actual face bounding box across sample frames so stickers never occlude the face.

    Uses OpenCV Haar / MediaPipe Face if available, falling back to YCbCr skin-tone + upper-frame saliency detection.
    Returns normalized [0, 1] box coordinates + Editroom center coordinates [-0.5, 0.5] + recommended sticker anchor.
    """
    src = Path(video_path).resolve()
    if not src.exists():
        raise FileNotFoundError(f"人脸探测输入视频不存在: {video_path}")

    info = probe_media_real_duration(src)
    dur = max(0.5, info.duration)
    timestamps = [round(dur * (i + 1) / (sample_count + 1), 2) for i in range(sample_count)]
    boxes: list[tuple[float, float, float, float]] = []
    engine_used = "skin_saliency"

    with tempfile.TemporaryDirectory(prefix="vl_face_") as td:
        tdir = Path(td)
        for idx, ts in enumerate(timestamps):
            jpg = tdir / f"f_{idx}.jpg"
            subprocess.run(
                ["ffmpeg", "-y", "-v", "error", "-ss", f"{ts:.2f}", "-i", str(src), "-frames:v", "1", "-vf", "scale=320:-1", str(jpg)],
                check=False,
            )
            if not jpg.exists():
                continue
            im = Image.open(jpg).convert("RGB")
            w, h = im.size
            arr = np.array(im, dtype=np.uint8)

            # 1. Try OpenCV Haar cascade if installed
            detected_frame = False
            try:
                import cv2

                gray = cv2.cvtColor(arr, cv2.COLOR_RGB2GRAY)
                cascade = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
                faces = cascade.detectMultiScale(gray, 1.15, 4, minSize=(28, 28))
                if len(faces) > 0:
                    fx, fy, fw, fh = max(faces, key=lambda b: b[2] * b[3])
                    boxes.append((fx / w, fy / h, fw / w, fh / h))
                    engine_used = "opencv_haar"
                    detected_frame = True
            except Exception:
                pass

            if detected_frame:
                continue

            # 2. Zero-dependency YCbCr skin-tone cluster detection in upper 70% of frame
            r = arr[:, :, 0].astype(np.float32)
            g = arr[:, :, 1].astype(np.float32)
            b = arr[:, :, 2].astype(np.float32)
            cb = 128.0 - 0.168736 * r - 0.331264 * g + 0.5 * b
            cr = 128.0 + 0.5 * r - 0.418688 * g - 0.081312 * b
            skin = (cb >= 77) & (cb <= 127) & (cr >= 133) & (cr <= 173) & (r > 65)
            upper_h = int(h * 0.72)
            skin_upper = skin[:upper_h, :]
            ys, xs = np.where(skin_upper)
            if len(xs) >= max(24, int(w * h * 0.008)):
                x0 = float(np.percentile(xs, 12)) / w
                x1 = float(np.percentile(xs, 88)) / w
                y0 = float(np.percentile(ys, 10)) / h
                y1 = float(np.percentile(ys, 88)) / h
                bw = max(0.18, min(0.45, x1 - x0 + 0.08))
                bh = max(0.24, min(0.55, y1 - y0 + 0.10))
                cx = max(bw / 2, min(1.0 - bw / 2, (x0 + x1) / 2.0))
                cy = max(bh / 2, min(0.68, (y0 + y1) / 2.0))
                boxes.append((cx - bw / 2, cy - bh / 2, bw, bh))

    if boxes:
        bx = float(np.median([b[0] for b in boxes]))
        by = float(np.median([b[1] for b in boxes]))
        bw = float(np.median([b[2] for b in boxes]))
        bh = float(np.median([b[3] for b in boxes]))
        detected = True
    else:
        # Sensible talking-head fallback centered in upper half
        bx, by, bw, bh = 0.31, 0.14, 0.38, 0.50
        detected = False
        engine_used = "default_talking_head_prior"

    cx = round(bx + bw / 2.0, 3)
    cy = round(by + bh / 2.0, 3)
    # Pick opposite chest corner to keep sticker completely clear of speaker face
    recommended_anchor = "chest_left" if cx > 0.56 else "chest_right"

    return {
        "detected": detected,
        "engine_used": engine_used,
        "x_min": round(max(0.0, bx), 3),
        "y_min": round(max(0.0, by), 3),
        "width": round(min(1.0, bw), 3),
        "height": round(min(1.0, bh), 3),
        "x_max": round(min(1.0, bx + bw), 3),
        "y_max": round(min(1.0, by + bh), 3),
        "cx": cx,
        "cy": cy,
        "norm_x": round(cx - 0.5, 3),
        "norm_y": round(cy - 0.5, 3),
        "recommended_anchor": recommended_anchor,
    }
