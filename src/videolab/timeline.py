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
    duration = float(data.get("format", {}).get("duration") or 0.0)
    width, height, fps = 1920, 1080, 30.0
    has_video, has_audio = False, False
    for st in data.get("streams", []):
        ctype = st.get("codec_type")
        if ctype == "video" and not has_video:
            has_video = True
            width = int(st.get("width") or 1920)
            height = int(st.get("height") or 1080)
            rate = str(st.get("r_frame_rate") or "30/1")
            if "/" in rate:
                num, den = rate.split("/", 1)
                fps = float(num) / max(1.0, float(den))
            else:
                fps = float(rate)
            st_dur = float(st.get("duration") or 0.0)
            if duration <= 0 and st_dur > 0:
                duration = st_dur
        elif ctype == "audio":
            has_audio = True
            st_dur = float(st.get("duration") or 0.0)
            if duration <= 0 and st_dur > 0:
                duration = st_dur

    return ProbedMedia(
        path=str(p.resolve()),
        duration=round(duration, 4),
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
    ) -> TimelineClip:
        """Add a clip with real duration probing, integer-frame snapping, and collision prevention."""
        track = self._get_track(project, track_id)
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

        # Clamp requested duration against real media duration so clips never overrun or swallow neighbors
        if real_dur > 0:
            avail = max(1.0 / fps, real_dur - max(0.0, trim_in_sec))
            duration_sec = min(float(duration_sec), avail)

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
            metadata=metadata or {},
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
        self._push_history(project)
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

        fps = project.fps
        dur = target_clip.end_sec - target_clip.start_sec
        if "duration_sec" in updates and updates["duration_sec"] is not None:
            dur = max(1.0 / fps, float(updates["duration_sec"]))
            if target_clip.source_duration_sec > 0:
                avail = max(1.0 / fps, target_clip.source_duration_sec - target_clip.trim_in_sec)
                dur = min(dur, avail)
        if "start_sec" in updates and updates["start_sec"] is not None:
            sf = sec_to_frames(max(0.0, float(updates["start_sec"])), fps)
        else:
            sf = target_clip.start_frame
        ef = sf + max(1, sec_to_frames(dur, fps))
        target_clip.start_frame = sf
        target_clip.end_frame = ef
        target_clip.start_sec = frames_to_sec(sf, fps)
        target_clip.end_sec = frames_to_sec(ef, fps)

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

        if "track_id" in updates and updates["track_id"] and updates["track_id"] != target_track.id:
            dest_track = self._get_track(project, str(updates["track_id"]))
            if dest_track.kind != target_track.kind:
                raise ValueError(f"不能将 {target_track.kind} 片段移动到 {dest_track.kind} 轨道 ({dest_track.id})")
            if dest_track.locked:
                raise ValueError(f"目标轨道 {dest_track.id} 已锁定")
            target_track.clips = [c for c in target_track.clips if c.id != target_clip.id]
            target_clip.track_id = dest_track.id
            dest_track.clips.append(target_clip)
            dest_track.clips.sort(key=lambda c: c.start_frame)
        else:
            target_track.clips.sort(key=lambda c: c.start_frame)
        self.save_project(project)
        return target_clip

    def split_clip(
        self,
        project: TimelineProject,
        clip_id: str,
        split_sec: float,
    ) -> tuple[TimelineClip, TimelineClip]:
        """Split a clip at exact integer frame boundary with zero 1-frame gap."""
        self._push_history(project)
        fps = project.fps
        for tr in project.tracks:
            for idx, cl in enumerate(tr.clips):
                if cl.id == clip_id:
                    split_f = sec_to_frames(split_sec, fps)
                    if split_f <= cl.start_frame or split_f >= cl.end_frame:
                        raise ValueError("切点必须位于片段内部时间范围内")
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
                    self.save_project(project)
                    return cl, right_clip
        raise ValueError(f"未找到片段 ID: {clip_id}")

    def delete_clip(self, project: TimelineProject, clip_id: str, ripple: bool = False) -> bool:
        self._push_history(project)
        fps = project.fps
        for tr in project.tracks:
            removed = next((c for c in tr.clips if c.id == clip_id), None)
            if removed is None:
                continue
            tr.clips = [c for c in tr.clips if c.id != clip_id]
            if ripple:
                gap_frames = max(0, removed.end_frame - removed.start_frame)
                if gap_frames > 0:
                    for cl in tr.clips:
                        if cl.start_frame >= removed.end_frame:
                            cl.start_frame = max(0, cl.start_frame - gap_frames)
                            cl.end_frame = max(cl.start_frame + 1, cl.end_frame - gap_frames)
                            cl.start_sec = frames_to_sec(cl.start_frame, fps)
                            cl.end_sec = frames_to_sec(cl.end_frame, fps)
                    tr.clips.sort(key=lambda c: c.start_frame)
            self.save_project(project)
            return True
        return False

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
    s = max(0.0, float(sec))
    h = int(s // 3600)
    m = int((s % 3600) // 60)
    rem = s % 60.0
    cs = int(round((rem - int(rem)) * 100))
    sec_i = int(rem)
    if cs >= 100:
        sec_i += 1
        cs = 0
    return f"{h}:{m:02d}:{sec_i:02d}.{cs:02d}"


def _esc_ass_text(txt: str) -> str:
    return (txt or "").replace("\\", "\\\\").replace("{", "\\{").replace("}", "\\}").replace("\n", "\\N").strip()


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
    ass_content = (
        "[Script Info]\n"
        "ScriptType: v4.00+\n"
        f"PlayResX: {W}\n"
        f"PlayResY: {H}\n"
        "ScaledBorderAndShadow: yes\n\n"
        "[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
        f"Style: Sub,Noto Sans CJK SC,{sub_size},&H00FFFFFF,&H0000FFFF,&H00121418,&H96000000,-1,0,0,0,100,100,0,0,1,3,1,2,48,48,{int(H * 0.055)},1\n"
        f"Style: Title,Noto Sans CJK SC,{title_size},&H0018C5F5,&H00FFFFFF,&H00121418,&H80000000,-1,0,0,0,100,100,1,0,1,4,2,5,32,32,32,1\n"
        f"Style: Sticker,Noto Sans CJK SC,{sticker_size},&H00FFFFFF,&H0000FFFF,&H003B22E1,&HC03B22E1,-1,0,0,0,100,100,1,-3,3,8,0,5,24,24,24,1\n\n"
        "[Events]\n"
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
        + "\n".join(events)
        + "\n"
    )
    ass_path.write_text(ass_content, encoding="utf-8")
    return True


def _esc_ffmpeg_filter_path(p: Path) -> str:
    return p.resolve().as_posix().replace("\\", "/").replace(":", "\\:").replace("'", "\\'")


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

    audio_clips: list[TimelineClip] = []
    for tid in ("A1", "A2", "A3"):
        tr = next((t for t in project.tracks if t.id == tid), None)
        if tr and not tr.muted:
            audio_clips.extend([c for c in tr.clips if c.source_path and Path(c.source_path).exists() and not c.muted])

    # Fallback: include non-muted video clip audio if A1 has no separated audio
    if not audio_clips:
        for vc in video_clips:
            if not vc.muted:
                info = probe_media_real_duration(vc.source_path)
                if info.has_audio:
                    audio_clips.append(vc)

    inputs = ["-f", "lavfi", "-t", f"{total_dur:.3f}", "-i", f"color=c=#090A0D:s={W}x{H}:r={fps}"]
    filter_parts: list[str] = []
    last_v = "[0:v]"
    idx = 1

    for vc in video_clips:
        dur = max(0.05, vc.end_sec - vc.start_sec)
        if vc.media_type == "image":
            inputs.extend(["-loop", "1", "-t", f"{dur:.3f}", "-i", vc.source_path])
        else:
            inputs.extend(["-ss", f"{vc.trim_in_sec:.3f}", "-t", f"{dur:.3f}", "-i", vc.source_path])

        pw = max(2, int(round(vc.rect.width * W)) // 2 * 2)
        ph = max(2, int(round(vc.rect.height * H)) // 2 * 2)
        # Convert normalized center [-0.5..0.5] to FFmpeg top-left x, y
        px = int(round((vc.rect.x + 0.5) * W - pw / 2.0))
        py = int(round((vc.rect.y + 0.5) * H - ph / 2.0))

        # Apply clip transition_in alpha fade when configured (crossfade / slam / wipe_left / glitch)
        trans_filter = ""
        if vc.transition_in and vc.transition_in.kind != "none" and vc.transition_in.duration_frames > 0:
            tdur = min(dur * 0.45, max(0.08, vc.transition_in.duration_frames / max(1, fps)))
            trans_filter = f",format=rgba,fade=t=in:st=0:d={tdur:.3f}:alpha=1"

        v_lbl = f"[vclip{idx}]"
        out_lbl = f"[vstage{idx}]"
        filter_parts.append(
            f"[{idx}:v]scale={pw}:{ph}:force_original_aspect_ratio=decrease,"
            f"pad={pw}:{ph}:(ow-iw)/2:(oh-ih)/2:color=#090A0D,"
            f"setsar=1{trans_filter},setpts=PTS-STARTPTS+{vc.start_sec:.3f}/TB{v_lbl};"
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
        for ac in audio_clips:
            dur = max(0.05, ac.end_sec - ac.start_sec)
            inputs.extend(["-ss", f"{ac.trim_in_sec:.3f}", "-t", f"{dur:.3f}", "-i", ac.source_path])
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
    via FFmpeg so Remotion renders the exact edited presenter video (preserving alpha if present) + dry vocal.
    Returns (speaker_src, audio_src, has_real_alpha, was_restitched).
    """
    valid_v1 = [c for c in sorted(v1_clips, key=lambda x: x.start_sec) if c.source_path and Path(c.source_path).exists()]
    valid_a1 = [c for c in sorted(a1_clips, key=lambda x: x.start_sec) if c.source_path and Path(c.source_path).exists() and not c.muted]
    if not valid_v1:
        return "", (valid_a1[0].source_path if valid_a1 else ""), False, False

    first_v1 = valid_v1[0]
    alpha_p = str((first_v1.metadata or {}).get("alpha_video_path") or "")
    has_real_alpha = bool(alpha_p and Path(alpha_p).exists()) or bool((first_v1.metadata or {}).get("has_real_alpha", False))
    base_video = alpha_p if (alpha_p and Path(alpha_p).exists()) else first_v1.source_path

    # Detect whether the user actually edited/trimmed/split V1 or A1
    v1_edited = (
        len(valid_v1) > 1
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
        seg_files: list[Path] = []
        ext = ".webm" if has_real_alpha else ".mp4"
        for idx, cl in enumerate(valid_v1):
            src_alpha = str((cl.metadata or {}).get("alpha_video_path") or "")
            src_p = src_alpha if (has_real_alpha and src_alpha and Path(src_alpha).exists()) else cl.source_path
            seg_out = sync_dir / f"v1_cut_{idx}{ext}"
            dur = max(0.1, cl.end_sec - cl.start_sec)
            if has_real_alpha:
                cmd = [
                    "ffmpeg", "-y", "-v", "error",
                    "-ss", f"{max(0.0, cl.trim_in_sec):.3f}", "-t", f"{dur:.3f}",
                    "-c:v", "libvpx-vp9", "-i", src_p, "-an",
                    "-c:v", "libvpx-vp9", "-pix_fmt", "yuva420p", "-deadline", "realtime", "-cpu-used", "6", "-auto-alt-ref", "0",
                    str(seg_out),
                ]
            else:
                cmd = [
                    "ffmpeg", "-y", "-v", "error",
                    "-ss", f"{max(0.0, cl.trim_in_sec):.3f}", "-t", f"{dur:.3f}",
                    "-i", src_p, "-an",
                    "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p", "-r", str(project.fps),
                    str(seg_out),
                ]
            subprocess.run(cmd, check=True)
            seg_files.append(seg_out)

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


def sync_project_to_planning_table(
    project: TimelineProject,
    existing_table: Any | None = None,
) -> dict[str, Any]:
    """Synchronize live multi-track NLE edits (V1/V2/V3/V4/A1 cuts, moves, deletes, subtitle edits)
    back into a Remotion-ready VisualPlanningTable + speaker/audio/segments bundle (re-stitching edited V1/A1!).
    """
    from .schema import PlanningRow, VisualPlanningTable

    v1_clips = next((t.clips for t in project.tracks if t.id == "V1"), [])
    v2_clips = next((t.clips for t in project.tracks if t.id == "V2"), [])
    v3_clips = next((t.clips for t in project.tracks if t.id == "V3"), [])
    v4_clips = next((t.clips for t in project.tracks if t.id == "V4"), [])
    a1_clips = next((t.clips for t in project.tracks if t.id == "A1"), [])

    speaker_src, audio_src, has_real_alpha, v1_restitched = _render_edited_v1_and_a1_for_remotion(project, v1_clips, a1_clips)
    total_dur = round(max(2.0, project.duration_sec), 2)

    # Build synced subtitle segments directly from live V4 track
    segments: list[dict[str, Any]] = []
    for idx, sc in enumerate(sorted(v4_clips, key=lambda c: c.start_sec)):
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

    # Reconstruct PlanningRows from edited V2 motion clips (or fallback to V1/existing rows)
    source_rows = sorted(v2_clips, key=lambda c: c.start_sec)
    is_portrait = project.height > project.width
    rows: list[PlanningRow] = []
    for idx, mc in enumerate(source_rows):
        meta = mc.metadata or {}
        comp = str(meta.get("component_type") or "magazine_collage")
        s0 = round(mc.start_sec, 2)
        s1 = round(max(s0 + 0.4, mc.end_sec), 2)
        # Match any overlapping V3 sticker and V4 subtitle inside [s0, s1]
        st_match = next((s for s in v3_clips if s.start_sec >= s0 - 0.1 and s.start_sec < s1), None)
        sub_texts = [
            str((sub.metadata or {}).get("text") or sub.name).strip()
            for sub in v4_clips
            if ((sub.start_sec + sub.end_sec) / 2.0) >= s0 - 0.05 and ((sub.start_sec + sub.end_sec) / 2.0) <= s1 + 0.05
        ]
        subtitle = "，".join([t for t in sub_texts if t]) or str(meta.get("subtitle") or mc.name)
        trig_word = str((st_match.metadata or {}).get("text") if st_match else "") or str(meta.get("title") or mc.name)
        trig_time = round(st_match.start_sec if st_match else (s0 + min(0.4, (s1 - s0) * 0.25)), 2)
        trans_kind = mc.transition_in.kind if mc.transition_in and mc.transition_in.kind != "none" else "zoom_punch"
        row_title = str(meta.get("title") or mc.name)
        layout = (
            "hidden"
            if comp == "chapter_impact"
            else ("fullscreen" if comp == "behind_head" else ("split" if is_portrait else "pip_bottom_left"))
        )
        structured = build_structured_scene_data(
            comp,  # type: ignore[arg-type]
            subtitle,
            row_title,
            trig_word[:16],
            idx,
            topic_title=project.name,
            visual_cue=str(meta.get("visual_cue") or mc.name),
        )
        structured.update({"synced_from_nle": True, "clip_id": mc.id, "punch_in": idx % 2 == 1})
        rows.append(
            PlanningRow(
                row_id=idx + 1,
                start=s0,
                end=s1,
                trigger_word=trig_word[:16],
                trigger_time=trig_time,
                roll_type="A-roll" if comp in ("behind_head",) else ("Split" if comp == "vs_split" else "B-roll"),
                component_type=comp,  # type: ignore[arg-type]
                speaker_layout=layout,  # type: ignore[arg-type]
                title=row_title,
                subtitle=subtitle,
                visual_action=str(meta.get("visual_cue") or mc.name),
                sticker_text=trig_word[:12],
                sfx="slam" if idx % 2 == 0 else "pop",
                transition_in=trans_kind,
                auto_snapped=True,
                data=structured,
            )
        )

    if not rows and existing_table and getattr(existing_table, "rows", None):
        rows = list(existing_table.rows)
    if not rows:
        rows = [
            PlanningRow(
                row_id=1,
                start=0.0,
                end=total_dur,
                trigger_word=project.name[:10],
                trigger_time=0.5,
                component_type="magazine_collage",
                title=project.name,
                subtitle=segments[0]["text"] if segments else project.name,
                visual_action="多轨剪辑主镜头",
            )
        ]

    table = VisualPlanningTable(
        title=project.name,
        fps=project.fps,
        width=project.width,
        height=project.height,
        duration_sec=total_dur,
        style_preset=project.style_preset,
        speaker_has_alpha=has_real_alpha or bool(getattr(existing_table, "speaker_has_alpha", False)),
        bgm_mood=str(getattr(existing_table, "bgm_mood", "magazine_funk") or "magazine_funk"),
        rows=rows,
    )
    return {
        "planning_table": table.model_dump(),
        "segments": segments,
        "speaker_src": speaker_src,
        "audio_src": audio_src,
        "speaker_has_alpha": table.speaker_has_alpha,
        "v1_restitched": v1_restitched,
        "synced_clips": {
            "v1": len(v1_clips),
            "v2": len(v2_clips),
            "v3": len(v3_clips),
            "v4": len(v4_clips),
        },
    }
