"""Digital human & TTS module:
Supports:
1. Script -> High-quality TTS (MiniMax / OpenAI / Edge-TTS) -> Digital Human (HeyGen API or custom HTTP)
2. Clean real audio -> Digital Human (HeyGen audio-driven / custom HTTP)
3. Local pre-rendered digital human video (with optional green-screen chroma key)
"""

from __future__ import annotations

import asyncio
import os
import subprocess
import time
from pathlib import Path
from typing import Any
import httpx


async def _edge_tts_async(text: str, voice: str, out_mp3: Path) -> None:
    import edge_tts
    comm = edge_tts.Communicate(text, voice)
    await comm.save(str(out_mp3))


def synthesize_tts(text: str, out_path: str | Path, cfg: dict[str, Any]) -> Path:
    """Generate clean speech audio from script text."""
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    av_cfg = cfg.get("avatar", {})
    provider = av_cfg.get("tts_provider", "edge")

    openai_key = os.getenv("OPENAI_API_KEY", "").strip()
    minimax_key = os.getenv("MINIMAX_API_KEY", "").strip()

    if provider == "minimax" and minimax_key:
        group_id = os.getenv("MINIMAX_GROUP_ID", "").strip()
        url = f"https://api.minimax.chat/v1/t2a_v2?GroupId={group_id}" if group_id else "https://api.minimax.chat/v1/t2a_v2"
        resp = httpx.post(
            url,
            headers={"Authorization": f"Bearer {minimax_key}", "Content-Type": "application/json"},
            json={
                "model": "speech-02-hd",
                "text": text,
                "stream": False,
                "voice_setting": {"voice_id": av_cfg.get("minimax_voice_id", "male-qn-qingse"), "speed": 1.05},
                "audio_setting": {"sample_rate": 44100, "format": "mp3"},
            },
            timeout=120,
        )
        resp.raise_for_status()
        hex_audio = resp.json()["data"]["audio"]
        out_path.write_bytes(bytes.fromhex(hex_audio))
        return out_path

    if provider == "openai" and openai_key:
        from openai import OpenAI
        client = OpenAI(api_key=openai_key, base_url=os.getenv("OPENAI_BASE_URL") or None)
        speech = client.audio.speech.create(
            model="gpt-4o-mini-tts",
            voice=av_cfg.get("openai_voice", "onyx"),
            input=text,
        )
        speech.write_to_file(str(out_path))
        return out_path

    # Default free high-clarity fallback: Edge-TTS
    voice = av_cfg.get("edge_voice", "zh-CN-YunxiNeural")
    asyncio.run(_edge_tts_async(text, voice, out_path))
    return out_path


def generate_heygen_avatar(
    *,
    script_text: str | None = None,
    audio_url: str | None = None,
    out_video: str | Path,
    cfg: dict[str, Any],
) -> Path:
    """Generate a digital-human talking-head video via HeyGen v2 API (green screen by default)."""
    api_key = os.getenv("HEYGEN_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("Missing HEYGEN_API_KEY environment variable.")

    av_cfg = cfg.get("avatar", {})
    avatar_id = av_cfg.get("heygen_avatar_id") or os.getenv("HEYGEN_AVATAR_ID", "")
    voice_id = av_cfg.get("heygen_voice_id") or os.getenv("HEYGEN_VOICE_ID", "")
    if not avatar_id:
        raise RuntimeError("Missing heygen_avatar_id in config or HEYGEN_AVATAR_ID env var.")

    if audio_url:
        voice_payload = {"type": "audio", "audio_url": audio_url}
    elif script_text:
        if not voice_id:
            raise RuntimeError("Missing heygen_voice_id for text-driven HeyGen generation.")
        voice_payload = {"type": "text", "input_text": script_text, "voice_id": voice_id, "speed": 1.05}
    else:
        raise ValueError("Either script_text or audio_url must be provided.")

    bg_payload = {"type": "color", "value": "#00FF00"} if av_cfg.get("green_screen", True) else {"type": "color", "value": "#090A0D"}
    aspect = cfg.get("video", {}).get("aspect", "16:9")
    dim = {"width": 1080, "height": 1920} if aspect == "9:16" else {"width": 1920, "height": 1080}

    headers = {"X-Api-Key": api_key, "Content-Type": "application/json"}
    create_resp = httpx.post(
        "https://api.heygen.com/v2/video/generate",
        headers=headers,
        json={
            "video_inputs": [
                {
                    "character": {"type": "avatar", "avatar_id": avatar_id, "avatar_style": "normal"},
                    "voice": voice_payload,
                    "background": bg_payload,
                }
            ],
            "dimension": dim,
        },
        timeout=60,
    )
    create_resp.raise_for_status()
    video_id = create_resp.json()["data"]["video_id"]

    # Poll until completed
    for _ in range(180):
        st_resp = httpx.get(
            "https://api.heygen.com/v1/video_status.get",
            headers={"X-Api-Key": api_key},
            params={"video_id": video_id},
            timeout=30,
        )
        st_resp.raise_for_status()
        data = st_resp.json()["data"]
        status = data.get("status")
        if status == "completed":
            dl_url = data["video_url"]
            out_path = Path(out_video)
            out_path.parent.mkdir(parents=True, exist_ok=True)
            with httpx.stream("GET", dl_url, timeout=180) as r:
                r.raise_for_status()
                with open(out_path, "wb") as f:
                    for chunk in r.iter_bytes():
                        f.write(chunk)
            return out_path
        if status == "failed":
            raise RuntimeError(f"HeyGen generation failed: {data}")
        time.sleep(5)

    raise TimeoutError(f"HeyGen generation timed out for video_id={video_id}")


def render_placeholder_avatar(audio_path: str | Path, out_video: str | Path, width: int = 1280, height: int = 720) -> Path:
    """Create a clean studio-style animated waveform/avatar placeholder MP4 from audio for offline testing."""
    out_video = Path(out_video)
    out_video.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error",
            "-i", str(audio_path),
            "-filter_complex",
            f"color=c=#11131A:s={width}x{height}[bg];"
            f"[0:a]showwaves=s={width}x240:mode=cline:colors=#F5C518@0.9:rate=30[wave];"
            f"[bg][wave]overlay=(W-w)/2:(H-h)/2:shortest=1[v]",
            "-map", "[v]", "-map", "0:a",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "192k", "-shortest",
            str(out_video),
        ],
        check=True,
    )
    return out_video
