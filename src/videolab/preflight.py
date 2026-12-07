"""Pillar 4A: Preflight Pitfall Guard & One-Click Auto-Fixer.

Enforces every pitfall rule from the article:
1. FRAME_ALIGN        - Snap all boundaries to integer frames (prevents 1-frame gaps / transition errors)
2. DURATION_BOUND     - Clamp clip duration <= real probed media duration (prevents swallowing next clip)
3. NORM_COORDS        - Validate normalized coordinates [-0.5, 0.5] (prevents off-screen black frames)
4. AUDIO_SEPARATION   - Warn/mute concurrent raw video audio when separated A1 audio is missing
5. KEYWORD_BEAT_SYNC  - Pull trigger_time away from raw sentence start onto keyword timestamp
6. AB_ALTERNATION     - Break >2 consecutive same roll_type streaks
7. STATIC_DURATION    - Flag scenes longer than 4.5s
8. SAFE_ZONE_FACE     - Keep stickers/callouts out of the speaker face box
9. LOW_MEM_2D         - Cap heavy 3D canvases when low-memory mode is enabled
"""

from __future__ import annotations

from .schema import (
    PreflightIssue,
    PreflightReport,
    TimelineProject,
    VisualPlanningTable,
)
from .timeline import frames_to_sec, sec_to_frames, snap_time_to_frame


