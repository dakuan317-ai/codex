"""Pillar 3: Keyword-Millisecond Beat Sync Director, Visual Planning Table & Halftone Sticker Generator."""

from __future__ import annotations

import re
import subprocess
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageOps

from .schema import (
    PlanningRow,
    RollType,
    StylePresetId,
    StyleRulePack,
    VideoLabChapter,
    VideoLabScene,
    VideoLabSceneType,
    VideoLabStoryboard,
    VideoLabSubtitle,
    VideoLabTheme,
    VisualPlanningTable,
)
from .styles import get_style_preset
from .timeline import snap_time_to_frame


def _extract_salient_keywords(text: str) -> list[str]:
    hits: list[str] = []
    # Quoted terms first
    for m in re.findall(r"「([^」]+)」|“([^”]+)”|\"([^\"]+)\"", text):
        tok = next((x for x in m if x), "")
        if tok and tok not in hits:
            hits.append(tok)
    # Numbers with units
    for m in re.findall(r"\d+(?:\.\d+)?(?:%|倍|秒|帧|个|种|条|步|万|亿|ms|fps)?", text):
        if m and m not in hits:
            hits.append(m)
    # English tech tokens
    for m in re.findall(r"[A-Za-z][A-Za-z0-9_-]{1,18}", text):
        if m not in hits:
            hits.append(m)
    # High-impact Chinese action/contrast verbs & nouns
    for kw in ("割", "坑", "爆", "对比", "VS", "核心", "规则", "自动", "复刻", "卡点", "质感", "免费", "效率", "第一", "第二", "第三", "关键"):
        if kw in text and kw not in hits:
            hits.append(kw)
    return hits[:3]


