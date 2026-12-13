"""Pillar 4B: Keyframe Visual QA Engine.

Implements the article's self-inspection rule:
"做完先在关键时刻截图自己检查：文字有没有溢出或撞到别的元素、有没有空白帧、字是不是太小、有没有露黑边"
Extracts keyframes from rendered MP4 (or captures storyboard stills), checks blank frames,
black borders, and luminance/contrast anomalies, and produces a VisualQAReport.
"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image

from .schema import KeyframeAudit, VideoLabStoryboard, VisualQAReport


def _audit_audio_integrity(
    vid: Path,
    dur: float,
    expected_duration_sec: float | None = None,
    require_audio: bool = True,
) -> tuple[bool, float | None, list[str]]:
    """Verify rendered video has a non-silent audio stream and matches expected duration."""
    issues: list[str] = []
    probe = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-select_streams",
            "a:0",
            "-show_entries",
            "stream=codec_type",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(vid),
        ],
        capture_output=True,
        text=True,
    )
    audio_present = "audio" in (probe.stdout or "").lower()
    mean_db: float | None = None

    if not audio_present:
        if require_audio:
            issues.append("成片缺失音轨 (no audio stream)")
    else:
        vd = subprocess.run(
            [
                "ffmpeg",
                "-v",
                "info",
                "-i",
                str(vid),
                "-af",
                "volumedetect",
                "-f",
                "null",
                "-",
            ],
            capture_output=True,
            text=True,
        )
        m = re.search(r"mean_volume:\s*(-?\d+(?:\.\d+)?)\s*dB", vd.stderr or "")
        if m:
            mean_db = round(float(m.group(1)), 2)
            if mean_db < -55.0:
                issues.append(f"成片疑似静音/音量过低 (mean_volume={mean_db:.1f} dB)")

    if expected_duration_sec and expected_duration_sec > 0.5:
        tol = max(1.5, expected_duration_sec * 0.25)
        if abs(dur - expected_duration_sec) > tol:
            issues.append(f"成片时长异常 ({dur:.2f}s vs 预期 {expected_duration_sec:.2f}s)")

    return audio_present, mean_db, issues


def _analyze_frame_image(
    img_path: Path,
    scene_id: str,
    label: str,
    timestamp: float,
    frame_index: int,
) -> KeyframeAudit:
    img = Image.open(img_path).convert("RGB")
    arr = np.asarray(img, dtype=np.float32)
    luma = 0.2126 * arr[:, :, 0] + 0.7152 * arr[:, :, 1] + 0.0722 * arr[:, :, 2]

    mean_luma = float(np.mean(luma))
    luma_std = float(np.std(luma))

    # Check each outer 4% border band independently for unintended letterbox/pillarbox black bars ("露黑边")
    # Uniformity (low std) distinguishes real solid black bars from soft dark cinema vignettes.
    h, w = luma.shape
    bh = max(2, int(h * 0.04))
    bw = max(2, int(w * 0.04))
    edge_bands = {
        "上边": luma[:bh, :],
        "下边": luma[-bh:, :],
        "左边": luma[:, :bw],
        "右边": luma[:, -bw:],
    }
    center_luma = float(np.mean(luma[bh : max(bh + 1, h - bh), bw : max(bw + 1, w - bw)]))
    borders = np.concatenate([band.ravel() for band in edge_bands.values()])
    overall_black_ratio = float(np.mean(borders < 6.0))

    bar_edges: list[str] = []
    max_bar_ratio = 0.0
    for edge_name, band in edge_bands.items():
        edge_black = float(np.mean(band < 6.0))
        edge_std = float(np.std(band))
        if edge_black > 0.92 and edge_std < 3.5 and center_luma > 35.0:
            bar_edges.append(edge_name)
            max_bar_ratio = max(max_bar_ratio, edge_black)

    black_border_ratio = max_bar_ratio if bar_edges else overall_black_ratio

    issues: list[str] = []
    is_blank = luma_std < 4.5
    has_black_borders = bool(bar_edges)

    if is_blank:
        issues.append("检测到纯色/空白帧 (luma_std < 4.5)")
    if mean_luma < 10.0:
        issues.append(f"画面过暗/疑似黑屏 (mean_luma={mean_luma:.1f})")
    elif mean_luma > 246.0:
        issues.append(f"画面过曝 (mean_luma={mean_luma:.1f})")
    if has_black_borders:
        issues.append(f"检测到{'/'.join(bar_edges)}疑似露黑边 (black_border_ratio={black_border_ratio:.0%})")

    return KeyframeAudit(
        scene_id=scene_id,
        label=label,
        timestamp=round(timestamp, 3),
        frame_index=frame_index,
        image_path=str(img_path),
        mean_luma=round(mean_luma, 2),
        luma_std=round(luma_std, 2),
        black_border_ratio=round(black_border_ratio, 3),
        is_blank=is_blank,
        has_black_borders=has_black_borders,
        issues=issues,
    )


def _safe_float(raw: str | None, default: float) -> float:
    try:
        val = float((raw or "").strip())
        if val != val or val == float("inf") or val == float("-inf"):
            return default
        return val
    except (TypeError, ValueError):
        return default


def audit_video_keyframes(
    video_path: str | Path,
    out_dir: str | Path,
    timestamps: list[tuple[str, str, float]] | None = None,
    fps: int = 30,
    expected_duration_sec: float | None = None,
    require_audio: bool = True,
) -> VisualQAReport:
    """Grab PNG keyframes from a rendered MP4 at key moments and run automated visual + audio QA."""
    vid = Path(video_path)
    if not vid.exists():
        raise FileNotFoundError(f"视频不存在: {video_path}")
    out_dir = Path(out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    # Probe duration (prefer video stream duration if shorter than AAC-padded container duration)
    res = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(vid),
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    fmt_dur = max(0.5, _safe_float(res.stdout, 3.0))
    vres = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-select_streams",
            "v:0",
            "-show_entries",
            "stream=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(vid),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    vid_dur = _safe_float(vres.stdout, fmt_dur)
    sample_dur = min(fmt_dur, vid_dur) if vid_dur >= 0.2 else fmt_dur
    dur = fmt_dur

    if not timestamps:
        # Default probes: 0.6s opener title check + evenly spaced scene checkpoints
        pts = sorted({min(0.6, sample_dur * 0.2), sample_dur * 0.35, sample_dur * 0.65, max(0.05, sample_dur - 0.3)})
        timestamps = [(f"kp_{i+1:02d}", f"关键点 {t:.2f}s", t) for i, t in enumerate(pts)]

    max_sample_ts = max(0.05, sample_dur - 0.15)
    audits: list[KeyframeAudit] = []
    for idx, (sid, label, ts) in enumerate(timestamps):
        safe_ts = max(0.0, min(max_sample_ts, float(ts)))
        png = out_dir / f"qa_{idx+1:02d}_{sid}.png"
        png.unlink(missing_ok=True)
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-v",
                "error",
                "-ss",
                f"{safe_ts:.3f}",
                "-i",
                str(vid),
                "-frames:v",
                "1",
                str(png),
            ],
            check=False,
        )
        # Fallback if AAC-padded tail or keyframe seek produced no frame at safe_ts
        if not png.exists():
            retry_ts = max(0.0, min(safe_ts * 0.85, max(0.0, sample_dur - 0.35)))
            subprocess.run(
                [
                    "ffmpeg",
                    "-y",
                    "-v",
                    "error",
                    "-ss",
                    f"{retry_ts:.3f}",
                    "-i",
                    str(vid),
                    "-frames:v",
                    "1",
                    str(png),
                ],
                check=False,
            )
            if png.exists():
                safe_ts = retry_ts
        if not png.exists():
            subprocess.run(
                [
                    "ffmpeg",
                    "-y",
                    "-v",
                    "error",
                    "-i",
                    str(vid),
                    "-frames:v",
                    "1",
                    str(png),
                ],
                check=True,
            )
            safe_ts = 0.0
        audits.append(
            _analyze_frame_image(
                png,
                scene_id=sid,
                label=label,
                timestamp=safe_ts,
                frame_index=int(round(safe_ts * fps)),
            )
        )

    audio_present, mean_volume_db, audio_issues = _audit_audio_integrity(
        vid,
        dur=dur,
        expected_duration_sec=expected_duration_sec,
        require_audio=require_audio,
    )

    failed = sum(1 for a in audits if a.issues)
    passed = failed == 0 and len(audio_issues) == 0
    if passed:
        vol_hint = f" · 音频均值 {mean_volume_db:.1f} dB" if mean_volume_db is not None else ""
        summary = f"共抽检 {len(audits)} 帧关键画面 + 音轨完整性，全部通过音画 QA ({dur:.2f}s{vol_hint})"
    else:
        parts = []
        if failed:
            parts.append(f"{failed} 帧存在潜在视觉问题")
        if audio_issues:
            parts.append("音频/时长告警：" + "；".join(audio_issues))
        summary = f"共抽检 {len(audits)} 帧，发现 " + "；".join(parts)

    report = VisualQAReport(
        passed=passed,
        total_frames=len(audits),
        failed_frames=failed,
        audits=audits,
        audio_present=audio_present,
        mean_volume_db=mean_volume_db,
        duration_sec=round(dur, 3),
        audio_issues=audio_issues,
        summary=summary,
    )
    try:
        from .ai_pipeline import multimodal_review_visual_qa

        report, _ = multimodal_review_visual_qa(report)
    except Exception:
        pass
    # Keep failed_frames / passed consistent even if Vision AI appended issues
    report.failed_frames = sum(1 for a in report.audits if a.issues)
    if report.failed_frames > 0 or report.audio_issues:
        report.passed = False
    return report


def _sample_evenly(items: list[tuple[str, str, float]], max_count: int = 16) -> list[tuple[str, str, float]]:
    if len(items) <= max_count:
        return items
    if max_count <= 1:
        return [items[0]]
    n = len(items)
    picked: list[tuple[str, str, float]] = []
    seen: set[int] = set()
    for i in range(max_count):
        idx = int(round(i * (n - 1) / (max_count - 1)))
        if idx not in seen:
            seen.add(idx)
            picked.append(items[idx])
    return picked


def audit_storyboard_video(
    video_path: str | Path,
    storyboard: VideoLabStoryboard,
    out_dir: str | Path,
) -> VisualQAReport:
    """Audit a rendered VideoLabStoryboard MP4 at 0.6s opener + evenly sampled scene checkpoints across the entire video + audio integrity."""
    targets: list[tuple[str, str, float]] = [
        ("opener_06", "0.6s 首屏大标题检查", min(0.6, max(0.05, storyboard.duration_sec * 0.5)))
    ]
    for sc in storyboard.scenes:
        mid = (sc.start + sc.end) / 2.0
        targets.append((sc.id, f"{sc.type} 中点", mid))
        if sc.trigger_time > sc.start and sc.trigger_time < sc.end:
            targets.append((f"{sc.id}_beat", f"卡点「{sc.trigger_word}」", min(sc.end - 0.05, sc.trigger_time + 0.08)))
    # Sample evenly across the ENTIRE video (cap at 16 checkpoints for speed without skipping the second half)
    sampled = _sample_evenly(targets, max_count=16)
    return audit_video_keyframes(
        video_path,
        out_dir,
        timestamps=sampled,
        fps=storyboard.fps,
        expected_duration_sec=storyboard.duration_sec,
        require_audio=True,
    )
