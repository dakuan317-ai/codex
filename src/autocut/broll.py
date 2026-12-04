"""B-roll asset fetcher: Pexels video/photo search or local library matching."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any
import httpx


def fetch_broll_clip(
    query: str,
    dest_dir: str | Path,
    cfg: dict[str, Any],
    orientation: str = "landscape",
    idx: int = 0,
) -> str | None:
    """Fetch a B-roll MP4 from local cache or Pexels API. Returns local file path or None."""
    dest_dir = Path(dest_dir)
    dest_dir.mkdir(parents=True, exist_ok=True)
    broll_cfg = cfg.get("broll", {})
    provider = broll_cfg.get("provider", "pexels")

    # Check local directory first
    local_dir = Path(broll_cfg.get("local_dir", "assets/broll"))
    if local_dir.exists():
        candidates = sorted(
            [p for p in local_dir.iterdir() if p.suffix.lower() in {".mp4", ".mov", ".jpg", ".png"}]
        )
        for p in candidates:
            if any(tok.lower() in p.stem.lower() for tok in query.split()):
                return str(p.resolve())
        if provider == "local_dir" and candidates:
            return str(candidates[idx % len(candidates)].resolve())

    if provider != "pexels":
        return None

    api_key = os.getenv("PEXELS_API_KEY", "").strip()
    if not api_key:
        return None

    try:
        resp = httpx.get(
            "https://api.pexels.com/videos/search",
            headers={"Authorization": api_key},
            params={"query": query, "per_page": 3, "orientation": orientation},
            timeout=20,
        )
        resp.raise_for_status()
        videos = resp.json().get("videos", [])
        if not videos:
            return None
        files = videos[0].get("video_files", [])
        hd = [f for f in files if f.get("width", 0) >= 720] or files
        if not hd:
            return None
        url = hd[0]["link"]
        out_path = dest_dir / f"broll_{idx:02d}.mp4"
        with httpx.stream("GET", url, timeout=60) as r:
            r.raise_for_status()
            with open(out_path, "wb") as f:
                for chunk in r.iter_bytes():
                    f.write(chunk)
        return str(out_path)
    except Exception:
        return None
