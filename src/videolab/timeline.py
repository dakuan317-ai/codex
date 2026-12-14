"""Pillar 1: Multi-Track Timeline Engine & Editroom-Style Pitfall Guards.

Implements:
- Isolated per-project workspaces (eliminates stale recovery state)
- Real media duration probing via ffprobe before clip placement
- Exact integer-frame snapping (prevents 1-frame gaps & transition errors)
- Normalized center coordinates [-0.5, 0.5] (e.g., -0.25 left, +0.25 right)
- Clean audio track separation onto A1 with boundary crossfades
- Left/Right & Top/Bottom split-screen comparison builder + FFmpeg compositor
"""

from __future__ import annotations

import json
import os
import sys
import shutil
import subprocess
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .schema import (
    NormalizedRect,
    StylePresetId,
    TimelineClip,
    TimelineProject,
    Track,
    TransitionSpec,
)


@dataclass
class ProbedMedia:
    path: str
    duration: float
    width: int
    height: int
    fps: float
    has_video: bool
    has_audio: bool


def sec_to_frames(sec: float, fps: int) -> int:
    return max(0, int(round(float(sec) * max(1, int(fps)))))


def frames_to_sec(frames: int, fps: int) -> float:
    return round(int(frames) / max(1, int(fps)), 6)


def snap_time_to_frame(sec: float, fps: int) -> float:
    return frames_to_sec(sec_to_frames(sec, fps), fps)


def _safe_float(val: Any, default: float = 0.0) -> float:
    if val is None:
        return default
    s = str(val).strip()
    if not s or s.upper() == "N/A":
        return default
    try:
        if "/" in s:
            num_s, den_s = s.split("/", 1)
            den = float(den_s)
            if abs(den) < 1e-9:
                return default
            return float(num_s) / den
        return float(s)
    except (ValueError, TypeError, ZeroDivisionError):
        return default


def probe_media_real_duration(path: str | Path) -> ProbedMedia:
    """Probe actual media duration, dimensions, fps, and streams via ffprobe."""
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(f"媒体文件不存在: {path}")
    cmd = [
        "ffprobe",
        "-v",
        "error",
        "-show_entries",
        "format=duration:stream=codec_type,width,height,r_frame_rate,duration",
        "-of",
        "json",
        str(p),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, check=True)
    data = json.loads(res.stdout or "{}")
    duration = _safe_float(data.get("format", {}).get("duration"), 0.0)
    width, height, fps = 1920, 1080, 30.0
    has_video, has_audio = False, False
    for st in data.get("streams", []):
        ctype = st.get("codec_type")
        if ctype == "video" and not has_video:
            has_video = True
            width = int(_safe_float(st.get("width"), 1920) or 1920)
            height = int(_safe_float(st.get("height"), 1080) or 1080)
            parsed_fps = _safe_float(st.get("r_frame_rate"), 30.0)
            fps = parsed_fps if 1.0 <= parsed_fps <= 240.0 else 30.0
            st_dur = _safe_float(st.get("duration"), 0.0)
            if duration <= 0 and st_dur > 0:
                duration = st_dur
        elif ctype == "audio":
            has_audio = True
            st_dur = _safe_float(st.get("duration"), 0.0)
            if duration <= 0 and st_dur > 0:
                duration = st_dur

    return ProbedMedia(
        path=str(p.resolve()),
        duration=round(max(0.0, duration), 4),
        width=width,
        height=height,
        fps=round(fps, 3),
        has_video=has_video,
        has_audio=has_audio,
    )


def default_tracks() -> list[Track]:
    return [
        Track(id="V1", kind="video", role="主口播 / 主视频轨"),
        Track(id="V2", kind="video", role="B-roll / 动效 / 右侧对比轨"),
        Track(id="V3", kind="video", role="贴纸 / 标题 / 红章角标轨"),
        Track(id="V4", kind="video", role="双语字幕与 HUD 轨"),
        Track(id="A1", kind="audio", role="纯净人声干声轨 (防丢块)"),
        Track(id="A2", kind="audio", role="UI 音效与卡点重音轨"),
        Track(id="A3", kind="audio", role="BGM 自动避让轨"),
    ]


