"""Media preprocessing: probe, denoise, loudness normalization, and optional green-screen keying."""

from __future__ import annotations

import json
import os
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any


def _subproc_kwargs() -> dict[str, Any]:
    kw: dict[str, Any] = {"stdin": subprocess.DEVNULL}
    if os.name == "nt":
        kw["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    return kw


def _safe_float(val: Any, default: float = 0.0) -> float:
    if val is None:
        return default
    s = str(val).strip()
    if not s or s.upper() == "N/A":
        return default
    try:
        v = float(s)
        if v != v or v in (float("inf"), float("-inf")):
            return default
        return v
    except (TypeError, ValueError):
        return default


def _parse_fps(rate_val: Any, default: float = 30.0) -> float:
    s = str(rate_val or "").strip()
    if not s or s.upper() == "N/A":
        return default
    try:
        if "/" in s:
            num_s, den_s = s.split("/", 1)
            num = float(num_s)
            den = float(den_s)
            if den <= 0 or num <= 0:
                return default
            fps = num / den
        else:
            fps = float(s)
        if fps <= 0.1 or fps > 240.0 or fps != fps:
            return default
        return fps
    except (TypeError, ValueError, ZeroDivisionError):
        return default


def _extract_rotation_deg(stream: dict[str, Any]) -> int:
    tags = stream.get("tags") or {}
    for k, v in tags.items():
        if str(k).lower() == "rotate":
            rot = _safe_float(v, 0.0)
            if rot:
                return int(round(rot))
    for sd in stream.get("side_data_list") or []:
        if isinstance(sd, dict) and sd.get("rotation") is not None:
            rot = _safe_float(sd.get("rotation"), 0.0)
            if rot:
                return int(round(rot))
    return 0


def _is_hdr_stream(stream: dict[str, Any]) -> bool:
    trc = str(stream.get("color_transfer") or "").lower()
    pix = str(stream.get("pix_fmt") or "").lower()
    prim = str(stream.get("color_primaries") or "").lower()
    if trc in ("smpte2084", "arib-std-b67", "smpte428"):
        return True
    if prim == "bt2020" and ("10" in pix or "12" in pix or "p010" in pix):
        return True
    if any(tok in pix for tok in ("10le", "10be", "p010", "12le", "12be")):
        return True
    return False


@dataclass
class MediaInfo:
    duration: float
    width: int
    height: int
    fps: float
    has_audio: bool
    has_video: bool
    is_hdr: bool = False
    rotation: int = 0


def probe_media(path: str | Path) -> MediaInfo:
    cmd = [
        "ffprobe", "-v", "error",
        "-show_entries", (
            "format=duration:"
            "stream=codec_type,width,height,r_frame_rate,avg_frame_rate,duration,"
            "pix_fmt,color_transfer,color_primaries,color_space,side_data_list:"
            "stream_tags=rotate"
        ),
        "-of", "json", str(path),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, check=True, **_subproc_kwargs())
    data = json.loads(res.stdout or "{}")
    duration = _safe_float((data.get("format") or {}).get("duration"), 0.0)
    width = 1920
    height = 1080
    fps = 30.0
    has_audio = False
    has_video = False
    is_hdr = False
    rotation = 0
    stream_dur = 0.0
    for st in data.get("streams", []):
        st_dur = _safe_float(st.get("duration"), 0.0)
        if st_dur > stream_dur:
            stream_dur = st_dur
        if st.get("codec_type") == "video" and not has_video:
            has_video = True
            w_raw = int(_safe_float(st.get("width"), 1920))
            h_raw = int(_safe_float(st.get("height"), 1080))
            rotation = _extract_rotation_deg(st)
            if abs(rotation) % 180 == 90:
                width, height = h_raw, w_raw
            else:
                width, height = w_raw, h_raw
            fps = _parse_fps(st.get("avg_frame_rate"), 0.0)
            if fps <= 0.1:
                fps = _parse_fps(st.get("r_frame_rate"), 30.0)
            is_hdr = _is_hdr_stream(st)
        elif st.get("codec_type") == "audio":
            has_audio = True
    if duration <= 0.0 and stream_dur > 0.0:
        duration = stream_dur
    return MediaInfo(
        duration=duration,
        width=max(2, width),
        height=max(2, height),
        fps=fps,
        has_audio=has_audio,
        has_video=has_video,
        is_hdr=is_hdr,
        rotation=rotation,
    )


def preprocess_media(
    input_path: str | Path,
    work_dir: str | Path,
    cfg: dict[str, Any],
) -> dict[str, Any]:
    """Normalize audio loudness, optionally denoise, cap >1080p sources to 1080p, normalize HDR -> SDR BT.709,
    enforce even dimensions, handle voiceless videos, and optionally chroma-key.
    """
    input_path = Path(input_path)
    work_dir = Path(work_dir)
    work_dir.mkdir(parents=True, exist_ok=True)

    info = probe_media(input_path)
    prep_cfg = cfg.get("preprocess", {})
    lufs = float(prep_cfg.get("loudness_lufs", -16.0))
    tp = float(prep_cfg.get("true_peak_db", -1.5))
    denoise = bool(prep_cfg.get("denoise", True))
    max_long_side = int(prep_cfg.get("max_long_side", 1920))

    audio_out_str = ""
    if info.has_audio:
        audio_out = work_dir / "preprocessed_audio.wav"
        afilters = []
        if denoise:
            afilters.append("highpass=f=80,afftdn=nf=-25")
        afilters.append(f"loudnorm=I={lufs}:TP={tp}:LRA=11")
        af_str = ",".join(afilters)

        subprocess.run(
            [
                "ffmpeg", "-y", "-v", "error",
                "-i", str(input_path),
                "-vn", "-af", af_str,
                "-ar", "16000", "-ac", "1", "-c:a", "pcm_s16le",
                str(audio_out),
            ],
            check=True,
            **_subproc_kwargs(),
        )
        audio_out_str = str(audio_out)

    video_out = work_dir / "preprocessed.mp4"
    # Produce normalized 30fps SDR BT.709 mp4 with even dimensions (capped to 1080p max long side)
    scale_parts: list[str] = []
    if max(info.width, info.height) > max_long_side:
        scale_parts.append(
            f"scale='if(gte(iw,ih),min({max_long_side},iw),-2)':'if(gte(iw,ih),-2,min({max_long_side},ih))'"
        )
    # Always enforce even dimensions so libx264 yuv420p never crashes on odd screen recordings (e.g. 1281x720)
    scale_parts.append("scale=trunc(iw/2)*2:trunc(ih/2)*2")
    base_vf = ",".join(scale_parts)

    audio_enc_args = (
        ["-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2"]
        if info.has_audio
        else ["-an"]
    )
    target_fps = str(int(cfg.get("video", {}).get("fps", 30)))

    def _run_video_encode(vf_chain: str) -> None:
        subprocess.run(
            [
                "ffmpeg", "-y", "-v", "error",
                "-i", str(input_path),
                "-vf", vf_chain,
                "-r", target_fps,
                "-c:v", "libx264", "-preset", "ultrafast", "-crf", "20", "-pix_fmt", "yuv420p",
                "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
                "-movflags", "+faststart",
                *audio_enc_args,
                str(video_out),
            ],
            check=True,
            **_subproc_kwargs(),
        )

    if info.is_hdr:
        hdr_chains = [
            f"{base_vf},zscale=t=linear:npl=100,format=gbrpf32le,zscale=p=bt709,tonemap=tonemap=hable:desat=0,zscale=t=bt709:m=bt709:r=tv,format=yuv420p",
            f"{base_vf},colorspace=all=bt709:iall=bt2020:fast=1,format=yuv420p",
            f"{base_vf},format=yuv420p",
        ]
        last_exc: Exception | None = None
        for chain in hdr_chains:
            try:
                _run_video_encode(chain)
                last_exc = None
                break
            except Exception as exc:
                last_exc = exc
        if last_exc is not None:
            raise last_exc
    else:
        _run_video_encode(f"{base_vf},format=yuv420p")

    chroma_cfg = prep_cfg.get("chroma_key", {})
    alpha_out = ""
    has_alpha = False
    if chroma_cfg.get("enabled"):
        keyed = work_dir / "preprocessed_alpha.webm"
        color = chroma_cfg.get("color", "0x00ff00")
        sim = float(chroma_cfg.get("similarity", 0.18))
        blend = float(chroma_cfg.get("blend", 0.08))
        subprocess.run(
            [
                "ffmpeg", "-y", "-v", "error",
                "-i", str(video_out),
                "-vf", f"chromakey={color}:{sim}:{blend},format=yuva420p",
                "-c:v", "libvpx-vp9", "-auto-alt-ref", "0", "-b:v", "2M",
                "-an", str(keyed),
            ],
            check=True,
            **_subproc_kwargs(),
        )
        alpha_out = str(keyed)
        has_alpha = True

    out_info = probe_media(video_out)
    return {
        "video": str(video_out),
        "audio_16k": audio_out_str,
        "alpha_video": alpha_out,
        "has_alpha": has_alpha,
        "info": out_info,
    }
