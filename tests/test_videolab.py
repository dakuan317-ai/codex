"""Comprehensive unit & end-to-end tests for the standalone VideoLab module (all 4 pillars)."""

from __future__ import annotations

import asyncio
import json
import subprocess
from pathlib import Path

from fastapi.testclient import TestClient

from videolab.audio_fx import generate_pro_sfx_bank, mix_events_audio
from videolab.director_pro import (
    create_halftone_sticker,
    find_keyword_beat,
    generate_planning_table,
    planning_table_to_storyboard,
)
from videolab.preflight import preflight_planning_table, preflight_project
from videolab.schema import MotionScene, NormalizedRect, PlanningRow, VisualPlanningTable
from videolab.server import app
from videolab.styles import analyze_reference_video, get_style_preset, list_shotcraft_recipes
from videolab.timeline import MultiTrackEngine, probe_media_real_duration, render_multitrack_ffmpeg
from videolab.vibe_motion import build_motion_html, render_vibe_motion
from videolab.visual_qa import audit_video_keyframes


def _make_sample_video(path: Path, color: str = "0x1E3A8A", duration: float = 1.5, freq: int = 440) -> Path:
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-t",
            f"{duration:.2f}",
            "-i",
            f"testsrc2=size=640x360:rate=30",
            "-f",
            "lavfi",
            "-t",
            f"{duration:.2f}",
            "-i",
            f"sine=frequency={freq}:sample_rate=48000",
            "-vf",
            f"drawbox=x=20:y=20:w=220:h=120:color={color}@0.85:t=fill",
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            str(path),
        ],
        check=True,
    )
    return path


def test_pillar1_multitrack_guards_and_split_comparison(tmp_path: Path):
    eng = MultiTrackEngine(tmp_path / "projects")
    v_left = _make_sample_video(tmp_path / "left.mp4", color="0x0F172A", duration=1.2, freq=330)
    v_right = _make_sample_video(tmp_path / "right.mp4", color="0xF5C518", duration=1.4, freq=550)

    # Probe real duration
    info = probe_media_real_duration(v_left)
    assert info.has_video and info.has_audio
    assert 1.0 <= info.duration <= 1.4

    # Add two clips with deliberate overrun + overlap + out-of-bounds coords; verify guards fix them
    proj = eng.create_project(name="Guard Test", fps=30)
    c1 = eng.add_clip(
        proj,
        "V1",
        name="Clip1",
        source_path=str(v_left),
        start_sec=0.0,
        duration_sec=9.9,  # exceeds real 1.2s -> must be clamped
        rect={"x": -2.0, "y": 0.0, "width": 0.5, "height": 1.0},  # clamped to -0.5
        separate_audio=True,
    )
    assert c1.end_sec <= info.duration + 0.05
    assert c1.rect.x == -0.5
    assert c1.muted is True  # separated to A1

    # Verify A1 got extracted clean audio
    a1 = next(t for t in proj.tracks if t.id == "A1")
    assert len(a1.clips) == 1
    assert Path(a1.clips[0].source_path).exists()

    # Deliberately place c2 overlapping c1 -> auto-shifted cleanly to c1.end_frame
    c2 = eng.add_clip(proj, "V1", name="Clip2", source_path=str(v_right), start_sec=0.5, duration_sec=1.0)
    assert c2.start_frame == c1.end_frame

    # Apply transition -> exact integer frame boundary
    tr = eng.apply_transition(proj, "V1", c1.id, c2.id, kind="crossfade", duration_frames=6)
    assert tr["snapped_boundary_frame"] == c1.end_frame

    # Split comparison render
    cmp_proj = eng.create_split_comparison(str(v_left), str(v_right), title="对比演示", width=640, height=360)
    out_mp4 = render_multitrack_ffmpeg(cmp_proj, tmp_path / "compare.mp4")
    assert out_mp4.exists() and out_mp4.stat().st_size > 10_000


def test_pillar2_vibe_motion_4_textures_and_render(tmp_path: Path):
    recipes = list_shotcraft_recipes()
    assert len(recipes) >= 12
    textures = {r.texture for r in recipes}
    assert textures == {"2d_canvas", "spring_ui", "camera_3d", "shader_fx"}

    preset = get_style_preset("magazine_collage")
    scene = MotionScene(
        id="test_wall",
        recipe_id="kinetic_20_wall",
        texture="2d_canvas",
        width=640,
        height=360,
        fps=15,  # fast test render while verifying exact frame-seek pipeline
        duration_sec=0.6,
        title="20 格低内存动效墙",
        subtitle="2D Canvas Math Engine",
        palette=preset.palette,
    )
    html_src = build_motion_html(scene, low_memory_2d=True)
    assert "__VIDEOLAB_SEEK__" in html_src

    res = render_vibe_motion(
        scene,
        out_mp4=tmp_path / "motion_wall.mp4",
        work_dir=tmp_path / "work_motion",
        low_memory_2d=True,
        with_sfx=True,
    )
    out_p = Path(res["out_mp4"])
    assert out_p.exists() and out_p.stat().st_size > 8_000
    assert res["total_frames"] == 9


def test_pillar3_style_cloner_beat_sync_and_halftone_sticker(tmp_path: Path):
    sample = _make_sample_video(tmp_path / "ref.mp4", color="0xF5C518", duration=2.0)

    # Reference video style cloner
    pack = analyze_reference_video(sample, preset_hint="magazine_collage")
    assert pack.palette.accent.startswith("#")
    assert len(pack.rules) >= 4
    assert pack.avg_shot_sec >= 1.5

    # Keyword-millisecond beat sync (must snap to "割" at 4.28s, NOT sentence start 3.50s)
    word, t_beat, matched = find_keyword_beat(
        text="这其实就是割韭菜",
        seg_start=3.50,
        seg_end=5.00,
        words=[
            {"word": "这其实就是", "start": 3.50, "end": 4.20},
            {"word": "割", "start": 4.28, "end": 4.50},
            {"word": "韭菜", "start": 4.50, "end": 4.95},
        ],
        fps=30,
    )
    assert matched is True
    assert "割" in word and len(word) >= 2
    assert abs(t_beat - 4.266667) < 0.04  # frame-snapped near 4.28s

    # Visual Planning Table generation + Storyboard compile
    segs = [
        {
            "id": 1,
            "out_start": 0.0,
            "out_end": 3.0,
            "text": "以前手剪一条片子要3小时，VS现在AI只需19秒",
            "words": [
                {"word": "以前手剪", "start": 0.0, "end": 0.9},
                {"word": "VS", "start": 1.4, "end": 1.7},
                {"word": "19秒", "start": 2.4, "end": 2.9},
            ],
        },
        {
            "id": 2,
            "out_start": 3.0,
            "out_end": 6.0,
            "text": "第一条核心规则就是不要割韭菜，直接看对标",
            "words": [
                {"word": "第一条", "start": 3.0, "end": 3.6},
                {"word": "割", "start": 4.28, "end": 4.5},
                {"word": "对标", "start": 5.2, "end": 5.9},
            ],
        },
        {
            "id": 3,
            "out_start": 6.0,
            "out_end": 9.0,
            "text": "这20种动效风格全用2D画布画出来",
            "words": [{"word": "20种", "start": 6.5, "end": 7.2}],
        },
    ]
    table = generate_planning_table(segs, duration_sec=9.0, aspect="9:16", style_preset="magazine_collage")
    assert len(table.rows) >= 3
    sb = planning_table_to_storyboard(table, segments=segs)
    assert sb.width == 1080 and sb.height == 1920
    assert len(sb.scenes) == len(table.rows)

    # Zero-cost Halftone cutout sticker PNG
    sticker_png = create_halftone_sticker(sample, tmp_path / "sticker.png", accent_hex="#F5C518")
    assert sticker_png.exists() and sticker_png.stat().st_size > 2_000


def test_pillar4_preflight_autofix_and_visual_qa(tmp_path: Path):
    # Construct a deliberately pitfall-ridden VisualPlanningTable
    bad_table = VisualPlanningTable(
        title="踩坑测试",
        fps=30,
        duration_sec=10.0,
        rows=[
            PlanningRow(row_id=1, start=0.0, end=2.517, trigger_word="割", trigger_time=0.0, roll_type="B-roll", component_type="magazine_collage"),
            PlanningRow(row_id=2, start=2.6, end=5.1, trigger_word="核心", trigger_time=2.6, roll_type="B-roll", component_type="checklist"),
            PlanningRow(row_id=3, start=5.1, end=10.0, trigger_word="贴纸", trigger_time=5.1, roll_type="B-roll", component_type="halftone_sticker", data={"anchor": "center_face"}),
        ],
    )
    rep = preflight_planning_table(bad_table, auto_fix=True)
    assert rep.fixed_count >= 4
    # Verify auto-fixes took effect:
    assert bad_table.rows[0].trigger_time > 0.2  # pulled away from sentence start 0.0
    assert bad_table.rows[1].start == bad_table.rows[0].end  # gap snapped closed
    assert bad_table.rows[2].roll_type == "A-roll"  # broke >2 consecutive B-roll streak
    assert bad_table.rows[2].data["anchor"] == "chest_right"  # moved sticker off face

    # Keyframe Visual QA on a good colorful video vs pure black blank video
    good_vid = _make_sample_video(tmp_path / "good.mp4", duration=1.5)
    qa_good = audit_video_keyframes(good_vid, tmp_path / "qa_good")
    assert qa_good.passed is True
    assert qa_good.total_frames >= 3

    blank_vid = tmp_path / "blank.mp4"
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error",
            "-f", "lavfi", "-t", "1.0", "-i", "color=c=black:s=320x180:r=30",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", str(blank_vid),
        ],
        check=True,
    )
    qa_blank = audit_video_keyframes(blank_vid, tmp_path / "qa_blank")
    assert qa_blank.passed is False
    assert any(a.is_blank for a in qa_blank.audits)


def test_sound_skill_and_mcp_and_fastapi(tmp_path: Path):
    bank = generate_pro_sfx_bank(tmp_path / "sfx")
    assert len(bank) == 24
    assert {"pop", "whoosh", "swoosh_deep", "tick", "chime", "slam", "stamp_thud", "paper_rip", "glitch", "riser", "shutter", "keyboard", "notification", "sparkle", "error_buzz", "countdown_beep", "boom_sub", "laser_zap", "camera_flash", "coin_ping", "scratch_dj", "heartbeat", "typing_burst", "alarm_blip"} == set(bank.keys())
    mixed = mix_events_audio(2.0, tmp_path / "mix.wav", tmp_path / "mix_work", [(0.2, "slam"), (1.1, "paper_rip")], bgm_mood="magazine_funk")
    assert mixed.exists() and mixed.stat().st_size > 50_000

    # MCP tool registration (all 16 tools)
    from videolab.mcp_server import mcp

    tools = asyncio.run(mcp.list_tools())
    names = {t.name for t in tools}
    assert {
        "videolab_list_presets_and_recipes",
        "videolab_create_project",
        "videolab_add_clip",
        "videolab_build_comparison",
        "videolab_render_vibe_motion",
        "videolab_analyze_reference_style",
        "videolab_create_planning_table",
        "videolab_create_halftone_sticker",
        "videolab_preflight",
        "videolab_visual_qa",
        "videolab_render_from_planning_table",
        "videolab_get_asset_ammunition",
        "videolab_generate_bgm",
        "videolab_get_broll",
        "videolab_edit_clip",
        "videolab_video_to_planning_table",
    }.issubset(names)

    # FastAPI endpoints smoke test
    client = TestClient(app)
    r_idx = client.get("/")
    assert r_idx.status_code == 200
    assert "VideoLab Pro" in r_idx.text

    r_h = client.get("/api/videolab/health")
    assert r_h.status_code == 200
    assert r_h.json()["status"] == "ok"
    assert r_h.json()["ui_attached"] is True

    r_cat = client.get("/api/videolab/catalog")
    assert r_cat.status_code == 200
    assert len(r_cat.json()["style_presets"]) == 4
    assert len(r_cat.json()["shotcraft_recipes"]) == 24

    r_prev = client.post("/api/videolab/motion/preview", json={"recipe_id": "magazine_collage_slam", "title": "API Preview"})
    assert r_prev.status_code == 200
    assert "drawMagazineCollage" in r_prev.text


def test_full_ammunition_library_live_edit_and_video_ingest(tmp_path: Path):
    from videolab.assets_lib import export_sticker_svg, generate_procedural_broll, get_full_asset_ammunition
    from videolab.audio_fx import generate_procedural_bgm
    from videolab.video_ingest import ingest_video_to_planning_table

    # 1. Asset ammunition catalog completeness
    amm = get_full_asset_ammunition()
    assert amm["counts"]["sfx"] == 24
    assert amm["counts"]["bgm"] == 10
    assert amm["counts"]["stickers"] == 64
    assert amm["counts"]["textures"] == 14
    assert amm["counts"]["templates"] == 8
    assert amm["counts"]["fonts"] == 6

    # 2. Procedural royalty-free BGM, SVG sticker export & offline procedural B-roll MP4
    bgm_wav = generate_procedural_bgm("cyber_pulse", tmp_path / "cyber.wav", duration_sec=4.0)
    assert bgm_wav.exists() and bgm_wav.stat().st_size > 100_000
    svg_p = export_sticker_svg("stamp_pain", tmp_path / "stickers")
    assert svg_p.exists() and "<svg" in svg_p.read_text(encoding="utf-8")
    broll_mp4 = generate_procedural_broll("tech_grid", tmp_path / "broll.mp4", duration_sec=1.2, width=640, height=360)
    assert broll_mp4.exists() and broll_mp4.stat().st_size > 5_000

    # 3. Multi-track live edit: update_clip + integer-frame split + delete + undo + redo
    eng = MultiTrackEngine(tmp_path / "edit_proj")
    proj = eng.create_project(name="Live Edit", fps=30)
    c1 = eng.add_clip(proj, "V1", name="Main", source_path=str(broll_mp4), start_sec=0.0, duration_sec=1.2)
    upd = eng.update_clip(proj, c1.id, {"x": 0.25, "width": 0.5})
    assert upd.rect.x == 0.25 and upd.rect.width == 0.5
    left_c, right_c = eng.split_clip(proj, c1.id, 0.6)
    assert left_c.end_frame == right_c.start_frame
    assert len(next(t for t in proj.tracks if t.id == "V1").clips) == 2
    eng.delete_clip(proj, right_c.id)
    assert len(next(t for t in proj.tracks if t.id == "V1").clips) == 1
    proj_undone = eng.undo(proj)
    assert len(next(t for t in proj_undone.tracks if t.id == "V1").clips) == 2
    proj_redone = eng.redo(proj_undone)
    assert len(next(t for t in proj_redone.tracks if t.id == "V1").clips) == 1

    # 4. End-to-end video -> ASR/fallback -> Beat-Sync Planning Table + Template API
    vid = _make_sample_video(tmp_path / "talk.mp4", duration=2.0)
    ing = ingest_video_to_planning_table(vid, tmp_path / "ingest", rough_cut=False, use_llm=False)
    assert len(ing["planning_table"]["rows"]) >= 1
    assert ing["preflight"]["passed"] is True

    client = TestClient(app)
    r_amm = client.get("/api/videolab/assets/catalog")
    assert r_amm.status_code == 200 and r_amm.json()["counts"]["stickers"] == 64
    r_tpl = client.post("/api/videolab/templates/viral_talking_head_30s/apply")
    assert r_tpl.status_code == 200 and len(r_tpl.json()["planning_table"]["rows"]) == 6
    r_sfx = client.get("/api/videolab/assets/sfx/paper_rip")
    assert r_sfx.status_code == 200 and len(r_sfx.content) > 5_000
    r_bgm = client.get("/api/videolab/assets/bgm/magazine_funk?duration_sec=4")
    assert r_bgm.status_code == 200 and len(r_bgm.content) > 50_000


