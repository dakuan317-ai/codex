"""Intelligent rough-cut engine:
- Compresses long silences using word boundaries / Silero VAD
- Filters pure filler utterances and trims leading/trailing filler words
- Uses LLM (with deterministic similarity fallback) to drop false starts / retakes
- Snaps cut points to word boundaries with padding + audio crossfades
- Remaps word & segment timestamps to the clean output timeline
"""

from __future__ import annotations

import json
import os
import re
import subprocess
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any

from .schema import EDL, EditSegment, TranscriptSegment, WordTimestamp


def _strip_punct(text: str) -> str:
    return re.sub(r"[\s，。！？、,.!?:;\"'“”‘’（）()]+", "", text).lower()


def _detect_retakes_llm(segments: list[EditSegment], cfg: dict[str, Any]) -> set[int]:
    """Identify false starts / repeated retakes using OpenAI/Anthropic if key is configured."""
    if len(segments) < 2:
        return set()

    lines = [f"[{s.id}] ({s.src_start:.2f}-{s.src_end:.2f}s): {s.text}" for s in segments]
    prompt = (
        "你是资深口播剪辑师。以下是按时间顺序排列的口播句子列表。\n"
        "请找出其中属于「说错重录 / 卡壳废句 / 重复开头但后面重说了一遍」的句子 ID。\n"
        "规则：如果连续两句意思高度重叠或前一句说到一半重来，只删前面失败的，保留最后表达完整的那一句。不要误删正常递进或总结。\n"
        "只返回 JSON：{\"drop_ids\": [1, 4], \"reasons\": {\"1\": \"重录前半句\"}}\n\n"
        + "\n".join(lines)
    )

    openai_key = os.getenv("OPENAI_API_KEY", "").strip()
    anthropic_key = os.getenv("ANTHROPIC_API_KEY", "").strip()
    dir_cfg = cfg.get("director", {})

    try:
        if openai_key:
            from openai import OpenAI
            client = OpenAI(api_key=openai_key, base_url=os.getenv("OPENAI_BASE_URL") or None)
            resp = client.chat.completions.create(
                model=dir_cfg.get("openai_model", "gpt-4o-mini"),
                temperature=0.0,
                response_format={"type": "json_object"},
                messages=[{"role": "user", "content": prompt}],
            )
            data = json.loads(resp.choices[0].message.content or "{}")
            return {int(i) for i in data.get("drop_ids", [])}
        if anthropic_key:
            import anthropic
            client = anthropic.Anthropic(api_key=anthropic_key)
            resp = client.messages.create(
                model=dir_cfg.get("anthropic_model", "claude-3-5-sonnet-latest"),
                max_tokens=512,
                temperature=0.0,
                messages=[{"role": "user", "content": prompt}],
            )
            text = resp.content[0].text
            m = re.search(r"\{.*\}", text, re.S)
            if m:
                data = json.loads(m.group(0))
                return {int(i) for i in data.get("drop_ids", [])}
    except Exception:
        pass

    return _detect_retakes_heuristic(segments)


def _detect_retakes_heuristic(segments: list[EditSegment]) -> set[int]:
    """Deterministic fallback: drop earlier segment when adjacent sentences share >= 60% prefix/similarity."""
    drops: set[int] = set()
    for i in range(len(segments) - 1):
        a = _strip_punct(segments[i].text)
        b = _strip_punct(segments[i + 1].text)
        if not a or not b:
            continue
        ratio = SequenceMatcher(None, a, b).ratio()
        prefix_len = min(len(a), len(b), 6)
        same_prefix = prefix_len >= 5 and a[:prefix_len] == b[:prefix_len]
        if ratio >= 0.62 or (same_prefix and ratio >= 0.42 and len(a) <= len(b)):
            drops.add(segments[i].id)
    return drops


