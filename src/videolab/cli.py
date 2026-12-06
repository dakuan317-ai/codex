"""Standalone CLI for VideoLab Workbench (`videolab`)."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from .director_pro import create_halftone_sticker
from .schema import MotionScene
from .server import serve_videolab
from .styles import analyze_reference_video, get_style_preset, list_shotcraft_recipes
from .timeline import MultiTrackEngine, render_multitrack_ffmpeg
from .vibe_motion import render_vibe_motion
from .visual_qa import audit_video_keyframes


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="videolab",
        description="VideoLab Pro: Multi-Track, Vibe Motion 60fps, Beat-Sync Magazine Director & Visual QA CLI",
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_srv = sub.add_parser("serve", help="Start VideoLab FastAPI backend server")
    p_srv.add_argument("--host", default="127.0.0.1")
    p_srv.add_argument("--port", type=int, default=7861)

    p_mot = sub.add_parser("motion", help="Render a Vibe Motion 60fps clip from a Shotcraft recipe")
    p_mot.add_argument("--recipe", default="kinetic_20_wall")
    p_mot.add_argument("--texture", default="2d_canvas", choices=["2d_canvas", "spring_ui", "camera_3d", "shader_fx"])
    p_mot.add_argument("--preset", default="magazine_collage")
    p_mot.add_argument("--title", default="Vibe Motion Studio")
    p_mot.add_argument("--subtitle", default="60fps Math Canvas")
    p_mot.add_argument("--duration", type=float, default=3.0)
    p_mot.add_argument("--fps", type=int, default=60)
    p_mot.add_argument("--width", type=int, default=1280)
    p_mot.add_argument("--height", type=int, default=720)
    p_mot.add_argument("-o", "--out", default="output/videolab_motion.mp4")

    p_cmp = sub.add_parser("compare", help="Create & render a Before/After split-screen comparison video")
    p_cmp.add_argument("--left", required=True)
    p_cmp.add_argument("--right", required=True)
    p_cmp.add_argument("--title", default="原片 vs AI 成片对比")
    p_cmp.add_argument("--orientation", default="horizontal", choices=["horizontal", "vertical"])
    p_cmp.add_argument("-o", "--out", default="output/videolab_compare.mp4")

    p_sty = sub.add_parser("analyze-style", help="Analyze reference video palette & cut pacing into StyleRulePack JSON")
    p_sty.add_argument("video")
    p_sty.add_argument("--preset", default="magazine_collage")

    p_stk = sub.add_parser("sticker", help="Generate zero-cost monochrome halftone cutout sticker PNG")
    p_stk.add_argument("source")
    p_stk.add_argument("-o", "--out", default="output/halftone_sticker.png")
    p_stk.add_argument("--accent", default="#F5C518")

    p_qa = sub.add_parser("qa", help="Run automated Keyframe Visual QA on a rendered MP4")
    p_qa.add_argument("video")
    p_qa.add_argument("-o", "--out-dir", default="output/videolab_qa")

    sub.add_parser("recipes", help="List all 12 built-in Shotcraft motion recipes")
    sub.add_parser("neon-alias", help="Print the one-line Antigravity Neon CLI shortcut command")

    args = parser.parse_args()

    if args.cmd == "serve":
        serve_videolab(host=args.host, port=args.port)
    elif args.cmd == "motion":
        preset = get_style_preset(args.preset)
        scene = MotionScene(
            id=f"cli_{args.recipe}",
            recipe_id=args.recipe,
            texture=args.texture,
            width=args.width,
            height=args.height,
            fps=args.fps,
            duration_sec=args.duration,
            title=args.title,
            subtitle=args.subtitle,
            palette=preset.palette,
        )
        res = render_vibe_motion(scene, out_mp4=args.out, work_dir=Path(args.out).resolve().parent / "work_motion")
        print(json.dumps(res, ensure_ascii=False, indent=2))
    elif args.cmd == "compare":
        eng = MultiTrackEngine()
        proj = eng.create_split_comparison(args.left, args.right, title=args.title, orientation=args.orientation)
        out = render_multitrack_ffmpeg(proj, args.out)
        print(json.dumps({"project_id": proj.project_id, "out_mp4": str(out)}, ensure_ascii=False, indent=2))
    elif args.cmd == "analyze-style":
        pack = analyze_reference_video(args.video, preset_hint=args.preset)
        print(pack.model_dump_json(indent=2))
    elif args.cmd == "sticker":
        out = create_halftone_sticker(args.source, args.out, accent_hex=args.accent)
        print(json.dumps({"sticker_png": str(out)}, ensure_ascii=False))
    elif args.cmd == "qa":
        rep = audit_video_keyframes(args.video, out_dir=args.out_dir)
        print(rep.model_dump_json(indent=2))
    elif args.cmd == "recipes":
        print(json.dumps([r.model_dump() for r in list_shotcraft_recipes()], ensure_ascii=False, indent=2))
    elif args.cmd == "neon-alias":
        print('echo "alias neon=\'agy --model gemini-4-neon-high --dangerously-skip-permissions\'" >> ~/.zshrc && source ~/.zshrc')


if __name__ == "__main__":
    main()