def test_settings_center_and_5_ai_stages_and_18_mcp_tools(tmp_path: Path, monkeypatch):
    import os
    from videolab.ai_pipeline import (
        ai_director_and_auto_broll,
        multimodal_enhance_style_rules,
        multimodal_review_visual_qa,
        polish_subtitles_and_packaging,
        semantic_rough_cut_segments,
    )
    from videolab.settings import (
        VideoLabSettings,
        get_masked_settings,
        load_settings,
        save_settings,
        test_settings_connections,
    )

    # 1. Settings persistence, masking, blank-patch preservation, clear flag & env sync
    ws = tmp_path / "settings_ws"
    monkeypatch.delenv("PEXELS_API_KEY", raising=False)
    monkeypatch.delenv("PIXABAY_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)

    s1 = save_settings(
        {
            "pexels_api_key": "px_test_key_12345678",
            "pixabay_api_key": "pb_test_key_87654321",
            "openai_api_key": "sk-live-secret-9999",
            "llm_provider": "rules_only",
            "llm_model": "gemini-2.5-flash",
            "vision_model": "gemini-2.5-flash",
            "enable_semantic_rough_cut": True,
            "enable_ai_director_broll": True,
            "enable_multimodal_style": True,
            "enable_multimodal_qa": True,
            "enable_subtitle_polish_copy": True,
        },
        ws,
    )
    assert s1.pexels_api_key == "px_test_key_12345678"
    assert os.environ.get("PEXELS_API_KEY") == "px_test_key_12345678"

    masked = get_masked_settings(ws)
    assert masked["pexels_configured"] is True
    assert "****" in masked["pexels_api_key_masked"]
    assert "12345678" not in masked["pexels_api_key_masked"]

    # Blank or masked secret patch must preserve existing secrets
    save_settings({"pexels_api_key": "", "openai_api_key": "sk-l****9999", "llm_model": "deepseek-chat"}, ws)
    s2 = load_settings(ws)
    assert s2.pexels_api_key == "px_test_key_12345678"
    assert s2.openai_api_key == "sk-live-secret-9999"
    assert s2.llm_model == "deepseek-chat"

    # Explicit clear removes secret
    save_settings({"clear_pexels_api_key": True, "clear_pixabay_api_key": True, "clear_openai_api_key": True}, ws)
    s3 = load_settings(ws)
    assert s3.pexels_api_key == "" and s3.pixabay_api_key == "" and s3.openai_api_key == ""
    conn = test_settings_connections(ws)
    assert conn["pexels"]["ok"] is False
    assert conn["pixabay"]["ok"] is False

    # 2. All 5 AI stages work cleanly in deterministic rules_only fallback
    rules_cfg = VideoLabSettings(llm_provider="rules_only")

    # Stage 1: Semantic Rough Cut drops filler & repeated NG take
    raw_segs = [
        {"id": 1, "out_start": 0.0, "out_end": 1.0, "text": "呃 那个"},
        {"id": 2, "out_start": 1.0, "out_end": 3.0, "text": "今天我来教大家用AI剪辑"},
        {"id": 3, "out_start": 3.0, "out_end": 6.0, "text": "今天我来教大家用AI剪辑一条商业杂志风口播视频"},
        {"id": 4, "out_start": 6.0, "out_end": 9.0, "text": "以前手剪3小时，VS现在AI只需19秒"},
    ]
    kept, tr1 = semantic_rough_cut_segments(raw_segs, settings=rules_cfg)
    assert tr1["removed_count"] == 2
    assert len(kept) == 2

    # Stage 2: AI Director + Auto English broll_query
    tbl = generate_planning_table(kept, duration_sec=6.0, style_preset="magazine_collage")
    tbl2, tr2 = ai_director_and_auto_broll(tbl, auto_fetch_broll=False, settings=rules_cfg)
    assert all(r.data.get("broll_query") for r in tbl2.rows)
    assert "stage" in tr2

    # Stage 3 & Stage 4: Multimodal Reference Breakdown & Multimodal Visual QA
    sample_vid = _make_sample_video(tmp_path / "ai_sample.mp4", duration=1.5)
    pack = analyze_reference_video(sample_vid, preset_hint="magazine_collage")
    pack2, tr3 = multimodal_enhance_style_rules(sample_vid, pack, settings=rules_cfg)
    assert len(pack2.rules) >= 3 and "stage" in tr3

    qa_rep = audit_video_keyframes(sample_vid, tmp_path / "qa_ai")
    qa_rep2, tr4 = multimodal_review_visual_qa(qa_rep, settings=rules_cfg)
    assert qa_rep2.passed is True and "stage" in tr4

    # Stage 5: Subtitle Proper-Noun Polish (preserving timestamps) + 3 Viral Covers & Social Copy
    typo_segs = [
        {"id": 1, "out_start": 0.0, "out_end": 3.0, "text": "我们用瑞莫神和反重力配合吉米尼自动渲染视频"},
        {"id": 2, "out_start": 3.0, "out_end": 6.0, "text": "底层用派森调爱抚爱抚保证零报错"},
    ]
    pkg = polish_subtitles_and_packaging(typo_segs, topic_hint="AI 剪辑神器", settings=rules_cfg)
    assert "Remotion" in pkg["segments"][0]["text"]
    assert "Antigravity" in pkg["segments"][0]["text"]
    assert "Gemini" in pkg["segments"][0]["text"]
    assert "Python" in pkg["segments"][1]["text"]
    assert "FFmpeg" in pkg["segments"][1]["text"]
    assert pkg["segments"][0]["out_start"] == 0.0 and pkg["segments"][0]["out_end"] == 3.0
    assert len(pkg["cover_titles"]) == 3
    assert len(pkg["hashtags"]) >= 3

    # 3. 18 MCP tools registered
    from videolab.mcp_server import mcp

    tools = asyncio.run(mcp.list_tools())
    names = {t.name for t in tools}
    assert len(names) >= 18
    assert {"videolab_configure_settings", "videolab_ai_polish_and_package"}.issubset(names)

    # 4. FastAPI Settings & AI Endpoints (using isolated VIDEOLAB_ROOT)
    import videolab.server as srv

    monkeypatch.setattr(srv, "VIDEOLAB_ROOT", ws)
    client = TestClient(app)
    r_get = client.get("/api/videolab/settings")
    assert r_get.status_code == 200
    assert "llm_provider" in r_get.json()

    r_post = client.post("/api/videolab/settings", json={"llm_provider": "rules_only", "llm_model": "gemini-2.5-flash"})
    assert r_post.status_code == 200 and r_post.json()["llm_provider"] == "rules_only"

    r_test = client.post("/api/videolab/settings/test")
    assert r_test.status_code == 200 and "results" in r_test.json()

    r_broll = client.post(
        "/api/videolab/ai/auto-broll",
        json={"planning_table": tbl.model_dump(), "auto_fetch_broll": False},
    )
    assert r_broll.status_code == 200
    assert all(row["data"].get("broll_query") for row in r_broll.json()["planning_table"]["rows"])

    r_pkg = client.post(
        "/api/videolab/ai/polish-packaging",
        json={"segments": typo_segs, "topic_hint": "口播自动剪辑"},
    )
    assert r_pkg.status_code == 200
    assert len(r_pkg.json()["cover_titles"]) == 3


def test_matting_face_safe_zone_broadcast_voice_and_cross_track_move(tmp_path: Path, monkeypatch):
    from videolab.audio_fx import enhance_voice_broadcast
    from videolab.matting import detect_speaker_face_box, matte_portrait_video

    # 1. Synthetic speaker video with skin-toned face region on the RIGHT side (x ~ 72%)
    vid = tmp_path / "speaker_right.mp4"
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error",
            "-f", "lavfi", "-t", "1.2", "-i", "color=c=0x0F172A:s=640x360:r=15",
            "-f", "lavfi", "-t", "1.2", "-i", "sine=frequency=260:sample_rate=48000",
            "-vf", "drawbox=x=400:y=60:w=140:h=160:color=0xE8B49A@1.0:t=fill",
            "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac",
            str(vid),
        ],
        check=True,
    )

    # 2. Dynamic speaker face detection picks up right-side speaker and recommends chest_left anchor
    fbox = detect_speaker_face_box(vid)
    assert fbox["detected"] is True
    assert fbox["cx"] > 0.56
    assert fbox["recommended_anchor"] == "chest_left"

    # 3. Dynamic SAFE_ZONE_FACE guard on VisualPlanningTable & TimelineProject
    tbl = VisualPlanningTable(
        title="动态避让测试",
        fps=30,
        duration_sec=3.0,
        face_box=fbox,
        rows=[
            PlanningRow(
                row_id=1, start=0.0, end=3.0, trigger_word="重点", trigger_time=1.2,
                roll_type="A-roll", component_type="halftone_sticker",
                data={"anchor": "center_face", "sticker_x": 0.22, "sticker_y": -0.10},
            )
        ],
    )
    rep_tbl = preflight_planning_table(tbl, auto_fix=True)
    assert rep_tbl.fixed_count >= 1
    assert tbl.rows[0].data["anchor"] == "chest_left"
    assert tbl.rows[0].data["sticker_x"] < 0

    eng = MultiTrackEngine(tmp_path / "xtrack_proj")
    proj = eng.create_project(name="Cross Track & Face Guard", fps=30)
    proj.face_box = fbox
    stk = eng.add_clip(
        proj, "V3", name="挡脸贴纸", media_type="sticker", start_sec=0.0, duration_sec=1.2,
        rect={"x": 0.22, "y": -0.10, "width": 0.2, "height": 0.2},
    )
    rep_proj = preflight_project(proj, auto_fix=True)
    assert any(iss.rule_id == "SAFE_ZONE_FACE" and iss.fixed for iss in rep_proj.issues)
    assert stk.rect.x < 0

    # 4. Cross-track move (V3 -> V2 succeeds; V2 -> A2 rejects mismatched track kind)
    moved = eng.update_clip(proj, stk.id, {"track_id": "V2", "start_sec": 0.5, "duration_sec": 1.0})
    assert moved.track_id == "V2"
    assert any(c.id == stk.id for c in next(t for t in proj.tracks if t.id == "V2").clips)
    assert not any(c.id == stk.id for c in next(t for t in proj.tracks if t.id == "V3").clips)

    try:
        eng.update_clip(proj, stk.id, {"track_id": "A2"})
        assert False, "Expected ValueError on video->audio cross-track move"
    except ValueError:
        pass

    # 5. CPU Portrait Matting -> transparent VP9-Alpha WebM (yuva420p)
    out_webm = tmp_path / "portrait_alpha.webm"
    mres = matte_portrait_video(vid, out_webm, quality="fast", engine="soft_portrait")
    assert Path(mres["alpha_video"]).exists()
    assert mres["has_alpha"] is True and mres["frame_count"] >= 10
    probe_meta = json.loads(
        subprocess.check_output(
            ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=pix_fmt:stream_tags=alpha_mode", "-of", "json", str(out_webm)],
            text=True,
        )
    )
    stream0 = probe_meta["streams"][0]
    assert "yuva" in stream0.get("pix_fmt", "") or stream0.get("tags", {}).get("alpha_mode") == "1"

    # 6. Broadcast Voice Chain (-16 LUFS + highpass + FFT denoise + compressor)
    enh_wav = enhance_voice_broadcast(vid, tmp_path / "voice_broadcast.wav")
    assert enh_wav.exists() and enh_wav.stat().st_size > 100_000

    # 7. FastAPI routes & 20 MCP tools
    import videolab.server as srv
    from videolab.mcp_server import mcp

    tools = asyncio.run(mcp.list_tools())
    names = {t.name for t in tools}
    assert len(names) >= 20
    assert {"videolab_matte_portrait", "videolab_detect_face_and_enhance_voice"}.issubset(names)

    monkeypatch.setattr(srv, "VIDEOLAB_ROOT", tmp_path / "api_ws")
    client = TestClient(app)
    r_face = client.post("/api/videolab/face/detect", json={"video_path": str(vid)})
    assert r_face.status_code == 200 and r_face.json()["recommended_anchor"] == "chest_left"

    r_voice = client.post("/api/videolab/audio/enhance-voice", json={"media_path": str(vid)})
    assert r_voice.status_code == 200 and Path(r_voice.json()["enhanced_wav"]).exists()

    r_mat = client.post("/api/videolab/matting/portrait", json={"video_path": str(vid), "quality": "fast"})
    assert r_mat.status_code == 200 and r_mat.json()["has_alpha"] is True


def test_cloud_matting_settings_slicing_custom_http_and_fallback(tmp_path: Path, monkeypatch):
    import httpx
    import videolab.matting as mmod
    from videolab.settings import get_masked_settings, save_settings

    ws = tmp_path / "cloud_ws"
    ws.mkdir()

    # 1. Settings persistence & secret masking for Section D (Cloud GPU Matting)
    save_settings(
        {
            "matting_provider": "custom_http",
            "fal_api_key": "fal_live_secret_1234567890",
            "replicate_api_token": "r8_live_token_abcdef1234",
            "matting_custom_url": "https://matte.example.internal/v1/remove",
            "matting_custom_key": "cust_bearer_99887766",
            "matting_segments_only": True,
        },
        workspace_dir=ws,
    )
    masked = get_masked_settings(ws)
    assert masked["matting_provider"] == "custom_http"
    assert masked["matting_segments_only"] is True
    assert masked["fal_configured"] is True and "1234567890" not in masked["fal_api_key_masked"]
    assert masked["replicate_configured"] is True and "abcdef1234" not in masked["replicate_api_token_masked"]
    assert masked["matting_custom_url"] == "https://matte.example.internal/v1/remove"
    assert masked["matting_custom_configured"] is True

    # 2. Generate a 3.0s talking-head test clip + a genuine VP9-Alpha WebM payload for mocked cloud return
    vid = tmp_path / "speaker_3s.mp4"
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error",
            "-f", "lavfi", "-t", "3.0", "-i", "color=c=0x111827:s=320x180:r=15",
            "-f", "lavfi", "-t", "3.0", "-i", "sine=frequency=320:sample_rate=48000",
            "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac",
            str(vid),
        ],
        check=True,
    )
    alpha_fixture = tmp_path / "fixture_alpha.webm"
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error",
            "-f", "lavfi", "-t", "1.0", "-i", "color=c=0x22C55E:s=320x180:r=15",
            "-vf", "format=yuva420p",
            "-c:v", "libvpx-vp9", "-pix_fmt", "yuva420p", "-deadline", "realtime", "-cpu-used", "6", "-auto-alt-ref", "0",
            str(alpha_fixture),
        ],
        check=True,
    )
    alpha_bytes = alpha_fixture.read_bytes()

    class _FakeResp:
        def __init__(self, content: bytes, ctype: str = "video/webm"):
            self.content = content
            self.headers = {"content-type": ctype}

        def raise_for_status(self):
            return None

    called_urls: list[str] = []

    def _fake_post(url: str, *args, **kwargs):
        called_urls.append(url)
        return _FakeResp(alpha_bytes, "video/webm")

    monkeypatch.setattr(httpx, "post", _fake_post)

    # 3. Segment-only cloud matting (0.5s..1.5s out of 3.0s -> ~66.7% cost saved)
    out_cloud = tmp_path / "cloud_seg.webm"
    res = mmod.matte_portrait_video(
        vid,
        out_cloud,
        provider="auto",
        start_sec=0.5,
        end_sec=1.5,
        workspace_dir=ws,
    )
    assert res["engine_used"] == "custom_http"
    assert res["cloud_provider"] == "custom_http"
    assert res["sliced_segment"] == [0.5, 1.5]
    assert res["billed_duration_sec"] == 1.0
    assert res["cost_saved_pct"] >= 60.0
    assert called_urls == ["https://matte.example.internal/v1/remove"]
    assert mmod._probe_has_alpha(out_cloud) is True

    # 4. Batch BehindHead segment cost-saver skips non-BehindHead rows
    seg_res = mmod.matte_behind_head_segments(
        vid,
        rows=[
            {"row_id": 1, "start": 0.2, "end": 1.2, "component_type": "behind_head"},
            {"row_id": 2, "start": 1.2, "end": 3.0, "component_type": "broll_card"},
        ],
        out_dir=tmp_path / "bh_segs",
        provider="auto",
        workspace_dir=ws,
    )
    assert seg_res["segment_count"] == 1
    assert seg_res["cost_saved_pct"] >= 60.0

    # 5. Graceful fallback to local CPU VP9-Alpha if cloud API fails
    def _failing_post(url: str, *args, **kwargs):
        raise RuntimeError("cloud 503 overloaded")

    monkeypatch.setattr(httpx, "post", _failing_post)
    out_fb = tmp_path / "fallback_alpha.webm"
    fb_res = mmod.matte_portrait_video(
        vid,
        out_fb,
        provider="fal_bria",
        quality="fast",
        start_sec=0.0,
        end_sec=0.8,
        workspace_dir=ws,
    )
    assert fb_res["cloud_provider"] == "local"
    assert "回退本地" in fb_res["fallback_reason"]
    assert out_fb.exists() and mmod._probe_has_alpha(out_fb) is True


def test_ripple_delete_waveform_extraction_and_rest_routes(tmp_path: Path, monkeypatch):
    import videolab.server as srv
    from videolab.timeline import extract_audio_waveform

    eng = MultiTrackEngine(tmp_path / "ripple_ws")
    proj = eng.create_project(name="Ripple & Waveform Test", fps=30)

    c1 = eng.add_clip(proj, "V2", name="片段1", media_type="motion", start_sec=0.0, duration_sec=1.0)
    c2 = eng.add_clip(proj, "V2", name="片段2", media_type="motion", start_sec=1.0, duration_sec=1.5)
    c3 = eng.add_clip(proj, "V2", name="片段3", media_type="motion", start_sec=2.5, duration_sec=1.5)
    # Unrelated track clip should NOT shift
    v3_clip = eng.add_clip(proj, "V3", name="角标", media_type="sticker", start_sec=2.5, duration_sec=1.0)

    # Ripple delete middle clip c2 (1.0..2.5s): c3 shifts left by exact 45 frames -> 1.0..2.5s
    assert eng.delete_clip(proj, c2.id, ripple=True) is True
    v2_clips = {c.id: c for c in next(t for t in proj.tracks if t.id == "V2").clips}
    assert c2.id not in v2_clips
    assert v2_clips[c1.id].start_sec == 0.0 and v2_clips[c1.id].end_sec == 1.0
    assert v2_clips[c3.id].start_frame == v2_clips[c1.id].end_frame
    assert v2_clips[c3.id].start_sec == 1.0 and v2_clips[c3.id].end_sec == 2.5
    v3_after = next(c for c in next(t for t in proj.tracks if t.id == "V3").clips if c.id == v3_clip.id)
    assert v3_after.start_sec == 2.5

    # Waveform peak extraction on synthetic audio clip
    aud = tmp_path / "tone.mp4"
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error",
            "-f", "lavfi", "-t", "1.5", "-i", "color=c=0x000000:s=160x90:r=15",
            "-f", "lavfi", "-t", "1.5", "-i", "sine=frequency=440:sample_rate=48000",
            "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac",
            str(aud),
        ],
        check=True,
    )
    peaks = extract_audio_waveform(aud, bars=48)
    assert len(peaks) == 48
    assert all(0.05 <= p <= 1.0 for p in peaks)
    assert max(peaks) == 1.0

    # FastAPI routes: DELETE ?ripple=true, POST /api/videolab/media/waveform, POST /api/videolab/matting/portrait (sliced)
    monkeypatch.setattr(srv, "VIDEOLAB_ROOT", tmp_path / "rest_ws")
    client = TestClient(app)

    r_create = client.post("/api/videolab/projects", json={"name": "REST Ripple", "fps": 30})
    assert r_create.status_code == 200
    pid = r_create.json()["project_id"]

    r_a = client.post(f"/api/videolab/projects/{pid}/clips", json={"track_id": "V1", "name": "A", "media_type": "video", "start_sec": 0.0, "duration_sec": 2.0})
    r_b = client.post(f"/api/videolab/projects/{pid}/clips", json={"track_id": "V1", "name": "B", "media_type": "video", "start_sec": 2.0, "duration_sec": 2.0})
    cid_a = r_a.json()["clip"]["id"]
    cid_b = r_b.json()["clip"]["id"]

    r_del = client.delete(f"/api/videolab/projects/{pid}/clips/{cid_a}?ripple=true")
    assert r_del.status_code == 200 and r_del.json()["ripple"] is True
    v1_clips = next(t for t in r_del.json()["project"]["tracks"] if t["id"] == "V1")["clips"]
    assert len(v1_clips) == 1 and v1_clips[0]["id"] == cid_b and v1_clips[0]["start_sec"] == 0.0

    r_wf = client.post("/api/videolab/media/waveform", json={"media_path": str(aud), "bars": 64})
    assert r_wf.status_code == 200 and len(r_wf.json()["peaks"]) == 64

    r_mat = client.post(
        "/api/videolab/matting/portrait",
        json={"video_path": str(aud), "quality": "fast", "provider": "local", "start_sec": 0.2, "end_sec": 1.0},
    )
    assert r_mat.status_code == 200
    mdata = r_mat.json()
    assert mdata["has_alpha"] is True
    assert mdata["sliced_segment"] == [0.2, 1.0]
    assert mdata["cost_saved_pct"] > 30.0


def test_script_studio_approval_gate_voice_fal_avatar_and_nle_bridge(tmp_path: Path, monkeypatch):
    import binascii
    import httpx
    import videolab.server as srv
    from videolab.mcp_server import mcp
    from videolab.script_studio import list_installed_vendor_skills
    from videolab.settings import get_masked_settings, save_settings

    # 1. Verify official upstream SKILL.md files are vendored locally
    skills = list_installed_vendor_skills()
    installed_ids = {s["id"] for s in skills if s["installed"]}
    assert {
        "huashu-douyin-script",
        "huashu-script-polish",
        "huashu-proofreading",
        "minimax-multimodal-toolkit",
        "fal-ugc",
        "heygen-video",
    }.issubset(installed_ids)

    # 2. Verify Section E settings masking (fal.ai primary + MiniMax TTS + HeyGen)
    ws = tmp_path / "studio_ws"
    ws.mkdir()
    save_settings(
        {
            "fal_api_key": "fal_shared_secret_987654321",
            "minimax_api_key": "mmx_live_key_1122334455",
            "minimax_region": "cn",
            "minimax_voice_id": "my_cloned_voice_01",
            "avatar_provider": "fal_omnihuman",
            "heygen_api_key": "hg_backup_secret_556677",
        },
        workspace_dir=ws,
    )
    masked = get_masked_settings(ws)
    assert masked["avatar_provider"] == "fal_omnihuman"
    assert masked["minimax_configured"] is True and "1122334455" not in masked["minimax_api_key_masked"]
    assert masked["heygen_configured"] is True and "556677" not in masked["heygen_api_key_masked"]
    assert masked["providers_status"]["fal_avatar"]["available"] is True

    # 3. Full REST end-to-end flow: Idea -> Edit/Polish/Proofread -> Hard Lock Gate -> TTS -> fal.ai Avatar -> 7-Track NLE Bridge
    monkeypatch.setattr(srv, "VIDEOLAB_ROOT", ws)
    client = TestClient(app)

    r_sk = client.get("/api/videolab/skills/installed")
    assert r_sk.status_code == 200 and len(r_sk.json()["skills"]) >= 6

    r_gen = client.post(
        "/api/videolab/script/generate",
        json={"idea": "AI 数字人口播避坑指南", "target_duration_sec": 30, "persona": "毒舌避坑"},
    )
    assert r_gen.status_code == 200
    draft = r_gen.json()["draft"]
    did = draft["draft_id"]
    assert draft["status"] == "draft" and len(draft["segments"]) >= 3

    # Inject a banned word + AI cliche to verify huashu-proofreading & huashu-script-polish
    segs = draft["segments"]
    segs[0]["text"] = "总而言之，这是全网最低、绝对有效的口播方案。"
    r_upd = client.put(f"/api/videolab/script/{did}/segments", json={"segments": segs})
    assert r_upd.status_code == 200
    r_pr = client.post(f"/api/videolab/script/{did}/proofread")
    assert r_pr.status_code == 200 and len(r_pr.json()["issues"]) >= 2

    r_pol = client.post(f"/api/videolab/script/{did}/polish", json={"seg_id": segs[0]["seg_id"]})
    assert r_pol.status_code == 200
    polished_txt = r_pol.json()["draft"]["segments"][0]["text"]
    assert "总而言之" not in polished_txt and "绝对" not in polished_txt

    # Hard Gate: unapproved draft MUST be blocked from TTS & Digital Human spending!
    assert client.post(f"/api/videolab/script/{did}/synthesize-voice", json={}).status_code == 400
    assert client.post(f"/api/videolab/script/{did}/generate-avatar", json={}).status_code == 400

    # Approve & Lock script -> manual edits now blocked until unlocked!
    r_app = client.post(f"/api/videolab/script/{did}/approve", json={"approved": True})
    assert r_app.status_code == 200 and r_app.json()["draft"]["status"] == "approved"
    assert client.put(f"/api/videolab/script/{did}/segments", json={"segments": segs}).status_code == 400

    # Step 3: Mock MiniMax Speech v2 returning a real valid MP3 hex payload
    sample_mp3 = tmp_path / "mmx_sample.mp3"
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-t", "2.0", "-i", "sine=frequency=300:sample_rate=44100", "-c:a", "libmp3lame", str(sample_mp3)],
        check=True,
    )
    mp3_hex = binascii.hexlify(sample_mp3.read_bytes()).decode("ascii")

    # Also build a real 2s MP4 fixture for mocked fal.ai OmniHuman return
    sample_avatar = tmp_path / "fal_omni_sample.mp4"
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error",
            "-f", "lavfi", "-t", "2.0", "-i", "color=c=0x00FF00:s=320x180:r=24",
            "-f", "lavfi", "-t", "2.0", "-i", "sine=frequency=300:sample_rate=44100",
            "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac",
            str(sample_avatar),
        ],
        check=True,
    )
    avatar_bytes = sample_avatar.read_bytes()

    class _MockJsonResp:
        def __init__(self, data):
            self._data = data

        def raise_for_status(self):
            return None

        def json(self):
            return self._data

    class _MockStreamCtx:
        def __init__(self, raw: bytes):
            self._raw = raw

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def raise_for_status(self):
            return None

        def iter_bytes(self):
            yield self._raw

    called_endpoints: list[str] = []

    def _fake_post(url: str, *args, **kwargs):
        called_endpoints.append(url)
        if "t2a_v2" in url:
            return _MockJsonResp({"data": {"audio": mp3_hex}})
        if "storage/upload/initiate" in url:
            return _MockJsonResp({"upload_url": "https://upload.fal.test/put", "file_url": "https://cdn.fal.test/in.wav"})
        if "queue.fal.run" in url:
            return _MockJsonResp({"video": {"url": "https://cdn.fal.test/omnihuman_out.mp4"}})
        raise AssertionError(f"Unexpected POST URL: {url}")

    def _fake_put(url: str, *args, **kwargs):
        return _MockJsonResp({})

    def _fake_stream(method: str, url: str, *args, **kwargs):
        return _MockStreamCtx(avatar_bytes)

    monkeypatch.setattr(httpx, "post", _fake_post)
    monkeypatch.setattr(httpx, "put", _fake_put)
    monkeypatch.setattr(httpx, "stream", _fake_stream)

    r_tts = client.post(f"/api/videolab/script/{did}/synthesize-voice", json={"provider": "minimax"})
    assert r_tts.status_code == 200
    tts_data = r_tts.json()
    assert tts_data["provider_used"] == "minimax"
    assert tts_data["duration_sec"] >= 1.5
    assert len(tts_data["waveform"]) == 96
    assert len(tts_data["draft"]["word_timestamps"]) >= 3

    # Step 4: fal.ai OmniHuman Digital Human generation (sharing FAL_KEY)
    r_av = client.post(
        f"/api/videolab/script/{did}/generate-avatar",
        json={"provider": "fal_omnihuman", "portrait_image": "https://cdn.fal.test/speaker.png", "green_screen": True},
    )
    assert r_av.status_code == 200
    av_data = r_av.json()
    assert av_data["provider_used"] == "fal_omnihuman"
    assert any("fal-ai/bytedance/omnihuman" in u for u in called_endpoints)
    assert Path(av_data["avatar_video_path"]).exists()

    # Step 5: One-Click Bridge into VideoLab 7-Track Project
    r_br = client.post(f"/api/videolab/script/{did}/bridge-nle", json={"style_preset": "magazine_collage"})
    assert r_br.status_code == 200
    br = r_br.json()
    assert br["draft"]["status"] == "nle_imported"
    tracks = {t["id"]: t["clips"] for t in br["project"]["tracks"]}
    assert len(tracks["V1"]) == 1 and tracks["V1"][0]["muted"] is True
    assert len(tracks["A1"]) == 1
    assert len(tracks["V2"]) >= 3 and len(tracks["V3"]) >= 3 and len(tracks["V4"]) >= 3
    assert len(tracks["A2"]) >= 3 and len(tracks["A3"]) == 1
    assert len(br["planning_table"]["rows"]) >= 3

    # Verify new MCP tools registered
    tools = asyncio.run(mcp.list_tools())
    tool_names = {t.name for t in tools}
    assert {
        "videolab_generate_script_draft",
        "videolab_approve_and_synthesize_voice",
        "videolab_generate_avatar_and_bridge_nle",
    }.issubset(tool_names)