def extract_audio_waveform(media_path: str | Path, bars: int = 120) -> list[float]:
    """Extract normalized [0..1] RMS waveform peaks from any audio/video file via FFmpeg."""
    src = Path(media_path)
    if not src.exists():
        raise FileNotFoundError(f"媒体文件不存在: {media_path}")
    bars = max(16, min(400, int(bars)))
    cmd = [
        "ffmpeg",
        "-v",
        "error",
        "-i",
        str(src),
        "-vn",
        "-ac",
        "1",
        "-ar",
        "4000",
        "-f",
        "s16le",
        "-",
    ]
    proc = subprocess.run(cmd, capture_output=True, check=False)
    raw = proc.stdout or b""
    if len(raw) < 4:
        return [0.15] * bars
    import array
    import math

    samples = array.array("h")
    samples.frombytes(raw[: len(raw) - (len(raw) % 2)])
    n = len(samples)
    if n == 0:
        return [0.15] * bars
    chunk = max(1, n // bars)
    peaks: list[float] = []
    for i in range(bars):
        seg = samples[i * chunk : min(n, (i + 1) * chunk)]
        if not seg:
            peaks.append(0.05)
            continue
        rms = math.sqrt(sum(v * v for v in seg) / len(seg)) / 32768.0
        peaks.append(rms)
    mx = max(peaks) if peaks else 1.0
    if mx <= 1e-6:
        return [0.1] * bars
    return [round(max(0.05, min(1.0, p / mx)), 3) for p in peaks]


class MultiTrackEngine:
    """Editroom-inspired deterministic multi-track project manager."""

    def __init__(self, root_dir: str | Path = "output/videolab_projects") -> None:
        self.root_dir = Path(root_dir).resolve()
        self.root_dir.mkdir(parents=True, exist_ok=True)

    def create_project(
        self,
        name: str = "VideoLab Project",
        width: int = 1920,
        height: int = 1080,
        fps: int = 30,
        style_preset: StylePresetId = "magazine_collage",
        low_memory_2d_mode: bool = True,
        project_id: str | None = None,
    ) -> TimelineProject:
        """Create a cleanly isolated project directory (avoids stale recovery folder pitfall)."""
        pid = project_id or uuid.uuid4().hex[:10]
        ws = self.root_dir / pid
        if ws.exists():
            # Move any stale project dir aside rather than inheriting empty/broken tracks
            archive = self.root_dir / "_archived" / f"{pid}_{uuid.uuid4().hex[:6]}"
            archive.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(ws), str(archive))
        ws.mkdir(parents=True, exist_ok=True)
        (ws / "media").mkdir(exist_ok=True)
        (ws / "audio_extracted").mkdir(exist_ok=True)
        (ws / "keyframes").mkdir(exist_ok=True)

        proj = TimelineProject(
            project_id=pid,
            name=name,
            workspace_dir=str(ws),
            width=int(width),
            height=int(height),
            fps=int(fps),
            duration_sec=0.0,
            style_preset=style_preset,
            low_memory_2d_mode=low_memory_2d_mode,
            tracks=default_tracks(),
        )
        self.save_project(proj)
        return proj

    def save_project(self, project: TimelineProject) -> Path:
        self._recompute_duration(project)
        path = Path(project.workspace_dir) / "project.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(project.model_dump_json(indent=2), encoding="utf-8")
        return path

    def load_project(self, project_id_or_dir: str | Path) -> TimelineProject:
        cand = Path(project_id_or_dir)
        if cand.is_dir():
            pfile = cand / "project.json"
        elif cand.is_file():
            pfile = cand
        else:
            pfile = self.root_dir / str(project_id_or_dir) / "project.json"
        if not pfile.exists():
            raise FileNotFoundError(f"找不到工程文件: {pfile}")
        return TimelineProject(**json.loads(pfile.read_text(encoding="utf-8")))

    @staticmethod
    def _recompute_duration(project: TimelineProject) -> None:
        max_end = 0.0
        for tr in project.tracks:
            for cl in tr.clips:
                if cl.end_sec > max_end:
                    max_end = cl.end_sec
        project.duration_sec = snap_time_to_frame(max_end, project.fps)

    @staticmethod
    def _get_track(project: TimelineProject, track_id: str) -> Track:
        for tr in project.tracks:
            if tr.id == track_id:
                return tr
        raise ValueError(f"未知轨道 ID: {track_id}")

    def add_clip(
        self,
        project: TimelineProject,
        track_id: str,
        name: str,
        source_path: str = "",
        start_sec: float = 0.0,
        duration_sec: float | None = None,
        trim_in_sec: float = 0.0,
        media_type: str = "video",
        rect: NormalizedRect | dict[str, Any] | None = None,
        muted: bool = False,
        volume: float = 1.0,
        label: str = "",
        separate_audio: bool = False,
        metadata: dict[str, Any] | None = None,
        allow_loop: bool = False,
    ) -> TimelineClip:
        """Add a clip with real duration probing, integer-frame snapping, and collision prevention."""
        track = self._get_track(project, track_id)
        if track.locked:
            raise ValueError(f"轨道 {track_id} 已锁定，请先解锁后再添加片段")
        fps = project.fps

        real_dur = 0.0
        has_audio = False
        if source_path and Path(source_path).exists():
            info = probe_media_real_duration(source_path)
            real_dur = info.duration
            has_audio = info.has_audio
            if duration_sec is None:
                duration_sec = max(0.1, real_dur - trim_in_sec)
        elif duration_sec is None:
            duration_sec = 3.0

        meta_dict = dict(metadata or {})
        is_loopable = bool(allow_loop or meta_dict.get("loop") or media_type == "image")

        # Clamp requested duration against real media duration for non-loopable clips
        if real_dur > 0 and not is_loopable:
            avail = max(1.0 / fps, real_dur - max(0.0, trim_in_sec))
            duration_sec = min(float(duration_sec), avail)
        elif is_loopable and real_dur > 0 and float(duration_sec) > real_dur:
            meta_dict["loop"] = True

        start_frame = sec_to_frames(start_sec, fps)
        dur_frames = max(1, sec_to_frames(duration_sec, fps))
        end_frame = start_frame + dur_frames
        snapped_start = frames_to_sec(start_frame, fps)
        snapped_end = frames_to_sec(end_frame, fps)

        # Prevent same-track collision (Editroom pitfall: clips swallowing adjacent clips)
        for existing in sorted(track.clips, key=lambda c: c.start_frame):
            if start_frame < existing.end_frame and end_frame > existing.start_frame:
                # Auto-shift start_frame to existing.end_frame if overlap is within small boundary,
                # or trim end_frame cleanly if placed before existing.
                if start_frame >= existing.start_frame:
                    start_frame = existing.end_frame
                    end_frame = start_frame + dur_frames
                    snapped_start = frames_to_sec(start_frame, fps)
                    snapped_end = frames_to_sec(end_frame, fps)
                else:
                    end_frame = existing.start_frame
                    if end_frame <= start_frame:
                        raise ValueError(
                            f"轨道 {track_id} 在 [{snapped_start:.3f}s, {snapped_end:.3f}s] 与片段 {existing.id} 冲突"
                        )
                    snapped_end = frames_to_sec(end_frame, fps)

        if isinstance(rect, dict):
            norm_rect = NormalizedRect(**rect)
        elif rect is None:
            norm_rect = NormalizedRect()
        else:
            norm_rect = rect

        # Clamp normalized coordinates to safe visible bounds [-0.5, 0.5]
        norm_rect.x = max(-0.5, min(0.5, float(norm_rect.x)))
        norm_rect.y = max(-0.5, min(0.5, float(norm_rect.y)))
        norm_rect.width = max(0.05, min(1.0, float(norm_rect.width)))
        norm_rect.height = max(0.05, min(1.0, float(norm_rect.height)))

        clip_id = f"clip_{uuid.uuid4().hex[:8]}"
        clip = TimelineClip(
            id=clip_id,
            track_id=track_id,
            name=name,
            media_type=media_type,  # type: ignore[arg-type]
            source_path=str(Path(source_path).resolve()) if source_path and Path(source_path).exists() else source_path,
            source_duration_sec=real_dur,
            trim_in_sec=max(0.0, round(trim_in_sec, 4)),
            start_sec=snapped_start,
            end_sec=snapped_end,
            start_frame=start_frame,
            end_frame=end_frame,
            rect=norm_rect,
            muted=muted or (separate_audio and track.kind == "video"),
            volume=volume,
            label=label,
            metadata=meta_dict,
        )
        track.clips.append(clip)
        track.clips.sort(key=lambda c: c.start_frame)

        # Optionally extract clean audio onto A1 to prevent multi-cursor audio dropouts
        if separate_audio and track.kind == "video" and has_audio and source_path and Path(source_path).exists():
            self.extract_audio_to_a1(project, clip)

        self.save_project(project)
        return clip

    def _history_path(self, project: TimelineProject) -> Path:
        return Path(project.workspace_dir) / "history.json"

    def _push_history(self, project: TimelineProject) -> None:
        hp = self._history_path(project)
        data = {"undo": [], "redo": []}
        if hp.exists():
            try:
                data = json.loads(hp.read_text(encoding="utf-8"))
            except Exception:
                data = {"undo": [], "redo": []}
        data["undo"].append(project.model_dump())
        data["undo"] = data["undo"][-25:]
        data["redo"] = []
        hp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

    def undo(self, project: TimelineProject) -> TimelineProject:
        hp = self._history_path(project)
        if not hp.exists():
            return project
        data = json.loads(hp.read_text(encoding="utf-8"))
        if not data.get("undo"):
            return project
        prev = data["undo"].pop()
        data.setdefault("redo", []).append(project.model_dump())
        hp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        restored = TimelineProject(**prev)
        self.save_project(restored)
        return restored

    def redo(self, project: TimelineProject) -> TimelineProject:
        hp = self._history_path(project)
        if not hp.exists():
            return project
        data = json.loads(hp.read_text(encoding="utf-8"))
        if not data.get("redo"):
            return project
        nxt = data["redo"].pop()
        data.setdefault("undo", []).append(project.model_dump())
        hp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        restored = TimelineProject(**nxt)
        self.save_project(restored)
        return restored

    def update_clip(
        self,
        project: TimelineProject,
        clip_id: str,
        updates: dict[str, Any],
    ) -> TimelineClip:
        """Update clip position, duration, normalized coordinates, mute, volume, or label with frame-snap guards."""
        target_track: Track | None = None
        target_clip: TimelineClip | None = None
        for tr in project.tracks:
            for cl in tr.clips:
                if cl.id == clip_id:
                    target_track = tr
                    target_clip = cl
                    break
            if target_clip:
                break
        if not target_clip or not target_track:
            raise ValueError(f"未找到片段 ID: {clip_id}")
        if target_track.locked:
            raise ValueError(f"轨道 {target_track.id} 已锁定，无法修改片段")

        if "track_id" in updates and updates["track_id"] and updates["track_id"] != target_track.id:
            dest_check = self._get_track(project, str(updates["track_id"]))
            if dest_check.kind != target_track.kind:
                raise ValueError(f"不能将 {target_track.kind} 片段移动到 {dest_check.kind} 轨道 ({dest_check.id})")
            if dest_check.locked:
                raise ValueError(f"目标轨道 {dest_check.id} 已锁定")

        self._push_history(project)

        fps = project.fps
        old_sf = target_clip.start_frame
        old_ef = target_clip.end_frame
        old_trim = float(target_clip.trim_in_sec)

        is_loopable = bool(
            (target_clip.metadata or {}).get("loop")
            or target_clip.media_type == "image"
            or target_clip.track_id == "A3"
        )

        # Guard left-edge trim from causing A/V drift when requested trim_in_sec < 0
        req_start = updates.get("start_sec")
        req_dur = updates.get("duration_sec")
        req_trim = updates.get("trim_in_sec")
        if req_trim is not None and float(req_trim) < 0.0 and req_start is not None and req_dur is not None:
            excess = -float(req_trim)
            req_trim = 0.0
            req_start = float(req_start) + excess
            req_dur = max(1.0 / fps, float(req_dur) - excess)

        if req_trim is not None:
            new_trim = max(0.0, float(req_trim))
            if target_clip.source_duration_sec > 0 and not is_loopable:
                max_trim = max(0.0, target_clip.source_duration_sec - 1.0 / fps)
                new_trim = min(new_trim, max_trim)
            target_clip.trim_in_sec = round(new_trim, 4)

        dur = target_clip.end_sec - target_clip.start_sec
        if req_dur is not None:
            dur = max(1.0 / fps, float(req_dur))
            if target_clip.source_duration_sec > 0 and not is_loopable:
                avail = max(1.0 / fps, target_clip.source_duration_sec - target_clip.trim_in_sec)
                dur = min(dur, avail)
        if req_start is not None:
            sf = sec_to_frames(max(0.0, float(req_start)), fps)
        else:
            sf = target_clip.start_frame
        dur_frames = max(1, sec_to_frames(dur, fps))
        ef = sf + dur_frames

        # Resolve target track and prevent same-track clip overlap on time changes
        dest_track = (
            self._get_track(project, str(updates["track_id"]))
            if ("track_id" in updates and updates["track_id"] and updates["track_id"] != target_track.id)
            else target_track
        )
        time_changed = (sf != old_sf) or (ef != old_ef) or (dest_track.id != target_track.id)
        if time_changed:
            others = sorted([c for c in dest_track.clips if c.id != target_clip.id], key=lambda c: c.start_frame)
            for other in others:
                if sf < other.end_frame and ef > other.start_frame:
                    if sf >= other.start_frame:
                        sf = other.end_frame
                        ef = sf + dur_frames
                    else:
                        if other.start_frame > sf:
                            ef = other.start_frame
                        else:
                            sf = other.end_frame
                            ef = sf + dur_frames

        target_clip.start_frame = sf
        target_clip.end_frame = max(sf + 1, ef)
        target_clip.start_sec = frames_to_sec(target_clip.start_frame, fps)
        target_clip.end_sec = frames_to_sec(target_clip.end_frame, fps)

        # Keep companion A1 audio clip locked in sync when moving/trimming a V1 speaker clip
        if target_track.id == "V1" and dest_track.id == "V1" and (sf != old_sf or ef != old_ef or abs(target_clip.trim_in_sec - old_trim) > 1e-4):
            a1_tr = next((t for t in project.tracks if t.id == "A1"), None)
            if a1_tr and not a1_tr.locked:
                for a_cl in a1_tr.clips:
                    if abs(a_cl.start_frame - old_sf) <= 2 and abs(a_cl.end_frame - old_ef) <= 2:
                        a_cl.start_frame = target_clip.start_frame
                        a_cl.end_frame = target_clip.end_frame
                        a_cl.start_sec = target_clip.start_sec
                        a_cl.end_sec = target_clip.end_sec
                        a_cl.trim_in_sec = max(0.0, round(a_cl.trim_in_sec + (target_clip.trim_in_sec - old_trim), 4))
                        a1_tr.clips.sort(key=lambda c: c.start_frame)
                        break

        for coord, lo, hi in (("x", -0.5, 0.5), ("y", -0.5, 0.5), ("width", 0.05, 1.0), ("height", 0.05, 1.0)):
            if coord in updates and updates[coord] is not None:
                setattr(target_clip.rect, coord, max(lo, min(hi, float(updates[coord]))))
        if "muted" in updates and updates["muted"] is not None:
            target_clip.muted = bool(updates["muted"])
        if "volume" in updates and updates["volume"] is not None:
            target_clip.volume = max(0.0, min(2.0, float(updates["volume"])))
        if "label" in updates and updates["label"] is not None:
            target_clip.label = str(updates["label"])
        if "name" in updates and updates["name"] is not None:
            target_clip.name = str(updates["name"])
        if "text" in updates and updates["text"] is not None:
            txt_val = str(updates["text"]).strip()
            target_clip.metadata["text"] = txt_val
            if target_clip.track_id in ("V3", "V4"):
                target_clip.name = txt_val[:22] or target_clip.name
                target_clip.label = txt_val[:18] or target_clip.label
        if "title" in updates and updates["title"] is not None:
            ttl_val = str(updates["title"]).strip()
            target_clip.metadata["title"] = ttl_val
            if ttl_val:
                target_clip.name = ttl_val[:24]
        if "metadata" in updates and isinstance(updates["metadata"], dict):
            target_clip.metadata.update(updates["metadata"])

        if dest_track.id != target_track.id:
            target_track.clips = [c for c in target_track.clips if c.id != target_clip.id]
            target_clip.track_id = dest_track.id
            dest_track.clips.append(target_clip)
            dest_track.clips.sort(key=lambda c: c.start_frame)
        else:
            target_track.clips.sort(key=lambda c: c.start_frame)
        self.save_project(project)
        return target_clip

    def update_track(
        self,
        project: TimelineProject,
        track_id: str,
        *,
        muted: bool | None = None,
        locked: bool | None = None,
    ) -> Track:
        tr = self._get_track(project, track_id)
        if muted is not None:
            tr.muted = bool(muted)
        if locked is not None:
            tr.locked = bool(locked)
        self.save_project(project)
        return tr

    def split_clip(
        self,
        project: TimelineProject,
        clip_id: str,
        split_sec: float,
    ) -> tuple[TimelineClip, TimelineClip]:
        """Split a clip at exact integer frame boundary with zero 1-frame gap (syncing linked V1/A1)."""
        fps = project.fps
        found_tr: Track | None = None
        found_idx = -1
        found_cl: TimelineClip | None = None
        for tr in project.tracks:
            for idx, cl in enumerate(tr.clips):
                if cl.id == clip_id:
                    found_tr, found_idx, found_cl = tr, idx, cl
                    break
            if found_cl is not None:
                break
        if found_cl is None or found_tr is None:
            raise ValueError(f"未找到片段 ID: {clip_id}")
        if found_tr.locked:
            raise ValueError(f"轨道 {found_tr.id} 已锁定，无法切分")

        split_f = sec_to_frames(split_sec, fps)
        if split_f <= found_cl.start_frame or split_f >= found_cl.end_frame:
            raise ValueError("切点必须位于片段内部时间范围内")

        self._push_history(project)

        def _do_split(tr: Track, idx: int, cl: TimelineClip) -> tuple[TimelineClip, TimelineClip]:
            split_t = frames_to_sec(split_f, fps)
            left_dur = split_t - cl.start_sec
            right_clip = cl.model_copy(deep=True)
            right_clip.id = f"clip_{uuid.uuid4().hex[:8]}"
            right_clip.name = f"{cl.name} (右段)"
            right_clip.trim_in_sec = round(cl.trim_in_sec + left_dur, 4)
            right_clip.start_frame = split_f
            right_clip.start_sec = split_t

            cl.end_frame = split_f
            cl.end_sec = split_t
            tr.clips.insert(idx + 1, right_clip)
            return cl, right_clip

        left_c, right_c = _do_split(found_tr, found_idx, found_cl)

        # Keep V1 and A1 synchronized when splitting primary presenter track
        if found_tr.id in ("V1", "A1"):
            companion_id = "A1" if found_tr.id == "V1" else "V1"
            comp_tr = next((t for t in project.tracks if t.id == companion_id), None)
            if comp_tr and not comp_tr.locked:
                for c_idx, c_cl in enumerate(comp_tr.clips):
                    if c_cl.start_frame < split_f < c_cl.end_frame:
                        _do_split(comp_tr, c_idx, c_cl)
                        break

        self.save_project(project)
        return left_c, right_c

    def delete_clip(self, project: TimelineProject, clip_id: str, ripple: bool = False) -> bool:
        fps = project.fps
        target_tr: Track | None = None
        removed: TimelineClip | None = None
        for tr in project.tracks:
            cand = next((c for c in tr.clips if c.id == clip_id), None)
            if cand is not None:
                target_tr = tr
                removed = cand
                break
        if removed is None or target_tr is None:
            return False
        if target_tr.locked:
            raise ValueError(f"轨道 {target_tr.id} 已锁定，无法删除片段")

        self._push_history(project)
        target_tr.clips = [c for c in target_tr.clips if c.id != clip_id]

        # When deleting V1 with ripple, synchronize linked A1 and ripple downstream unlocked tracks
        if ripple:
            gap_frames = max(0, removed.end_frame - removed.start_frame)
            if gap_frames > 0:
                ripple_tracks = [target_tr]
                if target_tr.id == "V1":
                    for tr in project.tracks:
                        if tr.id in ("A1", "V2", "V3", "V4", "A2") and not tr.locked:
                            # Remove A1 clip occupying the exact same span as deleted V1 clip
                            if tr.id == "A1":
                                tr.clips = [
                                    c for c in tr.clips
                                    if not (abs(c.start_frame - removed.start_frame) <= 2 and abs(c.end_frame - removed.end_frame) <= 2)
                                ]
                            ripple_tracks.append(tr)
                for rtr in ripple_tracks:
                    for cl in rtr.clips:
                        if cl.start_frame >= removed.end_frame:
                            cl.start_frame = max(0, cl.start_frame - gap_frames)
                            cl.end_frame = max(cl.start_frame + 1, cl.end_frame - gap_frames)
                            cl.start_sec = frames_to_sec(cl.start_frame, fps)
                            cl.end_sec = frames_to_sec(cl.end_frame, fps)
                    rtr.clips.sort(key=lambda c: c.start_frame)

        self.save_project(project)
        return True

    def extract_audio_to_a1(self, project: TimelineProject, clip: TimelineClip) -> TimelineClip:
        """Extract clean 48kHz stereo WAV from a video clip onto track A1 with 15ms edge fades."""
        out_wav = Path(project.workspace_dir) / "audio_extracted" / f"{clip.id}.wav"
        dur = max(0.05, clip.end_sec - clip.start_sec)
        fade = min(0.015, dur / 4.0)
        af = f"afade=t=in:st=0:d={fade:.4f},afade=t=out:st={max(0.0, dur - fade):.4f}:d={fade:.4f}"
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-v",
                "error",
                "-ss",
                f"{clip.trim_in_sec:.4f}",
                "-t",
                f"{dur:.4f}",
                "-i",
                clip.source_path,
                "-vn",
                "-af",
                af,
                "-ar",
                "48000",
                "-ac",
                "2",
                "-c:a",
                "pcm_s16le",
                str(out_wav),
            ],
            check=True,
        )
        clip.muted = True
        a1 = self._get_track(project, "A1")
        aclip = TimelineClip(
            id=f"aud_{clip.id}",
            track_id="A1",
            name=f"{clip.name} (分离音轨)",
            media_type="audio",
            source_path=str(out_wav),
            source_duration_sec=dur,
            trim_in_sec=0.0,
            start_sec=clip.start_sec,
            end_sec=clip.end_sec,
            start_frame=clip.start_frame,
            end_frame=clip.end_frame,
            muted=False,
            volume=clip.volume,
            metadata={"linked_video_clip": clip.id},
        )
        a1.clips.append(aclip)
        a1.clips.sort(key=lambda c: c.start_frame)
        return aclip

    def apply_transition(
        self,
        project: TimelineProject,
        track_id: str,
        clip_a_id: str,
        clip_b_id: str,
        kind: str = "crossfade",
        duration_frames: int = 8,
    ) -> dict[str, Any]:
        """Snap clip_a.end_frame == clip_b.start_frame so transition never throws 'Nothing ends where this clip starts'."""
        track = self._get_track(project, track_id)
        clip_a = next((c for c in track.clips if c.id == clip_a_id), None)
        clip_b = next((c for c in track.clips if c.id == clip_b_id), None)
        if not clip_a or not clip_b:
            raise ValueError("找不到指定的相邻片段")

        if clip_a.end_frame != clip_b.start_frame:
            # Snap clip_b start to clip_a end preserving clip_b duration
            dur_f = max(1, clip_b.end_frame - clip_b.start_frame)
            clip_b.start_frame = clip_a.end_frame
            clip_b.end_frame = clip_b.start_frame + dur_f
            clip_b.start_sec = frames_to_sec(clip_b.start_frame, project.fps)
            clip_b.end_sec = frames_to_sec(clip_b.end_frame, project.fps)

        clip_b.transition_in = TransitionSpec(
            kind=kind,  # type: ignore[arg-type]
            duration_frames=max(0, int(duration_frames)),
        )
        self.save_project(project)
        return {
            "snapped_boundary_frame": clip_a.end_frame,
            "snapped_boundary_sec": clip_a.end_sec,
            "transition": clip_b.transition_in.model_dump(),
        }

    def create_split_comparison(
        self,
        left_video: str,
        right_video: str,
        title: str = "原片 vs AI 成片对比",
        left_label: str = "原片 BEFORE",
        right_label: str = "成片 AFTER",
        mute_left: bool = True,
        mute_right: bool = False,
        orientation: str = "horizontal",
        fps: int = 30,
        width: int = 1920,
        height: int = 1080,
    ) -> TimelineProject:
        """Build an Editroom-style split comparison project using normalized [-0.25, +0.25] coords."""
        proj = self.create_project(
            name=title,
            width=width,
            height=height,
            fps=fps,
            style_preset="cyber_desk",
        )
        l_info = probe_media_real_duration(left_video)
        r_info = probe_media_real_duration(right_video)
        dur = snap_time_to_frame(min(l_info.duration, r_info.duration), fps)

        if orientation == "vertical":
            l_rect = NormalizedRect(x=0.0, y=-0.25, width=1.0, height=0.5)
            r_rect = NormalizedRect(x=0.0, y=0.25, width=1.0, height=0.5)
        else:
            l_rect = NormalizedRect(x=-0.25, y=0.0, width=0.5, height=1.0)
            r_rect = NormalizedRect(x=0.25, y=0.0, width=0.5, height=1.0)

        self.add_clip(
            proj,
            "V1",
            name=left_label,
            source_path=left_video,
            start_sec=0.0,
            duration_sec=dur,
            rect=l_rect,
            muted=mute_left,
            label=left_label,
            separate_audio=(not mute_left),
        )
        self.add_clip(
            proj,
            "V2",
            name=right_label,
            source_path=right_video,
            start_sec=0.0,
            duration_sec=dur,
            rect=r_rect,
            muted=mute_right,
            label=right_label,
            separate_audio=(not mute_right),
        )
        self.add_clip(
            proj,
            "V3",
            name=title,
            media_type="title",
            start_sec=0.0,
            duration_sec=dur,
            rect=NormalizedRect(x=0.0, y=-0.42, width=0.8, height=0.12),
            label=title,
        )
        self.save_project(proj)
        return proj


