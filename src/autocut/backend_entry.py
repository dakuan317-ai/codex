"""Dedicated PyInstaller entrypoint for the desktop backend server and MCP stdio mode."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path


def _bootstrap_packaged_env() -> None:
    """Ensure bundled ffmpeg, node, studio, and userData paths are configured when frozen."""
    if getattr(sys, "frozen", False):
        exe_dir = Path(sys.executable).resolve().parent
        # Layout: <app>/resources/backend/autocut-backend.exe
        res_dir = exe_dir.parent
        ffmpeg_dir = res_dir / "ffmpeg"
        node_dir = res_dir / "node"
        studio_dir = res_dir / "studio"
        bundle_dir = studio_dir / "dist-bundle"

        os.environ.setdefault("AUTOCUT_ROOT", str(exe_dir))
        if studio_dir.exists():
            os.environ.setdefault("AUTOCUT_STUDIO_DIR", str(studio_dir))
        if bundle_dir.exists():
            os.environ.setdefault("AUTOCUT_STUDIO_BUNDLE", str(bundle_dir))
        if (node_dir / "node.exe").exists():
            os.environ.setdefault("AUTOCUT_NODE_PATH", str(node_dir / "node.exe"))
        elif (node_dir / "node").exists():
            os.environ.setdefault("AUTOCUT_NODE_PATH", str(node_dir / "node"))

        extra_paths = [str(p) for p in (ffmpeg_dir, node_dir) if p.exists()]
        if extra_paths:
            os.environ["PATH"] = os.pathsep.join(extra_paths + [os.environ.get("PATH", "")])

        if os.name == "nt":
            appdata = os.getenv("APPDATA") or str(Path.home() / "AppData" / "Roaming")
            user_data = Path(appdata) / "autocut-desktop"
        else:
            user_data = Path.home() / ".config" / "autocut-desktop"
        user_data.mkdir(parents=True, exist_ok=True)
        os.environ.setdefault("AUTOCUT_WORKSPACE", str(user_data / "jobs"))
        os.environ.setdefault("AUTOCUT_ENV_FILE", str(user_data / ".env"))


def main() -> None:
    _bootstrap_packaged_env()
    parser = argparse.ArgumentParser(description="AutoCut Backend Server")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=17860)
    parser.add_argument("--mcp", action="store_true", help="Run as MCP stdio server instead of HTTP UI")
    args = parser.parse_args()

    if args.mcp:
        from autocut.mcp_server import main as mcp_main
        mcp_main()
        return

    from autocut.ui_server import serve_ui
    serve_ui(host=args.host, port=args.port, open_browser=False)


if __name__ == "__main__":
    main()