def test_avatar_profiles_async_chunked_rerender_and_unified_llm_router(tmp_path: Path, monkeypatch):
    import time
    import videolab.ai_pipeline as aip
    import videolab.server as srv

    ws = tmp_path / "pro_audit_ws"
    ws.mkdir()
    monkeypatch.setattr(srv, "VIDEOLAB_ROOT", ws)
    client = TestClient(app)

    # 1. Avatar Profile Library CRUD
    r_p1 = client.post(
        "/api/videolab/avatars/profiles",
        json={"name": "科技博主分身", "provider": "fal_omnihuman", "portrait_image": "/tmp/me.png", "voice_id": "clone_01", "green_screen": True},
    )
    assert r_p1.status_code == 200
    pid = r_p1.json()["profile"]["profile_id"]
    r_plist = client.get("/api/videolab/avatars/profiles")
    assert r_plist.status_code == 200 and any(p["profile_id"] == pid for p in r_plist.json()["profiles"])

    # 2. Unified LLM router (agy / OpenAI) invoked by script_studio even without OPENAI_API_KEY
    routed_stages: list[str] = []

    def _fake_text_llm(stage: str, prompt: str, settings=None):
        routed_stages.append(stage)
        return (
            {
                "title": "统一路由生成的口播标题",
                "segments": [
                    {"role": "hook", "text": "前3秒钩子直接抓住注意力，别划走！", "keyword": "别划走", "visual_cue": "杂志大字"},
                    {"role": "insight", "text": "长口播自动分段生成数字人，单段不超二十五秒彻底防嘴型漂移。", "keyword": "防漂移", "visual_cue": "字在人后"},
                    {"role": "cta", "text": "点赞收藏直接开干！", "keyword": "开干", "visual_cue": "CTA卡片"},
                ],
            },
            {"provider": "antigravity_cli", "status": "ok"},
        )

    monkeypatch.setattr(aip, "call_text_llm_json", _fake_text_llm)
    r_gen = client.post("/api/videolab/script/generate", json={"idea": "长口播防漂移测试", "target_duration_sec": 60})
    assert r_gen.status_code == 200
    assert "script_studio" in routed_stages
    draft = r_gen.json()["draft"]
    did = draft["draft_id"]
    assert draft["title"] == "统一路由生成的口播标题"

    # Approve + synthesize local audio (~7s)
    assert client.post(f"/api/videolab/script/{did}/approve", json={"approved": True}).status_code == 200
    r_tts = client.post(f"/api/videolab/script/{did}/synthesize-voice", json={"provider": "local_edge"})
    assert r_tts.status_code == 200 and r_tts.json()["duration_sec"] >= 4.0

    # 3. Async background avatar job with max_chunk_sec=2.5 -> forces multi-chunk slicing & stitching!
    r_async = client.post(
        f"/api/videolab/script/{did}/generate-avatar-async",
        json={"provider": "local_demo", "green_screen": True, "max_chunk_sec": 2.5},
    )
    assert r_async.status_code == 200 and r_async.json()["status"] == "running"

    # Poll /avatar-status until completed
    final_st = {}
    for _ in range(40):
        st = client.get(f"/api/videolab/script/{did}/avatar-status").json()
        final_st = st
        if st["status"] in ("completed", "failed"):
            break
        time.sleep(0.2)
    assert final_st["status"] == "completed" and final_st["progress"] == 100
    assert len(final_st["avatar_segments"]) >= 2

    # 4. Single-segment re-render only re-renders segment 0 and re-stitches master MP4
    r_re = client.post(
        f"/api/videolab/script/{did}/avatar-segments/0/rerender",
        json={"provider": "local_demo", "green_screen": True},
    )
    assert r_re.status_code == 200
    assert r_re.json()["draft"]["avatar_segments"][0].get("rerendered_at", 0) > 0

    # 5. Enriched bridge-nle returns bridged_media URLs & waveform for auto-mounting NLE Monitor & PlanningView renderer
    r_br = client.post(f"/api/videolab/script/{did}/bridge-nle", json={"style_preset": "magazine_collage"})
    assert r_br.status_code == 200
    bm = r_br.json()["bridged_media"]
    assert bm["avatar_url"].endswith("/media/avatar")
    assert bm["audio_url"].endswith("/media/audio")
    assert bm["green_screen"] is True and len(bm["waveform"]) == 96

    # Clean up profile
    assert client.delete(f"/api/videolab/avatars/profiles/{pid}").json()["deleted"] is True


def test_p0_p1_audit_fixes_true_alpha_nle_sync_heygen_audio_minimax_clone(tmp_path: Path, monkeypatch):
    import subprocess
    import httpx
    import videolab.server as srv
    from videolab.matting import _probe_has_alpha
    from videolab.settings import save_settings, test_settings_connections

    ws = tmp_path / "p0p1_ws"
    ws.mkdir()
    monkeypatch.setattr(srv, "VIDEOLAB_ROOT", ws)
    monkeypatch.setattr(srv, "engine", srv.MultiTrackEngine(ws / "projects"))
    client = TestClient(app)

    # P2 Hardening: reject disallowed upload extension (.exe)
    bad_up = client.post("/api/videolab/upload", files={"file": ("malware.exe", b"MZ123", "application/octet-stream")})
    assert bad_up.status_code == 400

    # P0-1: Green-screen local_demo avatar MUST auto-key to a REAL VP9-Alpha WebM on bridge-nle
    r_gen = client.post("/api/videolab/script/generate", json={"idea": "真字在人后与多轨同步测试", "target_duration_sec": 30})
    assert r_gen.status_code == 200
    did = r_gen.json()["draft"]["draft_id"]
    assert client.post(f"/api/videolab/script/{did}/approve", json={"approved": True}).status_code == 200
    assert client.post(f"/api/videolab/script/{did}/synthesize-voice", json={"provider": "local_edge"}).status_code == 200
    assert client.post(
        f"/api/videolab/script/{did}/generate-avatar",
        json={"provider": "local_demo", "green_screen": True, "max_chunk_sec": 25.0},
    ).status_code == 200

    r_br = client.post(f"/api/videolab/script/{did}/bridge-nle", json={"style_preset": "magazine_collage"})
    assert r_br.status_code == 200
    br = r_br.json()
    bm = br["bridged_media"]
    assert bm["has_real_alpha"] is True
    assert bm["alpha_video_path"].endswith(".webm")
    assert Path(bm["alpha_video_path"]).exists()
    assert _probe_has_alpha(Path(bm["alpha_video_path"])) is True
    assert br["planning_table"]["speaker_has_alpha"] is True

    # P0-2a: Multi-track FFmpeg export burns V4 subtitles & V3 stickers via .overlays.ass
    pid = br["project"]["project_id"]
    r_exp = client.post(f"/api/videolab/projects/{pid}/export")
    assert r_exp.status_code == 200
    out_mp4 = Path(r_exp.json()["out_mp4"])
    assert out_mp4.exists() and out_mp4.stat().st_size > 5000
    ass_file = out_mp4.with_suffix(".overlays.ass")
    assert ass_file.exists() and "Style: Sub" in ass_file.read_text(encoding="utf-8")

    # P0-2b: Deleting a V2 clip in NLE and syncing to Remotion planning table updates row count & preserves true alpha speaker
    v2_clips = next(t["clips"] for t in br["project"]["tracks"] if t["id"] == "V2")
    orig_v2_count = len(v2_clips)
    assert client.delete(f"/api/videolab/projects/{pid}/clips/{v2_clips[-1]['id']}").status_code == 200
    r_sync = client.post(f"/api/videolab/projects/{pid}/sync-planning", json={"existing_table": br["planning_table"]})
    assert r_sync.status_code == 200
    synced = r_sync.json()
    assert len(synced["planning_table"]["rows"]) == orig_v2_count - 1
    assert synced["speaker_has_alpha"] is True
    assert synced["speaker_src"].endswith(".webm")
    assert len(synced["segments"]) >= 3

    # P1-4: History drafts list returns created draft
    r_hist = client.get("/api/videolab/script/drafts")
    assert r_hist.status_code == 200 and any(d["draft_id"] == did for d in r_hist.json()["drafts"])

    # P1-3: HeyGen multi-chunk uploads chunk WAV as audio_asset_id instead of repeating full script text
    sample_mp4 = tmp_path / "heygen_chunk.mp4"
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error",
            "-f", "lavfi", "-t", "1.5", "-i", "color=c=0x00FF00:s=320x180:r=24",
            "-f", "lavfi", "-t", "1.5", "-i", "sine=frequency=320:sample_rate=48000",
            "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac",
            str(sample_mp4),
        ],
        check=True,
    )
    sample_bytes = sample_mp4.read_bytes()
    heygen_payloads: list[dict] = []

    class _Resp:
        def __init__(self, data, status_code=200):
            self._data = data
            self.status_code = status_code
            self.text = str(data)

        def raise_for_status(self):
            return None

        def json(self):
            return self._data

    class _Stream:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def raise_for_status(self):
            return None

        def iter_bytes(self):
            yield sample_bytes

    def _mock_post(url: str, *args, **kwargs):
        if "upload.heygen.com/v1/asset" in url:
            return _Resp({"data": {"id": f"asset_{len(heygen_payloads)}"}})
        if "api.heygen.com/v2/video/generate" in url:
            heygen_payloads.append(kwargs.get("json") or {})
            return _Resp({"data": {"video_id": f"vid_{len(heygen_payloads)}"}})
        if "/v1/get_voice" in url:
            auth = (kwargs.get("headers") or {}).get("Authorization", "")
            if "BAD_KEY" in auth:
                return _Resp({"base_resp": {"status_code": 2049, "status_msg": "invalid api key"}}, status_code=200)
            return _Resp({"base_resp": {"status_code": 0, "status_msg": "success"}}, status_code=200)
        if "/v1/files/upload" in url:
            return _Resp({"file": {"file_id": 998877}})
        if "/v1/voice_clone" in url:
            return _Resp({"base_resp": {"status_code": 0, "status_msg": "success"}, "demo_audio": "https://cdn.mmx.test/demo.mp3"})
        raise AssertionError(f"Unexpected POST: {url}")

    def _mock_get(url: str, *args, **kwargs):
        if "video_status.get" in url:
            return _Resp({"data": {"status": "completed", "video_url": "https://cdn.heygen.test/chunk.mp4"}})
        return _Resp({})

    monkeypatch.setattr(httpx, "post", _mock_post)
    monkeypatch.setattr(httpx, "get", _mock_get)
    monkeypatch.setattr(httpx, "stream", lambda *a, **kw: _Stream())

    save_settings({"heygen_api_key": "hg-test-key", "minimax_api_key": "BAD_KEY"}, ws)

    # P1-5a: Real MiniMax auth check rejects invalid key (no longer fake ok=True!)
    res_bad = test_settings_connections(ws)
    assert res_bad["minimax_tts"]["ok"] is False
    assert "2049" in res_bad["minimax_tts"]["message"]

    save_settings({"minimax_api_key": "GOOD_MMX_KEY"}, ws)
    res_good = test_settings_connections(ws)
    assert res_good["minimax_tts"]["ok"] is True

    # P1-5b: 1-click MiniMax voice cloning registers voice_id & persists into settings
    sample_wav = tmp_path / "speaker_15s.wav"
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-t", "1.5", "-i", "sine=frequency=220:sample_rate=48000", str(sample_wav)],
        check=True,
    )
    r_cl = client.post("/api/videolab/voice/clone", json={"sample_audio_path": str(sample_wav), "voice_id": "boss_voice_01"})
    assert r_cl.status_code == 200
    assert r_cl.json()["cloned"] is True and r_cl.json()["voice_id"] == "boss_voice_01"

    # P1-3 verification: HeyGen multi-chunk uses uploaded audio_asset_id per chunk!
    r_hg = client.post(
        f"/api/videolab/script/{did}/generate-avatar",
        json={"provider": "heygen", "green_screen": True, "max_chunk_sec": 3.0},
    )
    assert r_hg.status_code == 200
    assert len(heygen_payloads) >= 2
    for pl in heygen_payloads:
        voice_obj = pl["video_inputs"][0]["voice"]
        assert voice_obj["type"] == "audio" and voice_obj["audio_asset_id"].startswith("asset_")


def test_commercial_route1_9x16_v1_restitch_budget_guard_lock_cancel_cleanup_sandbox(tmp_path: Path, monkeypatch):
    import os
    import time
    import videolab.server as srv
    from videolab.commercial_ops import (
        acquire_avatar_draft_lock,
        enforce_budget_guard,
        record_cost_entry,
        recover_stale_jobs,
        release_avatar_draft_lock,
    )
    from videolab.matting import _probe_has_alpha
    from videolab.script_studio import load_draft, save_draft
    from videolab.settings import save_settings
    from videolab.timeline import probe_media_real_duration

    ws = tmp_path / "commercial_r1_ws"
    ws.mkdir()
    monkeypatch.setattr(srv, "VIDEOLAB_ROOT", ws)
    monkeypatch.setattr(srv, "engine", srv.MultiTrackEngine(ws / "projects"))
    client = TestClient(app)

    # 1. Path Sandbox: sensitive host paths MUST return HTTP 403
    assert client.post("/api/videolab/face/detect", json={"video_path": "/etc/passwd"}).status_code == 403
    assert client.post("/api/videolab/voice/clone", json={"sample_audio_path": "/opt/antigravity/tokens/secret.wav"}).status_code == 403
    assert client.get("/api/videolab/files/../../etc/passwd").status_code in (403, 404)

    # 2. Full 9:16 Vertical Pipeline (Script -> TTS -> Local Avatar -> 1080x1920 NLE Project & Planning Table)
    r_gen = client.post(
        "/api/videolab/script/generate",
        json={"idea": "抖音竖屏爆款商业口播测试", "target_duration_sec": 30, "aspect": "9:16"},
    )
    assert r_gen.status_code == 200
    did = r_gen.json()["draft"]["draft_id"]
    assert r_gen.json()["draft"]["aspect"] == "9:16"
    assert client.post(f"/api/videolab/script/{did}/approve", json={"approved": True}).status_code == 200
    assert client.post(f"/api/videolab/script/{did}/synthesize-voice", json={"provider": "local_edge"}).status_code == 200
    r_av = client.post(
        f"/api/videolab/script/{did}/generate-avatar",
        json={"provider": "local_demo", "green_screen": True},
    )
    assert r_av.status_code == 200
    vinfo = probe_media_real_duration(r_av.json()["avatar_video_path"])
    assert vinfo.height > vinfo.width, f"Expected 9:16 portrait video, got {vinfo.width}x{vinfo.height}"

    r_br = client.post(f"/api/videolab/script/{did}/bridge-nle", json={"style_preset": "magazine_collage"})
    assert r_br.status_code == 200
    br = r_br.json()
    assert br["project"]["width"] == 1080 and br["project"]["height"] == 1920
    assert br["planning_table"]["width"] == 1080 and br["planning_table"]["height"] == 1920
    pid = br["project"]["project_id"]

    # 3. Edited V1 Cut-Stitching on NLE -> Remotion Sync (split V1 & ripple-delete middle/right chunk -> shorter stitched WebM!)
    v1_clip = next(t["clips"][0] for t in br["project"]["tracks"] if t["id"] == "V1")
    orig_v1_dur = v1_clip["end_sec"] - v1_clip["start_sec"]
    r_sp = client.post(f"/api/videolab/projects/{pid}/clips/{v1_clip['id']}/split", json={"split_sec": round(orig_v1_dur * 0.5, 2)})
    assert r_sp.status_code == 200
    right_id = r_sp.json()["right"]["id"]
    assert client.delete(f"/api/videolab/projects/{pid}/clips/{right_id}?ripple=true").status_code == 200

    r_sync = client.post(f"/api/videolab/projects/{pid}/sync-planning", json={"existing_table": br["planning_table"]})
    assert r_sync.status_code == 200
    synced = r_sync.json()
    assert synced["v1_restitched"] is True
    assert synced["speaker_has_alpha"] is True
    assert Path(synced["speaker_src"]).exists()
    assert _probe_has_alpha(Path(synced["speaker_src"])) is True
    stitched_dur = probe_media_real_duration(synced["speaker_src"]).duration
    assert stitched_dur < orig_v1_dur - 0.5, f"Expected shortened stitched V1 (< {orig_v1_dur - 0.5}s), got {stitched_dur}s"

    # 4. Async Background Export Job (/export-async + /jobs/{job_id})
    r_ex = client.post(f"/api/videolab/projects/{pid}/export-async")
    assert r_ex.status_code == 200
    ex_jid = r_ex.json()["job_id"]
    final_job = {}
    for _ in range(120):
        j = client.get(f"/api/videolab/jobs/{ex_jid}").json()
        final_job = j
        if j["status"] in ("completed", "failed"):
            break
        time.sleep(0.25)
    assert final_job["status"] == "completed" and final_job["progress"] == 100
    assert Path(final_job["result"]["out_mp4"]).exists()

    # 5. Idempotent Anti-Double-Spend Lock & Cancel API
    assert acquire_avatar_draft_lock(did) is True
    try:
        r_dup = client.post(f"/api/videolab/script/{did}/generate-avatar-async", json={"provider": "local_demo"})
        assert r_dup.status_code == 200 and r_dup.json().get("already_running") is True
    finally:
        release_avatar_draft_lock(did)

    # 6. Stale-Job Recovery after simulated server crash (draft stuck in avatar_rendering)
    stuck = load_draft(did, workspace_dir=ws)
    stuck.status = "avatar_rendering"
    save_draft(stuck, workspace_dir=ws)
    rec = recover_stale_jobs(ws)
    assert rec["recovered_drafts"] >= 1
    assert load_draft(did, workspace_dir=ws).status == "tts_ready"

    # 7. Cost Ledger & Daily/Single-Job Budget Circuit Breaker
    save_settings({"daily_budget_usd": 5.0, "max_single_job_usd": 3.0}, ws)
    record_cost_entry(provider="fal_omnihuman", operation="avatar_generate", est_usd=2.5, actual_usd=2.5, duration_sec=50.0, draft_id=did, workspace_dir=ws)
    r_lg = client.get("/api/videolab/ops/ledger")
    assert r_lg.status_code == 200
    lg = r_lg.json()
    assert lg["today_spent_usd"] >= 2.5 and lg["daily_budget_usd"] == 5.0
    try:
        enforce_budget_guard(3.5, daily_budget_usd=5.0, max_single_job_usd=3.0, workspace_dir=ws)
        assert False, "Expected per-job budget circuit breaker to raise"
    except ValueError as exc:
        assert "单次任务" in str(exc)
    try:
        enforce_budget_guard(2.8, daily_budget_usd=5.0, max_single_job_usd=3.0, workspace_dir=ws)
        assert False, "Expected daily budget circuit breaker to raise"
    except ValueError as exc:
        assert "日预算" in str(exc)

    # 8. Workspace Storage Inspection & Expired Cache Cleanup (preserves drafts & projects!)
    old_cache = ws / "renders" / "old_run_01"
    old_cache.mkdir(parents=True, exist_ok=True)
    old_file = old_cache / "stale.mp4"
    old_file.write_bytes(b"0" * 4096)
    old_ts = time.time() - 10 * 24 * 3600
    os.utime(old_cache, (old_ts, old_ts))
    os.utime(old_file, (old_ts, old_ts))

    r_st = client.get("/api/videolab/ops/storage")
    assert r_st.status_code == 200 and r_st.json()["total_files"] >= 1
    r_cl = client.post("/api/videolab/ops/cleanup", json={"max_age_hours": 168.0, "include_uploads": False})
    assert r_cl.status_code == 200 and r_cl.json()["removed_files"] >= 1
    assert not old_cache.exists()
    # Draft & project remain untouched!
    assert load_draft(did, workspace_dir=ws).draft_id == did


