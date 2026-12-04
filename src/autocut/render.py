"""Remotion bridge: stages media into studio/public/assets and renders final MP4."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any, Callable

from .config import REPO_ROOT
from .schema import Storyboard
from .sfx import mix_storyboard_audio


def _resolve_studio_dir() -> Path:
    env_dir = os.getenv("AUTOCUT_STUDIO_DIR", "").strip()
    if env_dir and Path(env_dir).exists():
        return Path(env_dir)
    return REPO_ROOT / "studio"


STUDIO_DIR = _resolve_studio_dir()


def _stage_file(src: str | Path, dest_dir: Path, name: str) -> str:
    src_path = Path(src)
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest_name = f"{name}{src_path.suffix}"
    dest = dest_dir / dest_name
    shutil.copy2(src_path, dest)
    return f"assets/{dest_name}"


def render_with_remotion(
    storyboard: Storyboard,
    out_mp4: str | Path,
    work_dir: str | Path,
    cfg: dict[str, Any],
    composition_id: str | None = None,
    on_progress: Callable[[int, str], None] | None = None,
) -> Path:
    work_dir = Path(work_dir)
    out_mp4 = Path(out_mp4).resolve()
    out_mp4.parent.mkdir(parents=True, exist_ok=True)

    studio_dir = _resolve_studio_dir()
    entry_or_bundle = os.getenv("AUTOCUT_STUDIO_BUNDLE", "").strip()
    use_bundle = bool(entry_or_bundle and Path(entry_or_bundle).exists())

    render_bundle_dir: Path | None = None
    if use_bundle:
        # Remotion resolves staticFile() against <bundle_dir>/public/ when rendering a bundle;
        # staging into work_dir/bundle keeps Program Files read-only and isolates concurrent jobs.
        render_bundle_dir = work_dir / "bundle"
        if render_bundle_dir.exists():
            shutil.rmtree(render_bundle_dir)
        shutil.copytree(
            Path(entry_or_bundle),
            render_bundle_dir,
            ignore=shutil.ignore_patterns("public"),
        )
        public_assets = render_bundle_dir / "public" / "assets"
        entry_target = str(render_bundle_dir.resolve())
    else:
        public_assets = studio_dir / "public" / "assets"
        entry_target = "src/index.ts"

    if public_assets.exists():
        shutil.rmtree(public_assets)
    public_assets.mkdir(parents=True, exist_ok=True)

    # Mix master audio (clean voice + UI SFX + optional ducked BGM)
    master_wav = mix_storyboard_audio(storyboard, work_dir, cfg)

    # Stage speaker & audio into Remotion public/assets so staticFile() resolves cleanly
    sb_copy = storyboard.model_copy(deep=True)
    sb_copy.speaker_src = _stage_file(storyboard.speaker_src, public_assets, "speaker")
    sb_copy.audio_src = _stage_file(master_wav, public_assets, "master_audio")

    # Stage any local B-roll media
    for idx, sc in enumerate(sb_copy.scenes):
        media = sc.data.get("media_src")
        if media and Path(str(media)).exists():
            sc.data["media_src"] = _stage_file(str(media), public_assets, f"broll_{idx}")

    props_path = work_dir / "remotion_props.json"
    props_path.write_text(sb_copy.model_dump_json(indent=2), encoding="utf-8")

    comp = composition_id or ("AutoCutPortrait" if sb_copy.height > sb_copy.width else "AutoCutLandscape")

    node_bin = os.getenv("AUTOCUT_NODE_PATH", "").strip() or shutil.which("node")
    remotion_cli_js = studio_dir / "node_modules" / "@remotion" / "cli" / "remotion-cli.js"

    if node_bin and remotion_cli_js.exists():
        base_cmd = [node_bin, str(remotion_cli_js)]
    else:
        npx_bin = shutil.which("npx.cmd") or shutil.which("npx") or "npx"
        base_cmd = [npx_bin, "remotion"]

    cmd = [
        *base_cmd, "render",
        entry_target, comp, str(out_mp4),
        "--props", str(props_path.resolve()),
        "--codec", "h264",
        "--pixel-format", "yuv420p",
    ]
    chrome_bin = (
        os.getenv("AUTOCUT_CHROMIUM_PATH", "").strip()
        or shutil.which("google-chrome")
        or shutil.which("chromium")
        or shutil.which("chrome")
    )
    if chrome_bin and Path(chrome_bin).exists():
        cmd.extend(["--browser-executable", chrome_bin])

    try:
        if on_progress is None:
            subprocess.run(cmd, cwd=str(studio_dir), check=True)
            return out_mp4

        on_progress(1, f"启动 Remotion (target={entry_target})")
        proc = subprocess.Popen(
            cmd,
            cwd=str(studio_dir),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        lines: list[str] = []
        assert proc.stdout is not None
        ansi_re = re.compile(r"\x1b\[[0-9;]*m")
        for raw_line in proc.stdout:
            line = ansi_re.sub("", raw_line).strip()
            if line:
                lines.append(line)
                m = re.search(r"Rendered\s+(\d+)/(\d+)", line)
                if m:
                    done, total = int(m.group(1)), max(1, int(m.group(2)))
                    on_progress(int(done * 100 / total), line)
        rc = proc.wait()
        if rc != 0:
            raise RuntimeError(f"Remotion render failed (code={rc}): " + "\n".join(lines[-15:]))
        on_progress(100, "渲染完成")
        return out_mp4
    finally:
        if render_bundle_dir and render_bundle_dir.exists():
            shutil.rmtree(render_bundle_dir, ignore_errors=True)
