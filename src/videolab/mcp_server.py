"""Standalone VideoLab MCP Server (videolab-mcp).

Exposes all 4 pillars over stdio MCP so Antigravity / Gemini 4 Neon / Claude / Codex
can directly operate multi-track projects, Vibe Motion 60fps scenes, reference style cloning,
Visual Planning Tables, Preflight Auto-Fix, Halftone Stickers, and Keyframe Visual QA.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from mcp.server.mcpserver import MCPServer

from .director_pro import (
    create_halftone_sticker,
    generate_planning_table,
    planning_table_to_storyboard,
)
from .preflight import preflight_planning_table, preflight_project
from .render_bridge import render_videolab_storyboard
from .schema import MotionScene, StylePresetId, VideoLabStoryboard, VisualPlanningTable
from .styles import (
    analyze_reference_video,
    get_style_preset,
    list_shotcraft_recipes,
    list_style_presets,
)
from .timeline import MultiTrackEngine, probe_media_real_duration, render_multitrack_ffmpeg
from .vibe_motion import render_vibe_motion
from .visual_qa import audit_video_keyframes

mcp = MCPServer("videolab")
_engine = MultiTrackEngine()


@mcp.tool(description="List built-in style presets (magazine_collage, cyber_desk, hyperframes_minimal, cinema_shader) and 12 Shotcraft motion recipes.")
def videolab_list_presets_and_recipes(texture: str = "") -> dict[str, Any]:
    return {
        "style_presets": [p.model_dump() for p in list_style_presets()],
        "shotcraft_recipes": [r.model_dump() for r in list_shotcraft_recipes(texture or None)],
    }


@mcp.tool(description="Pillar 1: Create an isolated multi-track project (V1-V4 / A1-A3) with clean workspace and pitfall guards.")
def videolab_create_project(
    name: str = "VideoLab Project",
    width: int = 1920,
    height: int = 1080,
    fps: int = 30,
    style_preset: str = "magazine_collage",
    low_memory_2d_mode: bool = True,
) -> dict[str, Any]:
    proj = _engine.create_project(
        name=name,
        width=width,
        height=height,
        fps=fps,
        style_preset=style_preset,  # type: ignore[arg-type]
        low_memory_2d_mode=low_memory_2d_mode,
    )
    return proj.model_dump()


@mcp.tool(description="Pillar 1: Probe real media duration and place a clip onto a track (V1-V4/A1-A3) with integer-frame snapping, normalized [-0.5..0.5] coords, collision avoidance, and optional A1 audio separation.")
def videolab_add_clip(
    project_id: str,
    track_id: str,
    name: str,
    source_path: str = "",
    start_sec: float = 0.0,
    duration_sec: float | None = None,
    x: float = 0.0,
    y: float = 0.0,
    width: float = 1.0,
    height: float = 1.0,
    muted: bool = False,
    separate_audio: bool = True,
) -> dict[str, Any]:
    proj = _engine.load_project(project_id)
    clip = _engine.add_clip(
        proj,
        track_id=track_id,
        name=name,
        source_path=source_path,
        start_sec=start_sec,
        duration_sec=duration_sec,
        rect={"x": x, "y": y, "width": width, "height": height},
        muted=muted,
        separate_audio=separate_audio,
    )
    return {"clip": clip.model_dump(), "project_duration_sec": proj.duration_sec}


@mcp.tool(description="Pillar 1: Build and optionally render a side-by-side Before/After comparison video using normalized [-0.25, +0.25] coordinates and muted original audio.")
def videolab_build_comparison(
    left_video: str,
    right_video: str,
    title: str = "原片 vs AI 成片对比",
    out_mp4: str = "",
    orientation: str = "horizontal",
    fps: int = 30,
) -> dict[str, Any]:
    proj = _engine.create_split_comparison(
        left_video=left_video,
        right_video=right_video,
        title=title,
        orientation=orientation,
        fps=fps,
    )
    rendered = ""
    if out_mp4:
        rendered = str(render_multitrack_ffmpeg(proj, out_mp4))
    return {"project": proj.model_dump(), "rendered_mp4": rendered}


@mcp.tool(description="Pillar 2: Render a Vibe Motion 60fps clip (2d_canvas / spring_ui / camera_3d / shader_fx) from a Shotcraft recipe or custom HTML/Canvas code.")
def videolab_render_vibe_motion(
    recipe_id: str = "kinetic_20_wall",
    texture: str = "2d_canvas",
    title: str = "Vibe Motion Studio",
    subtitle: str = "2D Math 60fps Engine",
    duration_sec: float = 3.0,
    fps: int = 60,
    width: int = 1280,
    height: int = 720,
    style_preset: str = "magazine_collage",
    out_mp4: str = "output/videolab_motion/motion.mp4",
    low_memory_2d: bool = True,
    with_sfx: bool = True,
    custom_html: str = "",
) -> dict[str, Any]:
    preset = get_style_preset(style_preset)
    scene = MotionScene(
        id=f"vm_{recipe_id}",
        recipe_id=recipe_id,
        texture=texture,  # type: ignore[arg-type]
        width=width,
        height=height,
        fps=fps,
        duration_sec=duration_sec,
        title=title,
        subtitle=subtitle,
        palette=preset.palette,
        custom_html=custom_html,
    )
    work_dir = Path(out_mp4).resolve().parent / f"work_{recipe_id}"
    return render_vibe_motion(scene, out_mp4=out_mp4, work_dir=work_dir, low_memory_2d=low_memory_2d, with_sfx=with_sfx)


@mcp.tool(description="Pillar 3: Analyze a reference video to extract its 3-color palette, shot cut pacing, and actionable StyleRulePack.")
def videolab_analyze_reference_style(
    video_path: str,
    preset_hint: str = "magazine_collage",
) -> dict[str, Any]:
    pack = analyze_reference_video(video_path, preset_hint=preset_hint)  # type: ignore[arg-type]
    return pack.model_dump()


@mcp.tool(description="Pillar 3: Generate a keyword-millisecond beat-synced Visual Planning Table (《视觉编排表》) from transcript segments and run Preflight Auto-Fix.")
def videolab_create_planning_table(
    segments_json: str,
    duration_sec: float,
    title: str = "",
    aspect: str = "16:9",
    fps: int = 30,
    style_preset: str = "magazine_collage",
    auto_fix: bool = True,
) -> dict[str, Any]:
    segments = json.loads(segments_json)
    table = generate_planning_table(
        segments=segments,
        duration_sec=duration_sec,
        title=title,
        aspect=aspect,
        fps=fps,
        style_preset=style_preset,  # type: ignore[arg-type]
    )
    report = preflight_planning_table(table, auto_fix=auto_fix)
    return {"planning_table": table.model_dump(), "preflight": report.model_dump()}


@mcp.tool(description="Pillar 3: Generate a zero-cost monochrome newspaper halftone cutout PNG sticker from a speaker video or photo.")
def videolab_create_halftone_sticker(
    source_media: str,
    out_png: str = "output/videolab_stickers/speaker_sticker.png",
    accent_hex: str = "#F5C518",
    timestamp_sec: float = 0.5,
) -> dict[str, Any]:
    out = create_halftone_sticker(source_media, out_png, accent_hex=accent_hex, timestamp_sec=timestamp_sec)
    return {"sticker_png": str(out)}


@mcp.tool(description="Pillar 4: Run Preflight Pitfall Guard on a multi-track project or Visual Planning Table.")
def videolab_preflight(
    project_id: str = "",
    planning_table_json: str = "",
    auto_fix: bool = True,
) -> dict[str, Any]:
    if project_id:
        proj = _engine.load_project(project_id)
        rep = preflight_project(proj, auto_fix=auto_fix)
        if auto_fix:
            _engine.save_project(proj)
        return {"preflight": rep.model_dump(), "project": proj.model_dump()}
    if planning_table_json:
        table = VisualPlanningTable(**json.loads(planning_table_json))
        rep = preflight_planning_table(table, auto_fix=auto_fix)
        return {"preflight": rep.model_dump(), "planning_table": table.model_dump()}
    raise ValueError("请提供 project_id 或 planning_table_json")


@mcp.tool(description="Pillar 4: Run Keyframe Visual QA on any rendered MP4 to detect blank frames, black borders, and exposure defects.")
def videolab_visual_qa(
    video_path: str,
    out_dir: str = "output/videolab_qa",
    fps: int = 30,
) -> dict[str, Any]:
    report = audit_video_keyframes(video_path, out_dir=out_dir, fps=fps)
    return report.model_dump()


@mcp.tool(description="Compile a VisualPlanningTable into VideoLabStoryboard and render via Remotion + Pro Sound Skill + Auto Visual QA.")
def videolab_render_from_planning_table(
    planning_table_json: str,
    out_mp4: str = "output/videolab_render/final.mp4",
    speaker_src: str = "",
    audio_src: str = "",
    sticker_src: str = "",
    bgm_path: str = "",
) -> dict[str, Any]:
    table = VisualPlanningTable(**json.loads(planning_table_json))
    preflight_planning_table(table, auto_fix=True)
    sb = planning_table_to_storyboard(
        table,
        speaker_src=speaker_src,
        sticker_src=sticker_src,
        audio_src=audio_src,
    )
    return render_videolab_storyboard(
        sb,
        out_mp4=out_mp4,
        work_dir=Path(out_mp4).resolve().parent / "work",
        bgm_path=bgm_path,
    )


@mcp.tool(description="Asset Library: Get full ammunition catalog (16 SFX, 6 royalty-free BGM moods, 24 SVG stickers, 8 textures, 4 whole-video templates, 6 font packs).")
def videolab_get_asset_ammunition() -> dict[str, Any]:
    from .assets_lib import get_full_asset_ammunition

    return get_full_asset_ammunition()


@mcp.tool(description="Asset Library: Synthesize a royalty-free procedural BGM WAV (magazine_funk, cyber_pulse, lofi_focus, launch_epic, tension_cinematic, minimal_ambient).")
def videolab_generate_bgm(
    mood: str = "magazine_funk",
    duration_sec: float = 16.0,
    out_wav: str = "output/videolab_bgm/bgm.wav",
) -> dict[str, str]:
    from .audio_fx import generate_procedural_bgm

    out = generate_procedural_bgm(mood, out_wav, duration_sec=duration_sec)
    return {"bgm_wav": str(out), "mood": mood}


@mcp.tool(description="Asset Library: Search B-roll (Pexels / Pixabay / local vault) or generate an offline animated procedural B-roll MP4.")
def videolab_get_broll(
    query: str = "technology",
    procedural_theme: str = "",
    out_mp4: str = "output/videolab_broll/broll.mp4",
) -> dict[str, Any]:
    from .assets_lib import generate_procedural_broll, search_broll_hub

    if procedural_theme:
        out = generate_procedural_broll(procedural_theme, out_mp4)
        return {"generated_mp4": str(out), "theme": procedural_theme}
    return {"items": search_broll_hub(query=query)}


@mcp.tool(description="Pillar 1 Live Edit: Update clip position/coords/mute, split at integer frame, or undo/redo on a multi-track project.")
def videolab_edit_clip(
    project_id: str,
    action: str = "update",  # update | split | delete | undo | redo
    clip_id: str = "",
    split_sec: float = 1.0,
    updates_json: str = "{}",
) -> dict[str, Any]:
    proj = _engine.load_project(project_id)
    if action == "undo":
        return {"project": _engine.undo(proj).model_dump()}
    if action == "redo":
        return {"project": _engine.redo(proj).model_dump()}
    if action == "delete":
        return {"deleted": _engine.delete_clip(proj, clip_id), "project": proj.model_dump()}
    if action == "split":
        l, r = _engine.split_clip(proj, clip_id, split_sec)
        return {"left": l.model_dump(), "right": r.model_dump(), "project": proj.model_dump()}
    cl = _engine.update_clip(proj, clip_id, json.loads(updates_json or "{}"))
    return {"clip": cl.model_dump(), "project": proj.model_dump()}


@mcp.tool(description="End-to-End Video Ingest: Preprocess raw talking-head video -> faster-whisper word-level ASR -> Rough Cut -> LLM-enriched millisecond beat-sync Visual Planning Table.")
def videolab_video_to_planning_table(
    video_path: str,
    out_dir: str = "output/videolab_ingest",
    aspect: str = "16:9",
    style_preset: str = "magazine_collage",
    bgm_mood: str = "magazine_funk",
    rough_cut: bool = True,
) -> dict[str, Any]:
    from .video_ingest import ingest_video_to_planning_table

    return ingest_video_to_planning_table(
        video_path,
        out_dir,
        aspect=aspect,
        style_preset=style_preset,  # type: ignore[arg-type]
        bgm_mood=bgm_mood,
        rough_cut=rough_cut,
    )


@mcp.tool(description="Settings Center: Save Pexels/Pixabay B-roll keys, LLM provider/API Key/Base URL/models, and 5 LLM stage toggles.")
def videolab_configure_settings(patch_json: str = "{}") -> dict[str, Any]:
    from .settings import get_masked_settings, save_settings

    patch = json.loads(patch_json or "{}")
    if patch:
        save_settings(patch)
    return get_masked_settings()


@mcp.tool(description="AI Stage 5: Polish Whisper subtitle proper nouns preserving timestamps + generate 3 viral cover titles and social caption/hashtags.")
def videolab_ai_polish_and_package(
    segments_json: str = "[]",
    topic_hint: str = "",
) -> dict[str, Any]:
    from .ai_pipeline import polish_subtitles_and_packaging

    segs = json.loads(segments_json or "[]")
    return polish_subtitles_and_packaging(segs, topic_hint=topic_hint)


@mcp.tool(description="Portrait Matting ('字在人后'): Generate a transparent WebM VP9-Alpha portrait video via cloud API (fal.ai Bria / Replicate RVM / custom HTTP) or local fallback, supporting cost-saving segment slicing.")
def videolab_matte_portrait(
    video_path: str,
    out_webm: str = "output/videolab_matting/speaker_alpha.webm",
    quality: str = "fast",
    engine: str = "auto",
    provider: str = "auto",
    start_sec: float = 0.0,
    end_sec: float = 0.0,
) -> dict[str, Any]:
    from .matting import matte_portrait_video

    return matte_portrait_video(
        video_path,
        out_webm,
        quality="high" if quality == "high" else "fast",
        engine=engine,  # type: ignore[arg-type]
        provider=provider,  # type: ignore[arg-type]
        start_sec=start_sec,
        end_sec=end_sec,
    )


@mcp.tool(description="Talking-Head Prep: Detect dynamic speaker face safe-zone box and optionally run broadcast voice enhancement (-16 LUFS + FFT denoise).")
def videolab_detect_face_and_enhance_voice(
    video_path: str,
    out_wav: str = "output/videolab_audio/voice_broadcast.wav",
    enhance_voice: bool = True,
) -> dict[str, Any]:
    from .audio_fx import enhance_voice_broadcast
    from .matting import detect_speaker_face_box

    face_box = detect_speaker_face_box(video_path)
    enhanced = str(enhance_voice_broadcast(video_path, out_wav)) if enhance_voice else ""
    return {"face_box": face_box, "enhanced_wav": enhanced}


@mcp.tool(description="Creative Script Studio (huashu-douyin-script): Turn an idea into a structured Chinese talking-head script draft with compliance & AI-flavor checks.")
def videolab_generate_script_draft(
    idea: str,
    target_duration_sec: int = 45,
    persona: str = "干货拆解",
    reference_copy: str = "",
) -> dict[str, Any]:
    from .script_studio import estimate_production_cost, generate_script_draft

    draft = generate_script_draft(
        idea,
        target_duration_sec=target_duration_sec,
        persona=persona,
        reference_copy=reference_copy,
    )
    return {"draft": draft.model_dump(), "cost_estimate": estimate_production_cost(draft)}


@mcp.tool(description="Human Approval Gate + MiniMax TTS Audition: Approve & lock a script draft, then synthesize dry vocal WAV + aligned word timestamps.")
def videolab_approve_and_synthesize_voice(
    draft_id: str,
    provider: str = "auto",
    voice_id: str = "",
    speed: float = 1.0,
) -> dict[str, Any]:
    from .script_studio import approve_script_draft
    from .voice_studio import synthesize_draft_voice

    approve_script_draft(draft_id, approved=True)
    return synthesize_draft_voice(draft_id, provider=provider, voice_id=voice_id, speed=speed)


@mcp.tool(description="fal.ai Digital Human + VideoLab 7-Track Bridge: Render talking-head video (fal.ai primary / HeyGen / local demo) and import straight into a 7-track VideoLab project.")
def videolab_generate_avatar_and_bridge_nle(
    draft_id: str,
    provider: str = "auto",
    portrait_image: str = "",
    base_video: str = "",
    green_screen: bool = True,
    style_preset: str = "magazine_collage",
) -> dict[str, Any]:
    from .avatar_studio import bridge_draft_to_videolab_project, generate_digital_human_video

    avatar_res = generate_digital_human_video(
        draft_id,
        provider=provider,
        portrait_image=portrait_image,
        base_video=base_video,
        green_screen=green_screen,
    )
    bridge_res = bridge_draft_to_videolab_project(
        draft_id,
        projects_root=Path("output/videolab_workspace/projects"),
        style_preset=style_preset,  # type: ignore[arg-type]
    )
    return {"avatar": avatar_res, **bridge_res}


def main() -> None:
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()

