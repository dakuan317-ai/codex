"""ASR module: word-level timestamps via faster-whisper (local) or OpenAI Whisper API."""

from __future__ import annotations

import os
import re
import subprocess
import tempfile
from pathlib import Path
from typing import Any
import numpy as np

from .schema import TranscriptSegment, WordTimestamp


def _subproc_kwargs() -> dict[str, Any]:
    kw: dict[str, Any] = {"stdin": subprocess.DEVNULL}
    if os.name == "nt":
        kw["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    return kw


def _decode_audio_16k(media_path: str | Path) -> np.ndarray:
    pcm = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", str(media_path), "-f", "s16le", "-ac", "1", "-ar", "16000", "-"],
        capture_output=True,
        check=True,
        **_subproc_kwargs(),
    ).stdout
    return np.frombuffer(pcm, np.int16).astype(np.float32) / 32768.0


def transcribe_media(
    media_path: str | Path,
    cfg: dict[str, Any],
) -> list[TranscriptSegment]:
    if not media_path or not str(media_path).strip():
        return []
    mp = Path(media_path)
    if not mp.exists() or not mp.is_file():
        return []

    asr_cfg = cfg.get("asr", {})
    provider = asr_cfg.get("provider", "auto")
    openai_key = os.getenv("OPENAI_API_KEY", "").strip()

    if provider == "openai" or (provider == "auto" and openai_key and asr_cfg.get("prefer_cloud", False)):
        return _transcribe_openai(mp, asr_cfg, openai_key)
    return _transcribe_local(mp, asr_cfg)


def _transcribe_openai(media_path: str | Path, asr_cfg: dict[str, Any], api_key: str) -> list[TranscriptSegment]:
    from openai import OpenAI

    client = OpenAI(api_key=api_key, base_url=os.getenv("OPENAI_BASE_URL") or None)
    # Extract compressed mp3 under 25MB limit inside an auto-cleaned temporary directory
    with tempfile.TemporaryDirectory(prefix="autocut_asr_") as td:
        mp3_path = Path(td) / f"{Path(media_path).stem}.asr.mp3"
        try:
            subprocess.run(
                ["ffmpeg", "-y", "-v", "error", "-i", str(media_path), "-vn", "-ar", "16000", "-ac", "1", "-b:a", "64k", str(mp3_path)],
                check=True,
                **_subproc_kwargs(),
            )
            with open(mp3_path, "rb") as f:
                resp = client.audio.transcriptions.create(
                    model="whisper-1",
                    file=f,
                    language=asr_cfg.get("language", "zh"),
                    prompt=asr_cfg.get("initial_prompt", ""),
                    response_format="verbose_json",
                    timestamp_granularities=["word", "segment"],
                )
        finally:
            mp3_path.unlink(missing_ok=True)

    all_words = [
        WordTimestamp(word=str(w.word).strip(), start=float(w.start), end=float(w.end))
        for w in (getattr(resp, "words", None) or [])
        if str(w.word).strip()
    ]
    segments: list[TranscriptSegment] = []
    for idx, seg in enumerate(getattr(resp, "segments", None) or [], start=1):
        s_start = float(seg.start)
        s_end = float(seg.end)
        seg_words = [w for w in all_words if w.start >= s_start - 0.05 and w.end <= s_end + 0.05]
        segments.append(
            TranscriptSegment(
                id=idx,
                start=s_start,
                end=s_end,
                text=str(seg.text).strip(),
                words=seg_words,
            )
        )
    return segments


def _join_tokens_preserving_spaces(raw_tokens: list[str]) -> str:
    """Reconstruct segment text while preserving whitespace between English/ASCII words."""
    parts: list[str] = []
    for raw in raw_tokens:
        tok = raw.strip()
        if not tok:
            continue
        if parts:
            prev = parts[-1]
            # Preserve explicit leading whitespace from Whisper or separate adjacent ASCII alphanumeric words
            has_leading_space = raw[:1].isspace()
            both_latin = (
                prev[-1:].isascii()
                and prev[-1:].isalnum()
                and tok[0:1].isascii()
                and tok[0:1].isalnum()
            )
            if has_leading_space or both_latin:
                parts.append(" ")
        parts.append(tok)
    return re.sub(r"[ \t]{2,}", " ", "".join(parts)).strip()


def _transcribe_local(media_path: str | Path, asr_cfg: dict[str, Any]) -> list[TranscriptSegment]:
    from faster_whisper import WhisperModel

    model_size = asr_cfg.get("model_size", "small")
    language = asr_cfg.get("language", "zh")
    initial_prompt = asr_cfg.get("initial_prompt", "")

    model = WhisperModel(model_size, device="cpu", compute_type="int8")
    audio = _decode_audio_16k(media_path)
    if audio.size == 0:
        return []
    segs, _ = model.transcribe(
        audio,
        language=language,
        vad_filter=True,
        word_timestamps=True,
        initial_prompt=initial_prompt,
    )

    results: list[TranscriptSegment] = []
    for idx, s in enumerate(segs, start=1):
        words: list[WordTimestamp] = []
        raw_kept: list[str] = []
        for w in (s.words or []):
            raw_w = str(w.word or "")
            stripped = raw_w.strip()
            prob = float(getattr(w, "probability", 1.0))
            if not stripped:
                continue
            if stripped.isascii() and prob < 0.05:
                continue
            words.append(
                WordTimestamp(
                    word=stripped,
                    start=float(w.start),
                    end=float(w.end),
                    probability=prob,
                )
            )
            raw_kept.append(raw_w)

        clean_text = _join_tokens_preserving_spaces(raw_kept) if raw_kept else s.text.strip()
        results.append(
            TranscriptSegment(
                id=idx,
                start=float(s.start),
                end=float(s.end),
                text=clean_text,
                words=words,
            )
        )
    return results
