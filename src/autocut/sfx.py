"""Procedural UI SFX generator and BGM sidechain-ducking audio mixer."""

from __future__ import annotations

import math
import subprocess
import wave
from pathlib import Path
from typing import Any
import numpy as np

from .schema import Storyboard


def _write_wav(path: Path, samples: np.ndarray, sr: int = 48000) -> None:
    clipped = np.clip(samples, -1.0, 1.0)
    pcm = (clipped * 32767.0).astype(np.int16)
    stereo = np.column_stack([pcm, pcm]).ravel()
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(stereo.tobytes())


def generate_ui_sfx(sfx_dir: str | Path) -> dict[str, Path]:
    """Synthesize clean, non-intrusive UI sound effects (pop, whoosh, tick, chime)."""
    sfx_dir = Path(sfx_dir)
    sfx_dir.mkdir(parents=True, exist_ok=True)
    sr = 48000
    out: dict[str, Path] = {}

    # 1. Pop (short warm marimba-like click, 90ms)
    t = np.linspace(0, 0.09, int(sr * 0.09), endpoint=False)
    freq = 680 * np.exp(-14 * t) + 220
    pop = 0.28 * np.sin(2 * math.pi * np.cumsum(freq) / sr) * np.exp(-32 * t)
    p_pop = sfx_dir / "pop.wav"
    _write_wav(p_pop, pop, sr)
    out["pop"] = p_pop

    # 2. Whoosh (filtered noise swell, 240ms)
    n = int(sr * 0.24)
    rng = np.random.default_rng(42)
    noise = rng.normal(0, 1, n)
    # Simple moving-average lowpass + bell envelope
    kernel = np.ones(18) / 18.0
    smooth = np.convolve(noise, kernel, mode="same")
    env = np.sin(np.linspace(0, math.pi, n)) ** 1.6
    whoosh = 0.22 * smooth * env
    p_whoosh = sfx_dir / "whoosh.wav"
    _write_wav(p_whoosh, whoosh, sr)
    out["whoosh"] = p_whoosh

    # 3. Tick (crisp digital counter tick, 45ms)
    t3 = np.linspace(0, 0.045, int(sr * 0.045), endpoint=False)
    tick = 0.20 * np.sin(2 * math.pi * 1320 * t3) * np.exp(-75 * t3)
    p_tick = sfx_dir / "tick.wav"
    _write_wav(p_tick, tick, sr)
    out["tick"] = p_tick

    # 4. Chime (two-tone soft confirmation, 280ms)
    t4 = np.linspace(0, 0.28, int(sr * 0.28), endpoint=False)
    chime = (0.16 * np.sin(2 * math.pi * 880 * t4) + 0.14 * np.sin(2 * math.pi * 1318.5 * t4)) * np.exp(-10 * t4)
    p_chime = sfx_dir / "chime.wav"
    _write_wav(p_chime, chime, sr)
    out["chime"] = p_chime

    return out


def mix_storyboard_audio(
    storyboard: Storyboard,
    work_dir: str | Path,
    cfg: dict[str, Any],
) -> Path:
    """Mix clean speaker voice + scene transition SFX + optional ducked BGM into master WAV."""
    work_dir = Path(work_dir)
    sfx_cfg = cfg.get("sfx", {})
    voice_path = Path(storyboard.audio_src)
    master_wav = work_dir / "master_audio.wav"

    sfx_enabled = bool(sfx_cfg.get("enabled", True))
    bgm_raw = str(sfx_cfg.get("bgm_path", "")).strip()
    has_bgm = bool(bgm_raw and Path(bgm_raw).exists())

    if not sfx_enabled and not has_bgm:
        subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-i", str(voice_path), "-ar", "48000", "-ac", "2", str(master_wav)],
            check=True,
        )
        return master_wav

    inputs = ["-i", str(voice_path)]
    filter_parts: list[str] = ["[0:a]aformat=sample_rates=48000:channel_layouts=stereo[voice]"]
    mix_labels = ["[voice]"]

    # Optional BGM with sidechain ducking
    if has_bgm:
        bgm_vol = float(sfx_cfg.get("bgm_volume", 0.14))
        inputs.extend(["-stream_loop", "-1", "-i", bgm_raw])
        filter_parts.append(
            f"[1:a]aformat=sample_rates=48000:channel_layouts=stereo,volume={bgm_vol}[bgm_raw];"
            f"[voice]asplit=2[v_main][v_sc];"
            f"[bgm_raw][v_sc]sidechaincompress=threshold=0.02:ratio=6:attack=30:release=350[bgm_ducked]"
        )
        mix_labels = ["[v_main]", "[bgm_ducked]"]

    # Scene SFX placements
    if sfx_enabled:
        sfx_bank = generate_ui_sfx(work_dir / "sfx_bank")
        active_scenes = [sc for sc in storyboard.scenes if sc.sfx != "none" and sc.sfx in sfx_bank][:30]
        base_idx = 2 if has_bgm else 1
        for i, sc in enumerate(active_scenes):
            inp_idx = base_idx + i
            inputs.extend(["-i", str(sfx_bank[sc.sfx])])
            delay_ms = max(0, int(sc.start * 1000))
            lbl = f"[sx{i}]"
            filter_parts.append(
                f"[{inp_idx}:a]aformat=sample_rates=48000:channel_layouts=stereo,adelay={delay_ms}|{delay_ms}[sx{i}]"
            )
            mix_labels.append(lbl)

    amix_in = "".join(mix_labels)
    filter_parts.append(
        f"{amix_in}amix=inputs={len(mix_labels)}:duration=first:normalize=0,alimiter=limit=0.95[out]"
    )

    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error",
            *inputs,
            "-filter_complex", ";".join(filter_parts),
            "-map", "[out]",
            "-t", f"{storyboard.duration_sec:.3f}",
            "-ar", "48000", "-ac", "2",
            str(master_wav),
        ],
        check=True,
    )
    return master_wav