def test_phase2_video_quality_upgrades(tmp_path: Path, monkeypatch):
    """Verify all 4 Phase 2 video-output quality upgrades end-to-end:
    1) Semantic structured card data (zero hardcoded defaults) + word_timestamps alignment + dynamic chapters + 25s seam cover
    2) 9:16 Portrait 50/50 split layout + Douyin/XHS safe-zone kinetic subtitles + real Remotion 1080x1920 render
    3) Automatic -16 LUFS broadcast voice mastering + real commercial BGM upload/list API
    4) High-precision alpha-channel & green-screen chromakey halftone sticker matting
    """
    from PIL import Image, ImageDraw
    import numpy as np
    import videolab.server as srv
    from videolab.audio_fx import generate_procedural_bgm
    from videolab.director_pro import _extract_subject_alpha, create_halftone_sticker, planning_table_to_storyboard
    from videolab.render_bridge import render_videolab_storyboard
    from videolab.script_studio import load_draft, save_draft

    ws = tmp_path / "phase2_quality_ws"
    ws.mkdir()
    monkeypatch.setattr(srv, "VIDEOLAB_ROOT", ws)
    client = TestClient(app)

    # 1. Generate a 9:16 portrait draft with explicit topic terms & word_timestamps + simulated 25s chunk seam
    r_gen = client.post(
        "/api/videolab/script/generate",
        json={"idea": "AI 咖啡机 30秒拉花实测对比", "target_duration_sec": 30, "aspect": "9:16"},
    )
    assert r_gen.status_code == 200
    did = r_gen.json()["draft"]["draft_id"]

    # Customize segments with concrete numbers/VS/CTA + approve + synthesize audio
    segs = [
        {"seg_id": "s1", "role": "hook", "label": "实测开场", "text": "别再买智商税了，这台 AI 咖啡机 30 秒就能拉出天鹅花。", "keyword": "30秒拉花", "visual_cue": "开场大字", "est_duration_sec": 3.0},
        {"seg_id": "s2", "role": "pain", "label": "手冲对比", "text": "传统手冲折腾 15 分钟，VS 智能奶泡一键只要 30 秒。", "keyword": "一键对比", "visual_cue": "左右对比", "est_duration_sec": 3.0},
        {"seg_id": "s3", "role": "proof", "label": "数据实测", "text": "出品速度提升 85%，绵密度达到 96%，成本直降 60%。", "keyword": "85%提速", "visual_cue": "数据图表", "est_duration_sec": 3.0},
        {"seg_id": "s4", "role": "cta", "label": "结尾福利", "text": "点个关注，评论区扣「拉花」领取完整参数清单。", "keyword": "领参数", "visual_cue": "行动号召", "est_duration_sec": 3.0},
    ]
    assert client.put(f"/api/videolab/script/{did}/segments", json={"title": "AI咖啡机30秒拉花实测", "segments": segs}).status_code == 200
    assert client.post(f"/api/videolab/script/{did}/approve", json={"approved": True}).status_code == 200
    assert client.post(f"/api/videolab/script/{did}/synthesize-voice", json={"provider": "local_edge"}).status_code == 200
    assert client.post(f"/api/videolab/script/{did}/generate-avatar", json={"provider": "local_demo", "green_screen": True}).status_code == 200

    # Inject realistic multi-word timestamps + a simulated chunk seam at 4.5s to verify alignment & seam cover
    dr = load_draft(did, workspace_dir=ws)
    dr.word_timestamps = [
        {"word": "别再买智商税了", "start": 0.0, "end": 1.1},
        {"word": "30秒拉花", "start": 1.1, "end": 2.0},
        {"word": "传统手冲15分钟", "start": 2.0, "end": 3.2},
        {"word": "一键对比", "start": 3.2, "end": 4.2},
        {"word": "85%提速", "start": 4.2, "end": 5.8},
        {"word": "领参数", "start": 5.8, "end": max(6.8, dr.audio_duration_sec)},
    ]
    dr.avatar_segments = [
        {"seg_index": 0, "start": 0.0, "end": 4.5, "duration_sec": 4.5},
        {"seg_index": 1, "start": 4.5, "end": max(6.8, dr.audio_duration_sec), "duration_sec": 2.5},
    ]
    save_draft(dr, workspace_dir=ws)

    # Bridge into NLE + PlanningTable
    r_br = client.post(f"/api/videolab/script/{did}/bridge-nle", json={"style_preset": "magazine_collage", "aspect": "9:16"})
    assert r_br.status_code == 200
    br = r_br.json()
    tbl_dict = br["planning_table"]
    assert tbl_dict["width"] == 1080 and tbl_dict["height"] == 1920

    rows = tbl_dict["rows"]
    # Verify structured data populated with topic content (NO hardcoded "传统方式" / "VideoLab AI" / "@VIDEOLAB"!)
    vs_row = next(r for r in rows if r["component_type"] == "vs_split")
    assert vs_row["speaker_layout"] == "split"
    assert "手冲" in vs_row["data"]["left_title"] or "手冲" in vs_row["data"]["left_desc"]
    assert vs_row["data"]["right_title"] != "VideoLab AI"

    cta_row = next(r for r in rows if r["component_type"] == "outro_cta")
    assert cta_row["data"]["handle"] != "@VIDEOLAB"
    assert len(cta_row["data"]["tags"]) >= 1

    # Verify 25s-style chunk seam (at 4.5s) automatically flagged seam_cover & punch_in
    assert any(r["data"].get("seam_cover") is True and r["data"].get("punch_in") is True for r in rows)

    # Compile Storyboard -> verify dynamic topic chapters (NOT hardcoded "开场炸裂") & word-level subtitles
    from videolab.schema import VisualPlanningTable

    tbl_obj = VisualPlanningTable.model_validate(tbl_dict)
    sb = planning_table_to_storyboard(
        tbl_obj,
        speaker_src=br["bridged_media"]["alpha_video_path"] or br["bridged_media"]["avatar_video_path"],
        speaker_has_alpha=bool(br["bridged_media"]["has_real_alpha"]),
        audio_src=br["bridged_media"]["audio_path"],
    )
    chap_titles = [c.title for c in sb.chapters]
    assert "开场炸裂" not in chap_titles and "实操对决" not in chap_titles
    assert len(sb.subtitles) >= len(rows)

    # 2. Upload real commercial BGM via /api/videolab/bgm/upload & list via /api/videolab/bgm/list
    bgm_src = generate_procedural_bgm("lofi_editorial", tmp_path / "real_commercial_bgm.wav", duration_sec=4.0)
    with bgm_src.open("rb") as fh:
        r_up = client.post("/api/videolab/bgm/upload", files={"file": ("cafe_jazz_bgm.wav", fh, "audio/wav")})
    assert r_up.status_code == 200
    up_bgm = r_up.json()
    assert Path(up_bgm["path"]).exists()
    r_list = client.get("/api/videolab/bgm/list")
    assert r_list.status_code == 200 and any(b["path"] == up_bgm["path"] for b in r_list.json()["custom_bgm"])

    # 3. High-precision halftone sticker matting (transparent PNG -> source_alpha, green-screen -> chromakey_green)
    trans_png = tmp_path / "portrait_alpha.png"
    im_a = Image.new("RGBA", (240, 240), (0, 0, 0, 0))
    ImageDraw.Draw(im_a).ellipse([60, 40, 180, 210], fill=(220, 160, 130, 255))
    im_a.save(trans_png)
    _, mode_a = _extract_subject_alpha(im_a, has_real_source_alpha=True)
    assert mode_a == "source_alpha"
    stk_out = create_halftone_sticker(trans_png, tmp_path / "stk_alpha.png")
    assert stk_out.exists()
    stk_arr = np.asarray(Image.open(stk_out).convert("RGBA"))
    assert stk_arr[2, 2, 3] == 0  # Outer corner remains cleanly transparent!

    gs_png = tmp_path / "portrait_green.png"
    im_g = Image.new("RGBA", (240, 240), (0, 235, 20, 255))
    ImageDraw.Draw(im_g).ellipse([65, 45, 175, 205], fill=(210, 145, 115, 255))
    im_g.save(gs_png)
    _, mode_g = _extract_subject_alpha(im_g, has_real_source_alpha=False)
    assert mode_g in ("chromakey_green", "rembg")

    # 4. Real 9:16 Portrait Remotion render with auto -16 LUFS broadcast mastering + uploaded real BGM
    # Trim storyboard to 3.5s (2 scenes: hook + split VS card) for fast real Remotion verification
    sb_fast = sb.model_copy(deep=True)
    sb_fast.duration_sec = 3.5
    sb_fast.scenes = sb_fast.scenes[:2]
    sb_fast.scenes[0].start, sb_fast.scenes[0].end = 0.0, 1.5
    sb_fast.scenes[1].start, sb_fast.scenes[1].end = 1.5, 3.5
    sb_fast.scenes[1].speaker_layout = "split"
    sb_fast.subtitles = sb_fast.subtitles[:2]
    sb_fast.subtitles[0].start, sb_fast.subtitles[0].end = 0.0, 1.5
    sb_fast.subtitles[1].start, sb_fast.subtitles[1].end = 1.5, 3.5

    out_916 = tmp_path / "portrait_916_final.mp4"
    res_916 = render_videolab_storyboard(
        sb_fast,
        out_mp4=out_916,
        work_dir=tmp_path / "render_916_work",
        bgm_path=up_bgm["path"],
        auto_enhance_voice=True,
        run_visual_qa=True,
    )
    assert out_916.exists() and out_916.stat().st_size > 10_000
    assert res_916["composition"] == "VideoLabPortrait"
    assert res_916["voice_mastered"] is True
    assert res_916["bgm_source"] == "custom"
    assert res_916["visual_qa"]["passed"] is True


def test_phase3_final_commercial_6_upgrades(tmp_path: Path, monkeypatch):
    """Verify all 6 Final Commercial upgrades end-to-end:
    1) Stage 2 AI Auto-B-roll downloads/materializes real stock footage into row.data['media_src'] & wires broll_stage
    2) BrollStage plays short video B-roll cleanly at late timestamps via <Sequence>+<Loop> (zero frozen frames)
    3) White-label brand settings (empty author_tag/disclaimer -> zero third-party watermarks; custom tag honored)
    4) MiniMax native subtitle_enable millisecond timestamp parsing (`timestamp_source == 'minimax_native'`)
    5) Single-frame WYSIWYG still preview endpoint (`/api/videolab/planning/preview-frame`)
    6) High-bitrate CRF 17 commercial mode + 1-click viral cover PNG (9:16, 3:4, 16:9) + Dual-Aspect 9:16+16:9 async export
    """
    import binascii
    import subprocess
    import time
    import httpx
    from PIL import Image, ImageDraw
    import videolab.ai_pipeline as aip
    import videolab.server as srv
    from videolab.director_pro import planning_table_to_storyboard
    from videolab.schema import PlanningRow, VisualPlanningTable
    from videolab.settings import save_settings
    from videolab.voice_studio import _parse_minimax_native_subtitles

    ws = tmp_path / "phase3_ws"
    ws.mkdir()
    monkeypatch.setattr(srv, "VIDEOLAB_ROOT", ws)
    client = TestClient(app)

    # 1. White-label settings: default has ZERO hardcoded VIDEOLAB PRO watermark; custom tag honored
    r_cfg = client.get("/api/videolab/settings").json()
    assert r_cfg["brand_author_tag"] == "" and r_cfg["brand_disclaimer"] == ""
    save_settings({"brand_author_tag": "@咖啡实验室", "brand_disclaimer": "", "render_quality_preset": "commercial"}, ws)

    # Create a real 2s test B-roll MP4 + portrait PNG
    stock_mp4 = tmp_path / "stock_cafe_2s.mp4"
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "testsrc2=size=640x360:rate=30:duration=2.0", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(stock_mp4)],
        check=True,
    )
    portrait_png = tmp_path / "presenter.png"
    im_p = Image.new("RGBA", (320, 420), (0, 0, 0, 0))
    ImageDraw.Draw(im_p).ellipse([70, 50, 250, 380], fill=(225, 175, 145, 255))
    im_p.save(portrait_png)
    ws_portrait = ws / "uploads" / "presenter.png"
    ws_portrait.parent.mkdir(parents=True, exist_ok=True)
    ws_portrait.write_bytes(portrait_png.read_bytes())

    # 2. Stage 2 Auto-B-roll materialization into row.data['media_src'] & broll_stage
    monkeypatch.setattr(
        aip,
        "search_broll_hub",
        lambda q, orientation="portrait", count=2, **_kw: [
            {"source": "local", "title": "Stock Cafe", "media_type": "video", "duration": 2.0, "local_path": str(stock_mp4), "download_url": ""}
        ],
    )
    tbl = VisualPlanningTable(
        title="咖啡拉花实测",
        fps=30,
        width=1080,
        height=1920,
        duration_sec=4.0,
        style_preset="magazine_collage",
        rows=[
            PlanningRow(row_id=1, start=0.0, end=2.0, trigger_word="开场", trigger_time=0.6, roll_type="B-roll", component_type="magazine_collage", speaker_layout="split", title="实测开场", subtitle="三秒看懂拉花秘诀"),
            PlanningRow(row_id=2, start=2.0, end=4.0, trigger_word="实拍", trigger_time=2.6, roll_type="B-roll", component_type="broll_stage", speaker_layout="split", title="实拍空镜展示", subtitle="高清实拍空镜循环播放"),
        ],
    )
    r_broll = client.post("/api/videolab/ai/auto-broll", json={"planning_table": tbl.model_dump(), "auto_fetch_broll": True})
    assert r_broll.status_code == 200
    broll_res = r_broll.json()
    assert broll_res["trace"]["broll_downloaded_rows"] >= 2
    enriched_tbl = broll_res["planning_table"]
    assert Path(enriched_tbl["rows"][1]["data"]["media_src"]).exists()
    assert enriched_tbl["rows"][0]["component_type"] == "broll_stage"

    # Verify white-label author_tag flows cleanly into storyboard
    sb_check = planning_table_to_storyboard(VisualPlanningTable.model_validate(enriched_tbl), workspace_dir=ws)
    assert sb_check.theme.author_tag == "@咖啡实验室"
    assert sb_check.theme.disclaimer == ""

    # 3. MiniMax native millisecond subtitle parsing (`subtitle_enable: True`)
    parsed_ms = _parse_minimax_native_subtitles(
        {"subtitles": [{"text": "别再买智商税", "time_begin": 120, "time_end": 1380}, {"text": "30秒拉花", "time_begin": 1420, "time_end": 2600}]}
    )
    assert len(parsed_ms) == 2
    assert parsed_ms[0]["start"] == 0.12 and parsed_ms[1]["end"] == 2.6

    # Also test synthesize-voice end-to-end with mocked MiniMax native timestamps
    r_g = client.post("/api/videolab/script/generate", json={"idea": "原生词戳测试", "target_duration_sec": 15, "aspect": "9:16"})
    did = r_g.json()["draft"]["draft_id"]
    assert client.post(f"/api/videolab/script/{did}/approve", json={"approved": True}).status_code == 200
    save_settings({"minimax_api_key": "mmx_test_native_key", "tts_provider": "minimax"}, ws)
    tmp_mp3 = tmp_path / "mmx_sample.mp3"
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "sine=frequency=220:duration=2.0", "-c:a", "libmp3lame", str(tmp_mp3)],
        check=True,
    )
    mp3_hex = binascii.hexlify(tmp_mp3.read_bytes()).decode("ascii")

    class _MockResp:
        status_code = 200
        def __init__(self, payload):
            self._p = payload
        def raise_for_status(self):
            return None
        def json(self):
            return self._p

    captured_payload: dict = {}
    def _fake_mmx_post(url: str, *args, **kwargs):
        captured_payload.update(kwargs.get("json") or {})
        return _MockResp({
            "data": {
                "audio": mp3_hex,
                "subtitle_file": [
                    {"text": "原生词戳测试", "time_begin": 0, "time_end": 950},
                    {"text": "精准卡点", "time_begin": 980, "time_end": 1950},
                ],
            }
        })
    monkeypatch.setattr(httpx, "post", _fake_mmx_post)
    r_tts = client.post(f"/api/videolab/script/{did}/synthesize-voice", json={"provider": "minimax"})
    assert r_tts.status_code == 200
    assert captured_payload.get("subtitle_enable") is True
    assert r_tts.json()["timestamp_source"] == "minimax_native"
    assert r_tts.json()["word_timestamps"][1]["start"] == 0.98

    # 4. Viral Cover PNG Generator (9:16 Douyin, 3:4 Xiaohongshu, 16:9 Bilibili)
    for asp, exp_w, exp_h in (("9:16", 1080, 1920), ("3:4", 1080, 1440), ("16:9", 1920, 1080)):
        r_cov = client.post(
            "/api/videolab/cover/generate",
            json={
                "title": "手冲15分钟VS智能奶泡30秒",
                "subtitle": "真实实测参数一次公开",
                "aspect": asp,
                "portrait_media": str(ws_portrait),
                "badge_text": "实测对比",
            },
        )
        assert r_cov.status_code == 200
        cov = r_cov.json()
        assert cov["width"] == exp_w and cov["height"] == exp_h
        assert cov["has_portrait"] is True
        assert Path(cov["cover_png"]).exists()

    # 5. Instant Single-Frame Still Preview (/api/videolab/planning/preview-frame) on late B-roll row (t=2.6s > 2.0s clip!)
    r_prev = client.post(
        "/api/videolab/planning/preview-frame",
        json={"table": enriched_tbl, "row_id": 2},
    )
    assert r_prev.status_code == 200
    prev = r_prev.json()
    assert Path(prev["out_png"]).exists() and Path(prev["out_png"]).stat().st_size > 8_000
    assert prev["composition"] == "VideoLabPortrait"

    # 6. Dual-Aspect One-Click Commercial Export (/api/videolab/planning/render-dual-async) — 1.2s ultra-fast dual render
    short_tbl = VisualPlanningTable(
        title="双比例实测",
        fps=30,
        width=1080,
        height=1920,
        duration_sec=1.2,
        style_preset="magazine_collage",
        rows=[
            PlanningRow(
                row_id=1,
                start=0.0,
                end=1.2,
                trigger_word="双出",
                trigger_time=0.4,
                roll_type="Split",
                component_type="vs_split",
                speaker_layout="split",
                title="一鱼两吃测试",
                subtitle="一次渲染同时出竖屏和横屏",
            )
        ],
    )
    r_dual = client.post(
        "/api/videolab/planning/render-dual-async",
        json={"table": short_tbl.model_dump(), "quality_preset": "commercial", "run_visual_qa": False},
    )
    assert r_dual.status_code == 200
    djid = r_dual.json()["job_id"]
    dual_final = {}
    for _ in range(360):
        st = client.get(f"/api/videolab/jobs/{djid}").json()
        dual_final = st
        if st["status"] in ("completed", "failed"):
            break
        time.sleep(0.5)
    assert dual_final["status"] == "completed", f"Dual render failed: {dual_final}"
    dres = dual_final["result"]
    assert Path(dres["portrait"]["out_mp4"]).exists()
    assert Path(dres["landscape"]["out_mp4"]).exists()
    assert dres["portrait"]["composition"] == "VideoLabPortrait"
    assert dres["landscape"]["composition"] == "VideoLabLandscape"
    assert dres["portrait"]["crf"] == 17 and dres["landscape"]["crf"] == 17


