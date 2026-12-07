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


@dataclass
class MediaInfo:
    duration: float
    width: int
    height: int
    fps: float
    has_audio: bool
    has_video: bool


def probe_media(path: str | Path) -> MediaInfo:
    cmd = [
        "ffprobe", "-v", "error",
        "-show_entries", "format=duration:stream=codec_type,width,height,r_frame_rate",
        "-of", "json", str(path),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, check=True, **_subproc_kwargs())
    data = json.loads(res.stdout)
    duration = float(data.get("format", {}).get("duration", 0.0))
    width = 1920
    height = 1080
    fps = 30.0
    has_audio = False
    has_video = False
    for st in data.get("streams", []):
        if st.get("codec_type") == "video" and not has_video:
            has_video = True
            width = int(st.get("width", 1920))
            height = int(st.get("height", 1080))
            rate = st.get("r_frame_rate", "30/1")
            num, den = rate.split("/")
            fps = float(num) / max(float(den), 1.0)
        elif st.get("codec_type") == "audio":
            has_audio = True
    return MediaInfo(
        duration=duration,
        width=width,
        height=height,
        fps=fps,
        has_audio=has_audio,
        has_video=has_video,
    )


def preprocess_media(
    input_path: str | Path,
    work_dir: str | Path,
    cfg: dict[str, Any],
) -> dict[str, Any]:
    """Normalize audio loudness, optionally denoise, cap >1080p sources to 1080p, and optionally chroma-key."""
    input_path = Path(input_path)
    work_dir = Path(work_dir)
    work_dir.mkdir(parents=True, exist_ok=True)

    info = probe_media(input_path)
    prep_cfg = cfg.get("preprocess", {})
    lufs = float(prep_cfg.get("loudness_lufs", -16.0))
    tp = float(prep_cfg.get("true_peak_db", -1.5))
    denoise = bool(prep_cfg.get("denoise", True))
    max_long_side = int(prep_cfg.get("max_long_side", 1920))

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

    video_out = work_dir / "preprocessed.mp4"
    # Produce normalized 30fps mp4 (capped to 1080p max long side + ultrafast preset so 4K phone videos ingest 4-6x faster)
    vf_args: list[str] = []
    if max(info.width, info.height) > max_long_side:
        vf_args = [
            "-vf",
            f"scale='if(gte(iw,ih),min({max_long_side},iw),-2)':'if(gte(iw,ih),-2,min({max_long_side},ih))'",
        ]
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error",
            "-i", str(input_path),
            *vf_args,
            "-r", str(int(cfg.get("video", {}).get("fps", 30))),
            "-c:v", "libx264", "-preset", "ultrafast", "-crf", "20", "-pix_fmt", "yuv420p",
            "-movflags", "+faststart",
            "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
            str(video_out),
        ],
        check=True,
        **_subproc_kwargs(),
    )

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
        "audio_16k": str(audio_out),
        "alpha_video": alpha_out,
        "has_alpha": has_alpha,
        "info": out_info,
    }
