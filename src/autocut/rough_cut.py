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

from .llm_brain import call_json_brain
from .schema import EDL, EditSegment, ModelCallTrace, TranscriptSegment, WordTimestamp


def _strip_punct(text: str) -> str:
    return re.sub(r"[\s，。！？、,.!?:;\"'“”‘’（）()]+", "", text).lower()


def _parse_int_id(raw: Any) -> int | None:
    if isinstance(raw, bool):
        return None
    if isinstance(raw, int):
        return raw
    m = re.search(r"-?\d+", str(raw or ""))
    return int(m.group(0)) if m else None


def _detect_retakes_llm(segments: list[EditSegment], cfg: dict[str, Any]) -> tuple[set[int], ModelCallTrace | None]:
    """Identify false starts / repeated retakes using unified LLM brain (Antigravity / ChatGPT OAuth / API)."""
    if len(segments) < 2:
        return set(), None

    lines = [f"[{s.id}] ({s.src_start:.2f}-{s.src_end:.2f}s): {s.text}" for s in segments]
    prompt = (
        "你是资深口播剪辑师。以下是按时间顺序排列的口播句子列表。\n"
        "请找出其中属于「说错重录 / 卡壳废句 / 重复开头但后面重说了一遍」的句子 ID。\n"
        "规则：如果连续两句意思高度重叠或前一句说到一半重来，只删前面失败的，保留最后表达完整的那一句。不要误删正常递进或总结。\n"
        "只返回 JSON：{\"drop_ids\": [1, 4], \"reasons\": {\"1\": \"重录前半句\"}}\n\n"
        + "\n".join(lines)
    )

    data, trace = call_json_brain(stage="口误重录判重 (Retake Detection)", prompt=prompt, cfg=cfg)
    if data and isinstance(data.get("drop_ids"), list):
        valid_ids = {s.id for s in segments}
        parsed_ids: set[int] = set()
        for item in data.get("drop_ids", []):
            pid = _parse_int_id(item)
            if pid is not None and pid in valid_ids:
                parsed_ids.add(pid)
        return parsed_ids, trace

    return _detect_retakes_heuristic(segments), trace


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


def recompute_edl_timeline(edl: EDL, cfg: dict[str, Any]) -> EDL:
    """Recompute output timeline timestamps (out_start/out_end/words/duration_out) after modifying segment `keep` flags."""
    rc_cfg = cfg.get("rough_cut", {})
    enabled = bool(rc_cfg.get("enabled", True))
    min_silence = float(rc_cfg.get("min_silence_sec", 0.38))
    keep_pause = float(rc_cfg.get("keep_pause_sec", 0.12))

    if not enabled:
        for s in edl.segments:
            if not s.keep:
                continue
            s.out_start = round(s.src_start, 3)
            s.out_end = round(s.src_end, 3)
        edl.duration_out = round(edl.duration_src, 3)
        return edl

    out_cursor = 0.0
    prev_kept: EditSegment | None = None
    for s in edl.segments:
        if not s.keep:
            continue
        prev_out_start = s.out_start
        if prev_kept is not None:
            gap = s.src_start - prev_kept.src_end
            if gap <= 0:
                s.src_start = round(prev_kept.src_end, 3)
                if s.src_end <= s.src_start + 0.04:
                    s.keep = False
                    s.reason = "相邻片段重叠合并"
                    continue
            elif gap < min_silence:
                out_cursor += min(gap, keep_pause)
            else:
                out_cursor += keep_pause

        dur = max(0.05, s.src_end - s.src_start)
        s.out_start = round(out_cursor, 3)
        s.out_end = round(out_cursor + dur, 3)

        # Shift existing word timestamps by delta (or relative to src_start on initial build)
        delta = s.out_start - prev_out_start
        if s.words and abs(delta) > 1e-4:
            shifted_words: list[WordTimestamp] = []
            for w in s.words:
                ws = max(s.out_start, min(s.out_end, w.start + delta))
                we = max(ws + 0.02, min(s.out_end, w.end + delta))
                shifted_words.append(
                    WordTimestamp(
                        word=w.word,
                        start=round(ws, 3),
                        end=round(min(we, s.out_end), 3),
                        probability=w.probability,
                    )
                )
            s.words = shifted_words
        out_cursor = s.out_end
        prev_kept = s

    edl.duration_out = round(out_cursor, 3)
    return edl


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

    # Passthrough mode when rough_cut is disabled: preserve original video & exact timestamps untouched
    if not enabled:
        pass_segments: list[EditSegment] = []
        for seg in transcript:
            s_start = round(max(0.0, seg.start), 3)
            s_end = round(min(duration_src, max(s_start + 0.05, seg.end)), 3)
            pass_words = [
                WordTimestamp(
                    word=w.word,
                    start=round(max(0.0, min(duration_src, w.start)), 3),
                    end=round(max(0.0, min(duration_src, w.end)), 3),
                    probability=w.probability,
                )
                for w in seg.words
            ]
            pass_segments.append(
                EditSegment(
                    id=seg.id,
                    src_start=s_start,
                    src_end=s_end,
                    out_start=s_start,
                    out_end=s_end,
                    text=seg.text,
                    keep=True,
                    reason="",
                    words=pass_words,
                )
            )
        return EDL(
            source_video=str(source_video),
            duration_src=round(duration_src, 3),
            duration_out=round(duration_src, 3),
            width=width,
            height=height,
            fps=fps,
            is_digital_human=is_digital_human,
            has_alpha=has_alpha,
            alpha_video=alpha_video,
            segments=pass_segments,
            model_calls=[],
        )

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
                keep=not is_pure_filler,
                reason="纯语气词/空段" if is_pure_filler else "",
                words=words,
            )
        )

    # Retake detection on kept segments
    traces: list[ModelCallTrace] = []
    if rc_cfg.get("dedupe_retakes", True):
        kept = [s for s in edit_segments if s.keep]
        drop_ids, retake_trace = _detect_retakes_llm(kept, cfg)
        if retake_trace:
            traces.append(retake_trace)
        if len(drop_ids) < len(kept):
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
        model_calls=traces,
    )