def test_permanent_regression_gates_20_components_routes_and_av_qa(tmp_path: Path):
    """Permanent 3-layer anti-regression gates (Gates A, B, C) preventing recurring cross-layer bugs."""
    import ast
    import re
    import wave

    import numpy as np

    from videolab.avatar_studio import _concat_avatar_segments
    from videolab.director_pro import build_structured_scene_data, planning_table_to_storyboard
    from videolab.render_bridge import render_videolab_still
    from videolab.server import app as videolab_app

    # ── Gate A: 20/20 Component TSX Prop Contracts & Zero-Boilerplate Check ──
    all_20_components = [
        "magazine_collage", "vs_split", "chapter_impact", "kinetic_wall",
        "halftone_sticker", "spotlight_focus", "code_diff_terminal", "chart_reveal",
        "chat_bubble_flow", "torn_paper_gallery", "outro_cta", "opener_wall",
        "behind_head", "checklist", "timeline", "prompt_box",
        "stat_counter", "diagram_flow", "notify_stack", "broll_stage",
    ]
    sample_title = "商业增长3步实操拆解"
    sample_sub = "用真实转化案例拆解90%团队踩过的坑，实测交付效率提升3倍。"
    for i, comp in enumerate(all_20_components):
        data = build_structured_scene_data(
            comp, sample_sub, sample_title, "3倍", i, topic_title=sample_title
        )
        assert isinstance(data, dict), f"{comp} must return dict"
        dumped = json.dumps(data, ensure_ascii=False)
        for forbidden in ("VideoLab", "7 轨", "传统手剪"):
            assert forbidden not in dumped, f"{comp} leaked boilerplate '{forbidden}': {dumped}"

        if comp == "chat_bubble_flow":
            msgs = data.get("messages") or []
            assert len(msgs) >= 2
            assert all("user" in m and "text" in m and "side" in m for m in msgs)
        elif comp == "torn_paper_gallery":
            cards = data.get("cards") or []
            # v1.2.1: cards come ONLY from real spoken clauses (no canned filler) -> 2 clauses = 2 cards
            assert 2 <= len(cards) <= 3
            assert all({"tag", "title", "note"} <= set(c.keys()) for c in cards)
            assert all(c["title"] != c["note"] for c in cards), f"Duplicate card copy: {cards}"
        elif comp == "timeline":
            tracks = data.get("tracks") or []
            assert len(tracks) >= 2
            assert all({"label", "bar_start", "bar_end", "tag"} <= set(t.keys()) for t in tracks)
        elif comp == "notify_stack":
            items = data.get("items") or []
            assert len(items) >= 2
            assert all({"badge", "title", "desc"} <= set(it.keys()) for it in items)
        elif comp == "code_diff_terminal":
            assert {"filename", "before", "after", "status"} <= set(data.keys())
        elif comp == "diagram_flow":
            assert len(data.get("nodes") or []) >= 2 and data.get("center")  # real clauses only, no filler
        elif comp == "checklist":
            assert len(data.get("items") or []) >= 2
        elif comp == "broll_stage":
            assert data.get("caption") and data.get("query")
        elif comp == "vs_split":
            assert data.get("left_title") and data.get("right_title") and data.get("vs_text")
        elif comp == "chart_reveal":
            bars = data.get("bars") or []
            assert len(bars) >= 2 and all("label" in b and "value" in b for b in bars)

    # ── Gate B: Whole-Repo Python AST Import Guard & 100% Frontend-Backend Route Parity ──
    repo_root = Path(__file__).resolve().parents[1]
    stdlib_watch = {"os", "re", "json", "sys", "shutil", "subprocess", "tempfile", "time", "math", "uuid"}
    for py_file in sorted((repo_root / "src" / "videolab").glob("*.py")):
        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
        imported: set[str] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    imported.add(alias.asname or alias.name.split(".")[0])
            elif isinstance(node, ast.ImportFrom):
                for alias in node.names:
                    imported.add(alias.asname or alias.name)
        for node in ast.walk(tree):
            if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
                if node.value.id in stdlib_watch:
                    assert node.value.id in imported, (
                        f"Missing 'import {node.value.id}' in {py_file.name}:{node.lineno}"
                    )

    api_ts = (repo_root / "videolab-ui" / "src" / "api.ts").read_text(encoding="utf-8")
    frontend_paths = set()
    for raw in re.findall(r"""[`"'](/api/videolab/[^`"'?\s]+)[`"']""", api_ts):
        norm = re.sub(r"\$\{[^}]+\}", "{param}", raw)
        frontend_paths.add(norm)
    assert len(frontend_paths) >= 40

    backend_paths = set()
    for route in videolab_app.routes:
        p = getattr(route, "path", "")
        if p.startswith("/api/videolab/"):
            backend_paths.add(re.sub(r"\{[^}]+\}", "{param}", p))
    missing_routes = sorted(frontend_paths - backend_paths)
    assert not missing_routes, f"Frontend api.ts calls missing backend routes: {missing_routes}"

    # ── Gate C1: Audio BGM Fade-In/Out + SFX Gain Bus ──
    mix_wav = mix_events_audio(
        duration_sec=3.0,
        out_wav=tmp_path / "gate_mix.wav",
        work_dir=tmp_path / "gate_mix_work",
        sfx_events=[(0.5, "pop"), (1.2, "whoosh")],
        bgm_mood="magazine_funk",
        bgm_volume=0.30,
        sfx_volume=0.55,
    )
    assert mix_wav.exists() and mix_wav.stat().st_size > 100_000
    with wave.open(str(mix_wav), "rb") as wf:
        assert wf.getframerate() == 48000 and wf.getnchannels() == 2
        pcm = np.frombuffer(wf.readframes(wf.getnframes()), dtype=np.int16).astype(np.float32)
    mid_rms = float(np.sqrt(np.mean(pcm[len(pcm) // 3 : len(pcm) // 2] ** 2)))
    tail_rms = float(np.sqrt(np.mean(pcm[-int(48000 * 2 * 0.08) :] ** 2)))
    assert mid_rms > 200.0 and tail_rms < mid_rms * 0.45, f"BGM fade-out did not attenuate tail ({tail_rms:.1f} vs {mid_rms:.1f})"

    # ── Gate C2: Multi-Chunk Avatar Concat with Mismatched Resolutions ──
    chunk_a = tmp_path / "chunk_a.mp4"
    chunk_b = tmp_path / "chunk_b.mp4"
    for p, size, freq in ((chunk_a, "640x360", 440), (chunk_b, "720x480", 520)):
        subprocess.run(
            [
                "ffmpeg", "-y", "-v", "error",
                "-f", "lavfi", "-t", "1.0", "-i", f"testsrc2=size={size}:rate=25",
                "-f", "lavfi", "-t", "1.0", "-i", f"sine=frequency={freq}:sample_rate=44100",
                "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
                "-c:a", "aac", str(p),
            ],
            check=True,
        )
    merged = _concat_avatar_segments([chunk_a, chunk_b], tmp_path / "merged_avatar.mp4")
    assert merged.exists()
    pr = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height", "-of", "csv=p=0", str(merged)],
        capture_output=True, text=True, check=True,
    )
    assert pr.stdout.strip() == "640,360"
    dur_p = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", str(merged)],
        capture_output=True, text=True, check=True,
    )
    assert 1.7 <= float(dur_p.stdout.strip()) <= 2.4

    # ── Gate C3: Green-Screen Still Preview Parity + Subtitle Position/Size Propagation ──
    green_vid = tmp_path / "green_speaker.mp4"
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error",
            "-f", "lavfi", "-t", "1.5", "-i", "color=c=0x00FF00:s=360x640:r=30",
            "-vf", "drawbox=x=110:y=160:w=140:h=340:color=0x1E293B:t=fill",
            "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
            str(green_vid),
        ],
        check=True,
    )
    tbl = VisualPlanningTable(
        title="竖屏防溢出与绿幕仍帧验证",
        fps=30,
        width=1080,
        height=1920,
        duration_sec=2.0,
        style_preset="magazine_collage",
        subtitle_position="high",
        subtitle_size="lg",
        rows=[
            PlanningRow(
                row_id=1,
                start=0.0,
                end=2.0,
                trigger_word="3倍",
                trigger_time=0.8,
                roll_type="Split",
                component_type="torn_paper_gallery",
                speaker_layout="split",
                title="核心三板斧拆解",
                subtitle="第一步拆结构，第二步控节奏，第三步做数据复盘。",
            )
        ],
    )
    sb = planning_table_to_storyboard(tbl, speaker_src=str(green_vid), speaker_has_alpha=True)
    assert sb.theme.subtitle_position == "high"
    assert sb.theme.subtitle_size == "lg"
    still_work = tmp_path / "still_gate_work"
    still_res = render_videolab_still(
        storyboard=sb,
        out_png=tmp_path / "torn_paper_split.png",
        frame_index=30,
        work_dir=still_work,
    )
    assert Path(still_res["out_png"]).exists() and Path(still_res["out_png"]).stat().st_size > 10_000
    staged_props = json.loads((still_work / "still_props.json").read_text(encoding="utf-8"))
    assert staged_props["speaker_has_alpha"] is True
    assert staged_props["speaker_src"].endswith(".webm")

    # ── Gate C4: Audio & Duration Integrity Gate in Visual QA ──
    good_av = _make_sample_video(tmp_path / "good_av.mp4", duration=1.5)
    qa_ok = audit_video_keyframes(good_av, tmp_path / "qa_av_ok", expected_duration_sec=1.5)
    assert qa_ok.passed is True
    assert qa_ok.audio_present is True
    assert qa_ok.mean_volume_db is not None and qa_ok.mean_volume_db > -45.0
    assert qa_ok.audio_issues == []

    no_audio_vid = tmp_path / "no_audio_color.mp4"
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error",
            "-f", "lavfi", "-t", "1.5", "-i", "testsrc2=size=640x360:rate=30",
            "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
            str(no_audio_vid),
        ],
        check=True,
    )
    qa_no_audio = audit_video_keyframes(no_audio_vid, tmp_path / "qa_no_audio", expected_duration_sec=1.5)
    assert qa_no_audio.passed is False
    assert qa_no_audio.audio_present is False
    assert any("缺失音轨" in msg for msg in qa_no_audio.audio_issues)

    # ── Gate C5: GTX 1660 Ti (6GB VRAM) & 8GB RAM Hardware Profile Guardrails ──
    from videolab.render_bridge import detect_render_hardware

    gtx_1660ti = detect_render_hardware(
        "commercial",
        override_probe={
            "cpu_count": 12,
            "ram_gb": 16.0,
            "has_gpu": True,
            "gpu_name": "NVIDIA GeForce GTX 1660 Ti",
            "vram_mb": 6144,
            "system": "Windows",
        },
    )
    assert gtx_1660ti["concurrency"] == 3
    assert gtx_1660ti["gl"] == "angle"
    assert gtx_1660ti["hardware_acceleration"] == "if-possible"

    cpu_8gb = detect_render_hardware(
        "commercial",
        override_probe={
            "cpu_count": 2,
            "ram_gb": 8.0,
            "has_gpu": False,
            "gpu_name": "",
            "vram_mb": 0,
            "system": "Linux",
        },
    )
    assert cpu_8gb["concurrency"] == 2
    assert cpu_8gb["gl"] == "auto"
    assert cpu_8gb["hardware_acceleration"] == "disable"

    # Verify /api/videolab/health exposes render_hardware and bundle fingerprint tracks studio/public static assets
    from fastapi.testclient import TestClient
    from videolab.render_bridge import _compute_studio_src_fingerprint

    hc = TestClient(videolab_app).get("/api/videolab/health")
    assert hc.status_code == 200
    rh = hc.json().get("render_hardware") or {}
    assert "concurrency" in rh and "gl" in rh and "hardware_acceleration" in rh

    fake_studio = tmp_path / "fake_studio"
    (fake_studio / "src").mkdir(parents=True)
    (fake_studio / "public").mkdir(parents=True)
    (fake_studio / "src" / "index.ts").write_text("export {};\n", encoding="utf-8")
    (fake_studio / "public" / "grain_256.png").write_bytes(b"v1")
    fp1 = _compute_studio_src_fingerprint(fake_studio)
    (fake_studio / "public" / "grain_256.png").write_bytes(b"v2_changed")
    fp2 = _compute_studio_src_fingerprint(fake_studio)
    assert fp1 != fp2, "Bundle fingerprint must invalidate when studio/public static asset changes"


def test_v12_ai_director_user_assets_preflight_and_bidirectional_nle(tmp_path: Path, monkeypatch):
    from PIL import Image
    import videolab.ai_pipeline as aip
    import videolab.server as srv
    from videolab.director_pro import planning_table_to_storyboard
    from videolab.preflight import preflight_planning_table
    from videolab.schema import PlanningRow, VisualPlanningTable
    from videolab.timeline import MultiTrackEngine, planning_table_to_nle_project, sync_project_to_planning_table

    ws = tmp_path / "v12_ws"
    ws.mkdir()

    # 1. Caption chunking must NEVER leak next-sentence words across hard Chinese/English punctuation
    cap_tbl = VisualPlanningTable(
        title="字幕断句测试",
        fps=30,
        width=1080,
        height=1920,
        duration_sec=4.0,
        rows=[
            PlanningRow(
                row_id=1, start=0.0, end=4.0, trigger_word="搞定", trigger_time=1.0,
                component_type="clean_talk", title="搞定",
                subtitle="全在一个界面里搞定。他的名字叫小白，今天给大家实测！",
            )
        ],
    )
    cap_sb = planning_table_to_storyboard(cap_tbl, workspace_dir=ws)
    assert len(cap_sb.subtitles) >= 2
    assert "他的" not in cap_sb.subtitles[0].zh, f"Leaked word across period: {cap_sb.subtitles}"

    # 2. User Asset Pool analysis (real PNG screenshot + mocked vision JSON)
    shot_png = tmp_path / "workbench_ui.png"
    Image.new("RGB", (1280, 720), color=(20, 30, 55)).save(shot_png)
    monkeypatch.setattr(
        aip,
        "call_vision_llm_json",
        lambda *args, **kwargs: (
            {
                "summary": "VideoLab 多轨剪辑与编排表工作台界面",
                "tags": ["工作台", "编排表", "多轨"],
                "recommended_style": "tilt_3d",
                "badge_text": "工作台实录",
            },
            {"provider": "mock_vision", "used": True},
        ),
    )
    asset = aip.analyze_user_media_asset(shot_png, workspace_dir=ws)
    assert asset["kind"] == "image"
    assert asset["vision_used"] is True
    assert asset["recommended_style"] == "tilt_3d"
    assert "工作台" in asset["summary"]
    assert asset["thumbnail_url"].startswith("/api/videolab/files/")

    # 3. AI Full-Transcript Director (Mode A: full plan + anti-hallucinated chart guard + user asset placement)
    segs = [
        {"id": 1, "out_start": 0.0, "out_end": 2.6, "text": "很多人剪口播都要花三个小时，实在太累了。"},
        {"id": 2, "out_start": 2.6, "out_end": 5.4, "text": "所以我直接用这个工作台界面来自动生成编排表。"},
        {"id": 3, "out_start": 5.4, "out_end": 8.4, "text": "最后一键导出成片，全程丝滑无比。"},
    ]
    base_tbl = VisualPlanningTable(
        title="工作台实测",
        fps=30,
        width=1080,
        height=1920,
        duration_sec=8.4,
        style_preset="magazine_collage",
        speaker_has_alpha=True,
        rows=[
            PlanningRow(
                row_id=1, start=0.0, end=2.6, trigger_word="三小时", trigger_time=1.0,
                component_type="clean_talk", title="旧流程太慢", subtitle=segs[0]["text"],
            ),
            PlanningRow(
                row_id=2, start=2.6, end=5.4, trigger_word="工作台", trigger_time=3.5,
                component_type="typewriter_board", title="工作台自动编排", subtitle=segs[1]["text"],
            ),
            PlanningRow(
                row_id=3, start=5.4, end=8.4, trigger_word="一键导出", trigger_time=6.4,
                component_type="clean_talk", title="一键导出成片", subtitle=segs[2]["text"],
            ),
        ],
    )

    def _mock_director_llm(stage: str, prompt: str, *args, **kwargs):
        if "局部精修" in stage or "局部" in stage or "revise" in prompt.lower():
            return (
                {
                    "director_plan_summary": "按指令把第 1 镜改为字在人后开场冲击",
                    "updates": [
                        {
                            "row_id": 1,
                            "component_type": "behind_head",
                            "title": "三小时剪辑痛点",
                            "trigger_word": "太累了",
                            "director_note": "开场用字在人后强化痛点",
                        }
                    ],
                },
                {"provider": "mock_llm", "used": True},
            )
        return (
            {
                "title": "AI 工作台实测",
                "director_plan_summary": "先抛痛点，再3D悬浮展示真实工作台界面，最后干净收尾",
                "chapters": ["剪辑痛点", "工作台实录", "一键成片"],
                "scenes": [
                    {
                        "seg_ids": [1],
                        "narrative_role": "黄金钩子",
                        "component_type": "chart_reveal",  # Hallucinated chart on non-numeric speech — MUST be stripped!
                        "speaker_preset": "cutout_right",
                        "title": "手剪口播太耗时",
                        "trigger_word": "太累了",
                        "sfx": "pop",
                        "director_note": "开场抓痛点",
                    },
                    {
                        "seg_ids": [2],
                        "narrative_role": "实录演示",
                        "component_type": "broll_stage",
                        "speaker_preset": "cutout_right",
                        "title": "AI 工作台自动编排",
                        "trigger_word": "工作台",
                        "user_asset_id": asset["asset_id"],
                        "display_style": "tilt_3d",
                        "sfx": "whoosh",
                        "director_note": "自动插入用户上传的工作台截图并用3D透视展示",
                    },
                    {
                        "seg_ids": [3],
                        "narrative_role": "收尾引导",
                        "component_type": "clean_talk",
                        "speaker_preset": "fullscreen_talk",
                        "title": "一键渲染导出",
                        "trigger_word": "一键导出",
                        "sfx": "none",
                        "director_note": "纯净口播收尾呼吸",
                    },
                ],
            },
            {"provider": "mock_llm", "used": True},
        )

    monkeypatch.setattr(aip, "call_text_llm_json", _mock_director_llm)
    planned_tbl, trace = aip.ai_full_director_plan(
        table=base_tbl,
        segments=segs,
        user_assets=[asset],
        auto_fetch_broll=False,
        workspace_dir=ws,
    )
    assert trace["llm_used"] is True
    assert trace["user_assets_placed"] == 1
    assert planned_tbl.chapters == ["剪辑痛点", "工作台实录", "一键成片"]
    assert "工作台" in planned_tbl.director_plan_summary
    # Hallucinated chart_reveal on non-numeric speech must be downgraded!
    assert planned_tbl.rows[0].component_type != "chart_reveal"
    # User asset must be materialized on beat 2 with tilt_3d display style!
    assert planned_tbl.rows[1].component_type == "broll_stage"
    assert planned_tbl.rows[1].data.get("media_src") == str(shot_png.resolve())
    assert planned_tbl.rows[1].data.get("display_style") == "tilt_3d"
    # Storyboard must honor authentic AI chapters
    sb = planning_table_to_storyboard(planned_tbl, workspace_dir=ws)
    assert [c.title for c in sb.chapters] == ["剪辑痛点", "工作台实录", "一键成片"]

    # Mode B: Targeted Natural-Language Revise leaves untouched rows intact & returns changed_row_ids
    revised_tbl, rev_trace = aip.ai_full_director_plan(
        table=planned_tbl,
        director_instruction="把第1镜改成字在人后",
        revise_mode=True,
        auto_fetch_broll=False,
        workspace_dir=ws,
    )
    assert rev_trace["changed_row_ids"] == [1]
    assert revised_tbl.rows[0].component_type == "behind_head"
    assert revised_tbl.rows[1].data.get("media_src") == str(shot_png.resolve())

    # 4. Preflight STATIC_DURATION (>6.5s) is now auto_fixable=True (enables punch_in) and scores 100!
    long_tbl = VisualPlanningTable(
        title="长镜头去坑测试",
        fps=30,
        width=1080,
        height=1920,
        duration_sec=14.4,
        style_preset="magazine_collage",
        rows=[
            PlanningRow(row_id=1, start=0.0, end=7.2, trigger_word="核心", trigger_time=2.0, roll_type="A-roll", component_type="clean_talk", title="长镜头一", subtitle="这是一个超过六点五秒的口播镜头"),
            PlanningRow(row_id=2, start=7.2, end=14.4, trigger_word="重点", trigger_time=9.0, roll_type="B-roll", component_type="typewriter_board", title="长镜头二", subtitle="这是第二个超过六点五秒的板书镜头"),
        ],
    )
    rep = preflight_planning_table(long_tbl, auto_fix=True)
    assert rep.score == 100
    assert rep.fixed_count >= 1
    assert long_tbl.rows[0].data.get("punch_in") is True
    assert all(r.component_type != "magazine_collage" for r in long_tbl.rows)

    # 5. Bidirectional Planning Table <-> 7-Track NLE Bridge (lossless round-trip)
    spk_vid = tmp_path / "spk_v12.mp4"
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error",
            "-f", "lavfi", "-t", "9.0", "-i", "color=c=0x1e293b:s=360x640:r=30",
            "-f", "lavfi", "-t", "9.0", "-i", "sine=frequency=260:sample_rate=48000",
            "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac",
            str(spk_vid),
        ],
        check=True,
    )
    eng = MultiTrackEngine(ws / "nle_projects")
    proj = planning_table_to_nle_project(eng, planned_tbl, speaker_src=str(spk_vid))
    track_counts = {t.id: len(t.clips) for t in proj.tracks}
    assert track_counts["V1"] == 1
    assert track_counts["V2"] == 3
    assert track_counts["V3"] == 3
    assert track_counts["V4"] == 3
    assert track_counts["A1"] == 1
    assert track_counts["A2"] >= 2
    assert track_counts["A3"] == 1

    synced = sync_project_to_planning_table(proj)
    rt_tbl = VisualPlanningTable.model_validate(synced["planning_table"])
    assert rt_tbl.chapters == ["剪辑痛点", "工作台实录", "一键成片"]
    assert rt_tbl.director_plan_summary == planned_tbl.director_plan_summary
    assert len(rt_tbl.rows) == 3
    assert rt_tbl.rows[1].data.get("media_src") == str(shot_png.resolve())
    assert rt_tbl.rows[1].data.get("display_style") == "tilt_3d"
    assert rt_tbl.rows[1].speaker_layout != "split"
    assert rt_tbl.rows[1].director_note != ""

    # REST endpoint smoke check for /api/videolab/planning/to-nle
    monkeypatch.setattr(srv, "VIDEOLAB_ROOT", ws)
    monkeypatch.setattr(srv, "engine", eng)
    client = TestClient(app)
    r_nle = client.post(
        "/api/videolab/planning/to-nle",
        json={"planning_table": planned_tbl.model_dump(), "speaker_src": str(spk_vid)},
    )
    assert r_nle.status_code == 200
    assert r_nle.json()["project"]["project_id"]
    assert r_nle.json()["preflight"]["passed"] is True


