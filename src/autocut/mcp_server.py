"""MCP Server for AutoCut: lets Claude Desktop / Claude Code / Codex / Cursor
act as the zero-extra-API-key Director over your existing subscription.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from mcp.server.mcpserver import MCPServer

from .avatar import generate_heygen_avatar, render_placeholder_avatar, synthesize_tts
from .broll import fetch_broll_clip
from .cli import run_pipeline
from .config import load_config, load_director_skill
from .preprocess import preprocess_media
from .render import render_with_remotion
from .rough_cut import apply_edl_cut, build_edl
from .schema import EDL, Storyboard, WordTimestamp
from .transcribe import transcribe_media

mcp = MCPServer("autocut")


@mcp.tool(description="Step 1: Preprocess video (or generate TTS/avatar from script_text) and transcribe with word-level timestamps.")
def prepare_media_for_edit(
    input_video: str = "",
    script_text: str = "",
    out_dir: str = "output/mcp_job",
    use_heygen: bool = False,
) -> dict[str, Any]:
    """Prepares media, runs ASR, builds initial EDL (without dropping retakes yet), and returns segments for LLM review."""
    cfg = load_config()
    out_root = Path(out_dir).resolve()
    work_dir = out_root / "work"
    work_dir.mkdir(parents=True, exist_ok=True)

    is_digital = False
    if script_text and not input_video:
        is_digital = True
        cfg = {
            **cfg,
            "asr": {
                **cfg.get("asr", {}),
                "initial_prompt": f"{cfg.get('asr', {}).get('initial_prompt', '')} {script_text[:240]}".strip(),
            },
        }
        if use_heygen:
            raw_vid = work_dir / "digital_human.mp4"
            generate_heygen_avatar(script_text=script_text, out_video=raw_vid, cfg=cfg)
        else:
            tts_mp3 = synthesize_tts(script_text, work_dir / "tts.mp3", cfg)
            raw_vid = render_placeholder_avatar(tts_mp3, work_dir / "avatar_preview.mp4")
        input_video = str(raw_vid)

    if not input_video:
        raise ValueError("Provide either input_video or script_text.")

    prep = preprocess_media(input_video, work_dir, cfg)
    info = prep["info"]
    transcript = transcribe_media(prep["audio_16k"], cfg)

    # Build initial EDL with retake dedupe off so the calling MCP client LLM can inspect & decide drop_ids
    cfg_no_dedupe = {**cfg, "rough_cut": {**cfg.get("rough_cut", {}), "dedupe_retakes": False}}
    edl = build_edl(
        source_video=prep["video"],
        transcript=transcript,
        duration_src=info.duration,
        width=info.width,
        height=info.height,
        fps=info.fps,
        cfg=cfg_no_dedupe,
        is_digital_human=is_digital,
        has_alpha=prep["has_alpha"],
        alpha_video=prep["alpha_video"],
    )
    edl_path = out_root / "edl_draft.json"
    edl_path.write_text(edl.model_dump_json(indent=2), encoding="utf-8")

    return {
        "edl_draft_path": str(edl_path),
        "duration_src": edl.duration_src,
        "segments": [
            {"id": s.id, "start": s.src_start, "end": s.src_end, "text": s.text, "keep": s.keep, "reason": s.reason}
            for s in edl.segments
        ],
        "next_step": "Review segments for retakes/false starts, then call apply_rough_cut_and_get_timeline with drop_ids.",
    }


@mcp.tool(description="Step 2: Apply rough-cut drops, cut & concatenate clean speaker video, and return timeline + director skill rules.")
def apply_rough_cut_and_get_timeline(
    edl_draft_path: str,
    drop_ids: list[int] | None = None,
    out_dir: str = "output/mcp_job",
) -> dict[str, Any]:
    """Marks drop_ids as keep=False, recomputes clean timeline, renders clean_speaker.mp4, and returns Storyboard schema guide."""
    cfg = load_config()
    out_root = Path(out_dir).resolve()
    work_dir = out_root / "work"
    edl = EDL(**json.loads(Path(edl_draft_path).read_text(encoding="utf-8")))

    drop_set = set(drop_ids or [])
    for s in edl.segments:
        if s.id in drop_set:
            s.keep = False
            s.reason = "MCP 导演标记重录/废句"

    # Recompute output timeline cleanly
    keep_pause = float(cfg.get("rough_cut", {}).get("keep_pause_sec", 0.12))
    min_silence = float(cfg.get("rough_cut", {}).get("min_silence_sec", 0.38))
    out_cursor = 0.0
    prev_kept = None
    for s in edl.segments:
        if not s.keep:
            continue
        if prev_kept is not None:
            gap = s.src_start - prev_kept.src_end
            if gap <= 0:
                s.src_start = round(prev_kept.src_end, 3)
                if s.src_end <= s.src_start + 0.04:
                    s.keep = False
                    continue
            elif gap < min_silence:
                out_cursor += min(gap, keep_pause)
            else:
                out_cursor += keep_pause
        dur = s.src_end - s.src_start
        s.out_start = round(out_cursor, 3)
        s.out_end = round(out_cursor + dur, 3)
        s.words = [
            WordTimestamp(
                word=w.word,
                start=round(min(max(0.0, w.start - s.src_start) + s.out_start, s.out_end), 3),
                end=round(min(max(0.02, w.end - s.src_start) + s.out_start, s.out_end), 3),
                probability=w.probability,
            )
            for w in s.words
        ]
        out_cursor = s.out_end
        prev_kept = s

    edl.duration_out = round(out_cursor, 3)
    edl = apply_edl_cut(edl, work_dir / "cuts", cfg)
    edl_path = out_root / "edl.json"
    edl_path.write_text(edl.model_dump_json(indent=2), encoding="utf-8")

    return {
        "edl_path": str(edl_path),
        "clean_video": edl.clean_video,
        "clean_audio": edl.clean_audio,
        "speaker_has_alpha": edl.has_alpha,
        "duration_out": edl.duration_out,
        "clean_segments": [
            {"id": s.id, "start": s.out_start, "end": s.out_end, "text": s.text}
            for s in edl.segments
            if s.keep
        ],
        "director_skill": load_director_skill(),
        "storyboard_schema": Storyboard.model_json_schema(),
        "next_step": "Build a Storyboard JSON using clean_segments + director_skill, then call render_storyboard.",
    }


@mcp.tool(description="Optional Step: Fetch a B-roll video/image clip by English search query (Pexels API or local assets/broll).")
def fetch_broll(
    query: str,
    dest_dir: str = "output/mcp_job/broll",
    orientation: str = "landscape",
) -> dict[str, Any]:
    cfg = load_config()
    path = fetch_broll_clip(query, dest_dir, cfg, orientation=orientation)
    return {"query": query, "media_src": path or ""}


@mcp.tool(description="Step 3: Mix UI SFX + optional BGM ducking and render final 16:9 or 9:16 MP4 via Remotion from Storyboard JSON.")
def render_storyboard(
    storyboard_json: str,
    out_mp4: str = "output/mcp_job/final.mp4",
    work_dir: str = "output/mcp_job/render",
) -> dict[str, Any]:
    cfg = load_config()
    sb = Storyboard(**json.loads(storyboard_json))
    out_path = render_with_remotion(sb, out_mp4, work_dir, cfg)
    return {"rendered_mp4": str(out_path), "width": sb.width, "height": sb.height, "duration_sec": sb.duration_sec}


@mcp.tool(description="One-shot autopilot: run full rough cut + director + Remotion render from a video path or script text.")
def auto_run_all(
    input_video: str = "",
    script_text: str = "",
    out_dir: str = "output/mcp_auto",
    aspect: str = "16:9",
    title: str = "",
    use_heygen: bool = False,
    dry_run: bool = False,
) -> dict[str, Any]:
    script_path: str | None = None
    if script_text and not input_video:
        out_root = Path(out_dir).resolve()
        out_root.mkdir(parents=True, exist_ok=True)
        sp = out_root / "script.txt"
        sp.write_text(script_text, encoding="utf-8")
        script_path = str(sp)
    return run_pipeline(
        input_video=input_video or None,
        script_file=script_path,
        out_dir=out_dir,
        aspect=aspect,
        title=title,
        use_avatar_api=use_heygen,
        render=not dry_run,
    )


def main() -> None:
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