def _fmt_ass_time(sec: float) -> str:
    total_cs = max(0, int(round(float(sec) * 100.0)))
    h = total_cs // 360000
    rem = total_cs % 360000
    m = rem // 6000
    rem = rem % 6000
    sec_i = rem // 100
    cs = rem % 100
    return f"{h}:{m:02d}:{sec_i:02d}.{cs:02d}"


def _esc_ass_text(txt: str) -> str:
    s = (txt or "").replace("\r\n", "\n").replace("\r", "\n")
    # Escape braces and backslashes safely for libass without breaking line breaks
    s = s.replace("\\", "＼").replace("{", "\\{").replace("}", "\\}").replace("\n", "\\N")
    return s.strip()


def _write_project_ass_overlays(project: TimelineProject, ass_path: Path) -> bool:
    """Build an ASS overlay file containing V4 subtitles and V3 title/sticker callouts for WYSIWYG FFmpeg export."""
    W, H = project.width, project.height
    events: list[str] = []

    for tid in ("V4", "V3"):
        tr = next((t for t in project.tracks if t.id == tid), None)
        if not tr or tr.muted:
            continue
        for cl in tr.clips:
            if cl.muted:
                continue
            text = str((cl.metadata or {}).get("text") or cl.label or cl.name or "").strip()
            if not text:
                continue
            if tid == "V4" or (cl.metadata or {}).get("kind") == "subtitle":
                style = "Sub"
                pos_tag = ""
            elif cl.media_type == "sticker":
                style = "Sticker"
                px = int(round((cl.rect.x + 0.5) * W))
                py = int(round((cl.rect.y + 0.5) * H))
                pos_tag = f"{{\\pos({px},{py})}}"
            elif cl.media_type == "title":
                style = "Title"
                px = int(round((cl.rect.x + 0.5) * W))
                py = int(round((cl.rect.y + 0.5) * H))
                pos_tag = f"{{\\pos({px},{py})}}"
            else:
                continue
            events.append(
                f"Dialogue: 0,{_fmt_ass_time(cl.start_sec)},{_fmt_ass_time(cl.end_sec)},{style},,0,0,0,,{pos_tag}{_esc_ass_text(text)}"
            )

    if not events:
        return False

    sub_size = max(28, int(round(H * 0.044)))
    title_size = max(32, int(round(H * 0.052)))
    sticker_size = max(26, int(round(H * 0.036)))
    cjk_font = "Microsoft YaHei" if os.name == "nt" else ("PingFang SC" if sys.platform == "darwin" else "Noto Sans CJK SC")
    ass_content = (
        "[Script Info]\n"
        "ScriptType: v4.00+\n"
        f"PlayResX: {W}\n"
        f"PlayResY: {H}\n"
        "ScaledBorderAndShadow: yes\n\n"
        "[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
        f"Style: Sub,{cjk_font},{sub_size},&H00FFFFFF,&H0000FFFF,&H00121418,&H96000000,-1,0,0,0,100,100,0,0,1,3,1,2,48,48,{int(H * 0.055)},1\n"
        f"Style: Title,{cjk_font},{title_size},&H0018C5F5,&H00FFFFFF,&H00121418,&H80000000,-1,0,0,0,100,100,1,0,1,4,2,5,32,32,32,1\n"
        f"Style: Sticker,{cjk_font},{sticker_size},&H00FFFFFF,&H0000FFFF,&H003B22E1,&HC03B22E1,-1,0,0,0,100,100,1,-3,3,8,0,5,24,24,24,1\n\n"
        "[Events]\n"
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
        + "\n".join(events)
        + "\n"
    )
    ass_path.write_text(ass_content, encoding="utf-8")
    return True