def test_v121_audio_mix_bgm_library_typos_and_no_empty_broll(tmp_path: Path, monkeypatch):
    import wave

    import numpy as np

    import videolab.ai_pipeline as aip

    class sf:  # minimal stdlib WAV helper (no soundfile dependency)
        @staticmethod
        def write(path, data, rate):
            pcm = (np.clip(np.asarray(data, dtype="float64"), -1, 1) * 32767).astype("<i2")
            with wave.open(str(path), "wb") as w:
                w.setnchannels(1)
                w.setsampwidth(2)
                w.setframerate(rate)
                w.writeframes(pcm.tobytes())

        @staticmethod
        def read(path):
            tmp = Path(str(path) + ".s16.wav")
            subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(path), "-c:a", "pcm_s16le", str(tmp)], check=True)
            with wave.open(str(tmp), "rb") as w:
                ch = w.getnchannels()
                rate = w.getframerate()
                raw = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").astype("float64") / 32767.0
            tmp.unlink(missing_ok=True)
            return (raw.reshape(-1, ch) if ch > 1 else raw), rate

    import videolab.server as srv
    from videolab.commercial_ops import _CLEANABLE_SUBDIRS, inspect_workspace_storage
    from videolab.director_pro import planning_table_to_storyboard

    ws = tmp_path / "v121_ws"
    ws.mkdir()

    # 1. SFX bank is peak-normalized (crisp, audible), BGM can be fully switched off
    voice = tmp_path / "voice.wav"
    sr = 48000
    t = np.arange(int(sr * 4.0)) / sr
    sf.write(voice, (0.3 * np.sin(2 * np.pi * 220 * t) * (1 + 0.5 * np.sin(2 * np.pi * 3 * t))).astype("float32"), sr)
    bgm = tmp_path / "bgm.wav"
    sf.write(bgm, (0.5 * np.sin(2 * np.pi * 1000 * t)).astype("float32"), sr)

    bank = generate_pro_sfx_bank(tmp_path / "bank")
    for k, path in list(bank.items())[:6]:
        data, _ = sf.read(path)
        assert np.max(np.abs(data)) > 0.5, f"SFX {k} too quiet"

    def _band_energy(wav: Path, lo: float, hi: float) -> float:
        d, r = sf.read(wav)
        if d.ndim > 1:
            d = d.mean(axis=1)
        spec = np.abs(np.fft.rfft(d)) ** 2
        freqs = np.fft.rfftfreq(len(d), 1.0 / r)
        return float(spec[(freqs >= lo) & (freqs < hi)].sum())

    out_off = mix_events_audio(4.0, tmp_path / "mix_off.wav", tmp_path / "w_off", [], voice_path=voice, bgm_path=bgm, bgm_volume=0.0)
    out_on = mix_events_audio(4.0, tmp_path / "mix_on.wav", tmp_path / "w_on", [], voice_path=voice, bgm_path=bgm, bgm_volume=0.2)
    e_off = _band_energy(out_off, 990, 1010)
    e_on = _band_energy(out_on, 990, 1010)
    assert e_on > e_off * 5, "BGM toggle had no effect"
    assert _band_energy(out_off, 200, 240) > e_off * 10, "voice must dominate when BGM is off"

    # 2. Empty broll_stage (no media on disk) downgrades to clean_talk; no boilerplate; no 2-char word split
    tbl = VisualPlanningTable(
        title="v121",
        fps=30,
        width=1080,
        height=1920,
        duration_sec=6.0,
        speaker_src="/tmp/does_not_matter.mp4",
        audio_src="/tmp/voice_does_not_matter.wav",
        rows=[
            PlanningRow(
                row_id=1, start=0.0, end=3.0, trigger_word="时间线", trigger_time=1.0,
                component_type="broll_stage", title="时间线", subtitle="看完这条视频自动剪辑的工作台到底有多强",
                data={"media_src": str(tmp_path / "missing.png")},
            ),
            PlanningRow(
                row_id=2, start=3.0, end=6.0, trigger_word="编排表", trigger_time=4.0,
                component_type="clean_talk", title="编排表", subtitle="一键生成高清编排表",
            ),
        ],
    )
    sb = planning_table_to_storyboard(tbl, workspace_dir=ws)
    assert sb.scenes[0].type != "broll_stage"
    assert sb.audio_src == "/tmp/voice_does_not_matter.wav"
    dumped = json.dumps(sb.model_dump(), ensure_ascii=False)
    for fluff in ("拆解底层逻辑", "可直接复用的高转化实操动作", "效率与结果双闭环"):
        assert fluff not in dumped
    for sub in sb.subtitles:
        assert not sub.zh.endswith("视") and not sub.zh.startswith("频"), sub.zh

    # 2b. Captions compiled from RAW ASR segments are typo-cleaned and never split 或者 / 2-char terms
    seg_sb = planning_table_to_storyboard(
        tbl,
        segments=[{"id": 1, "out_start": 0.0, "out_end": 6.0, "text": "你只要丢一段文稿或者原声口播进去，它先自动切掉废话漆口，在按你吐字的好秒瞬间排好表"}],
        workspace_dir=ws,
    )
    caps = [x.zh for x in seg_sb.subtitles]
    joined_caps = "".join(caps)
    assert "漆口" not in joined_caps and "好秒" not in joined_caps and "毫秒" in joined_caps, caps
    assert not any(c.endswith("或") for c in caps) and not any(c.startswith("者") for c in caps), caps

    # 3. AI 全文导演策划 offline path auto-fixes ASR homophone typos
    monkeypatch.setattr(aip, "call_text_llm_json", lambda *a, **k: (None, {"provider": "none", "used": False}))
    typo_tbl = VisualPlanningTable(
        title="错别字",
        fps=30,
        width=1080,
        height=1920,
        duration_sec=3.0,
        rows=[
            PlanningRow(
                row_id=1, start=0.0, end=3.0, trigger_word="多鬼", trigger_time=1.0,
                component_type="clean_talk", title="多鬼时间线",
                subtitle="去掉废话漆口，好秒级卡点，导入多鬼时间线，导出9比16输品",
            )
        ],
    )
    fixed_tbl, _ = aip.ai_full_director_plan(table=typo_tbl, segments=None, auto_fetch_broll=False, workspace_dir=ws)
    sub = fixed_tbl.rows[0].subtitle
    for bad in ("漆口", "好秒", "多鬼", "输品"):
        assert bad not in sub, sub
    assert "气口" in sub and "毫秒" in sub and "多轨" in sub

    # 4. Persistent BGM library: upload -> list -> delete; never part of cleanable dirs
    monkeypatch.setattr(srv, "VIDEOLAB_ROOT", ws)
    client = TestClient(app)
    r_up = client.post("/api/videolab/bgm/upload", files={"file": ("my_song.wav", bgm.read_bytes(), "audio/wav")})
    assert r_up.status_code == 200
    bgm_id = r_up.json()["id"]
    lst = client.get("/api/videolab/bgm/list").json()["custom_bgm"]
    assert any(b["id"] == bgm_id for b in lst)
    assert "bgm_library" not in _CLEANABLE_SUBDIRS and "user_assets" not in _CLEANABLE_SUBDIRS
    assert inspect_workspace_storage(ws)["breakdown"]["bgm_library"]["files"] == 1
    assert client.delete("/api/videolab/bgm/..%2Fsecret").status_code in (400, 404)
    assert client.delete(f"/api/videolab/bgm/{bgm_id}").status_code == 200
    assert client.get("/api/videolab/bgm/list").json()["custom_bgm"] == []


def test_v122_nle_playback_urls_alpha_safety_and_vision_diagnostics(tmp_path: Path, monkeypatch):
    from PIL import Image

    import videolab.ai_pipeline as aip
    import videolab.server as srv
    from videolab.director_pro import planning_table_to_storyboard
    from videolab.render_bridge import _stage_storyboard_assets
    from videolab.timeline import MultiTrackEngine

    ws = tmp_path / "v122_ws"
    ws.mkdir()

    # Create white-wall opaque MP4 (NOT green-screen) + vocal WAV + BGM WAV
    white_mp4 = tmp_path / "white_wall_speaker.mp4"
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error",
            "-f", "lavfi", "-t", "2.0", "-i", "color=c=0xF5F5F0:s=360x640:r=30",
            "-f", "lavfi", "-t", "2.0", "-i", "sine=frequency=300:sample_rate=48000",
            "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac",
            str(white_mp4),
        ],
        check=True,
    )
    vocal_wav = ws / "ingest" / "vocal.wav"
    vocal_wav.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-t", "2.0", "-i", "sine=frequency=440:sample_rate=48000", str(vocal_wav)],
        check=True,
    )
    bgm_wav = ws / "bgm_library" / "bg.wav"
    bgm_wav.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-t", "2.0", "-i", "sine=frequency=180:sample_rate=48000", str(bgm_wav)],
        check=True,
    )

    # 1. /api/videolab/planning/to-nle returns playable speaker_url, audio_url, bgm_url + Range-capable media stream
    eng = MultiTrackEngine(ws / "projects")
    monkeypatch.setattr(srv, "VIDEOLAB_ROOT", ws)
    monkeypatch.setattr(srv, "engine", eng)
    client = TestClient(app)

    tbl = VisualPlanningTable(
        title="v122_nle_test",
        fps=30,
        width=1080,
        height=1920,
        duration_sec=2.0,
        speaker_src=str(white_mp4),
        audio_src=str(vocal_wav),
        bgm_path=str(bgm_wav),
        speaker_has_alpha=True,  # user erroneously checked alpha without matting!
        rows=[
            PlanningRow(
                row_id=1, start=0.0, end=2.0, trigger_word="字在人后", trigger_time=0.5,
                component_type="behind_head", speaker_layout="fullscreen", speaker_shape="cutout",
                title="字在人后测试", subtitle="测试透明通道安全降级",
            )
        ],
    )
    r_nle = client.post(
        "/api/videolab/planning/to-nle",
        json={"planning_table": tbl.model_dump(), "speaker_src": str(white_mp4), "audio_src": str(vocal_wav), "bgm_path": str(bgm_wav)},
    )
    assert r_nle.status_code == 200, r_nle.text
    body = r_nle.json()
    assert body["speaker_url"].startswith("/api/videolab/media/stream?path=")
    assert body["audio_url"] == "/api/videolab/files/ingest/vocal.wav"
    assert body["bgm_url"] == "/api/videolab/files/bgm_library/bg.wav"
    assert body["speaker_has_alpha"] is False  # verified via ffprobe, not blindly trusted!

    # Media streaming endpoint serves video with HTTP Range support & blocks non-media files
    r_vid = client.get(body["speaker_url"], headers={"Range": "bytes=0-1023"})
    assert r_vid.status_code in (200, 206)
    assert len(r_vid.content) > 0
    r_aud = client.get(body["audio_url"])
    assert r_aud.status_code == 200
    secret_file = tmp_path / "notes.txt"
    secret_file.write_text("secret", encoding="utf-8")
    assert client.get(f"/api/videolab/media/stream?path={secret_file}").status_code == 403

    # 2. _stage_storyboard_assets MUST downgrade opaque white-wall MP4 instead of running green-screen chromakey!
    sb = planning_table_to_storyboard(tbl, speaker_src=str(white_mp4), speaker_has_alpha=True, workspace_dir=ws)
    pub_assets = tmp_path / "pub_assets"
    pub_assets.mkdir()
    staged = _stage_storyboard_assets(sb, pub_assets, "v122", tmp_path / "stage_work")
    assert staged.speaker_has_alpha is False
    assert staged.scenes[0].speaker_shape == "full"

    # 3. analyze_user_media_asset surfaces clear vision_error diagnostic when Vision AI fails
    shot = tmp_path / "screen.png"
    Image.new("RGB", (640, 360), (15, 23, 42)).save(shot)
    monkeypatch.setattr(
        aip,
        "call_vision_llm_json",
        lambda *a, **k: (None, {"provider": "openai_compat", "status": "fallback", "error": "404 model not found: gemini-2.5-flash"}),
    )
    asset = aip.analyze_user_media_asset(shot, workspace_dir=ws)
    assert asset["vision_used"] is False
    assert "gemini-2.5-flash" in asset["vision_error"]


def test_v123_nle_subtitle_edit_track_mute_cancel_kill_and_think_json(tmp_path: Path, monkeypatch):
    import time

    import videolab.ai_pipeline as aip
    import videolab.server as srv
    from videolab.commercial_ops import (
        JobCanceledError,
        get_job,
        is_current_job_canceled,
        register_job_process,
        request_cancel_job,
        run_background_job,
        unregister_job_process,
    )
    from videolab.timeline import MultiTrackEngine, planning_table_to_nle_project, sync_project_to_planning_table

    ws = tmp_path / "v123_ws"
    ws.mkdir()

    # 1. _extract_json strips <think>{...}</think> reasoning blocks before parsing JSON
    parsed = aip._extract_json('<think>先思考 {invalid: true} 方案</think>\n```json\n{"ok": true, "count": 3}\n```')
    assert parsed == {"ok": True, "count": 3}

    # 2. NLE V4 subtitle editing + V3/V2 text edit + track mute + pip_bottom_center round-trip
    eng = MultiTrackEngine(ws / "projects")
    monkeypatch.setattr(srv, "VIDEOLAB_ROOT", ws)
    monkeypatch.setattr(srv, "engine", eng)
    client = TestClient(app)

    tbl = VisualPlanningTable(
        title="v123_nle_edit",
        fps=30,
        width=1080,
        height=1920,
        duration_sec=3.0,
        rows=[
            PlanningRow(
                row_id=1, start=0.0, end=3.0, trigger_word="气口", trigger_time=0.8,
                component_type="typewriter_board", speaker_layout="pip_bottom_center",
                title="原始标题", subtitle="原始错别字漆口字幕",
            )
        ],
    )
    proj = planning_table_to_nle_project(eng, tbl)
    v4_clip = next(t for t in proj.tracks if t.id == "V4").clips[0]
    v2_clip = next(t for t in proj.tracks if t.id == "V2").clips[0]

    r_sub = client.patch(f"/api/videolab/projects/{proj.project_id}/clips/{v4_clip.id}", json={"text": "纠偏后的精准气口字幕"})
    assert r_sub.status_code == 200, r_sub.text
    r_ttl = client.patch(f"/api/videolab/projects/{proj.project_id}/clips/{v2_clip.id}", json={"title": "精修后标题"})
    assert r_ttl.status_code == 200, r_ttl.text
    r_tr = client.patch(f"/api/videolab/projects/{proj.project_id}/tracks/A3", json={"muted": True})
    assert r_tr.status_code == 200 and r_tr.json()["track"]["muted"] is True

    reloaded = eng.load_project(proj.project_id)
    synced = sync_project_to_planning_table(reloaded, existing_table=tbl)
    rt = VisualPlanningTable.model_validate(synced["planning_table"])
    assert rt.rows[0].subtitle == "纠偏后的精准气口字幕"
    assert rt.rows[0].title == "精修后标题"
    assert rt.rows[0].speaker_layout == "pip_bottom_center"

    # 3. Real subprocess termination on job cancellation (no zombie process left behind!)
    child_holder: dict[str, subprocess.Popen] = {}

    def _long_task(on_prog):
        proc = subprocess.Popen(["python3", "-c", "import time; time.sleep(30)"])
        child_holder["proc"] = proc
        register_job_process(proc)
        try:
            while proc.poll() is None:
                if is_current_job_canceled():
                    proc.terminate()
                    raise JobCanceledError("canceled")
                time.sleep(0.05)
        finally:
            unregister_job_process(proc)
        return {"done": True}

    job = run_background_job("remotion_render", _long_task, target_id="cancel_test", workspace_dir=ws)
    for _ in range(40):
        if "proc" in child_holder:
            break
        time.sleep(0.05)
    assert "proc" in child_holder
    request_cancel_job(job["job_id"], workspace_dir=ws)
    for _ in range(40):
        st = get_job(job["job_id"], workspace_dir=ws)
        if st and st["status"] == "canceled":
            break
        time.sleep(0.05)
    st = get_job(job["job_id"], workspace_dir=ws)
    assert st and st["status"] == "canceled"
    assert child_holder["proc"].poll() is not None  # subprocess truly terminated!


def test_v124_stale_words_dropped_on_edited_subtitle_and_model_list_check(tmp_path: Path):
    from videolab.director_pro import planning_table_to_storyboard

    # When Whisper `words` still contain raw typos ("写脚板") while row.subtitle was corrected ("写脚本"),
    # storyboard MUST drop stale `words` so Remotion BilingualSubtitle never reverts the corrected caption!
    tbl = VisualPlanningTable(
        title="v124_words_guard",
        fps=30,
        width=1080,
        height=1920,
        duration_sec=3.0,
        rows=[
            PlanningRow(
                row_id=1, start=0.0, end=3.0, trigger_word="脚本", trigger_time=0.8,
                component_type="clean_talk", title="写脚本", subtitle="从写脚本到自动分镜",
                data={
                    "words": [
                        {"word": "从", "start": 0.1, "end": 0.3},
                        {"word": "写", "start": 0.3, "end": 0.5},
                        {"word": "脚", "start": 0.5, "end": 0.7},
                        {"word": "板", "start": 0.7, "end": 0.9},
                        {"word": "到自动分镜", "start": 0.9, "end": 2.4},
                    ]
                },
            )
        ],
    )
    sb = planning_table_to_storyboard(tbl, workspace_dir=tmp_path)
    assert sb.subtitles and sb.subtitles[0].zh == "从写脚本到自动分镜"
    assert sb.subtitles[0].words == [], f"Stale raw Whisper words must be dropped when zh was edited: {sb.subtitles[0].words}"


def test_v130_full_audit_hardening_and_orientation_toggle(tmp_path: Path, monkeypatch):
    import videolab.ai_pipeline as aip
    import videolab.server as srv
    from videolab.director_pro import planning_table_to_storyboard
    from videolab.settings import get_masked_settings, save_settings
    from videolab.timeline import MultiTrackEngine, _fmt_ass_time, planning_table_to_nle_project

    ws = tmp_path / "v130_ws"
    ws.mkdir()
    (ws / "videolab_settings.json").write_text('{"openai_api_key":"sk-secret"}', encoding="utf-8")
    (ws / "videolab_ops.db").write_bytes(b"sqlite-dummy")

    eng = MultiTrackEngine(ws / "projects")
    monkeypatch.setattr(srv, "VIDEOLAB_ROOT", ws)
    monkeypatch.setattr(srv, "engine", eng)
    client = TestClient(app)

    # 1. Security: block sensitive workspace files, reject bg_color_hex injection, enforce localhost CORS
    assert client.get("/api/videolab/files/videolab_settings.json").status_code == 403
    assert client.get("/api/videolab/files/videolab_ops.db").status_code == 403
    bad_matte = client.post(
        "/api/videolab/matting/portrait",
        json={"video_path": str(ws / "nonexistent.mp4"), "bg_color_hex": "00FF00,scale=1:1"},
    )
    assert bad_matte.status_code in (400, 422)

    cors_evil = client.options(
        "/api/videolab/health",
        headers={"Origin": "https://evil.example.com", "Access-Control-Request-Method": "GET"},
    )
    assert cors_evil.headers.get("access-control-allow-origin") != "https://evil.example.com"
    cors_local = client.options(
        "/api/videolab/health",
        headers={"Origin": "http://127.0.0.1:17861", "Access-Control-Request-Method": "GET"},
    )
    assert cors_local.headers.get("access-control-allow-origin") == "http://127.0.0.1:17861"

    # 2. Settings clear_fields actually clears stored API key
    save_settings({"openai_api_key": "sk-test-v130-secret"}, workspace_dir=ws)
    assert get_masked_settings(ws)["openai_configured"] is True
    save_settings({"clear_fields": ["openai_api_key"]}, workspace_dir=ws)
    assert get_masked_settings(ws)["openai_configured"] is False

    # 3. NLE Monitor 16:9 <-> 9:16 orientation toggle, locked track guard, and trim_in_sec persistence
    tbl = VisualPlanningTable(
        title="v130_toggle",
        fps=30,
        width=1080,
        height=1920,
        duration_sec=4.0,
        speaker_has_alpha=False,
        rows=[
            PlanningRow(
                row_id=1, start=0.0, end=2.0, trigger_word="核心", trigger_time=0.5,
                component_type="behind_head", speaker_layout="fullscreen", speaker_shape="cutout",
                title="核心重点", subtitle="这是一句比较长的中文测试字幕，最后两个字完成。",
            ),
            PlanningRow(
                row_id=2, start=2.0, end=4.0, trigger_word="效率", trigger_time=2.5,
                component_type="vs_split", speaker_layout="pip_bottom_left", speaker_shape="cutout",
                title="效率对比", subtitle="第二句口播字幕",
            ),
        ],
    )
    proj = planning_table_to_nle_project(eng, tbl)
    r_land = client.patch(f"/api/videolab/projects/{proj.project_id}", json={"width": 1920, "height": 1080})
    assert r_land.status_code == 200, r_land.text
    assert r_land.json()["project"]["width"] == 1920 and r_land.json()["project"]["height"] == 1080
    r_port = client.patch(f"/api/videolab/projects/{proj.project_id}", json={"width": 1080, "height": 1920})
    assert r_port.status_code == 200
    assert r_port.json()["project"]["width"] == 1080 and r_port.json()["project"]["height"] == 1920

    # trim_in_sec persists via PATCH clip
    v2_clip = next(t for t in proj.tracks if t.id == "V2").clips[0]
    r_trim = client.patch(
        f"/api/videolab/projects/{proj.project_id}/clips/{v2_clip.id}",
        json={"start_sec": 0.4, "duration_sec": 1.6, "trim_in_sec": 0.4},
    )
    assert r_trim.status_code == 200, r_trim.text
    reloaded_v2 = next(t for t in eng.load_project(proj.project_id).tracks if t.id == "V2").clips[0]
    assert abs(reloaded_v2.trim_in_sec - 0.4) < 1e-3

    # Locked track rejects mutations
    assert client.patch(f"/api/videolab/projects/{proj.project_id}/tracks/V2", json={"locked": True}).status_code == 200
    assert client.delete(f"/api/videolab/projects/{proj.project_id}/clips/{v2_clip.id}").status_code == 400

    # 4. ASS timestamp carry-over (never :60.00)
    assert _fmt_ass_time(59.999) == "0:01:00.00"

    # 5. Director caption chunking preserves trailing short fragment + non-alpha cutout downgrade
    sb = planning_table_to_storyboard(tbl, workspace_dir=ws)
    all_zh = "".join(s.zh for s in sb.subtitles)
    assert "完成" in all_zh, f"Trailing short fragment was dropped: {[s.zh for s in sb.subtitles]}"
    assert sb.scenes[0].speaker_shape != "cutout"
    assert sb.scenes[1].speaker_shape != "cutout"

    # 6. AI Pipeline strict real-number detection & SFX whitelist sanitization
    assert not aip._HAS_REAL_NUMBER_RE.search("我们用 GPT-4o 输出 1080p 视频")
    assert aip._HAS_REAL_NUMBER_RE.search("剪辑效率提升 300%，节省 10 倍时间")
    assert aip._sanitize_sfx("hallucinated_laser_boom") == "none"
    assert aip._sanitize_sfx("whoosh") == "whoosh"