def _subproc_kwargs() -> dict[str, Any]:
    kw: dict[str, Any] = {"stdin": subprocess.DEVNULL}
    if os.name == "nt":
        kw["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    return kw


def _source_has_audio(path: str | Path) -> bool:
    try:
        res = subprocess.run(
            [
                "ffprobe", "-v", "error",
                "-select_streams", "a:0",
                "-show_entries", "stream=codec_type",
                "-of", "csv=p=0",
                str(path),
            ],
            capture_output=True,
            text=True,
            check=False,
            **_subproc_kwargs(),
        )
        return "audio" in (res.stdout or "").lower()
    except Exception:
        return True


def apply_edl_cut(
    edl: EDL,
    work_dir: str | Path,
    cfg: dict[str, Any],
    on_progress: Any | None = None,
) -> EDL:
    """Render rough-cut clean video (and optional alpha video) from EDL via ffmpeg.

    - When rough_cut is disabled: passes through source video & original timestamps without re-encoding.
    - When rough_cut is enabled: uses frame-quantized video clips + lossless 48kHz PCM WAV concatenation
      followed by a SINGLE final AAC encode (zero cumulative AAC priming drift), and extracts a single still
      frame for pause freezes so cut-out NG motion frames never leak into pause segments.
    """
    work_dir = Path(work_dir)
    work_dir.mkdir(parents=True, exist_ok=True)
    sp_kw = _subproc_kwargs()
    has_audio = _source_has_audio(edl.source_video)

    # Passthrough when rough_cut is disabled: zero re-encoding, zero pause cutting!
    if not bool(cfg.get("rough_cut", {}).get("enabled", True)):
        edl.clean_video = edl.source_video
        if has_audio:
            clean_audio = work_dir / "clean_audio.wav"
            subprocess.run(
                [
                    "ffmpeg", "-y", "-v", "error",
                    "-i", edl.source_video,
                    "-vn", "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le",
                    str(clean_audio),
                ],
                check=True,
                **sp_kw,
            )
            edl.clean_audio = str(clean_audio)
        else:
            edl.clean_audio = ""
        if on_progress is not None:
            try:
                on_progress(1, 1)
            except Exception:
                pass
        return edl

    kept = [s for s in edl.segments if s.keep]
    if not kept:
        raise ValueError("No kept segments in EDL; cannot render rough cut.")

    video_clip_paths: list[Path] = []
    pcm_clip_paths: list[Path] = []
    alpha_clip_paths: list[Path] = []
    fade_sec = float(cfg.get("rough_cut", {}).get("audio_crossfade_ms", 15)) / 1000.0
    fps_int = max(15, int(round(edl.fps or 30)))
    fps_val = str(fps_int)
    total_kept = len(kept)

    # Track exact frame-quantized output timeline so video, audio, and subtitles never drift even 1 frame
    actual_cursor = 0.0
    for idx, seg in enumerate(kept):
        raw_dur = max(0.05, seg.src_end - seg.src_start)
        n_frames = max(2, int(round(raw_dur * fps_int)))
        exact_dur = n_frames / float(fps_int)

        vclip = work_dir / f"vcut_{idx:04d}.mp4"
        subprocess.run(
            [
                "ffmpeg", "-y", "-v", "error",
                "-ss", f"{seg.src_start:.3f}",
                "-i", edl.source_video,
                "-vf", f"fps={fps_val},scale=trunc(iw/2)*2:trunc(ih/2)*2",
                "-frames:v", str(n_frames),
                "-video_track_timescale", "90000",
                "-c:v", "libx264", "-preset", "ultrafast", "-crf", "19", "-pix_fmt", "yuv420p",
                "-an",
                str(vclip),
            ],
            check=True,
            **sp_kw,
        )
        video_clip_paths.append(vclip)

        # Lossless 48kHz stereo PCM audio clip of exact `exact_dur` (zero AAC priming drift!)
        aclip_wav = work_dir / f"acut_{idx:04d}.wav"
        if has_audio:
            fade_eff = min(fade_sec, exact_dur * 0.25)
            af = (
                f"atrim=0:{exact_dur:.6f},asetpts=PTS-STARTPTS,"
                f"afade=t=in:st=0:d={fade_eff:.3f},"
                f"afade=t=out:st={max(0.0, exact_dur - fade_eff):.3f}:d={fade_eff:.3f},"
                f"apad=whole_dur={exact_dur:.6f}"
            )
            subprocess.run(
                [
                    "ffmpeg", "-y", "-v", "error",
                    "-ss", f"{seg.src_start:.3f}",
                    "-i", edl.source_video,
                    "-vn", "-af", af,
                    "-t", f"{exact_dur:.6f}",
                    "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le",
                    str(aclip_wav),
                ],
                check=True,
                **sp_kw,
            )
        else:
            subprocess.run(
                [
                    "ffmpeg", "-y", "-v", "error",
                    "-f", "lavfi", "-t", f"{exact_dur:.6f}", "-i", "anullsrc=r=48000:cl=stereo",
                    "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le",
                    str(aclip_wav),
                ],
                check=True,
                **sp_kw,
            )
        pcm_clip_paths.append(aclip_wav)

        if edl.has_alpha and edl.alpha_video:
            alclip = work_dir / f"alcut_{idx:04d}.webm"
            subprocess.run(
                [
                    "ffmpeg", "-y", "-v", "error",
                    "-ss", f"{seg.src_start:.3f}",
                    "-i", edl.alpha_video,
                    "-vf", f"fps={fps_val},format=yuva420p",
                    "-frames:v", str(n_frames),
                    "-c:v", "libvpx-vp9", "-auto-alt-ref", "0", "-b:v", "2M",
                    "-an", str(alclip),
                ],
                check=True,
                **sp_kw,
            )
            alpha_clip_paths.append(alclip)

        # Update segment timestamps to exact quantized timeline
        prev_out_s = seg.out_start
        seg.out_start = round(actual_cursor, 3)
        seg.out_end = round(actual_cursor + exact_dur, 3)
        delta = seg.out_start - prev_out_s
        if seg.words and abs(delta) > 1e-4:
            for w in seg.words:
                w.start = round(max(seg.out_start, min(seg.out_end, w.start + delta)), 3)
                w.end = round(max(w.start + 0.02, min(seg.out_end, w.end + delta)), 3)
        actual_cursor += exact_dur

        # Insert brief natural pause if out_timeline has gap to next segment
        if idx + 1 < total_kept:
            pause = kept[idx + 1].out_start - (prev_out_s + raw_dur)
            if pause > 0.03:
                p_frames = max(1, int(round(pause * fps_int)))
                p_dur = p_frames / float(fps_int)
                # Extract EXACTLY 1 still frame at the end of kept segment, then freeze-loop it.
                # This guarantees zero leak of subsequent cut-out NG motion frames!
                last_src = max(seg.src_start, seg.src_end - (1.0 / fps_int))
                still_png = work_dir / f"pause_frame_{idx:04d}.png"
                subprocess.run(
                    [
                        "ffmpeg", "-y", "-v", "error",
                        "-ss", f"{last_src:.3f}",
                        "-i", edl.source_video,
                        "-frames:v", "1",
                        "-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2",
                        str(still_png),
                    ],
                    check=True,
                    **sp_kw,
                )
                pvclip = work_dir / f"vpause_{idx:04d}.mp4"
                subprocess.run(
                    [
                        "ffmpeg", "-y", "-v", "error",
                        "-loop", "1", "-framerate", fps_val, "-i", str(still_png),
                        "-frames:v", str(p_frames),
                        "-video_track_timescale", "90000",
                        "-c:v", "libx264", "-preset", "ultrafast", "-crf", "19", "-pix_fmt", "yuv420p",
                        "-an",
                        str(pvclip),
                    ],
                    check=True,
                    **sp_kw,
                )
                video_clip_paths.append(pvclip)

                pawav = work_dir / f"apause_{idx:04d}.wav"
                subprocess.run(
                    [
                        "ffmpeg", "-y", "-v", "error",
                        "-f", "lavfi", "-t", f"{p_dur:.6f}", "-i", "anullsrc=r=48000:cl=stereo",
                        "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le",
                        str(pawav),
                    ],
                    check=True,
                    **sp_kw,
                )
                pcm_clip_paths.append(pawav)

                if edl.has_alpha and edl.alpha_video:
                    astill_png = work_dir / f"apause_frame_{idx:04d}.png"
                    subprocess.run(
                        [
                            "ffmpeg", "-y", "-v", "error",
                            "-c:v", "libvpx-vp9",
                            "-ss", f"{last_src:.3f}",
                            "-i", edl.alpha_video,
                            "-frames:v", "1",
                            "-pix_fmt", "rgba",
                            str(astill_png),
                        ],
                        check=True,
                        **sp_kw,
                    )
                    apclip = work_dir / f"alpause_{idx:04d}.webm"
                    subprocess.run(
                        [
                            "ffmpeg", "-y", "-v", "error",
                            "-loop", "1", "-framerate", fps_val, "-i", str(astill_png),
                            "-frames:v", str(p_frames),
                            "-vf", "format=yuva420p",
                            "-c:v", "libvpx-vp9", "-auto-alt-ref", "0", "-b:v", "2M",
                            "-an", str(apclip),
                        ],
                        check=True,
                        **sp_kw,
                    )
                    alpha_clip_paths.append(apclip)

                actual_cursor += p_dur

        if on_progress is not None:
            try:
                on_progress(idx + 1, total_kept)
            except Exception:
                pass

    edl.duration_out = round(actual_cursor, 3)

    def _quote_concat_path(p: Path) -> str:
        s = p.resolve().as_posix().replace("'", "'\\''")
        return f"file '{s}'"

    # 1. Losslessly concatenate PCM WAV clips -> single clean_audio.wav (0ms AAC priming drift!)
    pcm_concat = work_dir / "pcm_concat.txt"
    pcm_concat.write_text("\n".join(_quote_concat_path(p) for p in pcm_clip_paths), encoding="utf-8")
    clean_audio = work_dir / "clean_audio.wav"
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error",
            "-f", "concat", "-safe", "0", "-i", str(pcm_concat),
            "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le",
            str(clean_audio),
        ],
        check=True,
        **sp_kw,
    )
    edl.clean_audio = str(clean_audio)

    # 2. Concatenate video-only clips & mux clean_audio.wav with ONE single AAC encode
    vconcat_list = work_dir / "vconcat.txt"
    vconcat_list.write_text("\n".join(_quote_concat_path(p) for p in video_clip_paths), encoding="utf-8")
    clean_video = work_dir / "clean_speaker.mp4"
    try:
        subprocess.run(
            [
                "ffmpeg", "-y", "-v", "error",
                "-f", "concat", "-safe", "0", "-i", str(vconcat_list),
                "-i", str(clean_audio),
                "-map", "0:v:0", "-map", "1:a:0",
                "-c:v", "copy",
                "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
                "-movflags", "+faststart",
                "-shortest",
                str(clean_video),
            ],
            check=True,
            **sp_kw,
        )
    except Exception:
        subprocess.run(
            [
                "ffmpeg", "-y", "-v", "error",
                "-f", "concat", "-safe", "0", "-i", str(vconcat_list),
                "-i", str(clean_audio),
                "-map", "0:v:0", "-map", "1:a:0",
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "19", "-pix_fmt", "yuv420p",
                "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
                "-movflags", "+faststart",
                "-shortest",
                str(clean_video),
            ],
            check=True,
            **sp_kw,
        )
    edl.clean_video = str(clean_video)

    if alpha_clip_paths:
        aconcat = work_dir / "aconcat.txt"
        aconcat.write_text("\n".join(_quote_concat_path(p) for p in alpha_clip_paths), encoding="utf-8")
        clean_alpha = work_dir / "clean_speaker_alpha.webm"
        subprocess.run(
            [
                "ffmpeg", "-y", "-v", "error",
                "-f", "concat", "-safe", "0", "-i", str(aconcat),
                "-c:v", "libvpx-vp9", "-auto-alt-ref", "0", "-b:v", "2M",
                str(clean_alpha),
            ],
            check=True,
            **sp_kw,
        )
        edl.alpha_video = str(clean_alpha)

    return edl
