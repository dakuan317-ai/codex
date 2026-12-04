"""AutoCut CLI: end-to-end talking-head / digital-human rough-cut + Remotion packaging."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

from .avatar import generate_heygen_avatar, render_placeholder_avatar, synthesize_tts
from .config import load_config
from .director import create_storyboard
from .preprocess import preprocess_media, probe_media
from .render import render_with_remotion
from .rough_cut import apply_edl_cut, build_edl
from .schema import EDL, TranscriptSegment
from .transcribe import transcribe_media


def run_pipeline(
    *,
    input_video: str | None = None,
    script_file: str | None = None,
    out_dir: str = "output",
    aspect: str | None = None,
    title: str = "",
    config_path: str | None = None,
    use_avatar_api: bool = False,
    skip_rough_cut: bool = False,
    render: bool = True,
) -> dict[str, Any]:
    cfg = load_config(config_path)
    out_root = Path(out_dir).resolve()
    work_dir = out_root / "work"
    work_dir.mkdir(parents=True, exist_ok=True)

    target_aspect = aspect or cfg.get("video", {}).get("aspect", "16:9")

    # Step 1: Acquire or preprocess talking-head media
    is_digital = False
    if script_file and not input_video:
        text = Path(script_file).read_text(encoding="utf-8").strip()
        is_digital = True
        cfg = {
            **cfg,
            "asr": {
                **cfg.get("asr", {}),
                "initial_prompt": f"{cfg.get('asr', {}).get('initial_prompt', '')} {text[:240]}".strip(),
            },
        }
        if use_avatar_api:
            raw_vid = work_dir / "digital_human.mp4"
            generate_heygen_avatar(script_text=text, out_video=raw_vid, cfg=cfg)
        else:
            tts_mp3 = synthesize_tts(text, work_dir / "tts.mp3", cfg)
            raw_vid = render_placeholder_avatar(tts_mp3, work_dir / "avatar_preview.mp4")
        input_video = str(raw_vid)

    if not input_video:
        raise ValueError("Provide --input <video> or --script <text_file>.")

    prep = preprocess_media(input_video, work_dir, cfg)
    info = prep["info"]

    # Step 2: ASR with word-level timestamps
    transcript: list[TranscriptSegment] = transcribe_media(prep["audio_16k"], cfg)
    transcript_path = work_dir / "transcript.json"
    transcript_path.write_text(
        "[" + ",\n".join(s.model_dump_json(indent=2) for s in transcript) + "]",
        encoding="utf-8",
    )

    # Step 3: Rough-cut EDL & clean speaker video
    if skip_rough_cut:
        cfg_copy = {**cfg, "rough_cut": {**cfg.get("rough_cut", {}), "enabled": False}}
    else:
        cfg_copy = cfg

    edl: EDL = build_edl(
        source_video=prep["video"],
        transcript=transcript,
        duration_src=info.duration,
        width=info.width,
        height=info.height,
        fps=info.fps,
        cfg=cfg_copy,
        is_digital_human=is_digital,
        has_alpha=prep["has_alpha"],
        alpha_video=prep["alpha_video"],
    )
    edl = apply_edl_cut(edl, work_dir / "cuts", cfg_copy)
    edl_path = out_root / "edl.json"
    edl_path.write_text(edl.model_dump_json(indent=2), encoding="utf-8")

    # Step 4 & 5: AI Director Storyboard + Remotion render (16:9, 9:16, or both)
    aspects = ["16:9", "9:16"] if target_aspect == "both" else [target_aspect]
    outputs: list[str] = []
    for asp in aspects:
        tag = "portrait" if asp == "9:16" else "landscape"
        sb = create_storyboard(edl, cfg, aspect=asp, title_hint=title, assets_dir=work_dir)
        sb_path = out_root / f"storyboard_{tag}.json"
        sb_path.write_text(sb.model_dump_json(indent=2), encoding="utf-8")
        if render:
            final_mp4 = out_root / f"final_{tag}.mp4"
            render_with_remotion(sb, final_mp4, work_dir / f"render_{tag}", cfg)
            outputs.append(str(final_mp4))

    return {
        "edl": str(edl_path),
        "outputs": outputs,
        "duration_src": edl.duration_src,
        "duration_out": edl.duration_out,
    }


def main() -> None:
    parser = argparse.ArgumentParser(prog="autocut", description="Automated talking-head rough cut + Remotion packaging")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_run = sub.add_parser("run", help="Run full pipeline from raw video or script")
    p_run.add_argument("-i", "--input", help="Input talking-head or digital-human video path")
    p_run.add_argument("-s", "--script", help="Input script text file (drives TTS / digital human)")
    p_run.add_argument("-o", "--out", default="output", help="Output directory")
    p_run.add_argument("--aspect", choices=["16:9", "9:16", "both"], help="Output aspect ratio")
    p_run.add_argument("--title", default="", help="Override main title")
    p_run.add_argument("-c", "--config", help="Custom YAML config path")
    p_run.add_argument("--heygen", action="store_true", help="Use HeyGen API when generating from script")
    p_run.add_argument("--no-rough-cut", action="store_true", help="Skip rough-cut deletion, package directly")
    p_run.add_argument("--dry-run", action="store_true", help="Generate EDL and Storyboard JSON without rendering MP4")

    p_ui = sub.add_parser("ui", help="Launch local web workbench UI")
    p_ui.add_argument("--host", default="127.0.0.1", help="Bind host (default: 127.0.0.1)")
    p_ui.add_argument("--port", type=int, default=7860, help="Bind port (default: 7860)")
    p_ui.add_argument("--no-browser", action="store_true", help="Do not open browser automatically")

    args = parser.parse_args()
    if args.cmd == "run":
        res = run_pipeline(
            input_video=args.input,
            script_file=args.script,
            out_dir=args.out,
            aspect=args.aspect,
            title=args.title,
            config_path=args.config,
            use_avatar_api=args.heygen,
            skip_rough_cut=args.no_rough_cut,
            render=not args.dry_run,
        )
        print("Done:", res)
    elif args.cmd == "ui":
        from .ui_server import serve_ui
        serve_ui(host=args.host, port=args.port, open_browser=not args.no_browser)


if __name__ == "__main__":
    main()