def test_v131_fal_auth_check_and_pixabay_stock_broll_promotion(tmp_path: Path, monkeypatch):
    import httpx
    import videolab.ai_pipeline as aip
    import videolab.assets_lib as alib
    from videolab.settings import save_settings, test_settings_connections

    ws = tmp_path / "v131_ws"
    ws.mkdir()
    save_settings(
        {
            "fal_api_key": "fal-live-valid-key",
            "pixabay_api_key": "pb-live-valid-key",
            "enable_ai_director_broll": False,  # Test deterministic path + Pixabay stock B-roll promotion
        },
        workspace_dir=ws,
    )

    seen_requests: list[tuple[str, str, dict]] = []

    class _MockResp:
        def __init__(self, status_code: int, payload: dict):
            self.status_code = status_code
            self._payload = payload

        def json(self):
            return self._payload

    def _mock_post(url: str, *args, **kwargs):
        seen_requests.append(("POST", url, kwargs.get("params") or {}))
        if "storage/auth/token" in url:
            auth = (kwargs.get("headers") or {}).get("Authorization", "")
            if "fal-live-valid-key" in auth:
                return _MockResp(200, {"token": "tok_123", "base_url": "https://v3b.fal.media"})
            return _MockResp(401, {"detail": "unauthorized"})
        raise AssertionError(f"Unexpected POST URL: {url}")

    def _mock_get(url: str, *args, **kwargs):
        params = kwargs.get("params") or {}
        seen_requests.append(("GET", url, params))
        if "pixabay.com/api/videos" in url:
            # Real Pixabay API rejects per_page < 3 with HTTP 400!
            if int(params.get("per_page", 0)) < 3:
                return _MockResp(400, {"error": "per_page out of valid range"})
            q = str(params.get("q", ""))
            # Simulate narrow 3+ word query returning 0 hits so query broadening fallback is exercised!
            if len(q.split()) >= 3:
                return _MockResp(200, {"hits": []})
            return _MockResp(
                200,
                {
                    "hits": [
                        {
                            "id": 101,
                            "tags": "coding, laptop",
                            "duration": 6,
                            "videos": {
                                "medium": {"url": ""},  # empty URL must be skipped!
                                "small": {"url": "https://cdn.pixabay.com/video/clip_101.mp4"},
                            },
                        },
                        {
                            "id": 102,
                            "tags": "office, desk",
                            "duration": 8,
                            "videos": {
                                "medium": {"url": "https://cdn.pixabay.com/video/clip_102.mp4"},
                            },
                        },
                        {
                            "id": 103,
                            "tags": "studio, screen",
                            "duration": 7,
                            "videos": {
                                "medium": {"url": "https://cdn.pixabay.com/video/clip_103.mp4"},
                            },
                        },
                    ]
                },
            )
        return _MockResp(404, {})

    sample_stock_mp4 = ws / "sample_stock.mp4"
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error",
            "-f", "lavfi", "-i", "testsrc2=s=320x180:d=1",
            "-c:v", "libx264", "-preset", "ultrafast",
            str(sample_stock_mp4),
        ],
        check=True,
    )
    valid_mp4_bytes = sample_stock_mp4.read_bytes()

    class _MockStream:
        def __init__(self, url: str):
            self.url = url

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def raise_for_status(self):
            return None

        def iter_bytes(self):
            yield valid_mp4_bytes

    monkeypatch.setattr(httpx, "post", _mock_post)
    monkeypatch.setattr(httpx, "get", _mock_get)
    monkeypatch.setattr(httpx, "stream", lambda method, url, **kw: _MockStream(url))

    # 1. fal.ai connectivity check hits /storage/auth/token (NOT /tokens/current) and passes for valid key, fails for invalid key
    res_ok = test_settings_connections(ws)
    assert res_ok["fal_bria"]["ok"] is True
    assert res_ok["fal_avatar"]["ok"] is True
    assert all("/tokens/current" not in u for _, u, _ in seen_requests)

    res_bad = test_settings_connections(ws, overrides={"fal_api_key": "fal-invalid-key"})
    assert res_bad["fal_bria"]["ok"] is False
    assert res_bad["fal_avatar"]["ok"] is False

    # 2. search_broll_hub with count=2 MUST clamp per_page>=3, broaden narrow queries, and skip empty video URLs
    hits = alib.search_broll_hub("super rare narrow query", count=2, pixabay_key="pb-live-valid-key")
    pb_hits = [h for h in hits if h["source"] == "pixabay"]
    assert len(pb_hits) >= 1 and pb_hits[0]["download_url"].startswith("https://cdn.pixabay.com/")

    # 3. ai_full_director_plan(auto_fetch_broll=True) with NO user assets promotes >=2 middle cutaways to unique Pixabay clips
    tbl = VisualPlanningTable(
        title="v131_stock_broll",
        fps=30,
        width=1080,
        height=1920,
        duration_sec=18.0,
        rows=[
            PlanningRow(row_id=1, start=0.0, end=3.0, trigger_word="钩子", trigger_time=0.5, component_type="clean_talk", title="开场痛点钩子", subtitle="传统剪辑太慢了"),
            PlanningRow(row_id=2, start=3.0, end=6.0, trigger_word="呼吸", trigger_time=3.5, component_type="clean_talk", title="第二镜口播", subtitle="今天给你看新方法"),
            PlanningRow(row_id=3, start=6.0, end=9.0, trigger_word="代码", trigger_time=6.5, component_type="typewriter_board", title="自动剪辑工作台", subtitle="电脑自动切镜头配空镜"),
            PlanningRow(row_id=4, start=9.0, end=12.0, trigger_word="办公", trigger_time=9.5, component_type="spotlight_focus", title="团队协同效率", subtitle="办公室剪辑师直接下班"),
            PlanningRow(row_id=5, start=12.0, end=15.0, trigger_word="画面", trigger_time=12.5, component_type="torn_paper_gallery", title="高清实拍画面", subtitle="匹配全球高清实拍素材"),
            PlanningRow(row_id=6, start=15.0, end=18.0, trigger_word="关注", trigger_time=15.5, component_type="outro_cta", title="点赞关注", subtitle="点赞收藏下期见"),
        ],
    )
    out_tbl, trace = aip.ai_full_director_plan(table=tbl, auto_fetch_broll=True, workspace_dir=ws)
    assert trace["broll_downloaded_rows"] >= 2
    assert "pixabay" in trace.get("broll_sources", [])
    broll_rows = [r for r in out_tbl.rows if r.component_type == "broll_stage" and r.data.get("media_src")]
    assert len(broll_rows) >= 2
    # Must deduplicate clips across rows & never overwrite hook (row 0) or outro (last row)
    media_paths = [r.data["media_src"] for r in broll_rows]
    assert len(set(media_paths)) == len(media_paths)
    assert out_tbl.rows[0].component_type == "behind_head"
    assert out_tbl.rows[-1].component_type == "outro_cta"


def test_v140_ai_brain_manifest_segment_alpha_ai_cover_and_nle_sync(tmp_path: Path, monkeypatch):
    """v1.4.0 comprehensive regression:
    1. Live Studio Manifest reports 16 components, 64 stickers, BGM library, and cloud keys.
    2. Step 3a draft_director_rules generates content-aware editable rules; Step 3b respects LLM choices
       (`respect_llm_choices=True`) and passes direct `scene_data` losslessly without hardcoded overrides.
    3. Short 2s single-segment matte on a 12s raw speaker is auto-rescued into `alpha_segments` / `speaker_override_src`
       in BOTH `planning_table_to_storyboard` AND `planning_table_to_nle_project` (zero black screen!).
    4. `_ensure_studio_tsconfig` creates missing `tsconfig.json` cleanly for packaged Windows Remotion runs.
    5. `generate_viral_cover_png` invokes fal.ai Flux when configured and falls back cleanly to full-bleed editorial.
    6. `MultiTrackEngine.update_clip` keeps V1<->A1 in sync, guards negative trim_in_sec, and prevents same-track overlap.
    """
    import io
    import subprocess
    import httpx
    from PIL import Image
    from videolab import ai_pipeline as aip
    from videolab.director_pro import generate_viral_cover_png, planning_table_to_storyboard
    from videolab.render_bridge import _ensure_studio_tsconfig
    from videolab.schema import PlanningRow, VisualPlanningTable
    from videolab.settings import save_settings
    from videolab.timeline import MultiTrackEngine, planning_table_to_nle_project

    ws = tmp_path / "v140_ws"
    ws.mkdir()
    save_settings({"fal_api_key": "fal-test-v140", "enable_ai_director_broll": True}, workspace_dir=ws)

    # 1. Studio Manifest
    manifest = aip.build_studio_manifest(workspace_dir=ws)
    assert len(manifest["components"]) == 16
    assert manifest["stickers"]["total"] >= 24
    assert manifest["cloud_capabilities"]["has_fal_key"] is True

    # 2. Step 3a draft_director_rules + Step 3b respect_llm_choices + direct scene_data
    segs = [
        {"id": 1, "start": 0.0, "end": 4.0, "text": "传统手剪太慢了，今天看AI工作台。"},
        {"id": 2, "start": 4.0, "end": 8.0, "text": "第一步导入素材，第二步AI制定规则，第三步一键出片。"},
        {"id": 3, "start": 8.0, "end": 12.0, "text": "点赞收藏，下期继续分享。"},
    ]
    monkeypatch.setattr(aip, "call_text_llm_json", lambda stage, prompt, cfg=None: (None, {"provider": "rules_fallback"}))
    rules, r_trace = aip.draft_director_rules(segments=segs, workspace_dir=ws)
    assert rules["content_genre"]
    assert "chart_reveal" in rules["avoid_components"]  # no digits in transcript!

    # Now mock LLM returning an intentional clean_talk opener + custom diagram_flow scene_data -> MUST NOT be overridden!
    mock_llm_plan = {
        "title": "AI工作台实战演示",
        "director_plan_summary": "由AI自主决定开场用纯净口播建立信任，中段用三步流程图展示。",
        "chapters": ["开场共鸣", "三步闭环", "关注收尾"],
        "scenes": [
            {
                "seg_ids": [1],
                "narrative_role": "真诚开场",
                "title": "传统手剪真的太慢了",
                "trigger_word": "太慢了",
                "component_type": "clean_talk",
                "speaker_preset": "closeup_punch",
                "sfx": "none",
                "transition_in": "cut",
            },
            {
                "seg_ids": [2],
                "narrative_role": "三步流程",
                "title": "三步全自动剪辑闭环",
                "trigger_word": "三步",
                "component_type": "diagram_flow",
                "speaker_preset": "circle_br",
                "sfx": "tick",
                "transition_in": "crossfade",
                "scene_data": {"steps": ["导入原片", "AI定规则", "一键终渲"]},
            },
            {
                "seg_ids": [3],
                "narrative_role": "总结关注",
                "title": "点赞收藏不迷路",
                "trigger_word": "点赞收藏",
                "component_type": "outro_cta",
                "speaker_preset": "circle_center",
                "sfx": "chime",
                "transition_in": "cut",
            },
        ],
    }
    monkeypatch.setattr(aip, "call_text_llm_json", lambda stage, prompt, cfg=None: (mock_llm_plan, {"provider": "mock_llm", "status": "ok"}))
    base_tbl = VisualPlanningTable(title="demo", fps=30, width=1080, height=1920, duration_sec=12.0, rows=[])
    planned_tbl, p_trace = aip.ai_full_director_plan(
        table=base_tbl,
        segments=segs,
        director_rules=rules,
        auto_fetch_broll=False,
        workspace_dir=ws,
    )
    assert p_trace["llm_used"] is True
    # AI intentionally chose clean_talk on scene 0 — Python MUST respect it instead of forcing behind_head!
    assert planned_tbl.rows[0].component_type == "clean_talk"
    assert planned_tbl.rows[1].component_type == "diagram_flow"
    assert planned_tbl.rows[1].data.get("steps") == ["导入原片", "AI定规则", "一键终渲"]

    # 3. Short 2s matte on 12s raw video -> auto-rescued in BOTH storyboard & NLE V1!
    raw_12s = ws / "raw_12s.mp4"
    short_2s = ws / "matte_2s.webm"
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "color=c=0x1e293b:s=360x640:d=10",
         "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono", "-t", "10", "-c:v", "libx264", "-c:a", "aac", str(raw_12s)],
        check=True,
    )
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "color=c=0x00ff00:s=360x640:d=2",
         "-t", "2", "-c:v", "libvpx-vp9", "-pix_fmt", "yuva420p", str(short_2s)],
        check=True,
    )
    planned_tbl.duration_sec = 10.0
    planned_tbl.speaker_src = str(short_2s)  # Simulate bad legacy state where short matte overwrote speaker_src
    planned_tbl.raw_speaker_src = str(raw_12s)
    planned_tbl.rows[0].start, planned_tbl.rows[0].end = 0.0, 2.0
    planned_tbl.rows[1].start, planned_tbl.rows[1].end = 2.0, 6.0
    planned_tbl.rows[2].start, planned_tbl.rows[2].end = 6.0, 10.0

    sb = planning_table_to_storyboard(planned_tbl, workspace_dir=ws)
    assert sb.speaker_src == str(raw_12s)
    assert sb.scenes[0].speaker_override_src == str(short_2s)
    assert sb.scenes[1].speaker_override_src == ""

    eng = MultiTrackEngine(ws / "nle")
    nle_proj = planning_table_to_nle_project(eng, planned_tbl)
    v1_tr = next(t for t in nle_proj.tracks if t.id == "V1")
    assert len(v1_tr.clips) == 1
    assert Path(v1_tr.clips[0].source_path).resolve() == raw_12s.resolve()
    assert v1_tr.clips[0].end_sec >= 9.5

    # 4. _ensure_studio_tsconfig creates missing tsconfig.json cleanly
    fake_studio = tmp_path / "packaged_studio"
    fake_studio.mkdir()
    ensured = _ensure_studio_tsconfig(fake_studio)
    assert ensured.exists() and "jsx" in ensured.read_text(encoding="utf-8")

    # 5. fal.ai Flux AI cover generation (mocked via httpx) + redesigned local full-bleed fallback
    img_buf = io.BytesIO()
    Image.new("RGB", (512, 768), (20, 40, 80)).save(img_buf, format="PNG")
    fake_png_bytes = img_buf.getvalue()

    class _MockHttpxResp:
        def __init__(self, status_code: int, json_data=None, content: bytes = b""):
            self.status_code = status_code
            self._json = json_data or {}
            self.content = content or b"{}"
            self.text = ""

        def json(self):
            return self._json

    monkeypatch.setattr(
        httpx,
        "post",
        lambda url, **kw: _MockHttpxResp(200, {"images": [{"url": "https://v3b.fal.media/fake_cover.png"}]}),
    )
    monkeypatch.setattr(
        httpx,
        "get",
        lambda url, **kw: _MockHttpxResp(200, content=fake_png_bytes),
    )
    cov_ai = generate_viral_cover_png(
        "AI全自动工作台",
        "3分钟剪出商业级爆款",
        ws / "cover_ai.png",
        aspect="9:16",
        mode="ai_bg_composite",
        workspace_dir=ws,
    )
    assert cov_ai["engine"] == "fal_ai_bg_composite"
    assert Path(cov_ai["cover_png"]).exists()

    cov_loc = generate_viral_cover_png(
        "AI全自动工作台",
        "本地全幅电影级排版",
        ws / "cover_local.png",
        aspect="9:16",
        mode="local_editorial",
        workspace_dir=ws,
    )
    assert cov_loc["engine"] == "local_editorial"
    assert Path(cov_loc["cover_png"]).exists()

    # 6. MultiTrackEngine.update_clip V1<->A1 linked sync + negative trim_in guard + same-track collision guard
    v1_clip = v1_tr.clips[0]
    a1_tr = next(t for t in nle_proj.tracks if t.id == "A1")
    assert len(a1_tr.clips) == 1
    # Move V1 clip right by 1.0s -> A1 MUST follow automatically!
    eng.update_clip(nle_proj, v1_clip.id, {"start_sec": 1.0, "duration_sec": 5.0})
    nle_reloaded = eng.load_project(nle_proj.project_id)
    v1_after = next(t for t in nle_reloaded.tracks if t.id == "V1").clips[0]
    a1_after = next(t for t in nle_reloaded.tracks if t.id == "A1").clips[0]
    assert abs(v1_after.start_sec - 1.0) < 0.05
    assert abs(a1_after.start_sec - 1.0) < 0.05
    assert abs(a1_after.end_sec - v1_after.end_sec) < 0.05
    # Negative trim_in_sec left-trim guard: start_sec must NOT drift earlier than allowed by trim_in=0
    eng.update_clip(nle_reloaded, v1_after.id, {"start_sec": 0.5, "duration_sec": 5.5, "trim_in_sec": -0.5})
    v1_guarded = next(t for t in eng.load_project(nle_proj.project_id).tracks if t.id == "V1").clips[0]
    assert v1_guarded.trim_in_sec == 0.0
    assert abs(v1_guarded.start_sec - 1.0) < 0.05