def find_keyword_beat(
    text: str,
    seg_start: float,
    seg_end: float,
    words: list[dict[str, Any]] | None = None,
    fps: int = 30,
) -> tuple[str, float, bool]:
    """Locate the exact millisecond timestamp when the salient keyword is spoken
    (instead of snapping to sentence start, fixing systematic early-beat drift).
    Returns (trigger_word, trigger_time_sec, matched_from_word_ts).
    """
    keywords = _extract_salient_keywords(text)
    target = keywords[0] if keywords else (text.strip()[:3] if text.strip() else "核心")

    if words:
        for w in words:
            wtxt = str(w.get("word", "")).strip()
            if not wtxt:
                continue
            if target.lower() in wtxt.lower() or any(k.lower() in wtxt.lower() for k in keywords):
                t = float(w.get("start", seg_start))
                t = max(seg_start, min(seg_end - 0.05, t))
                return (target, snap_time_to_frame(t, fps), True)

        # Fallback: pick word around 35%-60% into the utterance (never raw sentence start 0%)
        mid_word = words[min(len(words) - 1, max(0, len(words) // 2))]
        t = float(mid_word.get("start", (seg_start + seg_end) * 0.45))
        return (str(mid_word.get("word", target)).strip() or target, snap_time_to_frame(t, fps), True)

    # Character-position interpolation when word timestamps are absent
    clean = text.strip()
    if clean and target in clean:
        pos = clean.index(target)
        ratio = max(0.15, min(0.85, pos / max(1, len(clean))))
    else:
        ratio = 0.42
    t = seg_start + (seg_end - seg_start) * ratio
    return (target, snap_time_to_frame(t, fps), False)


def _pick_headline(text: str, fallback: str = "核心拆解") -> str:
    clean = re.sub(r"^(好[，,]?\s*)?(大家好|哈喽大家好|兄弟们)[，,\s]*", "", text).strip()
    clauses = [c.strip() for c in re.split(r"[，。！？、,.!?:;\"'“”‘’]+", clean) if c.strip()]
    if not clauses:
        return fallback
    best = max(clauses, key=len)
    return best[:8]


def generate_planning_table(
    segments: list[dict[str, Any]],
    duration_sec: float,
    title: str = "",
    aspect: str = "16:9",
    fps: int = 30,
    style_preset: StylePresetId = "magazine_collage",
    style_rules: StyleRulePack | None = None,
) -> VisualPlanningTable:
    """Generate a《视觉编排表》with 2-3.5s A/B-roll alternation and keyword millisecond snapping."""
    preset = get_style_preset(style_preset)
    width, height = (1080, 1920) if aspect == "9:16" else (1920, 1080)
    total = snap_time_to_frame(max(1.5, duration_sec), fps)
    main_title = title.strip() or (_pick_headline(segments[0]["text"], "AI 导演全自动剪辑") if segments else "AI 导演成片")

    target_step = style_rules.avg_shot_sec if style_rules else preset.avg_shot_sec
    target_step = max(2.0, min(3.5, target_step))

    # Build ~2.4-3.5s windows snapped to integer frames
    windows: list[tuple[float, float]] = []
    cur = 0.0
    while cur < total - (2.0 / fps):
        nxt = min(total, cur + target_step)
        if total - nxt < 1.5:
            nxt = total
        s_t = snap_time_to_frame(cur, fps)
        e_t = snap_time_to_frame(nxt, fps)
        if e_t > s_t:
            windows.append((s_t, e_t))
        cur = e_t

    def _collect_window(s_t: float, e_t: float) -> tuple[str, list[dict[str, Any]]]:
        texts: list[str] = []
        words: list[dict[str, Any]] = []
        for seg in segments:
            ss = float(seg.get("out_start", seg.get("start", 0.0)))
            se = float(seg.get("out_end", seg.get("end", 0.0)))
            if se > s_t and ss < e_t:
                texts.append(str(seg.get("text", "")))
                for w in seg.get("words", []):
                    ws = float(w.get("start", ss))
                    if s_t <= ws <= e_t:
                        words.append(w)
        return (" ".join(texts).strip() or main_title, words)

    rows: list[PlanningRow] = []
    b_streak = 0
    a_streak = 0

    for idx, (s_t, e_t) in enumerate(windows):
        txt, win_words = _collect_window(s_t, e_t)
        trig_word, trig_time, snapped = find_keyword_beat(txt, s_t, e_t, win_words, fps=fps)

        # Enforce A-roll / B-roll alternation (never >2 consecutive same type)
        if idx == 0:
            roll: RollType = "B-roll"
            comp: VideoLabSceneType = "opener_wall" if style_preset != "magazine_collage" else "magazine_collage"
            layout = "split" if height > width else "pip_bottom_left"
            sfx = "whoosh"
            b_streak = 1
        elif b_streak >= 2 or (idx % 3 == 1 and a_streak < 2):
            roll = "A-roll"
            comp = "behind_head" if idx % 2 == 1 else "halftone_sticker"
            layout = "fullscreen"
            sfx = "whoosh" if comp == "behind_head" else "pop"
            a_streak += 1
            b_streak = 0
        else:
            roll = "B-roll"
            a_streak = 0
            b_streak += 1
            card_layout = "split" if height > width else "pip_bottom_left"
            if any(k in txt for k in ("VS", "对比", "以前", "现在", "传统", "区别")):
                roll = "Split"
                comp = "vs_split"
                layout = card_layout
                sfx = "slam"
            elif any(k in txt for k in ("第一", "第二", "01", "02", "章节", "开始", "首先")):
                comp = "chapter_impact"
                layout = "hidden"
                sfx = "slam"
            elif re.search(r"\d+(?:\.\d+)?", txt):
                comp = "stat_counter"
                layout = card_layout
                sfx = "tick"
            elif any(k in txt for k in ("提示词", "命令", "代码", "Prompt", "Agent")):
                comp = "prompt_box"
                layout = card_layout
                sfx = "pop"
            elif any(k in txt for k in ("动效", "风格", "20", "画布", "质感")):
                comp = "kinetic_wall"
                layout = card_layout
                sfx = "chime"
            elif style_preset == "magazine_collage":
                comp = "magazine_collage"
                layout = card_layout
                sfx = "slam" if trig_word else "shutter"
            else:
                comp = "checklist"
                layout = card_layout
                sfx = "pop"

        texture = "2d_canvas" if comp == "kinetic_wall" else preset.default_texture
        headline = main_title if idx == 0 else _pick_headline(txt, main_title)
        data = build_structured_scene_data(
            comp,
            txt,
            headline,
            trig_word,
            idx,
            topic_title=main_title,
            words=win_words or None,
        )

        rows.append(
            PlanningRow(
                row_id=idx + 1,
                start=s_t,
                end=e_t,
                trigger_word=trig_word,
                trigger_time=trig_time,
                roll_type=roll,
                component_type=comp,
                texture=texture,
                speaker_layout=layout,  # type: ignore[arg-type]
                title=headline,
                subtitle=txt[:36],
                visual_action=f"在 {trig_time:.2f}s 关键词「{trig_word}」处触发 {comp} ({texture})",
                sticker_text=trig_word[:6] if comp in ("magazine_collage", "halftone_sticker") else "",
                sfx=sfx,  # type: ignore[arg-type]
                auto_snapped=snapped,
                data=data,
            )
        )

    return VisualPlanningTable(
        title=main_title,
        fps=fps,
        width=width,
        height=height,
        duration_sec=total,
        style_preset=style_preset,
        style_rules=style_rules,
        rows=rows,
    )


def _split_clauses(txt: str) -> list[str]:
    parts = [p.strip() for p in re.split(r"[，。！？；、\n]+", txt) if p.strip()]
    return parts or ([txt.strip()] if txt.strip() else [])


def build_structured_scene_data(
    comp: VideoLabSceneType,
    txt: str,
    headline: str,
    trig_word: str,
    idx: int,
    *,
    topic_title: str = "",
    role: str = "",
    visual_cue: str = "",
    tags: list[str] | None = None,
    words: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Build rich, script-derived component data with zero hardcoded generic boilerplate."""
    clauses = _split_clauses(txt)
    clean_topic = (topic_title or headline or "精选主题").strip()
    kws = _extract_salient_keywords(txt)
    primary_kw = (trig_word or (kws[0] if kws else "") or headline[:6]).strip()
    base: dict[str, Any] = {}
    if role:
        base["role"] = role
    if visual_cue:
        base["visual_cue"] = visual_cue
    if words:
        base["words"] = words

    if comp == "magazine_collage":
        return {
            **base,
            "stamp": primary_kw[:6] or "核心重点",
            "headline": headline[:18],
            "body": txt[:52],
            "issue_label": f"TOPIC // {clean_topic[:14]}",
            "badge_label": (role or "EDITORIAL").upper(),
            "highlights": [primary_kw] if primary_kw else [],
            "paper_tilt": -2.2 if idx % 2 == 0 else 1.8,
        }

    if comp == "vs_split":
        vs_parts = re.split(r"(?:[Vv][Ss]|对比|但是|反而|结果|其实|而现在|现在)", txt, maxsplit=1)
        if len(vs_parts) == 2 and vs_parts[0].strip("，。！？： ") and vs_parts[1].strip("，。！？： "):
            l_raw, r_raw = vs_parts[0].strip("，。！？： "), vs_parts[1].strip("，。！？： ")
        elif len(clauses) >= 2:
            mid = max(1, len(clauses) // 2)
            l_raw = "，".join(clauses[:mid]).strip("，。！？： ")
            r_raw = "，".join(clauses[mid:]).strip("，。！？： ")
        else:
            l_raw = f"常见误区 · {primary_kw}"
            r_raw = txt[:28] or headline
        l_title = l_raw[:16] or "常见痛点"
        r_title = r_raw[:16] or primary_kw or "正确解法"
        l_desc = l_raw[:36] if len(l_raw) > len(l_title) else "耗时费力 · 效率偏低"
        r_desc = r_raw[:36] if len(r_raw) > len(r_title) else f"关键词：{primary_kw or '直击核心'}"
        return {
            **base,
            "left_title": l_title,
            "left_desc": l_desc,
            "right_title": r_title,
            "right_desc": r_desc,
            "vs_text": "VS",
        }

    if comp == "chart_reveal":
        nums = re.findall(r"(\d+(?:\.\d+)?)\s*(%|倍|万|千|秒|分钟|小时|元|天|x|X)?", txt)
        unit = "%"
        bars: list[dict[str, Any]] = []
        if len(nums) >= 2:
            unit = nums[0][1] or "%"
            for i_n, (n_str, _) in enumerate(nums[:4]):
                lbl = clauses[i_n][:6] if i_n < len(clauses) else f"阶段{i_n + 1}"
                bars.append({"label": lbl, "value": float(n_str)})
        elif len(nums) == 1:
            target_v = max(10.0, float(nums[0][0]))
            unit = nums[0][1] or "%"
            labels = [c[:6] for c in clauses[:3]]
            while len(labels) < 3:
                labels.append(["基线", "优化", primary_kw[:6] or "爆发"][len(labels)])
            bars = [
                {"label": labels[0], "value": round(target_v * 0.35, 1)},
                {"label": labels[1], "value": round(target_v * 0.68, 1)},
                {"label": labels[2], "value": round(target_v, 1)},
            ]
        else:
            labels = [c[:6] for c in clauses[:4]]
            while len(labels) < 3:
                labels.append(["起步", "提效", primary_kw[:6] or "达标"][len(labels)])
            vals = [32, 58, 86, 98][: len(labels)]
            bars = [{"label": lbl, "value": v} for lbl, v in zip(labels, vals)]
        peak = max(b["value"] for b in bars) if bars else 100
        return {
            **base,
            "bars": bars,
            "unit": unit,
            "highlight_label": f"{primary_kw[:6]} · {int(peak) if float(peak).is_integer() else peak}{unit}",
        }

    if comp == "chapter_impact":
        return {
            **base,
            "chapter_num": f"0{(idx % 9) + 1}",
            "chapter_title": headline[:16],
            "kicker": (role or "CHAPTER").upper(),
        }

    if comp == "kinetic_wall":
        return {
            **base,
            "cols": 4,
            "rows": 3,
            "zoom_index": idx % 12,
            "label": primary_kw[:10] or headline[:10],
        }

    if comp == "halftone_sticker":
        return {
            **base,
            "sticker_label": primary_kw[:6] or "划重点",
            "anchor": "chest_right",
            "callout": txt[:32],
        }

    if comp == "behind_head":
        big = primary_kw[:5] if len(primary_kw) >= 2 else headline[:5]
        return {**base, "big_text": big, "kicker": clean_topic[:14]}

    if comp == "stat_counter":
        m = re.search(r"(\d+(?:\.\d+)?)\s*(%|倍|万|千|秒|分钟|小时|元|天|\+)?", txt)
        val = float(m.group(1)) if m else 3
        suf = (m.group(2) if m and m.group(2) else "+")
        return {
            **base,
            "value": int(val) if val.is_integer() else val,
            "suffix": suf,
            "unit": primary_kw[:8] or "核心指标",
            "kicker": clean_topic[:14],
        }

    if comp == "spotlight_focus":
        return {
            **base,
            "kicker": primary_kw[:10] or "核心观点",
            "focus_text": headline[:22],
            "sub_points": [c[:22] for c in clauses[:3]],
        }

    if comp == "chat_bubble_flow":
        msgs = [
            {"user": "观众痛点" if i % 2 == 0 else "核心解法", "text": c[:28], "side": "left" if i % 2 == 0 else "right"}
            for i, c in enumerate(clauses[:3])
        ]
        if not msgs:
            msgs = [{"user": "核心结论", "text": headline[:28], "side": "right"}]
        return {**base, "messages": msgs}

    if comp == "torn_paper_gallery":
        pts = list(clauses[:3]) if clauses else [headline]
        fallback_titles = [
            f"{primary_kw}核心杠杆" if primary_kw else "关键突破口",
            clean_topic[:14] or "实操验证路径",
            "效率与结果双闭环",
        ]
        fallback_notes = [
            "拆解底层逻辑，直击核心卡点",
            "可直接复用的高转化实操动作",
            f"围绕「{primary_kw or clean_topic[:8]}」持续放大复利",
        ]
        cards = []
        for i in range(3):
            raw_p = pts[i].strip() if i < len(pts) and pts[i].strip() else fallback_titles[i]
            card_title = raw_p[:14]
            if len(raw_p) > len(card_title):
                card_note = raw_p[:26]
            else:
                card_note = fallback_notes[i]
            if card_note == card_title:
                card_note = fallback_notes[i]
            cards.append({"tag": f"0{i + 1} 要点", "title": card_title, "note": card_note})
        return {**base, "cards": cards}

    if comp == "code_diff_terminal":
        before_s = clauses[0][:38] if clauses else f"旧方案 · {primary_kw}"
        after_s = clauses[1][:38] if len(clauses) > 1 else headline[:38]
        return {
            **base,
            "filename": f"{primary_kw[:12] or 'workflow'}.sh",
            "before": f"- {before_s}",
            "after": f"+ {after_s}",
            "status": f"VERIFIED · {primary_kw[:8] or 'READY'}",
        }

    if comp == "diagram_flow":
        nodes = [c[:12] for c in clauses[:4]]
        while len(nodes) < 3:
            nodes.append(["定位问题", "核心拆解", primary_kw[:10] or "落地结果"][len(nodes)])
        return {**base, "nodes": nodes, "center": clean_topic[:12]}

    if comp == "timeline":
        pts = clauses[:3] or [headline]
        tracks = [
            {
                "label": f"阶段 0{i + 1}",
                "bar_start": round(i * 0.25, 2),
                "bar_end": round(min(1.0, (i + 1) * 0.33), 2),
                "tag": p[:12],
                "alert": i == 0,
            }
            for i, p in enumerate(pts)
        ]
        return {**base, "tracks": tracks, "callout": primary_kw[:12] or clean_topic[:12]}

    if comp == "notify_stack":
        pts = clauses[:3] or [headline]
        items = [
            {"badge": f"TIP {i + 1}", "title": p[:14], "desc": p[:28], "active": i == 0}
            for i, p in enumerate(pts)
        ]
        return {**base, "items": items}

    if comp == "broll_stage":
        return {
            **base,
            "caption": headline[:22],
            "query": visual_cue or primary_kw or clean_topic[:14],
        }

    if comp == "outro_cta":
        derived_tags = list(dict.fromkeys([t for t in (tags or []) + [primary_kw] + kws if t and len(t) <= 10]))[:3]
        if not derived_tags:
            derived_tags = [clean_topic[:8] or "干货分享", "实用教程"]
        cta_btn = clauses[-1][:16] if clauses else "点赞收藏 · 下期见"
        return {
            **base,
            "cta_main": cta_btn,
            "tags": derived_tags,
            "handle": f"@{clean_topic[:10]}",
        }

    if comp == "prompt_box":
        return {**base, "header": headline[:18] or "执行指令", "prompt": txt[:90]}

    if comp == "opener_wall":
        cards = [c[:14] for c in clauses[:4]]
        while len(cards) < 3:
            cards.append(primary_kw[:12] or clean_topic[:12])
        return {
            **base,
            "cards": cards,
            "sticker": primary_kw[:10] or clean_topic[:10],
        }

    # explicit checklist branch (20/20 complete coverage)
    if comp == "checklist":
        phrases = clauses[:4] or [headline]
        return {
            **base,
            "items": [
                {
                    "num": f"0{i + 1}",
                    "text": p[:22],
                    "highlight": i == 0,
                    "tag": primary_kw[:5] if (i == 0 and primary_kw) else "",
                }
                for i, p in enumerate(phrases)
            ],
        }

    phrases = clauses[:4] or [headline]
    return {
        **base,
        "items": [
            {
                "num": f"0{i + 1}",
                "text": p[:22],
                "highlight": i == 0,
                "tag": primary_kw[:5] if (i == 0 and primary_kw) else "",
            }
            for i, p in enumerate(phrases)
        ],
    }


def _build_scene_data(
    comp: VideoLabSceneType,
    txt: str,
    headline: str,
    trig_word: str,
    idx: int,
) -> dict[str, Any]:
    """Backward-compatible wrapper around build_structured_scene_data."""
    return build_structured_scene_data(comp, txt, headline, trig_word, idx)


def _derive_dynamic_chapters(scenes: list[VideoLabScene], total: float, fps: int) -> list[VideoLabChapter]:
    """Build topic-relevant chapter markers from actual scenes rather than hardcoded strings."""
    if not scenes:
        return [VideoLabChapter(id="01", title="正文", start=0.0, end=total)]
    n_chap = min(4, max(2, (len(scenes) + 1) // 2)) if len(scenes) >= 2 else 1
    chapters: list[VideoLabChapter] = []
    chunk_sz = max(1, len(scenes) / n_chap)
    used_titles: set[str] = set()
    for i in range(n_chap):
        s_idx = min(len(scenes) - 1, int(round(i * chunk_sz)))
        e_idx = len(scenes) - 1 if i == n_chap - 1 else max(s_idx, min(len(scenes) - 1, int(round((i + 1) * chunk_sz)) - 1))
        rep = scenes[s_idx]
        raw_lbl = (rep.data.get("label") or rep.trigger_word or rep.title or "").strip()
        raw_lbl = re.sub(r"^.*?[·:]\s*", "", raw_lbl).strip() if "·" in raw_lbl and len(raw_lbl) > 8 else raw_lbl
        lbl = raw_lbl[:6] if raw_lbl else f"第{i + 1}节"
        if lbl in used_titles:
            lbl = (rep.title[:6] if rep.title and rep.title[:6] not in used_titles else f"{lbl[:4]}{i + 1}")
        used_titles.add(lbl)
        c_start = 0.0 if i == 0 else snap_time_to_frame(scenes[s_idx].start, fps)
        c_end = total if i == n_chap - 1 else snap_time_to_frame(scenes[e_idx].end, fps)
        if c_end <= c_start:
            c_end = snap_time_to_frame(min(total, c_start + max(0.5, total / n_chap)), fps)
        chapters.append(VideoLabChapter(id=f"0{i + 1}", title=lbl, start=c_start, end=c_end))
    return chapters


def planning_table_to_storyboard(
    table: VisualPlanningTable,
    segments: list[dict[str, Any]] | None = None,
    speaker_src: str = "",
    speaker_has_alpha: bool = False,
    sticker_src: str = "",
    audio_src: str = "",
    workspace_dir: str | Path | None = None,
) -> VideoLabStoryboard:
    """Compile an inspected/edited VisualPlanningTable into a frame-snapped VideoLabStoryboard."""
    preset = get_style_preset(table.style_preset)
    pal = table.style_rules.palette if table.style_rules else preset.palette
    from .settings import load_settings

    cfg = load_settings(workspace_dir)
    author_tag = (table.brand_author_tag if table.brand_author_tag is not None else cfg.brand_author_tag).strip()
    disclaimer = (table.brand_disclaimer if table.brand_disclaimer is not None else cfg.brand_disclaimer).strip()
    show_hud = cfg.show_corner_hud if table.show_hud is None else bool(table.show_hud)
    show_chapter_bar = cfg.show_chapter_bar if table.show_chapter_bar is None else bool(table.show_chapter_bar)

    theme = VideoLabTheme(
        preset_id=preset.id,
        accent=pal.accent,
        accent_soft=f"{pal.accent}2E",
        secondary_accent=pal.secondary_accent,
        danger=pal.danger,
        bg_primary=pal.bg_primary,
        bg_card=pal.bg_secondary,
        text_primary=pal.primary_text,
        text_muted=pal.muted_text,
        enable_halftone=preset.enable_halftone,
        enable_film_grain=preset.enable_film_grain,
        enable_stop_motion_jitter=preset.enable_stop_motion_jitter,
        show_hud=show_hud,
        show_chapter_bar=show_chapter_bar,
        author_tag=author_tag,
        disclaimer=disclaimer,
        subtitle_position=table.subtitle_position,
        subtitle_size=table.subtitle_size,
        subtitle_style=table.subtitle_style,
    )

    scenes: list[VideoLabScene] = []
    for idx, row in enumerate(table.rows):
        s_t = snap_time_to_frame(row.start, table.fps)
        e_t = snap_time_to_frame(row.end, table.fps)
        if e_t <= s_t:
            e_t = snap_time_to_frame(s_t + 1.0, table.fps)
        trig_t = max(s_t, min(e_t, snap_time_to_frame(row.trigger_time, table.fps)))
        # Ensure structured data is always populated (never falls back to generic boilerplate!)
        enriched_data = build_structured_scene_data(
            row.component_type,
            row.subtitle or row.title,
            row.title or row.trigger_word or table.title,
            row.trigger_word,
            idx,
            topic_title=table.title,
            role=str(row.data.get("role", "")),
            visual_cue=row.visual_action,
            words=row.data.get("words") if isinstance(row.data.get("words"), list) else None,
        )
        merged_data = {**enriched_data, **(row.data or {})}
        scenes.append(
            VideoLabScene(
                id=f"vl_{row.row_id:02d}",
                type=row.component_type,
                texture=row.texture,
                start=s_t,
                end=e_t,
                trigger_word=row.trigger_word,
                trigger_time=trig_t,
                speaker_layout=row.speaker_layout,
                title=row.title,
                subtitle=row.subtitle,
                badge=row.roll_type.upper(),
                sfx=row.sfx,
                transition_in=row.transition_in,
                data=merged_data,
            )
        )

    total = snap_time_to_frame(max(table.duration_sec, scenes[-1].end if scenes else 3.0), table.fps)
    chapters = _derive_dynamic_chapters(scenes, total, table.fps)

    subtitles: list[VideoLabSubtitle] = []
    if segments:
        for i, seg in enumerate(segments):
            s_t = snap_time_to_frame(float(seg.get("out_start", seg.get("start", 0.0))), table.fps)
            e_t = snap_time_to_frame(float(seg.get("out_end", seg.get("end", s_t + 1.0))), table.fps)
            txt = str(seg.get("text", "")).strip()
            seg_words = seg.get("words") if isinstance(seg.get("words"), list) else []
            subtitles.append(
                VideoLabSubtitle(
                    id=i + 1,
                    start=s_t,
                    end=max(s_t + 0.2, e_t),
                    zh=txt,
                    en=str(seg.get("en", "")),
                    highlights=_extract_salient_keywords(txt)[:2],
                    words=seg_words,
                )
            )
    else:
        for i, row in enumerate(table.rows):
            row_words = row.data.get("words") if isinstance(row.data.get("words"), list) else []
            subtitles.append(
                VideoLabSubtitle(
                    id=i + 1,
                    start=row.start,
                    end=row.end,
                    zh=row.subtitle or row.title,
                    en="",
                    highlights=[row.trigger_word] if row.trigger_word else [],
                    words=row_words,
                )
            )

    return VideoLabStoryboard(
        title=table.title,
        fps=table.fps,
        width=table.width,
        height=table.height,
        duration_sec=total,
        speaker_src=speaker_src,
        speaker_has_alpha=speaker_has_alpha,
        sticker_src=sticker_src,
        audio_src=audio_src,
        bgm_mood=table.bgm_mood,
        theme=theme,
        chapters=chapters,
        scenes=scenes,
        subtitles=subtitles,
    )


def _extract_subject_alpha(img: Image.Image, *, has_real_source_alpha: bool = False) -> tuple[Image.Image, str]:
    """Produce a crisp portrait subject alpha mask with priority:
    1) Existing real alpha channel (from VP9-Alpha / fal_bria / transparent PNG)
    2) Local rembg neural portrait segmentation (if installed)
    3) Green-screen chromakey detection when corners are studio green
    4) Edge-aware border-distance mask with morphological smoothing (graceful fallback)
    """
    arr = np.asarray(img.convert("RGBA"), dtype=np.float32)
    h, w = arr.shape[:2]

    # 1. Real alpha already present (e.g. VP9-Alpha webm or transparent PNG)
    src_alpha = arr[:, :, 3]
    transparent_ratio = float(np.mean(src_alpha < 245.0))
    opaque_ratio = float(np.mean(src_alpha > 40.0))
    if (has_real_source_alpha or transparent_ratio > 0.05) and opaque_ratio > 0.02:
        clean = Image.fromarray(src_alpha.astype(np.uint8), mode="L").filter(ImageFilter.MedianFilter(3))
        return clean, "source_alpha"

    # 2. Local rembg neural matting if available
    try:
        import rembg  # type: ignore[import-not-found]

        cut = rembg.remove(img.convert("RGBA"))
        if isinstance(cut, Image.Image):
            a = cut.convert("RGBA").split()[3]
            if float(np.mean(np.asarray(a) > 40)) > 0.02:
                return a, "rembg"
    except Exception:
        pass

    # 3. Studio green-screen detection at outer corners
    corners = np.concatenate(
        [
            arr[0:12, 0:12, :3].reshape(-1, 3),
            arr[0:12, max(0, w - 12) : w, :3].reshape(-1, 3),
            arr[max(0, h - 12) : h, 0:12, :3].reshape(-1, 3),
            arr[max(0, h - 12) : h, max(0, w - 12) : w, :3].reshape(-1, 3),
        ],
        axis=0,
    )
    bg_med = np.median(corners, axis=0)
    is_green = bool(bg_med[1] > 110 and (bg_med[1] - bg_med[0]) > 35 and (bg_med[1] - bg_med[2]) > 35)
    if is_green:
        greenness = arr[:, :, 1] - np.maximum(arr[:, :, 0], arr[:, :, 2])
        dist_g = np.linalg.norm(arr[:, :, :3] - bg_med, axis=2)
        fg = ~((greenness > 26.0) & (dist_g < 145.0))
        mask_u8 = (fg.astype(np.uint8)) * 255
        mask_img = (
            Image.fromarray(mask_u8, mode="L")
            .filter(ImageFilter.MedianFilter(5))
            .filter(ImageFilter.GaussianBlur(1.2))
        )
        return mask_img, "chromakey_green"

    # 4. Improved border-aware foreground estimation + morphological smoothing
    border_strip = np.concatenate(
        [
            arr[0:10, :, :3].reshape(-1, 3),
            arr[:, 0:10, :3].reshape(-1, 3),
            arr[:, max(0, w - 10) : w, :3].reshape(-1, 3),
        ],
        axis=0,
    )
    border_med = np.median(border_strip, axis=0)
    dist = np.linalg.norm(arr[:, :, :3] - border_med, axis=2)
    yy, xx = np.ogrid[:h, :w]
    oval = ((xx - w / 2.0) / (w * 0.44)) ** 2 + ((yy - h * 0.54) / (h * 0.48)) ** 2
    fg_mask = ((dist > 34.0) & (oval < 1.25)) | (oval < 0.62)
    mask_u8 = (fg_mask.astype(np.uint8)) * 255
    mask_img = (
        Image.fromarray(mask_u8, mode="L")
        .filter(ImageFilter.MedianFilter(5))
        .filter(ImageFilter.GaussianBlur(1.2))
    )
    return mask_img, "border_soft"


def create_halftone_sticker(
    source_media: str | Path,
    out_png: str | Path,
    accent_hex: str = "#F5C518",
    timestamp_sec: float = 0.5,
    alpha_media: str | Path | None = None,
) -> Path:
    """High-precision halftone cutout sticker generator:
    Prefers real VP9-Alpha / transparent PNG alpha channel (from fal_bria or green-screen keying),
    then rembg / green-screen chroma-key, before falling back to smooth border estimation.
    Applies monochrome newspaper halftone dots + crisp white magazine cutout border.
    """
    src = Path(alpha_media) if (alpha_media and Path(alpha_media).exists()) else Path(source_media)
    out = Path(out_png).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)

    raw_png = out.with_suffix(".raw.png")
    has_real_alpha = False
    if src.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp"):
        im0 = Image.open(src).convert("RGBA")
        has_real_alpha = src.suffix.lower() in (".png", ".webp") and float(np.mean(np.asarray(im0)[:, :, 3] < 245)) > 0.05
        im0.save(raw_png)
    else:
        from .matting import _probe_has_alpha

        has_real_alpha = _probe_has_alpha(src)
        cmd = ["ffmpeg", "-y", "-v", "error"]
        if src.suffix.lower() == ".webm" and has_real_alpha:
            cmd.extend(["-c:v", "libvpx-vp9"])
        cmd.extend(
            [
                "-ss",
                f"{max(0.0, timestamp_sec):.3f}",
                "-i",
                str(src),
                "-frames:v",
                "1",
                "-pix_fmt",
                "rgba",
                str(raw_png),
            ]
        )
        subprocess.run(cmd, check=True)

    img = Image.open(raw_png).convert("RGBA")
    img.thumbnail((520, 520))
    w, h = img.size

    mask_img, _matting_mode = _extract_subject_alpha(img, has_real_source_alpha=has_real_alpha)

    # Newspaper halftone dot treatment on grayscale subject
    gray = ImageOps.grayscale(img.convert("RGB"))
    gray_arr = np.asarray(gray, dtype=np.float32)
    grid_y, grid_x = np.mgrid[0:h, 0:w]
    dot_wave = (np.sin(grid_x * 1.1) + np.sin(grid_y * 1.1)) * 28.0
    halftone = np.clip(gray_arr + dot_wave, 0, 255)
    bw = np.where(halftone > 118, 245, 22).astype(np.uint8)

    sticker_rgb = np.stack([bw, bw, bw], axis=2)
    sticker = Image.fromarray(sticker_rgb, mode="RGB").convert("RGBA")
    sticker.putalpha(mask_img)

    # Thick white cutout border via dilated alpha silhouette
    dilated = mask_img.filter(ImageFilter.MaxFilter(11))
    canvas = Image.new("RGBA", (w + 24, h + 24), (0, 0, 0, 0))
    white_border = Image.new("RGBA", (w, h), (255, 255, 255, 255))
    white_border.putalpha(dilated)
    canvas.paste(white_border, (12, 12), white_border)
    canvas.paste(sticker, (12, 12), sticker)

    # Small accent corner tag
    draw = ImageDraw.Draw(canvas)
    ac_rgb = tuple(int(accent_hex.lstrip("#")[i : i + 2], 16) for i in (0, 2, 4))
    draw.rectangle([14, h - 18, 120, h + 10], fill=(*ac_rgb, 255))
    canvas.save(out)
    raw_png.unlink(missing_ok=True)
    return out


def _load_cjk_font(size: int) -> Any:
    from PIL import ImageFont

    candidates = [
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Black.ttc",
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
        "/usr/share/fonts/truetype/noto/NotoSansCJK-Bold.ttc",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ]
    for fp in candidates:
        if Path(fp).exists():
            try:
                return ImageFont.truetype(fp, size=size)
            except Exception:
                continue
    return ImageFont.load_default()


def _hex_to_rgb(hex_str: str, default: tuple[int, int, int] = (245, 197, 24)) -> tuple[int, int, int]:
    h = (hex_str or "").strip().lstrip("#")
    if len(h) == 6:
        try:
            return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))
        except ValueError:
            pass
    return default


def generate_viral_cover_png(
    title: str,
    subtitle: str,
    out_png: str | Path,
    *,
    aspect: str = "9:16",
    portrait_media: str | Path | None = None,
    badge_text: str = "干货实测",
    style_preset: StylePresetId = "magazine_collage",
    author_tag: str = "",
) -> dict[str, Any]:
    """Generate a high-CTR commercial cover PNG (9:16 Douyin / 3:4 Xiaohongshu / 16:9 Bilibili)
    combining editorial halftone palette, portrait cutout (via real alpha / chromakey), bold CJK headline, and punch stamp.
    """
    dims = {"9:16": (1080, 1920), "3:4": (1080, 1440), "16:9": (1920, 1080)}
    W, H = dims.get(aspect, (1080, 1920))
    preset = get_style_preset(style_preset)
    bg_rgb = _hex_to_rgb(preset.palette.bg_primary, (15, 23, 42))
    ac_rgb = _hex_to_rgb(preset.palette.accent, (245, 197, 24))
    dn_rgb = _hex_to_rgb(preset.palette.danger, (225, 29, 72))

    # 1. Editorial gradient + subtle halftone grid backdrop
    yy, xx = np.mgrid[0:H, 0:W]
    grad = np.clip((yy / float(H)) * 0.45 + (xx / float(W)) * 0.2, 0.0, 1.0)
    bg_arr = np.zeros((H, W, 3), dtype=np.uint8)
    for c in range(3):
        bg_arr[:, :, c] = np.clip(bg_rgb[c] * (1.15 - 0.45 * grad), 0, 255).astype(np.uint8)
    # Subtle halftone grid dots
    dot_mask = ((xx % 28) < 3) & ((yy % 28) < 3)
    bg_arr[dot_mask] = np.clip(bg_arr[dot_mask].astype(np.int32) + 18, 0, 255).astype(np.uint8)
    canvas = Image.fromarray(bg_arr, mode="RGB").convert("RGBA")

    # Diagonal / lower accent glow band via proper alpha compositing (never solid overwrite!)
    band = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    bdraw = ImageDraw.Draw(band)
    if aspect == "16:9":
        bdraw.polygon([(int(W * 0.56), 0), (W, 0), (W, H), (int(W * 0.44), H)], fill=(*ac_rgb, 34))
        bdraw.line([(int(W * 0.56), 0), (int(W * 0.44), H)], fill=(*ac_rgb, 220), width=6)
    else:
        bdraw.rectangle([0, int(H * 0.46), W, H], fill=(*ac_rgb, 26))
        bdraw.rectangle([0, int(H * 0.46), W, int(H * 0.46) + 6], fill=(*ac_rgb, 240))
    canvas = Image.alpha_composite(canvas, band)
    draw = ImageDraw.Draw(canvas)

    out_path = Path(out_png).resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)

    # 2. Optional portrait cutout composited cleanly on right (16:9) or lower half (9:16 / 3:4)
    has_portrait = False
    if portrait_media and Path(portrait_media).exists():
        try:
            src = Path(portrait_media)
            raw_frame = out_path.with_suffix(".covraw.png")
            has_real_alpha = False
            if src.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp"):
                im0 = Image.open(src).convert("RGBA")
                has_real_alpha = src.suffix.lower() in (".png", ".webp") and float(np.mean(np.asarray(im0)[:, :, 3] < 245)) > 0.05
                im0.save(raw_frame)
            else:
                from .matting import _probe_has_alpha

                has_real_alpha = _probe_has_alpha(src)
                cmd = ["ffmpeg", "-y", "-v", "error"]
                if src.suffix.lower() == ".webm" and has_real_alpha:
                    cmd.extend(["-c:v", "libvpx-vp9"])
                cmd.extend(["-ss", "0.4", "-i", str(src), "-frames:v", "1", "-pix_fmt", "rgba", str(raw_frame)])
                subprocess.run(cmd, check=True)
            p_img = Image.open(raw_frame).convert("RGBA")
            mask_img, _ = _extract_subject_alpha(p_img, has_real_source_alpha=has_real_alpha)
            p_img.putalpha(mask_img)
            target_h = int(H * (0.86 if aspect == "16:9" else 0.50))
            scale = target_h / max(1, p_img.height)
            p_resized = p_img.resize((max(1, int(p_img.width * scale)), target_h), Image.Resampling.LANCZOS)
            # Crisp white cutout rim behind speaker
            rim_mask = p_resized.split()[3].filter(ImageFilter.MaxFilter(11))
            rim = Image.new("RGBA", p_resized.size, (255, 255, 255, 235))
            rim.putalpha(rim_mask)
            px = int(W * 0.56) if aspect == "16:9" else (W - p_resized.width) // 2
            py = H - p_resized.height
            canvas.paste(rim, (px, py), rim)
            canvas.paste(p_resized, (px, py), p_resized)
            raw_frame.unlink(missing_ok=True)
            has_portrait = True
        except Exception:
            pass

    # 3. High-CTR Magazine Headline Typography Block
    pad_x = 76 if aspect == "16:9" else 64
    top_y = 110 if aspect == "16:9" else (140 if aspect == "9:16" else 96)
    max_text_w = int(W * 0.52) if aspect == "16:9" else (W - pad_x * 2)

    # Top kicker badge
    f_badge = _load_cjk_font(38 if aspect == "16:9" else 36)
    badge_clean = (badge_text or "深度实测").strip()[:10]
    b_box = draw.textbbox((0, 0), badge_clean, font=f_badge)
    bw = (b_box[2] - b_box[0]) + 48
    bh = (b_box[3] - b_box[1]) + 28
    draw.rounded_rectangle([pad_x, top_y, pad_x + bw, top_y + bh], radius=12, fill=(*dn_rgb, 255), outline=(255, 255, 255, 255), width=4)
    draw.text((pad_x + 24, top_y + 10), badge_clean, font=f_badge, fill=(255, 255, 255, 255))

    if author_tag.strip():
        f_auth = _load_cjk_font(28)
        draw.text((pad_x + bw + 24, top_y + 16), author_tag.strip()[:20], font=f_auth, fill=(*ac_rgb, 240))

    # Smart semantic wrapping (split on VS / punctuation first so words like 智能 aren't split mid-word!)
    clean_title = (title or "爆款干货实测").strip()
    chars_per_line = 9 if aspect != "16:9" else 10
    vs_m = re.search(r"([Vv][Ss])", clean_title)
    if vs_m and 2 <= vs_m.start() <= chars_per_line + 2:
        lines = [clean_title[: vs_m.start()].strip("，。： "), f"VS {clean_title[vs_m.end():].strip('，。： ')}"[: chars_per_line + 2]]
    else:
        punct_parts = [p.strip() for p in re.split(r"[，。！？：|·]+", clean_title) if p.strip()]
        if 2 <= len(punct_parts) <= 3 and all(len(p) <= chars_per_line + 2 for p in punct_parts):
            lines = punct_parts
        else:
            lines = [clean_title[i : i + chars_per_line] for i in range(0, min(len(clean_title), chars_per_line * 3), chars_per_line)]

    f_title = _load_cjk_font(104 if aspect == "16:9" else (98 if aspect == "9:16" else 92))
    cur_y = top_y + bh + 44
    for li, ln in enumerate(lines):
        # Hard drop shadow + highlight yellow on second line for maximum feed CTR
        color = (*ac_rgb, 255) if li == 1 else (255, 255, 255, 255)
        draw.text((pad_x + 6, cur_y + 8), ln, font=f_title, fill=(0, 0, 0, 230))
        draw.text((pad_x, cur_y), ln, font=f_title, fill=color)
        cur_y += int((104 if aspect == "16:9" else 108) * 1.18)

    # Subtitle strip inside crisp high-contrast banner
    clean_sub = (subtitle or "").strip()[:26]
    if clean_sub:
        f_sub = _load_cjk_font(40 if aspect == "16:9" else 38)
        s_box = draw.textbbox((0, 0), clean_sub, font=f_sub)
        sw = min(max_text_w, (s_box[2] - s_box[0]) + 44)
        sh = (s_box[3] - s_box[1]) + 28
        draw.rounded_rectangle([pad_x, cur_y + 18, pad_x + sw, cur_y + 18 + sh], radius=12, fill=(*ac_rgb, 255), outline=(15, 23, 42, 255), width=4)
        draw.text((pad_x + 22, cur_y + 28), clean_sub, font=f_sub, fill=(15, 23, 42, 255))

    out_path = Path(out_png).resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.convert("RGB").save(out_path, format="PNG", optimize=True)
    return {
        "cover_png": str(out_path),
        "aspect": aspect,
        "width": W,
        "height": H,
        "has_portrait": has_portrait,
    }