def build_edl(
    source_video: str | Path,
    transcript: list[TranscriptSegment],
    duration_src: float,
    width: int,
    height: int,
    fps: float,
    cfg: dict[str, Any],
    is_digital_human: bool = False,
    has_alpha: bool = False,
    alpha_video: str = "",
) -> EDL:
    rc_cfg = cfg.get("rough_cut", {})
    enabled = bool(rc_cfg.get("enabled", True))
    pad_start = float(rc_cfg.get("pad_start_sec", 0.05))
    pad_end = float(rc_cfg.get("pad_end_sec", 0.07))
    min_silence = float(rc_cfg.get("min_silence_sec", 0.38))
    keep_pause = float(rc_cfg.get("keep_pause_sec", 0.12))
    fillers = {_strip_punct(w) for w in rc_cfg.get("filler_words", [])}

    edit_segments: list[EditSegment] = []
    for seg in transcript:
        words = list(seg.words)
        # Trim leading/trailing pure filler words if word timestamps exist
        while words and _strip_punct(words[0].word) in fillers and len(words) > 1:
            words.pop(0)
        while words and _strip_punct(words[-1].word) in fillers and len(words) > 1:
            words.pop()

        clean_text = _strip_punct(seg.text)
        is_pure_filler = clean_text in fillers or len(clean_text) == 0

        if words:
            s_start = max(0.0, words[0].start - pad_start)
            s_end = min(duration_src, words[-1].end + pad_end)
        else:
            s_start = max(0.0, seg.start - pad_start)
            s_end = min(duration_src, seg.end + pad_end)

        edit_segments.append(
            EditSegment(
                id=seg.id,
                src_start=round(s_start, 3),
                src_end=round(max(s_start + 0.05, s_end), 3),
                text=seg.text,
                keep=not (enabled and is_pure_filler),
                reason="纯语气词/空段" if (enabled and is_pure_filler) else "",
                words=words,
            )
        )

    # Retake detection on kept segments
    if enabled and rc_cfg.get("dedupe_retakes", True):
        kept = [s for s in edit_segments if s.keep]
        drop_ids = _detect_retakes_llm(kept, cfg)
        for s in edit_segments:
            if s.id in drop_ids:
                s.keep = False
                s.reason = "口误/重录废句"

    # Merge tiny gaps (< min_silence) and compute output timeline timestamps
    out_cursor = 0.0
    prev_kept: EditSegment | None = None
    for s in edit_segments:
        if not s.keep:
            continue
        if prev_kept is not None:
            gap = s.src_start - prev_kept.src_end
            if gap <= 0:
                # Overlap due to padding: pull current start forward so there's no duplicate audio
                s.src_start = round(prev_kept.src_end, 3)
                if s.src_end <= s.src_start + 0.04:
                    s.keep = False
                    s.reason = "相邻片段重叠合并"
                    continue
            elif gap < min_silence:
                # Natural short pause: preserve actual gap up to keep_pause
                out_cursor += min(gap, keep_pause)
            else:
                # Long silence compressed to natural breath pause
                out_cursor += keep_pause

        dur = s.src_end - s.src_start
        s.out_start = round(out_cursor, 3)
        s.out_end = round(out_cursor + dur, 3)

        # Remap word timestamps onto clean timeline
        remapped_words: list[WordTimestamp] = []
        for w in s.words:
            ws = max(0.0, w.start - s.src_start) + s.out_start
            we = max(ws + 0.02, w.end - s.src_start + s.out_start)
            remapped_words.append(
                WordTimestamp(
                    word=w.word,
                    start=round(min(ws, s.out_end), 3),
                    end=round(min(we, s.out_end), 3),
                    probability=w.probability,
                )
            )
        s.words = remapped_words
        out_cursor = s.out_end
        prev_kept = s

    return EDL(
        source_video=str(source_video),
        duration_src=round(duration_src, 3),
        duration_out=round(out_cursor, 3),
        width=width,
        height=height,
        fps=fps,
        is_digital_human=is_digital_human,
        has_alpha=has_alpha,
        alpha_video=alpha_video,
        segments=edit_segments,
    )


