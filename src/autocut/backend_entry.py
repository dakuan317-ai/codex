"""Dedicated PyInstaller entrypoint for the desktop backend server."""

from __future__ import annotations

import argparse
from autocut.ui_server import serve_ui


def main() -> None:
    parser = argparse.ArgumentParser(description="AutoCut Backend Server")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=17860)
    args = parser.parse_args()
    serve_ui(host=args.host, port=args.port, open_browser=False)


if __name__ == "__main__":
    main()