def preflight_project(project: TimelineProject, auto_fix: bool = True) -> PreflightReport:
    """Run pitfall checks (and optionally auto-fix) on a MultiTrack TimelineProject."""
    issues: list[PreflightIssue] = []
    fps = max(1, int(project.fps))

    for track in project.tracks:
        track.clips.sort(key=lambda c: c.start_frame)
        for i, clip in enumerate(track.clips):
            # 1. FRAME_ALIGN
            sf = sec_to_frames(clip.start_sec, fps)
            ef = max(sf + 1, sec_to_frames(clip.end_sec, fps))
            if abs(clip.start_sec - frames_to_sec(sf, fps)) > 1e-4 or abs(clip.end_sec - frames_to_sec(ef, fps)) > 1e-4:
                fixed = False
                if auto_fix:
                    clip.start_frame = sf
                    clip.end_frame = ef
                    clip.start_sec = frames_to_sec(sf, fps)
                    clip.end_sec = frames_to_sec(ef, fps)
                    fixed = True
                issues.append(
                    PreflightIssue(
                        rule_id="FRAME_ALIGN",
                        severity="warning" if fixed else "error",
                        message=f"片段 {clip.name} 已对齐到整数帧 [{sf}, {ef}]" if fixed else f"片段 {clip.name} 未对齐整数帧",
                        target_id=clip.id,
                        auto_fixable=True,
                        fixed=fixed,
                    )
                )

            # 2. DURATION_BOUND
            if clip.source_duration_sec > 0:
                max_avail = max(1.0 / fps, clip.source_duration_sec - clip.trim_in_sec)
                if (clip.end_sec - clip.start_sec) > max_avail + (1.0 / fps):
                    fixed = False
                    if auto_fix:
                        new_ef = sf + max(1, sec_to_frames(max_avail, fps))
                        clip.end_frame = new_ef
                        clip.end_sec = frames_to_sec(new_ef, fps)
                        fixed = True
                    issues.append(
                        PreflightIssue(
                            rule_id="DURATION_BOUND",
                            severity="warning" if fixed else "error",
                            message=f"片段 {clip.name} 超出素材真实时长 {clip.source_duration_sec:.2f}s，已自动截齐" if fixed else f"片段 {clip.name} 超出真实时长",
                            target_id=clip.id,
                            auto_fixable=True,
                            fixed=fixed,
                        )
                    )

            # 3. NORM_COORDS (Prevent pixel coordinate / off-screen black screen pitfall)
            r = clip.rect
            if abs(r.x) > 0.5 or abs(r.y) > 0.5 or r.width > 1.0 or r.height > 1.0:
                fixed = False
                if auto_fix:
                    r.x = max(-0.5, min(0.5, r.x))
                    r.y = max(-0.5, min(0.5, r.y))
                    r.width = max(0.05, min(1.0, r.width))
                    r.height = max(0.05, min(1.0, r.height))
                    fixed = True
                issues.append(
                    PreflightIssue(
                        rule_id="NORM_COORDS",
                        severity="warning" if fixed else "error",
                        message=f"片段 {clip.name} 坐标超出比例范围 [-0.5, 0.5]，已归一化纠偏" if fixed else f"片段 {clip.name} 坐标越界",
                        target_id=clip.id,
                        auto_fixable=True,
                        fixed=fixed,
                    )
                )

            # Overlap check within same track
            if i > 0:
                prev = track.clips[i - 1]
                if clip.start_frame < prev.end_frame:
                    fixed = False
                    if auto_fix:
                        dur_f = max(1, clip.end_frame - clip.start_frame)
                        clip.start_frame = prev.end_frame
                        clip.end_frame = clip.start_frame + dur_f
                        clip.start_sec = frames_to_sec(clip.start_frame, fps)
                        clip.end_sec = frames_to_sec(clip.end_frame, fps)
                        fixed = True
                    issues.append(
                        PreflightIssue(
                            rule_id="TRACK_COLLISION",
                            severity="warning" if fixed else "error",
                            message=f"轨道 {track.id} 片段 {clip.name} 与前片段撞车，已自动后移对齐" if fixed else f"轨道 {track.id} 片段碰撞",
                            target_id=clip.id,
                            auto_fixable=True,
                            fixed=fixed,
                        )
                    )

    # 4. AUDIO_SEPARATION check
    unmuted_vid = [
        c for t in project.tracks if t.kind == "video" for c in t.clips if c.media_type == "video" and not c.muted
    ]
    if len(unmuted_vid) > 1:
        issues.append(
            PreflightIssue(
                rule_id="AUDIO_SEPARATION",
                severity="warning",
                message=f"检测到 {len(unmuted_vid)} 个未静音视频片段同时混音，建议开启 separate_audio=True 抽离到 A1 轨防丢块",
                auto_fixable=False,
                fixed=False,
            )
        )

    # 8. SAFE_ZONE_FACE check for V3 sticker/overlay clips
    fbox = project.face_box or {"x_min": 0.31, "x_max": 0.69, "y_min": 0.14, "y_max": 0.64, "cx": 0.5}
    v3 = next((t for t in project.tracks if t.id == "V3"), None)
    if v3:
        for cl in v3.clips:
            if cl.media_type != "sticker":
                continue
            px = cl.rect.x + 0.5
            py = cl.rect.y + 0.5
            if (
                float(fbox.get("x_min", 0.31)) <= px <= float(fbox.get("x_max", 0.69))
                and float(fbox.get("y_min", 0.14)) <= py <= float(fbox.get("y_max", 0.64))
            ):
                fixed = False
                if auto_fix:
                    cl.rect.x = -0.32 if float(fbox.get("cx", 0.5)) > 0.56 else 0.32
                    cl.rect.y = 0.25
                    fixed = True
                issues.append(
                    PreflightIssue(
                        rule_id="SAFE_ZONE_FACE",
                        severity="warning" if fixed else "error",
                        message=f"V3 贴纸「{cl.name}」侵入说话人人脸安全区，已自动避让至安全角落" if fixed else f"V3 贴纸「{cl.name}」遮挡人脸",
                        target_id=cl.id,
                        auto_fixable=True,
                        fixed=fixed,
                    )
                )

    return _summarize_issues(issues)