def apply_edl_cut(edl: EDL, work_dir: str | Path, cfg: dict[str, Any]) -> EDL:
    """Render rough-cut clean video (and optional alpha video) from EDL via ffmpeg."""
    work_dir = Path(work_dir)
    work_dir.mkdir(parents=True, exist_ok=True)
    kept = [s for s in edl.segments if s.keep]
    if not kept:
        raise ValueError("No kept segments in EDL; cannot render rough cut.")

    # Build contiguous clips preserving short pauses computed in out_start/out_end
    clip_paths: list[Path] = []
    alpha_clip_paths: list[Path] = []
    keep_pause = float(cfg.get("rough_cut", {}).get("keep_pause_sec", 0.12))
    fade_sec = float(cfg.get("rough_cut", {}).get("audio_crossfade_ms", 15)) / 1000.0

    for idx, seg in enumerate(kept):
        clip = work_dir / f"cut_{idx:04d}.mp4"
        dur = max(0.05, seg.src_end - seg.src_start)
        # Add subtle audio fade-in/out at cut boundaries to prevent clicks
        af = f"afade=t=in:st=0:d={fade_sec:.3f},afade=t=out:st={max(0.0, dur - fade_sec):.3f}:d={fade_sec:.3f}"
        # If there is a gap before this segment in out_timeline, pad end of previous or start of this
        subprocess.run(
            [
                "ffmpeg", "-y", "-v", "error",
                "-ss", f"{seg.src_start:.3f}", "-t", f"{dur:.3f}",
                "-i", edl.source_video,
                "-af", af,
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p",
                "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
                str(clip),
            ],
            check=True,
        )
        clip_paths.append(clip)

        if edl.has_alpha and edl.alpha_video:
            aclip = work_dir / f"acut_{idx:04d}.webm"
            subprocess.run(
                [
                    "ffmpeg", "-y", "-v", "error",
                    "-ss", f"{seg.src_start:.3f}", "-t", f"{dur:.3f}",
                    "-i", edl.alpha_video,
                    "-c:v", "libvpx-vp9", "-auto-alt-ref", "0", "-b:v", "2M",
                    "-an", str(aclip),
                ],
                check=True,
            )
            alpha_clip_paths.append(aclip)

        # Insert brief natural pause if out_timeline has gap to next segment
        if idx + 1 < len(kept):
            pause = kept[idx + 1].out_start - seg.out_end
            if pause > 0.03:
                pclip = work_dir / f"pause_{idx:04d}.mp4"
                # Hold last frame cleanly with silence
                last_src = max(0.0, seg.src_end - 0.04)
                subprocess.run(
                    [
                        "ffmpeg", "-y", "-v", "error",
                        "-ss", f"{last_src:.3f}", "-i", edl.source_video,
                        "-f", "lavfi", "-t", f"{pause:.3f}", "-i", "anullsrc=r=48000:cl=stereo",
                        "-t", f"{pause:.3f}",
                        "-vf", f"tpad=stop_mode=clone:stop_duration={pause:.3f}",
                        "-map", "0:v:0", "-map", "1:a:0",
                        "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p",
                        "-c:a", "aac", "-b:a", "192k",
                        str(pclip),
                    ],
                    check=True,
                )
                clip_paths.append(pclip)
                if edl.has_alpha and edl.alpha_video:
                    apclip = work_dir / f"apause_{idx:04d}.webm"
                    subprocess.run(
                        [
                            "ffmpeg", "-y", "-v", "error",
                            "-ss", f"{last_src:.3f}", "-i", edl.alpha_video,
                            "-t", f"{pause:.3f}",
                            "-vf", f"tpad=stop_mode=clone:stop_duration={pause:.3f},format=yuva420p",
                            "-c:v", "libvpx-vp9", "-auto-alt-ref", "0", "-b:v", "2M",
                            "-an", str(apclip),
                        ],
                        check=True,
                    )
                    alpha_clip_paths.append(apclip)

    concat_list = work_dir / "concat.txt"
    concat_list.write_text("\n".join(f"file '{p.resolve()}'" for p in clip_paths), encoding="utf-8")
    clean_video = work_dir / "clean_speaker.mp4"
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error",
            "-f", "concat", "-safe", "0", "-i", str(concat_list),
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
            str(clean_video),
        ],
        check=True,
    )
    edl.clean_video = str(clean_video)

    clean_audio = work_dir / "clean_audio.wav"
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-i", str(clean_video), "-vn", "-ar", "48000", "-ac", "2", str(clean_audio)],
        check=True,
    )
    edl.clean_audio = str(clean_audio)

    if alpha_clip_paths:
        aconcat = work_dir / "aconcat.txt"
        aconcat.write_text("\n".join(f"file '{p.resolve()}'" for p in alpha_clip_paths), encoding="utf-8")
        clean_alpha = work_dir / "clean_speaker_alpha.webm"
        subprocess.run(
            [
                "ffmpeg", "-y", "-v", "error",
                "-f", "concat", "-safe", "0", "-i", str(aconcat),
                "-c:v", "libvpx-vp9", "-auto-alt-ref", "0", "-b:v", "2M",
                str(clean_alpha),
            ],
            check=True,
        )
        edl.alpha_video = str(clean_alpha)

    return edl