def _esc_ffmpeg_filter_path(p: Path) -> str:
    s = p.resolve().as_posix().replace("\\", "/")
    # Escape characters special to FFmpeg filtergraph single-quoted arguments
    return (
        s.replace("\\", "\\\\")
        .replace(":", "\\:")
        .replace("'", "'\\\\\\''")
        .replace("[", "\\[")
        .replace("]", "\\]")
    )


def render_multitrack_ffmpeg(project: TimelineProject, out_mp4: str | Path) -> Path:
    """Render a multi-track TimelineProject (V1/V2 normalized rects + transitions + V3/V4 ASS overlays + separated audio) via FFmpeg."""
    out_path = Path(out_mp4).resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fps = project.fps
    W, H = project.width, project.height
    total_dur = max(0.5, project.duration_sec)

    video_clips: list[TimelineClip] = []
    for tid in ("V1", "V2", "V3"):
        tr = next((t for t in project.tracks if t.id == tid), None)
        if tr and not tr.muted:
            video_clips.extend([c for c in tr.clips if c.media_type in ("video", "image", "motion") and c.source_path and Path(c.source_path).exists()])

    # Materialize synthesized A2 SFX & procedural A3 BGM clips so FFmpeg export preserves them
    synth_dir = Path(project.workspace_dir) / "export_audio_cache"
    sfx_bank: dict[str, Path] | None = None

    audio_clips: list[tuple[TimelineClip, str, bool]] = []  # (clip, resolved_path, should_loop)
    has_a1_audio = False
    for tid in ("A1", "A2", "A3"):
        tr = next((t for t in project.tracks if t.id == tid), None)
        if not tr or tr.muted:
            continue
        for cl in tr.clips:
            if cl.muted or cl.volume <= 0.001:
                continue
            src_p = cl.source_path if (cl.source_path and Path(cl.source_path).exists()) else ""
            if not src_p and tid == "A2":
                sfx_id = str((cl.metadata or {}).get("sfx_id") or cl.label or "").strip()
                if sfx_id and sfx_id.lower() != "none":
                    try:
                        if sfx_bank is None:
                            from .audio_fx import generate_pro_sfx_bank
                            sfx_bank = generate_pro_sfx_bank(synth_dir / "sfx")
                        cand = sfx_bank.get(sfx_id) or sfx_bank.get("pop")
                        if cand and cand.exists():
                            src_p = str(cand)
                    except Exception:
                        pass
            elif not src_p and tid == "A3":
                mood = str((cl.metadata or {}).get("bgm_mood") or cl.label or "").strip()
                if mood:
                    try:
                        from .audio_fx import generate_procedural_bgm
                        bgm_wav = synth_dir / f"bgm_{mood}.wav"
                        if not bgm_wav.exists():
                            generate_procedural_bgm(mood, bgm_wav, duration_sec=min(60.0, max(12.0, total_dur)))
                        if bgm_wav.exists():
                            src_p = str(bgm_wav)
                    except Exception:
                        pass
            if src_p and Path(src_p).exists():
                if tid == "A1":
                    has_a1_audio = True
                should_loop = bool(tid == "A3" or (cl.metadata or {}).get("loop"))
                audio_clips.append((cl, src_p, should_loop))

    # Fallback: include non-muted video clip audio whenever A1 has NO audio (even if A3 BGM is present!)
    if not has_a1_audio:
        a1_tr = next((t for t in project.tracks if t.id == "A1"), None)
        a1_explicitly_muted = bool(a1_tr and a1_tr.muted)
        if not a1_explicitly_muted:
            for vc in video_clips:
                if not vc.muted:
                    try:
                        info = probe_media_real_duration(vc.source_path)
                        if info.has_audio:
                            audio_clips.append((vc, vc.source_path, False))
                    except Exception:
                        pass

    inputs = ["-f", "lavfi", "-t", f"{total_dur:.3f}", "-i", f"color=c=#090A0D:s={W}x{H}:r={fps}"]
    filter_parts: list[str] = []
    last_v = "[0:v]"
    idx = 1

    for vc in video_clips:
        dur = max(0.05, vc.end_sec - vc.start_sec)
        if vc.media_type == "image":
            inputs.extend(["-loop", "1", "-t", f"{dur:.3f}", "-i", vc.source_path])
        else:
            needs_loop = bool(
                (vc.metadata or {}).get("loop")
                or (vc.source_duration_sec > 0 and dur > max(0.1, vc.source_duration_sec - vc.trim_in_sec) + 0.05)
            )
            if needs_loop:
                inputs.extend(["-stream_loop", "-1", "-ss", f"{vc.trim_in_sec:.3f}", "-t", f"{dur:.3f}", "-i", vc.source_path])
            else:
                inputs.extend(["-ss", f"{vc.trim_in_sec:.3f}", "-t", f"{dur:.3f}", "-i", vc.source_path])

        pw = max(2, int(round(vc.rect.width * W)) // 2 * 2)
        ph = max(2, int(round(vc.rect.height * H)) // 2 * 2)
        # Convert normalized center [-0.5..0.5] to FFmpeg top-left x, y
        px = int(round((vc.rect.x + 0.5) * W - pw / 2.0))
        py = int(round((vc.rect.y + 0.5) * H - ph / 2.0))

        # Apply clip transition_in alpha fade AFTER resetting PTS to 0 so trimmed clips fade properly
        trans_filter = ""
        if vc.transition_in and vc.transition_in.kind != "none" and vc.transition_in.duration_frames > 0:
            tdur = min(dur * 0.45, max(0.08, vc.transition_in.duration_frames / max(1, fps)))
            trans_filter = f",setpts=PTS-STARTPTS,format=rgba,fade=t=in:st=0:d={tdur:.3f}:alpha=1,setpts=PTS+{vc.start_sec:.3f}/TB"
        else:
            trans_filter = f",setpts=PTS-STARTPTS+{vc.start_sec:.3f}/TB"

        v_lbl = f"[vclip{idx}]"
        out_lbl = f"[vstage{idx}]"
        filter_parts.append(
            f"[{idx}:v]scale={pw}:{ph}:force_original_aspect_ratio=decrease,"
            f"pad={pw}:{ph}:(ow-iw)/2:(oh-ih)/2:color=#090A0D,"
            f"setsar=1{trans_filter}{v_lbl};"
            f"{last_v}{v_lbl}overlay=x={px}:y={py}:enable='between(t,{vc.start_sec:.3f},{vc.end_sec:.3f})'{out_lbl}"
        )
        last_v = out_lbl
        idx += 1

    # Burn V4 subtitles & V3 stickers/titles via libass when present
    ass_path = out_path.with_suffix(".overlays.ass")
    has_ass = _write_project_ass_overlays(project, ass_path)
    if has_ass:
        filter_parts.append(f"{last_v}ass='{_esc_ffmpeg_filter_path(ass_path)}',format=yuv420p[vfinal]")
    else:
        filter_parts.append(f"{last_v}format=yuv420p[vfinal]")

    audio_map: list[str] = []
    if audio_clips:
        mix_labels: list[str] = []
        for ac, src_p, should_loop in audio_clips:
            dur = max(0.05, ac.end_sec - ac.start_sec)
            if should_loop:
                inputs.extend(["-stream_loop", "-1", "-ss", f"{ac.trim_in_sec:.3f}", "-t", f"{dur:.3f}", "-i", src_p])
            else:
                inputs.extend(["-ss", f"{ac.trim_in_sec:.3f}", "-t", f"{dur:.3f}", "-i", src_p])
            delay_ms = max(0, int(round(ac.start_sec * 1000)))
            albl = f"[ac{idx}]"
            filter_parts.append(
                f"[{idx}:a]aformat=sample_rates=48000:channel_layouts=stereo,"
                f"volume={ac.volume:.3f},adelay={delay_ms}|{delay_ms}{albl}"
            )
            mix_labels.append(albl)
            idx += 1
        filter_parts.append(
            f"{''.join(mix_labels)}amix=inputs={len(mix_labels)}:duration=longest:normalize=0,alimiter=limit=0.95[afinal]"
        )
        audio_map = ["-map", "[afinal]", "-c:a", "aac", "-b:a", "192k"]
    else:
        inputs.extend(["-f", "lavfi", "-t", f"{total_dur:.3f}", "-i", "anullsrc=r=48000:cl=stereo"])
        filter_parts.append(f"[{idx}:a]anull[afinal]")
        audio_map = ["-map", "[afinal]", "-c:a", "aac", "-b:a", "128k"]

    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-v",
            "error",
            *inputs,
            "-filter_complex",
            ";".join(filter_parts),
            "-map",
            "[vfinal]",
            *audio_map,
            "-t",
            f"{total_dur:.3f}",
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "18",
            "-pix_fmt",
            "yuv420p",
            str(out_path),
        ],
        check=True,
    )
    return out_path


