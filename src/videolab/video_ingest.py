"""Direct Video -> faster-whisper Word-Level ASR -> Rough Cut -> LLM-Enriched Beat-Sync Planning Table."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Callable

from .director_pro import generate_planning_table
from .preflight import preflight_planning_table
from .schema import StylePresetId, VisualPlanningTable
from .timeline import probe_media_real_duration


def enrich_planning_with_llm(table: VisualPlanningTable, segments: list[dict[str, Any]]) -> tuple[VisualPlanningTable, dict[str, Any]]:
    """Optionally enrich titles, component choices, and transitions via unified LLM brain
    (Antigravity CLI / ChatGPT OAuth / OpenAI API), with silent zero-failure rule fallback.
    """
    try:
        from autocut.config import load_config
        from autocut.llm_brain import call_json_brain

        cfg = load_config()
        lines = [
            f"Row {r.row_id} [{r.start:.2f}-{r.end:.2f}s] word={r.trigger_word}@{r.trigger_time:.2f}s comp={r.component_type} title={r.title} sub={r.subtitle}"
            for r in table.rows
        ]
        prompt = (
            "你是顶级商业杂志与科技口播视频导演。请优化以下《视觉编排表》的每行标题（6-12字更有网感）与最契合的动效组件。\n"
            "可用组件：magazine_collage, vs_split, chapter_impact, kinetic_wall, halftone_sticker, spotlight_focus, code_diff_terminal, chart_reveal, chat_bubble_flow, torn_paper_gallery, outro_cta, opener_wall, behind_head, checklist, stat_counter, diagram_flow, prompt_box。\n"
            "只返回 JSON：{\"title\": \"总标题\", \"rows\": [{\"row_id\": 1, \"title\": \"新标题\", \"component_type\": \"magazine_collage\", \"transition_in\": \"slam\"}]}\n\n"
            + "\n".join(lines)
        )
        parsed, trace = call_json_brain(stage="VideoLab 导演编排优化", prompt=prompt, cfg=cfg)
        trace_dict = trace.model_dump()
        if parsed and isinstance(parsed.get("rows"), list):
            if parsed.get("title"):
                table.title = str(parsed["title"])[:24]
            by_id: dict[int, dict[str, Any]] = {}
            for x in parsed["rows"]:
                if isinstance(x, dict) and "row_id" in x:
                    try:
                        by_id[int(x["row_id"])] = x
                    except (TypeError, ValueError):
                        continue
            for r in table.rows:
                upd = by_id.get(r.row_id)
                if upd:
                    if upd.get("title"):
                        r.title = str(upd["title"])[:20]
                    if upd.get("component_type"):
                        try:
                            r.component_type = upd["component_type"]
                        except Exception:
                            pass
                    if upd.get("transition_in"):
                        try:
                            r.transition_in = upd["transition_in"]
                        except Exception:
                            pass
        return table, trace_dict
    except Exception as exc:
        return table, {"stage": "VideoLab 导演编排优化", "provider": "rules_fallback", "status": "fallback", "error": str(exc)}


def _extract_stereo_48k_wav(src_video: str | Path, out_wav: Path) -> str:
    import os
    import subprocess

    kw: dict[str, Any] = {"stdin": subprocess.DEVNULL}
    if os.name == "nt":
        kw["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error",
            "-i", str(src_video),
            "-vn", "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le",
            str(out_wav),
        ],
        check=True,
        **kw,
    )
    return str(out_wav)


def ingest_video_to_planning_table(
    video_path: str | Path,
    work_dir: str | Path,
    *,
    aspect: str = "16:9",
    fps: int = 30,
    style_preset: StylePresetId = "magazine_collage",
    bgm_mood: str = "magazine_funk",
    rough_cut: bool = True,
    use_llm: bool = False,
    fallback_script: str = "",
    enhance_voice: bool = True,
    detect_face: bool = True,
    matte_portrait: bool = False,
    matting_quality: str = "fast",
    on_progress: Callable[[int, str], None] | None = None,
) -> dict[str, Any]:
    """Fast local talking-head ingest:
    Raw MP4/MOV -> preprocess -> faster-whisper word-level ASR -> optional LLM semantic NG filter ->
    optional rough cut -> broadcast vocal chain (-16 LUFS) -> face safe-zone -> initial beat-sync《视觉编排表》.
    Heavy AI stages (subtitle polish, AI director, B-roll fetch) are decoupled by default (`use_llm=False`)
    so users can inspect raw ASR subtitles first and trigger each AI tool explicitly.
    """
    def _prog(pct: int, step: str) -> None:
        if on_progress:
            try:
                on_progress(pct, step)
            except Exception:
                pass

    cleaned_path = str(video_path).strip().strip('"').strip("'").strip("“”").strip()
    vid = Path(cleaned_path).resolve()
    if not vid.exists():
        raise FileNotFoundError(f"输入视频不存在: {cleaned_path}")
    wdir = Path(work_dir).resolve()
    wdir.mkdir(parents=True, exist_ok=True)

    _prog(6, "1/5 正在读取视频信息与标准化音视频...")
    info = probe_media_real_duration(vid)
    clean_video = str(vid)
    clean_audio = ""
    segments_dicts: list[dict[str, Any]] = []
    asr_mode = "faster_whisper"
    duration_out = info.duration
    llm_traces: list[dict[str, Any]] = []
    packaging: dict[str, Any] = {}

    try:
        from autocut.config import load_config
        from autocut.preprocess import preprocess_media
        from autocut.rough_cut import apply_edl_cut, build_edl, recompute_edl_timeline
        from autocut.transcribe import transcribe_media

        cfg = load_config()
        cfg = {
            **cfg,
            "rough_cut": {**cfg.get("rough_cut", {}), "enabled": rough_cut},
            **(
                {"director": {**cfg.get("director", {}), "provider": "rules"}}
                if not use_llm
                else {}
            ),
        }
        _prog(12, "1/5 正在标准化音视频并提取 16kHz 语音轨（4K 自动优化至 1080p）...")
        prep = preprocess_media(vid, wdir / "prep", cfg)
        _prog(28, "2/5 正在执行 faster-whisper 词级语音识别...")
        transcript = transcribe_media(prep["audio_16k"], cfg) if prep.get("audio_16k") else []
        if transcript:
            _prog(50, f"3/5 识别完成 ({len(transcript)} 句)，正在构建粗剪时间表...")
            edl = build_edl(
                source_video=prep["video"],
                transcript=transcript,
                duration_src=prep["info"].duration,
                width=prep["info"].width,
                height=prep["info"].height,
                fps=prep["info"].fps,
                cfg=cfg,
                has_alpha=prep["has_alpha"],
                alpha_video=prep["alpha_video"],
            )

            # P1-3: Run LLM semantic NG filtering BEFORE apply_edl_cut so video, audio, and subtitles stay 100% aligned!
            if use_llm and rough_cut:
                try:
                    from .ai_pipeline import semantic_rough_cut_segments
                    from .settings import load_settings

                    vl_settings = load_settings()
                    kept_candidates = [
                        {
                            "id": s.id,
                            "out_start": s.out_start,
                            "out_end": s.out_end,
                            "text": s.text,
                            "words": [w.model_dump() for w in s.words],
                        }
                        for s in edl.segments
                        if s.keep
                    ]
                    if len(kept_candidates) > 1:
                        _prog(54, "3/5 AI 语义去 NG 粗剪筛选中（切视频前对齐）...")
                        kept_after_llm, t1 = semantic_rough_cut_segments(kept_candidates, vl_settings)
                        llm_traces.append(t1)
                        kept_ids = {int(x["id"]) for x in kept_after_llm if "id" in x}
                        if kept_ids:
                            for s in edl.segments:
                                if s.keep and s.id not in kept_ids:
                                    s.keep = False
                                    s.reason = "AI 语义去NG"
                            edl = recompute_edl_timeline(edl, cfg)
                except Exception:
                    pass

            def _cut_prog(done: int, total: int) -> None:
                pct = 58 + int(round((done / max(1, total)) * 13))
                _prog(min(71, pct), f"3/5 正在切气口并合并粗剪 ({done}/{total} 段)...")

            if rough_cut:
                _prog(58, "3/5 正在切气口/停顿并合并粗剪视频...")
            else:
                _prog(58, "3/5 已关闭粗剪，直通原片与原始时间戳...")

            edl = apply_edl_cut(edl, wdir / "cuts", cfg, on_progress=_cut_prog)
            clean_video = edl.clean_video or prep["video"]
            clean_audio = edl.clean_audio or ""
            duration_out = max(1.0, edl.duration_out)
            segments_dicts = [
                {
                    "id": s.id,
                    "out_start": s.out_start,
                    "out_end": s.out_end,
                    "text": s.text,
                    "words": [w.model_dump() for w in s.words],
                }
                for s in edl.segments
                if s.keep
            ]
        else:
            clean_video = prep["video"]
            # P2-12: Empty ASR fallback extracts full-quality 48kHz stereo WAV instead of 16kHz mono ASR wav
            if prep["info"].has_audio:
                clean_audio = _extract_stereo_48k_wav(prep["video"], wdir / "clean_audio_48k.wav")
            else:
                clean_audio = ""
            duration_out = max(1.0, prep["info"].duration or info.duration)
    except Exception as exc:
        asr_mode = f"fallback ({exc.__class__.__name__})"

    # Broadcast vocal preprocessing chain (highpass + FFT denoise + compressor + -16 LUFS)
    voice_enhanced = False
    if enhance_voice and info.has_audio:
        _prog(73, "4/5 正在执行广播级 -16 LUFS 人声调音...")
        try:
            from .audio_fx import enhance_voice_broadcast

            enh_wav = enhance_voice_broadcast(clean_audio or clean_video, wdir / "voice_broadcast_48k.wav")
            clean_audio = str(enh_wav)
            voice_enhanced = True
        except Exception:
            pass

    # Dynamic speaker face safe-zone detection
    face_box: dict[str, Any] | None = None
    if detect_face:
        _prog(81, "4/5 正在探测人物脸部安全区...")
        try:
            from .matting import detect_speaker_face_box

            face_box = detect_speaker_face_box(clean_video)
        except Exception:
            face_box = None

    # Optional dynamic portrait matting (WebM VP9-Alpha for '字在人后')
    alpha_video = ""
    speaker_has_alpha = False
    matting_info: dict[str, Any] | None = None
    if matte_portrait:
        _prog(84, "正在生成透明通道人像（字在人后）...")
        try:
            from .matting import matte_portrait_video

            def _mat_prog(pct: int, step: str) -> None:
                mapped = 84 + int(round((pct / 100.0) * 5))
                _prog(min(89, mapped), step)

            mres = matte_portrait_video(
                clean_video,
                wdir / "speaker_alpha.webm",
                quality="high" if matting_quality == "high" else "fast",
                on_progress=_mat_prog,
            )
            alpha_video = mres["alpha_video"]
            speaker_has_alpha = True
            matting_info = mres
        except Exception:
            speaker_has_alpha = False

    # If silent/synthetic test video produced 0 spoken segments, fall back gracefully to evenly sliced script/placeholders
    if not segments_dicts:
        lines = [ln.strip() for ln in fallback_script.splitlines() if ln.strip()] or [
            "欢迎来到 VideoLab 全自动剪辑工作台",
            "第一条核心规则就是毫秒关键词卡点",
            "自动去坑体检加视觉 QA 一次过关",
        ]
        step = max(1.0, duration_out / len(lines))
        segments_dicts = [
            {"id": i + 1, "out_start": round(i * step, 3), "out_end": round(min(duration_out, (i + 1) * step), 3), "text": txt, "words": []}
            for i, txt in enumerate(lines)
        ]

    if use_llm:
        from .ai_pipeline import polish_subtitles_and_packaging
        from .settings import load_settings

        vl_settings = load_settings()
        _prog(89, "AI 字幕精校与封面文案生成中...")
        pkg = polish_subtitles_and_packaging(segments_dicts, topic_hint=vid.stem, settings=vl_settings)
        segments_dicts = pkg["segments"]
        packaging = {
            "cover_titles": pkg["cover_titles"],
            "social_caption": pkg["social_caption"],
            "hashtags": pkg["hashtags"],
        }
        llm_traces.append(pkg["trace"])

    _prog(91, "5/5 正在生成毫秒卡点初版《视觉编排表》...")
    table = generate_planning_table(
        segments=segments_dicts,
        duration_sec=duration_out,
        aspect=aspect,
        fps=fps,
        style_preset=style_preset,
    )
    table.bgm_mood = bgm_mood
    table.face_box = face_box
    table.speaker_has_alpha = speaker_has_alpha
    table.speaker_src = alpha_video or clean_video
    table.raw_speaker_src = clean_video
    table.audio_src = clean_audio

    if use_llm:
        from .ai_pipeline import ai_director_and_auto_broll
        from .settings import load_settings

        vl_settings = load_settings()
        _prog(94, "AI 导演分镜与空镜配词中...")
        table, t2 = ai_director_and_auto_broll(table, auto_fetch_broll=True, settings=vl_settings)
        llm_traces.append(t2)

    preflight = preflight_planning_table(table, auto_fix=True)
    _prog(100, f"ASR 识别与初版入表完成（{len(table.rows)} 镜头）")

    return {
        "clean_video": alpha_video or clean_video,
        "raw_clean_video": clean_video,
        "alpha_video": alpha_video,
        "speaker_has_alpha": speaker_has_alpha,
        "matting_info": matting_info,
        "clean_audio": clean_audio,
        "voice_enhanced": voice_enhanced,
        "face_box": face_box,
        "duration_src": info.duration,
        "duration_out": duration_out,
        "asr_mode": asr_mode,
        "segments": segments_dicts,
        "planning_table": table.model_dump(),
        "preflight": preflight.model_dump(),
        "llm_trace": llm_traces[-1] if llm_traces else None,
        "llm_traces": llm_traces,
        "packaging": packaging,
    }