def preflight_planning_table(
    table: VisualPlanningTable,
    auto_fix: bool = True,
    low_memory_2d: bool = True,
) -> PreflightReport:
    """Run pitfall checks (and auto-fix) on a VisualPlanningTable before rendering."""
    issues: list[PreflightIssue] = []
    fps = max(1, int(table.fps))

    streak_roll = ""
    streak_count = 0
    heavy_3d_count = 0

    for i, row in enumerate(table.rows):
        rid = f"row_{row.row_id}"
        # 1. FRAME_ALIGN
        s_snap = snap_time_to_frame(row.start, fps)
        e_snap = snap_time_to_frame(row.end, fps)
        if abs(row.start - s_snap) > 1e-4 or abs(row.end - e_snap) > 1e-4:
            if auto_fix:
                row.start = s_snap
                row.end = max(s_snap + frames_to_sec(1, fps), e_snap)
            issues.append(
                PreflightIssue(
                    rule_id="FRAME_ALIGN",
                    severity="warning" if auto_fix else "error",
                    message=f"第 {row.row_id} 行时间已对齐整数帧",
                    target_id=rid,
                    auto_fixable=True,
                    fixed=auto_fix,
                )
            )

        # Gap/overlap with previous row
        if i > 0:
            prev = table.rows[i - 1]
            if abs(row.start - prev.end) > (0.5 / fps):
                if auto_fix:
                    row.start = prev.end
                    if row.end <= row.start:
                        row.end = snap_time_to_frame(row.start + 2.5, fps)
                issues.append(
                    PreflightIssue(
                        rule_id="FRAME_ALIGN",
                        severity="warning" if auto_fix else "error",
                        message=f"第 {row.row_id} 行与上一行存在缝隙/重叠，已无缝吸附至 {prev.end:.3f}s",
                        target_id=rid,
                        auto_fixable=True,
                        fixed=auto_fix,
                    )
                )

        # 5. KEYWORD_BEAT_SYNC (Never snap trigger blindly to sentence start!)
        dur = max(0.2, row.end - row.start)
        if row.trigger_word and abs(row.trigger_time - row.start) < 0.04 and dur >= 1.0:
            if auto_fix:
                row.trigger_time = snap_time_to_frame(row.start + dur * 0.42, fps)
                row.auto_snapped = True
            issues.append(
                PreflightIssue(
                    rule_id="KEYWORD_BEAT_SYNC",
                    severity="warning" if auto_fix else "error",
                    message=f"第 {row.row_id} 行关键词「{row.trigger_word}」触发点偏早（卡在句首），已重对齐到 {row.trigger_time:.2f}s",
                    target_id=rid,
                    auto_fixable=True,
                    fixed=auto_fix,
                )
            )

        # 6. AB_ALTERNATION (Never >2 consecutive same roll_type — but NEVER clobber explicit user media / screenshots!)
        has_user_media = bool((row.data or {}).get("media_src") or (row.data or {}).get("user_asset_id"))
        if has_user_media:
            streak_roll = "USER_MEDIA"
            streak_count = 1
        elif row.roll_type == streak_roll:
            streak_count += 1
        else:
            streak_roll = row.roll_type
            streak_count = 1
        if streak_count > 2 and not has_user_media:
            if auto_fix:
                row.roll_type = "A-roll" if row.roll_type != "A-roll" else "B-roll"
                if row.roll_type == "A-roll":
                    row.speaker_layout = "fullscreen"
                    row.speaker_shape = "full"
                    row.speaker_x = 50.0
                    row.speaker_y = 50.0
                    row.speaker_scale = 1.08
                    row.sfx = "none"
                    row.transition_in = "cut"
                    if row.component_type not in ("halftone_sticker", "behind_head"):
                        row.component_type = "clean_talk"
                else:
                    row.speaker_layout = "pip_bottom_left"
                    row.speaker_shape = "cutout" if table.speaker_has_alpha else "circle"
                    row.speaker_x = 76.0
                    row.speaker_y = 66.0 if table.height > table.width else 72.0
                    row.speaker_scale = 0.64 if table.speaker_has_alpha else 0.36
                    row.component_type = "typewriter_board"
                streak_roll = row.roll_type
                streak_count = 1
            issues.append(
                PreflightIssue(
                    rule_id="AB_ALTERNATION",
                    severity="warning",
                    message=f"第 {row.row_id} 行连续超过 2 个同类镜头，已自动切换为「{row.component_type}」保持松紧呼吸节奏",
                    target_id=rid,
                    auto_fixable=True,
                    fixed=auto_fix,
                )
            )

        # 7. STATIC_DURATION (Allow natural 3-6.5s semantic sentences; auto-enable smooth punch-in zoom on >6.5s static shots!)
        has_dynamic_motion = bool(row.data.get("punch_in")) or row.component_type in (
            "broll_stage",
            "typewriter_board",
            "kinetic_wall",
            "torn_paper_gallery",
            "chat_bubble_flow",
        )
        if dur > 6.5 and not has_dynamic_motion:
            if auto_fix:
                row.data["punch_in"] = True
                if row.speaker_scale < 1.06 and row.speaker_shape == "full":
                    row.speaker_scale = 1.10
            issues.append(
                PreflightIssue(
                    rule_id="STATIC_DURATION",
                    severity="warning",
                    message=(
                        f"第 {row.row_id} 行单镜头 {dur:.1f}s 较长，已自动开启 1.10x 推镜呼吸动效防视觉疲劳"
                        if auto_fix
                        else f"第 {row.row_id} 行单镜头时长 {dur:.1f}s 超过 6.5s，建议开启推镜动效或拆镜"
                    ),
                    target_id=rid,
                    auto_fixable=True,
                    fixed=auto_fix,
                )
            )

        # 8. SAFE_ZONE_FACE (Sticker must not cover speaker's actual detected face box)
        fbox = table.face_box or {"x_min": 0.31, "x_max": 0.69, "y_min": 0.14, "y_max": 0.64, "cx": 0.5, "recommended_anchor": "chest_right"}
        safe_anchor = str(fbox.get("recommended_anchor") or ("chest_left" if float(fbox.get("cx", 0.5)) > 0.56 else "chest_right"))
        anchor = row.data.get("anchor")
        sx = row.data.get("sticker_x")
        sy = row.data.get("sticker_y")
        collides_xy = False
        if sx is not None and sy is not None:
            px = float(sx) + 0.5
            py = float(sy) + 0.5
            collides_xy = (
                float(fbox.get("x_min", 0.31)) <= px <= float(fbox.get("x_max", 0.69))
                and float(fbox.get("y_min", 0.14)) <= py <= float(fbox.get("y_max", 0.64))
            )
        if anchor == "center_face" or collides_xy:
            if auto_fix:
                row.data["anchor"] = safe_anchor
                if collides_xy:
                    row.data["sticker_x"] = -0.32 if safe_anchor == "chest_left" else 0.32
                    row.data["sticker_y"] = 0.25
            issues.append(
                PreflightIssue(
                    rule_id="SAFE_ZONE_FACE",
                    severity="warning" if auto_fix else "error",
                    message=f"第 {row.row_id} 行贴纸位置会遮挡说话人面部，已按动态人脸框自动避让至 {safe_anchor}",
                    target_id=rid,
                    auto_fixable=True,
                    fixed=auto_fix,
                )
            )

        # 9. LOW_MEM_2D guard
        if low_memory_2d and row.texture == "camera_3d":
            heavy_3d_count += 1
            if heavy_3d_count > 2:
                if auto_fix:
                    row.texture = "2d_canvas"
                issues.append(
                    PreflightIssue(
                        rule_id="LOW_MEM_2D",
                        severity="info",
                        message=f"第 {row.row_id} 行已启用 2D 画布低内存安全降级（防 8GB 内存爆掉）",
                        target_id=rid,
                        auto_fixable=True,
                        fixed=auto_fix,
                    )
                )

    return _summarize_issues(issues)


def _summarize_issues(issues: list[PreflightIssue]) -> PreflightReport:
    err_cnt = sum(1 for x in issues if x.severity == "error" and not x.fixed)
    warn_cnt = sum(1 for x in issues if x.severity == "warning" and not x.fixed)
    fixed_cnt = sum(1 for x in issues if x.fixed)
    score = max(0, 100 - err_cnt * 25 - warn_cnt * 8)
    return PreflightReport(
        passed=(err_cnt == 0),
        score=score,
        fixed_count=fixed_cnt,
        error_count=err_cnt,
        warning_count=warn_cnt,
        issues=issues,
    )