def _render_edited_v1_and_a1_for_remotion(
    project: TimelineProject,
    v1_clips: list[TimelineClip],
    a1_clips: list[TimelineClip],
) -> tuple[str, str, bool, bool]:
    """If V1 or A1 has been split/trimmed/deleted in the NLE, stitch ONLY the surviving edited cuts
    via FFmpeg (preserving timeline gaps so V1 stays 100% locked to A1 adelay!) so Remotion renders
    the exact edited presenter video (preserving alpha if present) + dry vocal.
    Returns (speaker_src, audio_src, has_real_alpha, was_restitched).
    """
    from .matting import _probe_has_alpha

    valid_v1 = [c for c in sorted(v1_clips, key=lambda x: x.start_sec) if c.source_path and Path(c.source_path).exists()]
    valid_a1 = [c for c in sorted(a1_clips, key=lambda x: x.start_sec) if c.source_path and Path(c.source_path).exists() and not c.muted]
    if not valid_v1:
        return "", (valid_a1[0].source_path if valid_a1 else ""), False, False

    first_v1 = valid_v1[0]
    alpha_p = str((first_v1.metadata or {}).get("alpha_video_path") or "")
    candidate_v = alpha_p if (alpha_p and Path(alpha_p).exists()) else first_v1.source_path
    has_real_alpha = bool(candidate_v and Path(candidate_v).exists() and _probe_has_alpha(Path(candidate_v)))
    base_video = candidate_v

    # Detect whether the user actually edited/trimmed/split/shifted V1 or A1
    v1_has_gap = first_v1.start_sec > 0.04 or any(
        (valid_v1[i].start_sec - valid_v1[i - 1].end_sec) > 0.04 for i in range(1, len(valid_v1))
    )
    v1_edited = (
        len(valid_v1) > 1
        or v1_has_gap
        or first_v1.trim_in_sec > 0.05
        or (
            first_v1.source_duration_sec > 0
            and abs((first_v1.end_sec - first_v1.start_sec) - first_v1.source_duration_sec) > 0.18
        )
    )
    a1_edited = bool(
        valid_a1
        and (
            len(valid_a1) > 1
            or valid_a1[0].start_sec > 0.04
            or valid_a1[0].trim_in_sec > 0.05
            or (
                valid_a1[0].source_duration_sec > 0
                and abs((valid_a1[0].end_sec - valid_a1[0].start_sec) - valid_a1[0].source_duration_sec) > 0.18
            )
        )
    )

    sync_dir = Path(project.workspace_dir) / "synced_remotion"
    sync_dir.mkdir(parents=True, exist_ok=True)
    was_restitched = False

    out_speaker = base_video
    if v1_edited:
        try:
            v_info = probe_media_real_duration(base_video)
            vw = max(2, int(v_info.width) // 2 * 2)
            vh = max(2, int(v_info.height) // 2 * 2)
        except Exception:
            vw, vh = max(2, project.width // 2 * 2), max(2, project.height // 2 * 2)

        seg_files: list[Path] = []
        ext = ".webm" if has_real_alpha else ".mp4"
        cursor = 0.0
        gap_idx = 0

        def _make_gap_segment(gap_dur: float) -> Path:
            nonlocal gap_idx
            gap_idx += 1
            gap_out = sync_dir / f"v1_gap_{gap_idx}{ext}"
            if has_real_alpha:
                subprocess.run(
                    [
                        "ffmpeg", "-y", "-v", "error",
                        "-f", "lavfi", "-t", f"{gap_dur:.3f}",
                        "-i", f"color=c=black@0.0:s={vw}x{vh}:r={project.fps},format=yuva420p",
                        "-an", "-c:v", "libvpx-vp9", "-pix_fmt", "yuva420p",
                        "-deadline", "realtime", "-cpu-used", "6", "-auto-alt-ref", "0",
                        str(gap_out),
                    ],
                    check=True,
                )
            else:
                subprocess.run(
                    [
                        "ffmpeg", "-y", "-v", "error",
                        "-f", "lavfi", "-t", f"{gap_dur:.3f}",
                        "-i", f"color=c=black:s={vw}x{vh}:r={project.fps}",
                        "-an", "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p",
                        "-r", str(project.fps),
                        str(gap_out),
                    ],
                    check=True,
                )
            return gap_out

        for idx, cl in enumerate(valid_v1):
            gap_dur = cl.start_sec - cursor
            if gap_dur > 0.04:
                seg_files.append(_make_gap_segment(gap_dur))
                cursor = cl.start_sec

            src_alpha = str((cl.metadata or {}).get("alpha_video_path") or "")
            src_p = src_alpha if (has_real_alpha and src_alpha and Path(src_alpha).exists()) else cl.source_path
            seg_out = sync_dir / f"v1_cut_{idx}{ext}"
            dur = max(0.1, cl.end_sec - cl.start_sec)
            # Only force libvpx-vp9 input decoder for .webm files (never .mov / ProRes / mp4!)
            dec_args = ["-c:v", "libvpx-vp9"] if str(src_p).lower().endswith(".webm") else []
            if has_real_alpha:
                cmd = [
                    "ffmpeg", "-y", "-v", "error",
                    "-ss", f"{max(0.0, cl.trim_in_sec):.3f}", "-t", f"{dur:.3f}",
                    *dec_args, "-i", src_p, "-an",
                    "-vf", f"scale={vw}:{vh}:force_original_aspect_ratio=decrease,pad={vw}:{vh}:(ow-iw)/2:(oh-ih)/2:color=black@0.0,format=yuva420p",
                    "-c:v", "libvpx-vp9", "-pix_fmt", "yuva420p", "-deadline", "realtime", "-cpu-used", "6", "-auto-alt-ref", "0",
                    "-r", str(project.fps),
                    str(seg_out),
                ]
            else:
                cmd = [
                    "ffmpeg", "-y", "-v", "error",
                    "-ss", f"{max(0.0, cl.trim_in_sec):.3f}", "-t", f"{dur:.3f}",
                    "-i", src_p, "-an",
                    "-vf", f"scale={vw}:{vh}:force_original_aspect_ratio=decrease,pad={vw}:{vh}:(ow-iw)/2:(oh-ih)/2:color=black",
                    "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p", "-r", str(project.fps),
                    str(seg_out),
                ]
            subprocess.run(cmd, check=True)
            seg_files.append(seg_out)
            cursor = max(cursor, cl.end_sec)

        stitched_v = sync_dir / f"speaker_edited_{int(project.duration_sec * 10)}{ext}"
        if len(seg_files) == 1:
            out_speaker = str(seg_files[0])
        else:
            list_txt = sync_dir / "v1_concat.txt"
            list_txt.write_text("\n".join(f"file '{p.resolve().as_posix()}'" for p in seg_files) + "\n", encoding="utf-8")
            if has_real_alpha:
                subprocess.run(
                    [
                        "ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-c:v", "libvpx-vp9", "-i", str(list_txt),
                        "-an", "-c:v", "libvpx-vp9", "-pix_fmt", "yuva420p", "-deadline", "realtime", "-cpu-used", "6", "-auto-alt-ref", "0",
                        str(stitched_v),
                    ],
                    check=True,
                )
            else:
                subprocess.run(
                    [
                        "ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(list_txt),
                        "-an", "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p", "-r", str(project.fps),
                        str(stitched_v),
                    ],
                    check=True,
                )
            out_speaker = str(stitched_v)
        was_restitched = True

    out_audio = valid_a1[0].source_path if valid_a1 else ""
    if valid_a1 and (a1_edited or v1_edited):
        # Stitch surviving A1 clips aligned to their exact timeline positions
        aud_inputs: list[str] = []
        aud_filters: list[str] = []
        aud_labels: list[str] = []
        for idx, ac in enumerate(valid_a1):
            dur = max(0.05, ac.end_sec - ac.start_sec)
            aud_inputs.extend(["-ss", f"{max(0.0, ac.trim_in_sec):.3f}", "-t", f"{dur:.3f}", "-i", ac.source_path])
            delay_ms = max(0, int(round(ac.start_sec * 1000)))
            lbl = f"[a{idx}]"
            aud_filters.append(f"[{idx}:a]aformat=sample_rates=48000:channel_layouts=stereo,volume={ac.volume:.3f},adelay={delay_ms}|{delay_ms}{lbl}")
            aud_labels.append(lbl)
        stitched_a = sync_dir / f"vocal_edited_{int(project.duration_sec * 10)}.wav"
        aud_filters.append(f"{''.join(aud_labels)}amix=inputs={len(aud_labels)}:duration=longest:normalize=0,alimiter=limit=0.95[aout]")
        subprocess.run(
            ["ffmpeg", "-y", "-v", "error", *aud_inputs, "-filter_complex", ";".join(aud_filters), "-map", "[aout]", "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", str(stitched_a)],
            check=True,
        )
        out_audio = str(stitched_a)
        was_restitched = True

    return out_speaker, out_audio, has_real_alpha, was_restitched


_PRESERVED_ROW_DATA_KEYS = frozenset({
    "media_src",
    "media_duration_sec",
    "display_style",
    "broll_query",
    "aspect",
    "accent",
    "theme",
    "badge",
    "callout",
    "caption",
    "camera_motion",
    "zoom_target",
    "overlay_mode",
    "items",
    "bars",
    "left",
    "right",
    "left_title",
    "right_title",
    "left_items",
    "right_items",
    "metric_value",
    "metric_label",
    "unit",
    "code_lines",
    "before_lines",
    "after_lines",
    "notifications",
    "steps",
    "tags",
    "cta_text",
})


def sync_project_to_planning_table(
    project: TimelineProject,
    existing_table: Any | None = None,
    *,
    preview_only: bool = False,
) -> dict[str, Any]:
    """Synchronize live multi-track NLE edits (V1/V2/V3/V4/A1/A2/A3 cuts, moves, deletes, mute flags, subtitle edits)
    back into a Remotion-ready VisualPlanningTable + speaker/audio/segments bundle.
    When `preview_only=True`, skips heavy ffmpeg V1/A1 restitching so the live @remotion/player monitor updates in ~3ms.
    """
    from .schema import PlanningRow, VisualPlanningTable

    def _track_obj(tid: str) -> Track | None:
        return next((t for t in project.tracks if t.id == tid), None)

    v1_tr = _track_obj("V1")
    v2_tr = _track_obj("V2")
    v3_tr = _track_obj("V3")
    v4_tr = _track_obj("V4")
    a1_tr = _track_obj("A1")
    a2_tr = _track_obj("A2")
    a3_tr = _track_obj("A3")

    v1_clips = [] if (v1_tr and v1_tr.muted) else (v1_tr.clips if v1_tr else [])
    v2_clips = [] if (v2_tr and v2_tr.muted) else (v2_tr.clips if v2_tr else [])
    v3_clips = [] if (v3_tr and v3_tr.muted) else (v3_tr.clips if v3_tr else [])
    v4_clips = [] if (v4_tr and v4_tr.muted) else (v4_tr.clips if v4_tr else [])
    a1_clips = [] if (a1_tr and a1_tr.muted) else (a1_tr.clips if a1_tr else [])
    a2_clips = [] if (a2_tr and a2_tr.muted) else (a2_tr.clips if a2_tr else [])
    a3_clips = [] if (a3_tr and a3_tr.muted) else (a3_tr.clips if a3_tr else [])

    if preview_only:
        speaker_src = ""
        has_real_alpha = False
        for c in sorted(v1_clips, key=lambda x: x.start_sec):
            if c.muted or not c.source_path:
                continue
            if Path(c.source_path).exists():
                speaker_src = c.source_path
                has_real_alpha = bool((c.metadata or {}).get("has_real_alpha", False))
                break
        audio_src = ""
        for c in sorted(a1_clips, key=lambda x: x.start_sec):
            if not c.muted and c.source_path and Path(c.source_path).exists():
                audio_src = c.source_path
                break
        v1_restitched = False
    else:
        speaker_src, audio_src, has_real_alpha, v1_restitched = _render_edited_v1_and_a1_for_remotion(project, v1_clips, a1_clips)
    total_dur = round(max(2.0, project.duration_sec), 2)

    # Restore table-level metadata persisted when imported from Planning Table
    meta_sidecar: dict[str, Any] = {}
    meta_path = Path(project.workspace_dir) / "planning_meta.json"
    if meta_path.exists():
        try:
            meta_sidecar = json.loads(meta_path.read_text(encoding="utf-8"))
        except Exception:
            meta_sidecar = {}

    # Detect whether user intentionally muted/emptied A1 after having voice audio
    a1_explicitly_silenced = bool(
        (a1_tr and a1_tr.muted)
        or (not a1_clips and bool(meta_sidecar.get("audio_src") or (v1_clips and all(c.muted for c in v1_clips))))
    )
    if a1_explicitly_silenced and not preview_only:
        # Synthesize silent vocal track so render_bridge does not resurrect old raw_speaker_src audio!
        sync_dir = Path(project.workspace_dir) / "synced_remotion"
        sync_dir.mkdir(parents=True, exist_ok=True)
        silent_wav = sync_dir / f"vocal_muted_{int(total_dur * 10)}.wav"
        if not silent_wav.exists():
            subprocess.run(
                [
                    "ffmpeg", "-y", "-v", "error",
                    "-f", "lavfi", "-t", f"{total_dur:.3f}",
                    "-i", "anullsrc=r=48000:cl=stereo",
                    "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le",
                    str(silent_wav),
                ],
                check=True,
            )
        audio_src = str(silent_wav)

    # Honor live A3 BGM track mute / delete / volume / source
    active_a3 = [c for c in a3_clips if not c.muted and c.volume > 0.001]
    if a3_tr is not None:
        if a3_tr.muted or not active_a3:
            synced_bgm_path = ""
            synced_bgm_mood = ""
            synced_bgm_vol = 0.0
        else:
            bclip = active_a3[0]
            synced_bgm_path = bclip.source_path if (bclip.source_path and Path(bclip.source_path).exists()) else ""
            synced_bgm_mood = str((bclip.metadata or {}).get("bgm_mood") or bclip.label or meta_sidecar.get("bgm_mood") or "magazine_funk")
            synced_bgm_vol = max(0.0, min(1.0, float(bclip.volume)))
    else:
        synced_bgm_path = str(getattr(existing_table, "bgm_path", "") or meta_sidecar.get("bgm_path") or "")
        synced_bgm_mood = str(getattr(existing_table, "bgm_mood", "") or meta_sidecar.get("bgm_mood") or "magazine_funk")
        synced_bgm_vol = float(getattr(existing_table, "bgm_volume", meta_sidecar.get("bgm_volume", 0.06)))

    # Build synced subtitle segments directly from live V4 track
    v4_muted = bool(v4_tr and v4_tr.muted)
    segments: list[dict[str, Any]] = []
    for idx, sc in enumerate(sorted(v4_clips, key=lambda c: c.start_sec)):
        if sc.muted:
            continue
        txt = str((sc.metadata or {}).get("text") or sc.label or sc.name or "").strip()
        if not txt:
            continue
        segments.append(
            {
                "id": idx + 1,
                "out_start": round(sc.start_sec, 2),
                "out_end": round(sc.end_sec, 2),
                "text": txt,
            }
        )

    from .director_pro import build_structured_scene_data

    # Reconstruct PlanningRows from edited V2 motion clips (or clean_talk passthrough when V2 muted)
    v1_muted = bool(v1_tr and v1_tr.muted)
    v2_muted = bool(v2_tr and v2_tr.muted)
    source_rows = sorted([c for c in v2_clips if not c.muted], key=lambda c: c.start_sec)
    is_portrait = project.height > project.width
    from .matting import _probe_has_alpha

    spk_exists = bool(speaker_src and Path(speaker_src).exists())
    probed_alpha = bool(spk_exists and _probe_has_alpha(Path(speaker_src)))
    effective_alpha = has_real_alpha or probed_alpha or (
        not spk_exists and not v1_muted and bool(getattr(existing_table, "speaker_has_alpha", False) or meta_sidecar.get("speaker_has_alpha", False))
    )
    rows: list[PlanningRow] = []
    for idx, mc in enumerate(source_rows):
        meta = mc.metadata or {}
        has_v2_media = bool(mc.source_path and Path(mc.source_path).exists())
        # Newly added V2 media clips without component_type default to broll_stage so they render visibly!
        default_comp = "broll_stage" if has_v2_media else "clean_talk"
        comp = str(meta.get("component_type") or default_comp)
        s0 = round(mc.start_sec, 2)
        s1 = round(max(s0 + 0.4, mc.end_sec), 2)
        # Match any overlapping V3 sticker, V4 subtitle, and A2 SFX inside [s0, s1]
        st_match = next((s for s in v3_clips if not s.muted and s.start_sec >= s0 - 0.12 and s.start_sec < s1), None)
        sfx_match = next((a for a in a2_clips if not a.muted and a.start_sec >= s0 - 0.12 and a.start_sec < s1), None)
        sub_texts = [
            str((sub.metadata or {}).get("text") or sub.name).strip()
            for sub in v4_clips
            if not sub.muted and ((sub.start_sec + sub.end_sec) / 2.0) >= s0 - 0.05 and ((sub.start_sec + sub.end_sec) / 2.0) <= s1 + 0.05
        ]
        subtitle = "" if v4_muted else ("，".join([t for t in sub_texts if t]) or str(meta.get("subtitle") or mc.name))
        trig_word = str((st_match.metadata or {}).get("text") if st_match else "") or str(
            meta.get("trigger_word") or meta.get("sticker_text") or meta.get("title") or mc.name
        )
        trig_time = round(st_match.start_sec if st_match else (s0 + min(0.4, (s1 - s0) * 0.25)), 2)
        trans_kind = (
            mc.transition_in.kind
            if mc.transition_in and mc.transition_in.kind not in ("", "none")
            else str(meta.get("transition_in") or "zoom_punch")
        )
        row_title = str(meta.get("title") or mc.name)

        saved_layout = str(meta.get("speaker_layout") or "")
        if saved_layout in ("fullscreen", "pip_bottom_left", "pip_bottom_center", "split", "hidden", "custom"):
            layout = saved_layout
        elif comp == "chapter_impact":
            layout = "hidden"
        elif comp in ("behind_head", "clean_talk"):
            layout = "fullscreen"
        else:
            layout = "custom" if is_portrait else "pip_bottom_left"

        saved_shape = str(meta.get("speaker_shape") or "")
        if saved_shape in ("full", "rounded", "circle", "cutout"):
            spk_shape = saved_shape
        elif layout == "fullscreen":
            spk_shape = "cutout" if effective_alpha else "full"
        else:
            spk_shape = "cutout" if effective_alpha else "rounded"
        if not effective_alpha and spk_shape == "cutout":
            spk_shape = "full" if layout == "fullscreen" else "rounded"
        if layout in ("pip_bottom_left", "pip_bottom_center") and spk_shape == "full":
            spk_shape = "cutout" if effective_alpha else "rounded"

        spk_x = float(meta["speaker_x"]) if meta.get("speaker_x") is not None else (50.0 if layout == "fullscreen" else (77.0 if is_portrait else 18.0))
        spk_y = float(meta["speaker_y"]) if meta.get("speaker_y") is not None else (50.0 if layout == "fullscreen" else (74.0 if is_portrait else 68.0))
        spk_scale = float(meta["speaker_scale"]) if meta.get("speaker_scale") is not None else (1.04 if layout == "fullscreen" else (0.72 if effective_alpha else 0.36))
        spk_outline = bool(meta.get("speaker_outline", False))

        raw_sfx = (
            str((sfx_match.metadata or {}).get("sfx_id") or sfx_match.label or "").strip()
            if sfx_match
            else ("none" if (a2_tr and a2_tr.muted) else str(meta.get("sfx") or "").strip())
        )
        valid_sfx = {
            "none", "pop", "whoosh", "swoosh_deep", "tick", "chime", "slam", "stamp_thud",
            "paper_rip", "glitch", "riser", "shutter", "keyboard", "notification", "sparkle",
            "error_buzz", "countdown_beep", "boom_sub", "laser_zap", "camera_flash",
            "coin_ping", "scratch_dj", "heartbeat", "typing_burst", "alarm_blip",
        }
        if raw_sfx in valid_sfx:
            sfx_val = raw_sfx
        else:
            meta_sfx = str(meta.get("sfx") or "").strip()
            sfx_val = meta_sfx if meta_sfx in valid_sfx else ("none" if comp == "clean_talk" else "pop")
        roll_type = str(meta.get("roll_type") or ("A-roll" if comp in ("behind_head", "clean_talk") else ("Split" if comp == "vs_split" else "B-roll")))
        texture = str(meta.get("texture") or ("2d_canvas" if comp in ("chart_reveal", "kinetic_wall", "stat_counter") else "spring_ui"))

        structured = build_structured_scene_data(
            comp,  # type: ignore[arg-type]
            subtitle,
            row_title,
            trig_word[:16],
            idx,
            topic_title=project.name,
            visual_cue=str(meta.get("visual_cue") or mc.name),
        )
        # Only carry whitelisted media/layout/chart keys from saved_row_data so edited NLE titles/subtitles are NOT overwritten!
        saved_row_data = meta.get("row_data")
        orig_title = str(meta.get("orig_title") or "")
        title_changed = bool(orig_title and row_title != orig_title)
        if isinstance(saved_row_data, dict):
            for k, v in saved_row_data.items():
                if k in _PRESERVED_ROW_DATA_KEYS or (not title_changed and k not in ("headline", "big_text", "title", "subtitle")):
                    structured[k] = v
        if has_v2_media and not structured.get("media_src"):
            structured["media_src"] = mc.source_path
        structured.update({"synced_from_nle": True, "clip_id": mc.id})

        rows.append(
            PlanningRow(
                row_id=idx + 1,
                start=s0,
                end=s1,
                trigger_word=trig_word[:16],
                trigger_time=trig_time,
                roll_type=roll_type,  # type: ignore[arg-type]
                component_type=comp,  # type: ignore[arg-type]
                texture=texture,  # type: ignore[arg-type]
                speaker_layout=layout,  # type: ignore[arg-type]
                speaker_x=spk_x,
                speaker_y=spk_y,
                speaker_scale=spk_scale,
                speaker_shape=spk_shape,  # type: ignore[arg-type]
                speaker_outline=spk_outline,
                title=row_title,
                subtitle=subtitle,
                visual_action=str(meta.get("visual_cue") or mc.name),
                sticker_text=str(meta.get("sticker_text") or trig_word[:12]),
                sfx=sfx_val,
                transition_in=trans_kind,
                auto_snapped=True,
                narrative_role=str(meta.get("narrative_role") or ""),
                director_note=str(meta.get("director_note") or ""),
                data=structured,
            )
        )

    if v1_muted:
        for r in rows:
            r.speaker_layout = "hidden"

    if not rows and not v2_muted and existing_table and getattr(existing_table, "rows", None):
        rows = list(existing_table.rows)
    if not rows:
        rows = [
            PlanningRow(
                row_id=1,
                start=0.0,
                end=total_dur,
                trigger_word="" if v2_muted else project.name[:10],
                trigger_time=0.5,
                component_type="clean_talk",
                speaker_layout="hidden" if v1_muted else "fullscreen",
                title=project.name,
                subtitle="" if v4_muted else (segments[0]["text"] if segments else project.name),
                visual_action="多轨剪辑主镜头",
            )
        ]

    resolved_audio = audio_src if a1_explicitly_silenced else (audio_src or str(getattr(existing_table, "audio_src", "") or meta_sidecar.get("audio_src") or ""))
    resolved_sfx_vol = 0.0 if (a2_tr and a2_tr.muted) else float(getattr(existing_table, "sfx_volume", meta_sidecar.get("sfx_volume", 0.90)))

    eff_spk_out = "" if v1_muted else (speaker_src or str(getattr(existing_table, "speaker_src", "") or meta_sidecar.get("speaker_src") or ""))
    eff_raw_spk_out = "" if v1_muted else str(getattr(existing_table, "raw_speaker_src", "") or meta_sidecar.get("raw_speaker_src") or eff_spk_out or "")

    table = VisualPlanningTable(
        title=project.name,
        fps=project.fps,
        width=project.width,
        height=project.height,
        duration_sec=total_dur,
        style_preset=project.style_preset,
        speaker_has_alpha=False if v1_muted else effective_alpha,
        bgm_mood=synced_bgm_mood,
        brand_author_tag=getattr(existing_table, "brand_author_tag", None) or meta_sidecar.get("brand_author_tag"),
        brand_disclaimer=getattr(existing_table, "brand_disclaimer", None) or meta_sidecar.get("brand_disclaimer"),
        show_hud=getattr(existing_table, "show_hud", None) if getattr(existing_table, "show_hud", None) is not None else meta_sidecar.get("show_hud"),
        show_chapter_bar=getattr(existing_table, "show_chapter_bar", None) if getattr(existing_table, "show_chapter_bar", None) is not None else meta_sidecar.get("show_chapter_bar"),
        subtitle_position=str(getattr(existing_table, "subtitle_position", "") or meta_sidecar.get("subtitle_position") or "standard"),  # type: ignore[arg-type]
        subtitle_size=str(getattr(existing_table, "subtitle_size", "") or meta_sidecar.get("subtitle_size") or "md"),  # type: ignore[arg-type]
        subtitle_style=str(getattr(existing_table, "subtitle_style", "") or meta_sidecar.get("subtitle_style") or "stroke"),  # type: ignore[arg-type]
        face_box=getattr(existing_table, "face_box", None) or meta_sidecar.get("face_box"),
        style_rules=getattr(existing_table, "style_rules", None) or meta_sidecar.get("style_rules"),
        director_plan_summary=str(getattr(existing_table, "director_plan_summary", "") or meta_sidecar.get("director_plan_summary") or ""),
        director_rules=dict(getattr(existing_table, "director_rules", None) or meta_sidecar.get("director_rules") or {}),
        alpha_segments=[] if v1_muted else list(getattr(existing_table, "alpha_segments", None) or meta_sidecar.get("alpha_segments") or []),
        chapters=list(getattr(existing_table, "chapters", None) or meta_sidecar.get("chapters") or []),
        user_assets=list(getattr(existing_table, "user_assets", None) or meta_sidecar.get("user_assets") or []),
        speaker_src=eff_spk_out,
        raw_speaker_src=eff_raw_spk_out,
        audio_src=resolved_audio,
        bgm_path=synced_bgm_path,
        bgm_volume=synced_bgm_vol,
        sfx_volume=resolved_sfx_vol,
        rows=rows,
    )
    return {
        "planning_table": table.model_dump(),
        "segments": segments,
        "speaker_src": speaker_src,
        "audio_src": resolved_audio,
        "speaker_has_alpha": table.speaker_has_alpha,
        "v1_restitched": v1_restitched,
        "synced_clips": {
            "v1": len(v1_clips),
            "v2": len(v2_clips),
            "v3": len(v3_clips),
            "v4": len(v4_clips),
            "a1": len(a1_clips),
            "a2": len(a2_clips),
        },
    }


def planning_table_to_nle_project(
    engine: MultiTrackEngine,
    table: Any,
    *,
    speaker_src: str = "",
    audio_src: str = "",
    bgm_path: str = "",
) -> TimelineProject:
    """Materialize a VisualPlanningTable into a real 7-track editable NLE project (V1-V4, A1-A3).

    Preserves every row's AI director metadata (camera layout, shape, user media_src,
    display_style, SFX, chapters, director notes, alpha_segments, director_rules) so editing
    in the NLE timeline and clicking '同步到编排表 / Remotion 终渲' round-trips losslessly.
    """
    from .matting import _probe_has_alpha

    proj = engine.create_project(
        name=table.title or "编排表多轨精调工程",
        width=int(table.width or 1080),
        height=int(table.height or 1920),
        fps=int(table.fps or 30),
        style_preset=table.style_preset,
        low_memory_2d_mode=True,
    )
    total_dur = max(
        2.0,
        float(table.duration_sec or 0.0),
        max((float(r.end) for r in table.rows), default=0.0),
    )

    eff_speaker = (speaker_src or table.speaker_src or "").strip()
    raw_speaker = (getattr(table, "raw_speaker_src", "") or "").strip()
    eff_audio = audio_src or table.audio_src
    eff_bgm = bgm_path or table.bgm_path
    alpha_segments = list(getattr(table, "alpha_segments", None) or [])

    # Rescue short single-segment matte (e.g. 6.27s) so V1 ALWAYS gets the full-length raw speaker video!
    if (
        eff_speaker
        and raw_speaker
        and eff_speaker != raw_speaker
        and Path(eff_speaker).exists()
        and Path(raw_speaker).exists()
        and total_dur >= 6.0
    ):
        try:
            spk_dur = probe_media_real_duration(eff_speaker).duration
            raw_dur = probe_media_real_duration(raw_speaker).duration
            if spk_dur > 0.3 and raw_dur > spk_dur + 1.5 and spk_dur < total_dur * 0.85:
                if not any(str(seg.get("alpha_video", "")) == eff_speaker for seg in alpha_segments):
                    alpha_segments.append({"start": 0.0, "end": round(spk_dur, 2), "alpha_video": eff_speaker})
                eff_speaker = raw_speaker
        except Exception:
            pass

    has_spk = bool(eff_speaker and Path(eff_speaker).exists())
    has_aud = bool(eff_audio and Path(eff_audio).exists())
    real_alpha = bool(has_spk and _probe_has_alpha(Path(eff_speaker)))

    # Persist table-level metadata sidecar for lossless round-trip
    meta_sidecar = {
        "bgm_mood": table.bgm_mood,
        "bgm_path": eff_bgm,
        "bgm_volume": float(table.bgm_volume),
        "sfx_volume": float(table.sfx_volume),
        "speaker_src": eff_speaker,
        "raw_speaker_src": raw_speaker or eff_speaker,
        "audio_src": eff_audio,
        "speaker_has_alpha": real_alpha,
        "brand_author_tag": table.brand_author_tag,
        "brand_disclaimer": table.brand_disclaimer,
        "show_hud": table.show_hud,
        "show_chapter_bar": table.show_chapter_bar,
        "subtitle_position": table.subtitle_position,
        "subtitle_size": table.subtitle_size,
        "subtitle_style": table.subtitle_style,
        "face_box": table.face_box,
        "style_rules": table.style_rules.model_dump() if table.style_rules else None,
        "director_plan_summary": table.director_plan_summary,
        "director_rules": dict(getattr(table, "director_rules", None) or {}),
        "alpha_segments": alpha_segments,
        "chapters": table.chapters,
        "user_assets": table.user_assets,
    }
    (Path(proj.workspace_dir) / "planning_meta.json").write_text(
        json.dumps(meta_sidecar, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    # V1: Primary speaker video (mute if separate A1 audio is supplied, else separate audio onto A1)
    speaker_src = eff_speaker
    audio_src = eff_audio
    bgm_path = eff_bgm
    if has_spk:
        spk_meta: dict[str, Any] = {
            "has_real_alpha": real_alpha,
            "from_planning": True,
        }
        engine.add_clip(
            proj,
            track_id="V1",
            name=Path(speaker_src).name,
            source_path=speaker_src,
            start_sec=0.0,
            duration_sec=total_dur,
            media_type="video",
            muted=has_aud,
            separate_audio=(not has_aud),
            label="主口播人像",
            metadata=spk_meta,
        )

    # A1: Clean broadcast vocal track
    if has_aud:
        engine.add_clip(
            proj,
            track_id="A1",
            name=Path(audio_src).name,
            source_path=audio_src,
            start_sec=0.0,
            duration_sec=total_dur,
            media_type="audio",
            volume=1.0,
            label="母带人声",
            metadata={"from_planning": True},
        )

    # V2 (Motion/B-roll/User Assets), V3 (Keyword markers), V4 (Subtitles), A2 (SFX)
    for idx, row in enumerate(sorted(table.rows, key=lambda r: (r.start, r.row_id))):
        s0 = max(0.0, float(row.start))
        dur = max(0.35, float(row.end) - s0)
        row_data = dict(row.data or {})
        media_src = str(row_data.get("media_src") or "")
        is_media = bool(media_src and Path(media_src).exists())
        is_img = is_media and Path(media_src).suffix.lower() in (".png", ".jpg", ".jpeg", ".webp", ".gif")

        v2_clip = engine.add_clip(
            proj,
            track_id="V2",
            name=row.title or f"镜头 #{idx + 1}",
            source_path=media_src if is_media else "",
            start_sec=s0,
            duration_sec=dur,
            media_type=("image" if is_img else ("video" if is_media else "motion")),
            label=f"{row.component_type}",
            allow_loop=True,
            metadata={
                "component_type": row.component_type,
                "texture": row.texture,
                "roll_type": row.roll_type,
                "speaker_layout": row.speaker_layout,
                "speaker_x": row.speaker_x,
                "speaker_y": row.speaker_y,
                "speaker_scale": row.speaker_scale,
                "speaker_shape": row.speaker_shape,
                "speaker_outline": row.speaker_outline,
                "title": row.title,
                "orig_title": row.title,
                "subtitle": row.subtitle,
                "visual_cue": row.visual_action,
                "trigger_word": row.trigger_word,
                "sticker_text": row.sticker_text,
                "sfx": row.sfx,
                "transition_in": row.transition_in,
                "narrative_role": row.narrative_role,
                "director_note": row.director_note,
                "row_data": row_data,
                "loop": True,
            },
        )
        if row.transition_in and row.transition_in not in ("none", "cut"):
            v2_clip.transition_in = TransitionSpec(kind=row.transition_in, duration_frames=6)

        # V3: Keyword beat sticker marker
        kw = (row.trigger_word or row.sticker_text or "").strip()
        if kw:
            t_kw = max(s0, min(s0 + max(0.1, dur - 0.3), float(row.trigger_time or s0)))
            kw_dur = min(0.85, max(0.3, s0 + dur - t_kw))
            engine.add_clip(
                proj,
                track_id="V3",
                name=kw[:12],
                start_sec=t_kw,
                duration_sec=kw_dur,
                media_type="sticker",
                label=kw[:12],
                metadata={"text": kw, "row_id": row.row_id},
            )

        # V4: Subtitle track
        sub_txt = (row.subtitle or "").strip()
        if sub_txt:
            engine.add_clip(
                proj,
                track_id="V4",
                name=sub_txt[:22],
                start_sec=s0,
                duration_sec=dur,
                media_type="title",
                label=sub_txt[:18],
                metadata={"text": sub_txt, "row_id": row.row_id},
            )

        # A2: Millisecond SFX beat
        sfx_id = (row.sfx or "").strip()
        if sfx_id and sfx_id.lower() != "none":
            t_sfx = max(s0, min(s0 + max(0.05, dur - 0.25), float(row.trigger_time or s0)))
            engine.add_clip(
                proj,
                track_id="A2",
                name=f"SFX: {sfx_id}",
                start_sec=t_sfx,
                duration_sec=min(0.45, max(0.2, s0 + dur - t_sfx)),
                media_type="audio",
                volume=max(0.0, min(2.0, float(table.sfx_volume))),
                label=sfx_id,
                metadata={"sfx_id": sfx_id, "row_id": row.row_id},
            )

    # A3: BGM track (loopable across entire duration without truncation!)
    bgm_vol = max(0.0, min(1.0, float(table.bgm_volume)))
    if bgm_path and Path(bgm_path).exists():
        engine.add_clip(
            proj,
            track_id="A3",
            name=Path(bgm_path).name,
            source_path=bgm_path,
            start_sec=0.0,
            duration_sec=total_dur,
            media_type="audio",
            volume=bgm_vol if bgm_vol > 0 else 0.12,
            muted=(bgm_vol <= 0.001),
            label="商用 BGM",
            allow_loop=True,
            metadata={"bgm_mood": table.bgm_mood, "from_planning": True, "loop": True},
        )
    elif table.bgm_mood and bgm_vol > 0.001:
        engine.add_clip(
            proj,
            track_id="A3",
            name=f"内置 BGM ({table.bgm_mood})",
            source_path="",
            start_sec=0.0,
            duration_sec=total_dur,
            media_type="audio",
            volume=bgm_vol,
            label=table.bgm_mood,
            allow_loop=True,
            metadata={"bgm_mood": table.bgm_mood, "procedural": True, "loop": True},
        )

    engine.save_project(proj)
    return proj


def update_project_settings(
    engine: MultiTrackEngine,
    project_id: str,
    *,
    name: str | None = None,
    width: int | None = None,
    height: int | None = None,
    fps: int | None = None,
) -> TimelineProject:
    """Update multi-track project canvas dimensions (e.g. 16:9 <-> 9:16), fps, or title."""
    proj = engine.load_project(project_id)
    if name is not None:
        cleaned = str(name).strip()
        if cleaned:
            proj.name = cleaned
    if width is not None:
        w = max(360, min(3840, int(width)))
        proj.width = w - (w % 2)
    if height is not None:
        h = max(360, min(3840, int(height)))
        proj.height = h - (h % 2)
    if fps is not None:
        proj.fps = max(15, min(60, int(fps)))
    engine.save_project(proj)
    return proj


