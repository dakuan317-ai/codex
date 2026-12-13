"""Dedicated PyInstaller entrypoint for the VideoLab Pro Windows Desktop App."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path


def _install_windows_no_window_patch() -> None:
    """Guarantee ZERO flashing black CMD windows from any subprocess (ffmpeg/ffprobe/node/remotion) on Windows."""
    if os.name != "nt":
        return
    import subprocess

    no_win = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
    orig_init = subprocess.Popen.__init__
    if getattr(orig_init, "_vl_nowin_patched", False):
        return

    def _patched_init(self, *args, **kwargs):
        if not kwargs.get("creationflags"):
            kwargs["creationflags"] = no_win
        return orig_init(self, *args, **kwargs)

    _patched_init._vl_nowin_patched = True  # type: ignore[attr-defined]
    subprocess.Popen.__init__ = _patched_init  # type: ignore[assignment]


def _bootstrap_packaged_env() -> None:
    """Configure bundled ffmpeg, node, pre-built Remotion studio bundle, and writable userData paths when frozen."""
    _install_windows_no_window_patch()
    for stream in (sys.stdout, sys.stderr):
        if stream is not None and hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass
    if getattr(sys, "frozen", False):
        exe_dir = Path(sys.executable).resolve().parent
        # Packaged layout: <install>/resources/backend/videolab-backend.exe
        res_dir = exe_dir.parent
        ffmpeg_dir = res_dir / "ffmpeg"
        node_dir = res_dir / "node"
        studio_dir = res_dir / "studio"
        bundle_dir = studio_dir / "dist-bundle"
        rvm_model = res_dir / "models" / "rvm_mobilenetv3_fp32.onnx"

        if studio_dir.exists():
            os.environ.setdefault("VIDEOLAB_STUDIO_DIR", str(studio_dir))
            os.environ.setdefault("AUTOCUT_STUDIO_DIR", str(studio_dir))
        if bundle_dir.exists():
            os.environ.setdefault("VIDEOLAB_STUDIO_BUNDLE", str(bundle_dir))
        if rvm_model.exists():
            os.environ.setdefault("VIDEOLAB_MATTING_ONNX", str(rvm_model))
        if (node_dir / "node.exe").exists():
            os.environ.setdefault("VIDEOLAB_NODE_PATH", str(node_dir / "node.exe"))
        elif (node_dir / "node").exists():
            os.environ.setdefault("VIDEOLAB_NODE_PATH", str(node_dir / "node"))

        extra_paths = [str(p) for p in (ffmpeg_dir, node_dir) if p.exists()]
        if extra_paths:
            os.environ["PATH"] = os.pathsep.join(extra_paths + [os.environ.get("PATH", "")])

        if os.name == "nt":
            appdata = os.getenv("APPDATA") or str(Path.home() / "AppData" / "Roaming")
            user_data = Path(appdata) / "VideoLab Pro"
        else:
            user_data = Path.home() / ".config" / "videolab-pro"
        user_data.mkdir(parents=True, exist_ok=True)
        os.environ.setdefault("VIDEOLAB_WORKSPACE", str(user_data / "workspace"))
        os.environ.setdefault("VIDEOLAB_WRITABLE_BUNDLE_DIR", str(user_data / "studio-bundle"))


def main() -> None:
    _bootstrap_packaged_env()
    parser = argparse.ArgumentParser(description="VideoLab Pro Backend Server")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=17861)
    parser.add_argument("--mcp", action="store_true", help="Run as MCP stdio server instead of HTTP UI")
    args = parser.parse_args()

    if args.mcp:
        from videolab.mcp_server import main as mcp_main

        mcp_main()
        return

    from videolab.server import serve_videolab

    serve_videolab(host=args.host, port=args.port)


if __name__ == "__main__":
    main()
