"""ASR module: word-level timestamps via faster-whisper (local) or OpenAI Whisper API."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path
from typing import Any
import numpy as np

from .schema import TranscriptSegment, WordTimestamp


def _decode_audio_16k(media_path: str | Path) -> np.ndarray:
    pcm = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", str(media_path), "-f", "s16le", "-ac", "1", "-ar", "16000", "-"],
        capture_output=True,
        check=True,
    ).stdout
    return np.frombuffer(pcm, np.int16).astype(np.float32) / 32768.0


def transcribe_media(
    media_path: str | Path,
    cfg: dict[str, Any],
) -> list[TranscriptSegment]:
    asr_cfg = cfg.get("asr", {})
    provider = asr_cfg.get("provider", "auto")
    openai_key = os.getenv("OPENAI_API_KEY", "").strip()

    if provider == "openai" or (provider == "auto" and openai_key and asr_cfg.get("prefer_cloud", False)):
        return _transcribe_openai(media_path, asr_cfg, openai_key)
    return _transcribe_local(media_path, asr_cfg)


def _transcribe_openai(media_path: str | Path, asr_cfg: dict[str, Any], api_key: str) -> list[TranscriptSegment]:
    from openai import OpenAI

    client = OpenAI(api_key=api_key, base_url=os.getenv("OPENAI_BASE_URL") or None)
    # Extract compressed mp3 under 25MB limit
    mp3_path = Path(media_path).with_suffix(".asr.mp3")
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-i", str(media_path), "-vn", "-ar", "16000", "-ac", "1", "-b:a", "64k", str(mp3_path)],
        check=True,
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

    all_words = [
        WordTimestamp(word=w.word, start=float(w.start), end=float(w.end))
        for w in (getattr(resp, "words", None) or [])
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


def _transcribe_local(media_path: str | Path, asr_cfg: dict[str, Any]) -> list[TranscriptSegment]:
    from faster_whisper import WhisperModel

    model_size = asr_cfg.get("model_size", "small")
    language = asr_cfg.get("language", "zh")
    initial_prompt = asr_cfg.get("initial_prompt", "")

    model = WhisperModel(model_size, device="cpu", compute_type="int8")
    audio = _decode_audio_16k(media_path)
    segs, _ = model.transcribe(
        audio,
        language=language,
        vad_filter=True,
        word_timestamps=True,
        initial_prompt=initial_prompt,
    )

    results: list[TranscriptSegment] = []
    for idx, s in enumerate(segs, start=1):
        words = [
            WordTimestamp(
                word=w.word.strip(),
                start=float(w.start),
                end=float(w.end),
                probability=float(getattr(w, "probability", 1.0)),
            )
            for w in (s.words or [])
            if w.word.strip()
            and not (w.word.strip().isascii() and float(getattr(w, "probability", 1.0)) < 0.05)
        ]
        clean_text = "".join(w.word for w in words).strip() if words else s.text.strip()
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