def test_v141_director_rules_codex_alpha_portrait_and_broll_guard(tmp_path: Path, monkeypatch):
    """v1.4.1 regressions:
    1. POST /api/videolab/ai/director-rules returns HTTP 200 (StyleRulePack imported at module level).
    2. call_text_llm_json routes antigravity_cli & chatgpt_oauth (Codex) via director.provider + preserves error trace.
    3. analyze_user_media_asset never marks vision_used=True on empty/placeholder responses.
    4. ALPHA_GUARD preserves real VP9-alpha cutouts even when table.speaker_has_alpha was omitted.
    5. download_broll_candidate rejects solid-black videos and accepts valid colorful clips.
    6. planning_table_to_storyboard probes speaker_width/speaker_height, cleans typos (输品->竖屏),
       emits clean outro_cta button (never raw misheard ASR), offsets 16:9 outro speaker left, and avoids bare-digit/broken highlights.
    """
    from PIL import Image
    import autocut.llm_brain as lb
    import videolab.ai_pipeline as aip
    import videolab.server as srv
    from videolab.director_pro import (
        _extract_salient_keywords,
        generate_planning_table,
        planning_table_to_storyboard,
    )
    from videolab.preflight import preflight_planning_table
    from videolab.settings import VideoLabSettings, save_settings, get_masked_settings

    ws = tmp_path / "v141_ws"
    ws.mkdir()
    monkeypatch.setattr(srv, "VIDEOLAB_ROOT", ws)
    save_settings({"llm_provider": "rules_only", "codex_model": "gpt-5.3-codex"}, workspace_dir=ws)
    pub = get_masked_settings(ws)
    assert pub["codex_model"] == "gpt-5.3-codex"

    # 1. POST /api/videolab/ai/director-rules -> HTTP 200 (was 500 PydanticUserError in v1.4.0)
    client = TestClient(app)
    r_rules = client.post(
        "/api/videolab/ai/director-rules",
        json={
            "segments": [{"id": 1, "out_start": 0.0, "out_end": 4.0, "text": "横屏还是输品，AI工作台一键全自动出片"}],
            "user_assets": [],
            "director_instruction": "科技感强一点",
        },
    )
    assert r_rules.status_code == 200, r_rules.text
    assert "director_rules" in r_rules.json()

    # 2. call_text_llm_json passes director.provider='antigravity' / 'chatgpt_oauth' and surfaces errors cleanly
    seen_cfgs: list[dict] = []

    def _fake_brain(*, stage, prompt, cfg):
        seen_cfgs.append(cfg)
        prov = (cfg.get("director") or {}).get("provider")
        if prov == "chatgpt_oauth":
            return {"ok": True, "via": "codex"}, lb.ModelCallTrace(
                stage=stage, provider="chatgpt_oauth", model=(cfg.get("director") or {}).get("codex_model", ""), status="success"
            )
        return None, lb.ModelCallTrace(
            stage=stage, provider="antigravity_cli", model="agy", status="fallback", error="agy CLI timed out"
        )

    monkeypatch.setattr(lb, "call_json_brain", _fake_brain)
    parsed_cx, tr_cx = aip.call_text_llm_json(
        "test_codex",
        "return json",
        settings=VideoLabSettings(llm_provider="chatgpt_oauth", codex_model="gpt-5.3-codex"),
    )
    assert parsed_cx == {"ok": True, "via": "codex"}
    assert seen_cfgs[-1]["director"]["provider"] == "chatgpt_oauth"
    assert seen_cfgs[-1]["director"]["codex_model"] == "gpt-5.3-codex"

    parsed_agy, tr_agy = aip.call_text_llm_json(
        "test_agy",
        "return json",
        settings=VideoLabSettings(llm_provider="antigravity_cli", agy_model="gemini-4-neon-high"),
    )
    assert parsed_agy is None
    assert seen_cfgs[-1]["director"]["provider"] == "antigravity"
    assert "agy CLI timed out" in (tr_agy.get("error") or "")

    # 3. analyze_user_media_asset refuses fake green Vision badge when summary is empty/placeholder
    img_p = tmp_path / "image.png"
    Image.new("RGB", (640, 360), (40, 60, 120)).save(img_p)
    monkeypatch.setattr(aip, "call_vision_llm_json", lambda stage, prompt, imgs, cfg=None: ({"summary": "", "label": ""}, {"provider": "openai_compat"}))
    ua_info = aip.analyze_user_media_asset(img_p, workspace_dir=ws, settings=VideoLabSettings(llm_provider="openai_api", openai_api_key="sk-test"))
    assert ua_info["vision_used"] is False
    assert ua_info["vision_error"]

    # 4. ALPHA_GUARD preserves real VP9-alpha cutout even if table.speaker_has_alpha=False
    alpha_webm = tmp_path / "speaker_alpha.webm"
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error",
            "-f", "lavfi", "-i", "color=c=0x2266aa:s=360x640:d=2",
            "-vf", "format=yuva420p",
            "-t", "2", "-c:v", "libvpx-vp9", "-pix_fmt", "yuva420p",
            str(alpha_webm),
        ],
        check=True,
    )
    tbl = generate_planning_table(
        [
            {"out_start": 0.0, "out_end": 2.0, "text": "无论横屏还是输品，甚至能自动9分钟剪完"},
            {"out_start": 2.0, "out_end": 4.0, "text": "第二段展示多轨时间轴工作流"},
            {"out_start": 4.0, "out_end": 6.0, "text": "第三段自动配音和动效节奏"},
            {"out_start": 6.0, "out_end": 8.0, "text": "想上手体验这套工具的评论区客客工作台"},
        ],
        duration_sec=8.0,
        aspect="16:9",
    )
    tbl.speaker_src = str(alpha_webm)
    tbl.speaker_has_alpha = False  # Simulate stale frontend flag
    tbl.rows[0].component_type = "behind_head"
    tbl.rows[0].speaker_shape = "cutout"
    tbl.rows[-1].component_type = "outro_cta"
    tbl.rows[-1].speaker_layout = "fullscreen"
    tbl.rows[-1].speaker_x = 50.0

    pf_rep = preflight_planning_table(tbl, auto_fix=True)
    assert tbl.speaker_has_alpha is True
    assert tbl.rows[0].speaker_shape == "cutout"
    assert not any(iss.rule_id == "ALPHA_GUARD" for iss in pf_rep.issues)

    # 5. download_broll_candidate rejects solid-black video clips and accepts colorful clips
    black_mp4 = tmp_path / "black_broll.mp4"
    color_mp4 = tmp_path / "color_broll.mp4"
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "color=c=black:s=320x180:d=2", "-c:v", "libx264", "-preset", "ultrafast", str(black_mp4)],
        check=True,
    )
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=320x180:d=2", "-c:v", "libx264", "-preset", "ultrafast", str(color_mp4)],
        check=True,
    )
    assert aip.download_broll_candidate({"local_path": str(black_mp4)}, ws / "broll_cache") is None
    assert aip.download_broll_candidate({"local_path": str(color_mp4)}, ws / "broll_cache") == color_mp4.resolve()

    # 6. Storyboard probes portrait speaker_width/height, cleans typos, clean outro CTA & side-by-side layout, clean keywords
    sb = planning_table_to_storyboard(tbl, workspace_dir=ws)
    assert sb.speaker_width == 360 and sb.speaker_height == 640
    assert sb.speaker_has_alpha is True
    assert "输品" not in sb.scenes[0].subtitle and "竖屏" in sb.scenes[0].subtitle
    outro_sc = sb.scenes[-1]
    assert outro_sc.type == "outro_cta"
    assert "客客" not in str(outro_sc.data.get("cta_main", ""))
    assert outro_sc.speaker_x < 40.0  # Side-by-side left placement on 16:9 so CTA card never covers face
    kws = _extract_salient_keywords("甚至能自动把9秒口播剪成爆款")
    assert "9" not in kws
    assert all(not kw.endswith("自") for kw in kws)


def test_v142_agy_timeout_probe_codex_auto_import_and_cleanup(tmp_path: Path, monkeypatch):
    """v1.4.2 regressions:
    1. _call_antigravity_cli catches TimeoutExpired cleanly (never leaks 5000-char prompt) and retries default model.
    2. probe_antigravity_cli performs real JSON round-trip probe and reports concise ok/error.
    3. codex_oauth._load_tokens automatically reuses ~/.codex/auth.json; /api/videolab/codex/* endpoints work.
    4. draft_director_rules uses compact manifest (omits 64 sticker IDs -> short fast prompt).
    5. cleanup_workspace_storage(max_age_hours=0) cleans current-session render cache while preserving bgm_library/projects.
    """
    import base64
    import json
    from types import SimpleNamespace
    import autocut.codex_oauth as cx
    import autocut.llm_brain as lb
    import videolab.ai_pipeline as aip
    import videolab.server as srv
    from videolab.commercial_ops import cleanup_workspace_storage
    from videolab.settings import VideoLabSettings

    # 1. agy timeout fallback from custom model to native default model + clean error without raw prompt dump
    monkeypatch.setattr(lb, "find_antigravity_cli", lambda: "agy.exe")
    seen_cmds: list[list[str]] = []

    def _timeout_then_ok(cmd, **kwargs):
        seen_cmds.append(list(cmd))
        if "--model" in cmd:
            raise subprocess.TimeoutExpired(cmd=cmd, timeout=kwargs.get("timeout", 60))
        return SimpleNamespace(returncode=0, stdout='{"ok": true}', stderr="")

    monkeypatch.setattr(lb.subprocess, "run", _timeout_then_ok)
    parsed, _ = lb._call_antigravity_cli("SUPER_SECRET_LONG_PROMPT_MARKER", model="slow-model", timeout=40)
    assert parsed == {"ok": True}
    assert any("--model" in c for c in seen_cmds) and any("--model" not in c for c in seen_cmds)

    # All variants time out -> concise error message WITHOUT raw prompt dump!
    monkeypatch.setattr(
        lb.subprocess,
        "run",
        lambda cmd, **kw: (_ for _ in ()).throw(subprocess.TimeoutExpired(cmd=cmd, timeout=kw.get("timeout", 40))),
    )
    try:
        lb._call_antigravity_cli("SUPER_SECRET_LONG_PROMPT_MARKER_NEVER_LEAK", model="slow-model", timeout=40)
        raise AssertionError("Expected RuntimeError on timeout")
    except RuntimeError as exc:
        msg = str(exc)
        assert "超时" in msg
        assert "SUPER_SECRET_LONG_PROMPT_MARKER_NEVER_LEAK" not in msg

    # 2. probe_antigravity_cli live check
    monkeypatch.setattr(lb.subprocess, "run", lambda cmd, **kw: SimpleNamespace(returncode=0, stdout='{"ok": true}', stderr=""))
    probe_ok = lb.probe_antigravity_cli()
    assert probe_ok["ok"] is True and "实测连通成功" in probe_ok["message"]

    # 3. codex_oauth auto-imports ~/.codex/auth.json & REST endpoints respond cleanly
    fake_store = tmp_path / "app_store" / "codex_auth.json"
    fake_cli = tmp_path / "home_codex" / "auth.json"
    fake_cli.parent.mkdir(parents=True, exist_ok=True)
    payload_b64 = base64.urlsafe_b64encode(json.dumps({"email": "creator@example.com", "exp": 9999999999}).encode()).decode().rstrip("=")
    fake_jwt = f"eyJhbGciOiJub25lIn0.{payload_b64}.sig"
    fake_cli.write_text(json.dumps({"tokens": {"access_token": fake_jwt, "id_token": fake_jwt}}), encoding="utf-8")
    monkeypatch.setattr(cx, "_auth_store_path", lambda: fake_store)
    monkeypatch.setattr(cx, "_local_codex_cli_path", lambda: fake_cli)

    st = cx.get_codex_status()
    assert st["logged_in"] is True and st["email"] == "creator@example.com"

    ws = tmp_path / "v142_ws"
    ws.mkdir()
    monkeypatch.setattr(srv, "VIDEOLAB_ROOT", ws)
    client = TestClient(app)
    r_st = client.get("/api/videolab/codex/status")
    assert r_st.status_code == 200 and r_st.json()["logged_in"] is True
    r_imp = client.post("/api/videolab/codex/import-cli")
    assert r_imp.status_code == 200 and r_imp.json()["email"] == "creator@example.com"

    # 4. Step 3a draft_director_rules uses compact manifest (omits 64 sticker IDs)
    captured_prompt: dict[str, str] = {}

    def _cap_llm(stage, prompt, settings=None):
        captured_prompt["p"] = prompt
        return {"content_genre": "工具演示", "recommended_style_preset": "cyber_desk"}, {"provider": "mock", "status": "ok"}

    monkeypatch.setattr(aip, "call_text_llm_json", _cap_llm)
    aip.draft_director_rules(
        segments=[{"id": 1, "out_start": 0.0, "out_end": 3.0, "text": "AI 自动剪辑实操演示"}],
        workspace_dir=ws,
        settings=VideoLabSettings(llm_provider="antigravity_cli"),
    )
    assert "stamp_pain" not in captured_prompt["p"]
    assert len(captured_prompt["p"]) < 2400

    # 5. cleanup_workspace_storage(max_age_hours=0) clears fresh render cache while preserving bgm_library & projects
    (ws / "renders").mkdir()
    (ws / "renders" / "fresh_temp.mp4").write_bytes(b"x" * 4096)
    (ws / "bgm_library").mkdir()
    (ws / "bgm_library" / "keep.mp3").write_bytes(b"y" * 1024)
    (ws / "projects").mkdir()
    (ws / "projects" / "keep.json").write_text("{}", encoding="utf-8")

    res_clean = cleanup_workspace_storage(ws, max_age_hours=0.0, include_uploads=False)
    assert res_clean["removed_files"] >= 1
    assert not (ws / "renders" / "fresh_temp.mp4").exists()
    assert (ws / "bgm_library" / "keep.mp3").exists()
    assert (ws / "projects" / "keep.json").exists()


def test_v143_live_storyboard_wysiwyg_nle_monitor(tmp_path: Path, monkeypatch):
    """v1.4.3 WYSIWYG NLE monitor regressions:
    1. POST /api/videolab/projects/{id}/live-storyboard compiles exact Remotion storyboard in preview_only mode (~ms).
    2. Local media paths (speaker_src, media_src) are rewritten to browser-streamable /api/videolab/media/stream?path=... URLs,
       and audio_src is cleared so @remotion/player does not double-play voice over NLE A1 audio.
    3. Editing a V2 clip's component_type / speaker_layout immediately reflects in live-storyboard.
    4. Muting V1 hides speaker, muting V2 hides motion cards (clean_talk), muting V4 clears subtitles.
    """
    import videolab.server as srv
    from videolab.director_pro import generate_planning_table
    from videolab.timeline import MultiTrackEngine, planning_table_to_nle_project

    ws = tmp_path / "v143_ws"
    ws.mkdir()
    monkeypatch.setattr(srv, "VIDEOLAB_ROOT", ws)
    eng = MultiTrackEngine(ws / "nle")
    monkeypatch.setattr(srv, "engine", eng)

    spk_mp4 = ws / "portrait_spk.mp4"
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=360x640:d=8", "-c:v", "libx264", "-preset", "ultrafast", str(spk_mp4)],
        check=True,
    )
    tbl = generate_planning_table(
        [
            {"out_start": 0.0, "out_end": 4.0, "text": "以前手剪3小时，VS现在AI只需19秒"},
            {"out_start": 4.0, "out_end": 8.0, "text": "评论区扣工作台领取体验"},
        ],
        duration_sec=8.0,
        aspect="16:9",
    )
    assert len(tbl.rows) >= 2
    tbl.speaker_src = str(spk_mp4)
    tbl.raw_speaker_src = str(spk_mp4)
    tbl.rows[0].component_type = "vs_split"
    tbl.rows[1].component_type = "outro_cta"

    proj = planning_table_to_nle_project(eng, tbl, speaker_src=str(spk_mp4))
    client = TestClient(app)

    r_live = client.post(f"/api/videolab/projects/{proj.project_id}/live-storyboard", json={"existing_table": tbl.model_dump()})
    assert r_live.status_code == 200, r_live.text
    sb = r_live.json()["storyboard"]
    assert sb["speaker_src"].startswith("/api/videolab/media/stream?path=")
    assert sb["audio_src"] == ""
    assert sb["speaker_width"] == 360 and sb["speaker_height"] == 640
    assert sb["scenes"][0]["type"] == "vs_split"
    assert sb["scenes"][1]["type"] == "outro_cta"
    assert len(sb["subtitles"]) >= 1

    # Edit V2 clip 0 component_type & speaker_layout -> live-storyboard reflects immediately
    v2_tr = next(t for t in proj.tracks if t.id == "V2")
    c0 = v2_tr.clips[0]
    r_upd = client.patch(
        f"/api/videolab/projects/{proj.project_id}/clips/{c0.id}",
        json={"metadata": {**(c0.metadata or {}), "component_type": "typewriter_board", "speaker_layout": "hidden"}},
    )
    assert r_upd.status_code == 200
    sb2 = client.post(f"/api/videolab/projects/{proj.project_id}/live-storyboard", json={"existing_table": tbl.model_dump()}).json()["storyboard"]
    assert sb2["scenes"][0]["type"] == "typewriter_board"
    assert sb2["scenes"][0]["speaker_layout"] == "hidden"

    # Mute V4 -> subtitles cleared; mute V1 -> speaker_src cleared & all layouts hidden
    client.patch(f"/api/videolab/projects/{proj.project_id}/tracks/V4", json={"muted": True})
    client.patch(f"/api/videolab/projects/{proj.project_id}/tracks/V1", json={"muted": True})
    sb3 = client.post(f"/api/videolab/projects/{proj.project_id}/live-storyboard", json={"existing_table": tbl.model_dump()}).json()["storyboard"]
    assert sb3["subtitles"] == []
    assert sb3["speaker_src"] == ""
    assert all(sc["speaker_layout"] == "hidden" for sc in sb3["scenes"])


def test_v144_matting_persistence_schema_bridge_chapters_and_subtitles(tmp_path: Path, monkeypatch):
    """v1.4.4 regressions:
    1. Matting persistence: both full-video alpha & segmented alpha survive AI director planning,
       NLE import (/planning/to-nle), and _resolve_render_media without being overwritten back to opaque video.
    2. 5-component Studio Manifest schema bridge: checklist string[], diagram_flow steps[],
       typewriter_board headline/body, stat_counter metric_value/metric_label, torn_paper_gallery cards[]
       normalize cleanly into valid Remotion props (no more blank grey ChecklistCard bars!).
    3. Portrait 9:16 chapters strip verbose prefixes and stay <=5 chars (zero '...' truncation).
    4. Subtitle chunking never strands dangling conjunctions like '和' at line end.
    """
    import videolab.server as srv
    from videolab.ai_pipeline import _apply_viral_cinematography_pass
    from videolab.director_pro import generate_planning_table, planning_table_to_storyboard
    from videolab.timeline import MultiTrackEngine

    ws = tmp_path / "v144_ws"
    ws.mkdir()
    monkeypatch.setattr(srv, "VIDEOLAB_ROOT", ws)
    eng = MultiTrackEngine(ws / "nle")
    monkeypatch.setattr(srv, "engine", eng)

    raw_mp4 = ws / "raw_spk.mp4"
    alpha_webm = ws / "alpha_spk.webm"
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=360x640:d=8", "-c:v", "libx264", "-preset", "ultrafast", str(raw_mp4)],
        check=True,
    )
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error",
            "-f", "lavfi", "-i", "color=c=0x00FF00@0.5:s=360x640:d=4,format=yuva420p",
            "-c:v", "libvpx-vp9", "-pix_fmt", "yuva420p", "-auto-alt-ref", "0",
            str(alpha_webm),
        ],
        check=True,
    )

    tbl = generate_planning_table(
        [
            {"out_start": 0.0, "out_end": 4.0, "text": "一键抠像把字做在人的后面，还有24种卡点音效和10套精选配乐自动混音"},
            {"out_start": 4.0, "out_end": 8.0, "text": "脚本到成片四步全打通，效率提升10倍"},
        ],
        duration_sec=8.0,
        aspect="9:16",
    )
    assert len(tbl.rows) >= 2
    tbl.speaker_src = str(raw_mp4)
    tbl.raw_speaker_src = str(raw_mp4)
    tbl.speaker_has_alpha = False
    tbl.alpha_segments = [{"start": 0.0, "end": 4.0, "alpha_video": str(alpha_webm)}]
    tbl.chapters = ["01 缘起：两天手搓AI工作台", "02 全流程与毫秒级编排", "03 特效素材库与一键抠像", "04 广播级质感与一鱼两吃"]

    # 1a. Segmented matting survives _apply_viral_cinematography_pass on row 0 without downgrading cutout_hero!
    tbl.rows[0].component_type = "behind_head"
    _apply_viral_cinematography_pass(tbl, llm_presets={tbl.rows[0].row_id: "cutout_hero"}, respect_llm_choices=True)
    assert tbl.rows[0].speaker_shape == "cutout"
    assert tbl.rows[0].data.get("alpha_overlay_src") == str(alpha_webm)

    # 1b. Full-video matting survives planning_to_nle AND _resolve_render_media even if req.speaker_has_alpha=False & req.speaker_src=raw
    tbl_full = tbl.model_copy(deep=True)
    tbl_full.speaker_src = str(alpha_webm)
    tbl_full.speaker_has_alpha = True
    client = TestClient(app)
    r_nle = client.post(
        "/api/videolab/planning/to-nle",
        json={"planning_table": tbl_full.model_dump(), "speaker_src": str(raw_mp4)},
    )
    assert r_nle.status_code == 200, r_nle.text
    assert r_nle.json()["speaker_src"] == str(alpha_webm)
    assert r_nle.json()["speaker_has_alpha"] is True

    resolved_spk, *_ = srv._resolve_render_media(
        srv.PlanningRenderReq(table=tbl_full, speaker_src=str(raw_mp4), speaker_has_alpha=False)
    )
    assert resolved_spk == str(alpha_webm)

    # 2. All 5 Studio Manifest AI scene_data schemas normalize losslessly into Remotion props
    tbl2 = generate_planning_table(
        [
            {"out_start": 0.0, "out_end": 3.0, "text": "还有24种卡点音效和10套精选配乐自动混音"},
            {"out_start": 3.0, "out_end": 6.0, "text": "从写脚本出数字人到自动分镜导出"},
            {"out_start": 6.0, "out_end": 9.0, "text": "核心观点拆解，效率直接起飞"},
            {"out_start": 9.0, "out_end": 12.0, "text": "实测效率提升10倍"},
            {"out_start": 12.0, "out_end": 15.0, "text": "三大亮点一次看全"},
        ],
        duration_sec=15.0,
        aspect="9:16",
    )
    tbl2.chapters = tbl.chapters
    tbl2.rows[0].component_type = "checklist"
    tbl2.rows[0].data = {"items": ["24种卡点音效", "10套精选背景音乐", "广播级母带降噪"]}
    tbl2.rows[1].component_type = "diagram_flow"
    tbl2.rows[1].data = {"steps": ["导入原片ASR", "AI导演编排", "Remotion终渲"]}
    tbl2.rows[2].component_type = "typewriter_board"
    tbl2.rows[2].data = {"headline": "全流程提效", "body": "不再手动逐帧对齐，一键直出"}
    tbl2.rows[3].component_type = "stat_counter"
    tbl2.rows[3].data = {"metric_value": "10x", "metric_label": "剪辑提效"}
    tbl2.rows[4].component_type = "torn_paper_gallery"
    tbl2.rows[4].data = {"cards": ["自动切气口", "精准落录屏", "一鱼两吃"]}

    sb = planning_table_to_storyboard(tbl2, workspace_dir=ws)
    # Checklist normalized string[] -> [{num, text, highlight}]
    chk_items = sb.scenes[0].data["items"]
    assert isinstance(chk_items[0], dict) and chk_items[0]["text"] == "24种卡点音效" and chk_items[0]["num"] == "01"
    # DiagramFlow normalized steps[] -> nodes[{label, title}]
    diag_nodes = sb.scenes[1].data["nodes"]
    assert len(diag_nodes) == 3 and diag_nodes[1]["title"] == "AI导演编排"
    # TypewriterBoard mapped headline/body -> header/lines
    assert sb.scenes[2].data["header"] == "全流程提效"
    assert any("一键直出" in ln for ln in sb.scenes[2].data["lines"])
    # StatCounter parsed metric_value/metric_label -> value/suffix/unit
    assert sb.scenes[3].data["value"] == 10 and sb.scenes[3].data["suffix"] == "x" and sb.scenes[3].data["unit"] == "剪辑提效"
    # TornPaperGallery normalized cards string[] -> [{tag, title, note}]
    tp_cards = sb.scenes[4].data["cards"]
    assert isinstance(tp_cards[0], dict) and tp_cards[0]["title"] == "自动切气口"

    # 3. Portrait chapters condensed to <=5 chars with prefixes stripped
    assert len(sb.chapters) == 4
    assert all(len(ch.title) <= 5 for ch in sb.chapters)
    assert sb.chapters[0].title == "缘起"

    # 4. Subtitles never end a chunk with dangling conjunction '和'
    sub_texts = [s.zh for s in sb.subtitles if "音效" in s.zh or "配乐" in s.zh]
    assert sub_texts and all(not t.endswith("和") for t in sub_texts), sub_texts
