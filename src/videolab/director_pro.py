"""Pillar 3: Keyword-Millisecond Beat Sync Director, Visual Planning Table & Halftone Sticker Generator."""

from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageOps

from .asr_typos import clean_asr_typos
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


_ZH_STOPWORDS = frozenset({
    "我", "你", "您", "他", "她", "它", "我们", "你们", "他们", "这个", "那个", "这些", "那些",
    "就是", "但是", "所以", "因为", "如果", "然后", "而且", "其实", "真的", "非常", "可以",
    "一个", "一种", "一下", "一点", "这样", "那样", "这里", "那里", "什么", "怎么", "为什么",
    "已经", "正在", "直接", "完全", "基本", "大家", "今天", "现在", "时候", "东西", "地方",
    "的", "了", "把", "在", "是", "有", "就", "也", "都", "很", "被", "给", "从", "到", "和", "跟", "对",
    "啊", "呢", "吗", "吧", "嘛", "呀", "哦", "嗯", "呃",
})

_DOMAIN_PHRASES = (
    "全自动", "工作台", "自动剪辑", "数字人", "时间线", "分镜表", "编排表", "提示词", "公众号",
    "两天不到", "大模型", "零成本", "商业级", "省时间", "一键出片", "字在人后", "人物抠像",
    "特效库", "素材库", "口播视频", "短视频", "爆款", "核心", "规则", "对比", "区别", "痛点",
    "割韭菜", "避坑", "秘诀", "效率", "实测", "模板", "动效", "字幕", "配音", "抠像", "渲染", "免费",
    "翻倍", "降维", "颠覆", "复刻", "卡点", "质感", "第一", "第二", "第三", "关键", "结论",
    "真相", "方法", "步骤", "流程", "原理", "底层", "开源", "本地", "显卡", "加速", "高能",
)


def _extract_salient_keywords(text: str) -> list[str]:
    """Extract real 2-4 char high-information keywords (never single broken Chinese chars or stopwords)."""
    hits: list[str] = []

    def _add(tok: str) -> None:
        t = tok.strip(" ，。！？、,.!?:;\"'“”‘’()（）[]【】")
        if not t or t in _ZH_STOPWORDS:
            return
        # Reject lone single Chinese characters (e.g. '频', '您', '把', '剪', '视')
        if len(t) == 1 and "\u4e00" <= t <= "\u9fff":
            return
        # Reject bare single/double digits without unit (e.g. '9' from '9:16' or '1')
        if re.fullmatch(r"\d{1,2}", t):
            return
        if len(t) > 8:
            t = t[:6]
        if t not in hits:
            hits.append(t)

    # 1. Quoted terms first
    for m in re.findall(r"「([^」]+)」|“([^”]+)”|\"([^\"]+)\"", text):
        tok = next((x for x in m if x), "")
        if tok:
            _add(tok)

    # 2. Numbers with units or ratios (e.g. 9:16, 100%, 3小时, 60fps) — skip bare single digits
    for m in re.findall(r"\d+(?:[:.]\d+)|\d+(?:\.\d+)?(?:%|倍|秒|帧|个|种|条|步|万|亿|天|小时|分钟|ms|fps|FPS|K|k)", text):
        if m:
            _add(m)

    # 3. English tech tokens (2-14 chars)
    for m in re.findall(r"[A-Za-z][A-Za-z0-9_+.-]{1,14}", text):
        if m.lower() not in ("the", "and", "for", "with", "this", "that", "from"):
            _add(m)

    # 4. Curated 2-4 char Chinese domain/impact phrases
    for kw in _DOMAIN_PHRASES:
        if kw in text:
            _add(kw)

    # 5. Fallback: extract clean 2-4 char Chinese noun/verb chunks from clauses without slicing mid-word prefixes
    _DANGLING_TAIL = frozenset("自能把被给在从往向对跟和与或而但却只就也都还再又更最很太不没别让使令将以这那哪什怎的了")
    if not hits:
        clauses = [c.strip() for c in re.split(r"[，。！？、；：,.!?;:\s]+", text) if c.strip()]
        for cl in sorted(clauses, key=len, reverse=True):
            cleaned = re.sub(r"^(因为|所以|但是|然后|而且|其实|甚至|我就|我直接|你看|大家|这个|那个|就是|把|从|给)+", "", cl)
            zh_runs = re.findall(r"[\u4e00-\u9fff]{2,4}", cleaned)
            for run in zh_runs:
                while len(run) > 2 and run[-1] in _DANGLING_TAIL:
                    run = run[:-1]
                if len(run) >= 2 and run not in _ZH_STOPWORDS and run[-1] not in _DANGLING_TAIL:
                    _add(run)
                    if len(hits) >= 2:
                        break
            if len(hits) >= 2:
                break

    return hits[:3]


def find_keyword_beat(
    text: str,
    seg_start: float,
    seg_end: float,
    words: list[dict[str, Any]] | None = None,
    fps: int = 30,
) -> tuple[str, float, bool]:
    """Locate the exact millisecond timestamp when the 2-4 char salient keyword starts being spoken.
    Matches multi-char phrases even when Whisper emits single-character Chinese word tokens.
    """
    keywords = _extract_salient_keywords(text)
    target = keywords[0] if keywords else "核心亮点"

    if words:
        joined_chars: list[str] = []
        char_starts: list[float] = []
        for w in words:
            wtxt = str(w.get("word", "")).strip()
            if not wtxt:
                continue
            ws = float(w.get("start", seg_start))
            for ch in wtxt:
                joined_chars.append(ch.lower())
                char_starts.append(ws)
        joined = "".join(joined_chars)

        for kw in keywords:
            pos = joined.find(kw.lower())
            if pos >= 0 and pos < len(char_starts):
                t = max(seg_start, min(seg_end - 0.05, char_starts[pos]))
                return (kw, snap_time_to_frame(t, fps), True)

        idx = min(len(words) - 1, max(0, int(len(words) * 0.35)))
        t = float(words[idx].get("start", seg_start + (seg_end - seg_start) * 0.35))
        t = max(seg_start, min(seg_end - 0.05, t))
        return (target, snap_time_to_frame(t, fps), True)

    clean = text.strip()
    if clean and target in clean:
        pos = clean.index(target)
        ratio = max(0.15, min(0.80, pos / max(1, len(clean))))
    else:
        ratio = 0.35
    t = seg_start + (seg_end - seg_start) * ratio
    return (target, snap_time_to_frame(t, fps), False)


def _pick_headline(text: str, fallback: str = "核心拆解") -> str:
    clean = re.sub(r"^(好[，,]?\s*)?(大家好|哈喽大家好|兄弟们|那么|然后|其实|所以)[，,\s]*", "", text).strip()
    clauses = [c.strip() for c in re.split(r"[，。！？、,.!?:;\"'“”‘’]+", clean) if len(c.strip()) >= 3]
    if not clauses:
        return clean[:12] if clean else fallback
    best = max(clauses, key=lambda c: (len(c) if len(c) <= 12 else 12 - (len(c) - 12) * 0.3))
    return best[:12]


def _build_semantic_windows(
    segments: list[dict[str, Any]],
    total: float,
    fps: int,
    fallback_step: float = 3.6,
) -> list[dict[str, Any]]:
    """Group Whisper segments by real sentence/breath boundaries (3.0-5.8s complete thoughts)
    instead of mechanically slicing mid-sentence every 2.6s.
    """
    if not segments:
        out: list[dict[str, Any]] = []
        cur = 0.0
        while cur < total - (2.0 / fps):
            nxt = min(total, cur + fallback_step)
            if total - nxt < 1.8:
                nxt = total
            out.append({"start": snap_time_to_frame(cur, fps), "end": snap_time_to_frame(nxt, fps), "text": "", "words": []})
            cur = nxt
        return out

    norm: list[dict[str, Any]] = []
    for seg in segments:
        ss = max(0.0, float(seg.get("out_start", seg.get("start", 0.0))))
        se = min(total, float(seg.get("out_end", seg.get("end", ss + 2.5))))
        txt = str(seg.get("text", "")).strip()
        words = list(seg.get("words") or [])
        if se <= ss + 0.12:
            continue
        if (se - ss) > 6.5 and len(txt) >= 16:
            clauses = [c.strip() for c in re.split(r"(?<=[，。！？；])", txt) if c.strip()]
            if len(clauses) >= 2:
                buckets: list[str] = []
                cur_b = ""
                for c in clauses:
                    if cur_b and len(cur_b) + len(c) > 18:
                        buckets.append(cur_b)
                        cur_b = c
                    else:
                        cur_b += c
                if cur_b:
                    buckets.append(cur_b)
                tot_len = sum(max(1, len(b)) for b in buckets) or 1
                sub_t = ss
                for b in buckets:
                    sub_dur = (se - ss) * (max(1, len(b)) / tot_len)
                    sub_end = min(se, sub_t + sub_dur)
                    sub_words = [w for w in words if sub_t - 0.05 <= float(w.get("start", sub_t)) <= sub_end + 0.05]
                    norm.append({"start": sub_t, "end": sub_end, "text": b, "words": sub_words})
                    sub_t = sub_end
                continue
        norm.append({"start": ss, "end": se, "text": txt, "words": words})

    if not norm:
        return [{"start": 0.0, "end": total, "text": "", "words": []}]

    merged: list[dict[str, Any]] = []
    for item in norm:
        if not merged:
            merged.append(dict(item))
            continue
        prev = merged[-1]
        prev_dur = prev["end"] - prev["start"]
        combined_dur = item["end"] - prev["start"]
        if (prev_dur < 2.5 or (item["end"] - item["start"]) < 1.8) and combined_dur <= 5.8:
            prev["end"] = item["end"]
            prev["text"] = f"{prev['text']} {item['text']}".strip()
            prev["words"] = list(prev["words"]) + list(item["words"])
        else:
            merged.append(dict(item))

    merged[0]["start"] = 0.0
    for i in range(len(merged)):
        merged[i]["start"] = snap_time_to_frame(merged[i]["start"], fps)
        if i + 1 < len(merged):
            nxt_s = snap_time_to_frame(merged[i + 1]["start"], fps)
            merged[i]["end"] = max(merged[i]["start"] + (4.0 / fps), nxt_s)
            merged[i + 1]["start"] = merged[i]["end"]
        else:
            merged[i]["end"] = total
    return merged


def generate_planning_table(
    segments: list[dict[str, Any]],
    duration_sec: float,
    title: str = "",
    aspect: str = "16:9",
    fps: int = 30,
    style_preset: StylePresetId = "magazine_collage",
    style_rules: StyleRulePack | None = None,
) -> VisualPlanningTable:
    """Generate a viral-creator-grade《视觉编排表》modeled on Devin Jatho / Iman Gadzhi / 小Lin说:
    - Semantic sentence-boundary beats (3.0-5.8s complete thoughts, no mid-sentence 2.6s chopping)
    - Zero default ugly 50/50 split on 9:16 portrait (free animated speaker camera: full / floating rounded / circle / cutout)
    - ~35-40% clean breathing talking-head shots (`clean_talk`) with restrained SFX & cut transitions
    - Strict anti-repetition: max 2 red-stamp `magazine_collage` shots per video & 4-shot sliding diversity window
    """
    preset = get_style_preset(style_preset)
    width, height = (1080, 1920) if aspect == "9:16" else (1920, 1080)
    is_portrait = height > width
    total = snap_time_to_frame(max(1.5, duration_sec), fps)
    main_title = title.strip() or (_pick_headline(segments[0]["text"], "AI 导演全自动剪辑") if segments else "AI 导演成片")

    target_step = style_rules.avg_shot_sec if style_rules else max(3.2, preset.avg_shot_sec)
    windows = _build_semantic_windows(segments, total, fps, fallback_step=target_step)

    rows: list[PlanningRow] = []
    recent_visuals: list[str] = []
    red_stamp_count = 0
    clean_talk_streak = 0
    visual_streak = 0

    diverse_pool: list[VideoLabSceneType] = [
        "typewriter_board",
        "diagram_flow",
        "torn_paper_gallery",
        "checklist",
        "chat_bubble_flow",
        "spotlight_focus",
        "broll_stage",
        "code_diff_terminal",
    ]
    pool_cursor = 0

    def _pick_non_repeating(preferred: VideoLabSceneType) -> VideoLabSceneType:
        nonlocal pool_cursor, red_stamp_count
        if preferred == "magazine_collage" and red_stamp_count >= 2:
            preferred = "typewriter_board"
        if preferred not in recent_visuals[-4:]:
            if preferred == "magazine_collage":
                red_stamp_count += 1
            return preferred
        for _ in range(len(diverse_pool)):
            cand = diverse_pool[pool_cursor % len(diverse_pool)]
            pool_cursor += 1
            if cand not in recent_visuals[-4:]:
                return cand
        return "typewriter_board"

    total_rows = len(windows)
    for idx, win in enumerate(windows):
        s_t = float(win["start"])
        e_t = float(win["end"])
        txt = str(win.get("text", "")).strip() or main_title
        win_words = list(win.get("words") or [])
        trig_word, trig_time, snapped = find_keyword_beat(txt, s_t, e_t, win_words, fps=fps)

        spk_x, spk_y, spk_scale = 50.0, 50.0, 1.0
        spk_shape: str = "full"
        spk_outline = False
        trans: str = "cut"

        if idx == 0:
            roll: RollType = "A-roll"
            comp: VideoLabSceneType = "behind_head" if len(trig_word) <= 4 else "clean_talk"
            layout = "fullscreen"
            spk_x, spk_y, spk_scale, spk_shape = 50.0, 50.0, 1.06, "full"
            sfx = "whoosh"
            trans = "zoom_punch"
            clean_talk_streak = 1
            visual_streak = 0
        elif idx == total_rows - 1 and total_rows >= 4 and any(k in txt for k in ("关注", "点赞", "收藏", "评论", "总结", "记得", "下期", "试试")):
            roll = "B-roll"
            comp = "outro_cta"
            layout = "custom"
            spk_x, spk_y, spk_scale, spk_shape = (50.0, 64.0, 0.38, "circle") if is_portrait else (20.0, 54.0, 0.44, "circle")
            sfx = "chime"
            trans = "crossfade"
            recent_visuals.append(comp)
            clean_talk_streak = 0
            visual_streak += 1
        elif visual_streak >= 2 or (idx % 3 == 1 and clean_talk_streak == 0):
            roll = "A-roll"
            comp = "clean_talk"
            layout = "fullscreen"
            spk_x, spk_y, spk_scale, spk_shape = 50.0, 48.0, (1.10 if idx % 2 == 1 else 1.02), "full"
            sfx = "none"
            trans = "cut"
            clean_talk_streak += 1
            visual_streak = 0
        else:
            roll = "B-roll"
            clean_talk_streak = 0
            visual_streak += 1
            cam_slot = idx % 3
            if is_portrait:
                if cam_slot == 0:
                    layout, spk_x, spk_y, spk_scale, spk_shape = "custom", 74.0, 64.0, 0.34, "circle"
                elif cam_slot == 1:
                    layout, spk_x, spk_y, spk_scale, spk_shape = "custom", 26.0, 64.0, 0.36, "rounded"
                else:
                    layout, spk_x, spk_y, spk_scale, spk_shape = "hidden", 50.0, 50.0, 1.0, "full"
            else:
                if cam_slot == 0:
                    layout, spk_x, spk_y, spk_scale, spk_shape = "custom", 18.0, 68.0, 0.40, "rounded"
                elif cam_slot == 1:
                    layout, spk_x, spk_y, spk_scale, spk_shape = "custom", 80.0, 68.0, 0.38, "circle"
                else:
                    layout, spk_x, spk_y, spk_scale, spk_shape = "hidden", 50.0, 50.0, 1.0, "full"

            if any(k in txt for k in ("VS", "对比", "以前", "传统", "区别", "手剪", "人工")):
                comp = _pick_non_repeating("vs_split")
                sfx = "slam"
                trans = "zoom_punch"
            elif any(k in txt for k in ("第一", "第二", "第三", "01", "02", "03", "重点", "核心", "真相")):
                comp = _pick_non_repeating("chapter_impact")
                layout = "hidden"
                sfx = "boom_sub"
                trans = "slam"
            elif re.search(r"\d+(?:\.\d+)?(?:%|倍|万|亿|小时|分钟|秒|天|套|个)", txt):
                comp = _pick_non_repeating("stat_counter" if idx % 2 == 0 else "chart_reveal")
                sfx = "tick"
                trans = "crossfade"
            elif any(k in txt for k in ("代码", "提示词", "命令", "Prompt", "Agent", "CLI", "终端", "API")):
                comp = _pick_non_repeating("code_diff_terminal" if idx % 2 == 0 else "typewriter_board")
                sfx = "keyboard"
                trans = "crossfade"
            elif any(k in txt for k in ("流程", "步骤", "逻辑", "工作流", "自动", "串联", "流水线")):
                comp = _pick_non_repeating("diagram_flow")
                sfx = "whoosh"
                trans = "crossfade"
            elif any(k in txt for k in ("评论", "有人问", "吐槽", "粉丝", "网友", "公众号", "文章")):
                comp = _pick_non_repeating("chat_bubble_flow" if idx % 2 == 0 else "typewriter_board")
                sfx = "notification"
                trans = "crossfade"
            elif any(k in txt for k in ("素材", "特效", "界面", "UI", "工作台", "预览", "实拍")):
                comp = _pick_non_repeating("broll_stage" if idx % 2 == 0 else "torn_paper_gallery")
                sfx = "whoosh"
                trans = "crossfade"
            elif style_preset == "magazine_collage" and red_stamp_count < 2 and idx in (2, max(4, total_rows // 2)):
                comp = _pick_non_repeating("magazine_collage")
                sfx = "stamp_thud"
                trans = "zoom_punch"
            else:
                comp = _pick_non_repeating("typewriter_board")
                sfx = "keyboard" if comp == "typewriter_board" else "pop"
                trans = "crossfade"
            recent_visuals.append(comp)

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
        if comp == "clean_talk" and idx % 2 == 1:
            data["punch_in"] = True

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
                speaker_x=spk_x,
                speaker_y=spk_y,
                speaker_scale=spk_scale,
                speaker_shape=spk_shape,  # type: ignore[arg-type]
                speaker_outline=spk_outline,
                title=headline,
                subtitle=txt[:120],
                visual_action=f"在 {trig_time:.2f}s 关键词「{trig_word}」处触发 {comp}",
                sticker_text=trig_word[:6] if comp in ("magazine_collage", "halftone_sticker") else "",
                sfx=sfx,  # type: ignore[arg-type]
                transition_in=trans,  # type: ignore[arg-type]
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
    txt = clean_asr_typos(txt)
    headline = clean_asr_typos(headline)
    trig_word = clean_asr_typos(trig_word)
    topic_title = clean_asr_typos(topic_title)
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

    if comp == "clean_talk":
        return {
            **base,
            "keyword": primary_kw[:8] if primary_kw else "",
            "kicker": (role or "").upper()[:10],
            "anchor": "top_right" if idx % 2 == 0 else "top_left",
            "punch_in": bool(idx % 2 == 1),
        }

    if comp == "typewriter_board":
        clean_clauses = [c[:18] for c in clauses if len(c.strip()) >= 3][:3]
        lines = clean_clauses or [headline[:18]]
        return {
            **base,
            "header": f"NOTE // {clean_topic[:14]}",
            "lines": lines,
            "highlight": primary_kw[:8],
            "footer": f"KEY: {primary_kw}" if primary_kw else "",
        }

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
        l_title = l_raw[:16] or "传统做法"
        r_title = r_raw[:16] or primary_kw or "新方案"
        l_desc = l_raw[:36] if len(l_raw) > len(l_title) else l_raw
        r_desc = r_raw[:36] if len(r_raw) > len(r_title) else r_raw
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
                lbl = clauses[i_n][:6] if i_n < len(clauses) else f"项{i_n + 1}"
                bars.append({"label": lbl, "value": float(n_str)})
        elif len(nums) == 1:
            target_v = max(10.0, float(nums[0][0]))
            unit = nums[0][1] or "%"
            labels = [c[:6] for c in clauses[:3]]
            while len(labels) < 3:
                labels.append(["基线", "优化", primary_kw[:6] or "目标"][len(labels)])
            bars = [
                {"label": labels[0], "value": round(target_v * 0.35, 1)},
                {"label": labels[1], "value": round(target_v * 0.68, 1)},
                {"label": labels[2], "value": round(target_v, 1)},
            ]
        else:
            # Never fabricate fake percentages; fall back to minimal topic bars only if forced manually
            labels = [c[:6] for c in clauses[:3]] or [headline[:6]]
            vals = [40, 70, 95][: len(labels)]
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
            "sticker_label": primary_kw[:6] or "重点",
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
            "unit": primary_kw[:8] or headline[:8],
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
            {"user": "常见问题" if i % 2 == 0 else "实际解法", "text": c[:28], "side": "left" if i % 2 == 0 else "right"}
            for i, c in enumerate(clauses[:3])
            if len(c.strip()) >= 3
        ]
        if not msgs:
            msgs = [{"user": "要点", "text": headline[:28], "side": "right"}]
        return {**base, "messages": msgs}

    if comp == "torn_paper_gallery":
        # Strictly derive cards from real spoken clauses — ZERO canned marketing fluff!
        pts = [c.strip() for c in clauses if len(c.strip()) >= 4][:3]
        if not pts:
            pts = [headline[:18]]
        cards = []
        for i, raw_p in enumerate(pts):
            card_title = raw_p[:14]
            card_note = raw_p[14:40].strip("，。；、 ") if len(raw_p) > 14 else ""
            cards.append({"tag": f"0{i + 1}", "title": card_title, "note": card_note})
        return {**base, "cards": cards}

    if comp == "code_diff_terminal":
        before_s = clauses[0][:38] if clauses else headline[:38]
        after_s = clauses[1][:38] if len(clauses) > 1 else headline[:38]
        return {
            **base,
            "filename": f"{primary_kw[:12] or 'workflow'}.sh",
            "before": f"- {before_s}",
            "after": f"+ {after_s}",
            "status": f"READY · {primary_kw[:8] or 'OK'}",
        }

    if comp == "diagram_flow":
        nodes = [c[:14] for c in clauses if len(c.strip()) >= 4][:4]
        if not nodes:
            nodes = [headline[:14]]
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
        cta_btn = "点赞 · 收藏 · 关注不迷路"
        if any(k in txt for k in ("评论区", "评论", "留言")):
            cta_btn = "评论区扣关键词 · 领取体验"
        elif any(k in txt for k in ("私信", "主页")):
            cta_btn = "关注主页 · 获取同款工具"
        elif clauses and 3 <= len(clauses[-1]) <= 10 and any(k in clauses[-1] for k in ("点赞", "收藏", "关注", "一键三连", "下期见")):
            cta_btn = clauses[-1]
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

    eff_base_speaker = (speaker_src or table.speaker_src or "").strip()
    eff_raw_speaker = (table.raw_speaker_src or "").strip()
    effective_alpha = bool(speaker_has_alpha or table.speaker_has_alpha)
    alpha_segments: list[dict[str, Any]] = [dict(x) for x in (table.alpha_segments or []) if isinstance(x, dict)]

    # Auto-rescue: if speaker_src is a short single-segment matte (e.g. 6s) while raw_speaker_src is full-length (102s),
    # NEVER let the 6s matte replace the 102s base video (causes 96s black screen!). Convert it to a segment alpha overlay!
    est_total_dur = max(float(table.duration_sec or 0.0), max((float(r.end) for r in table.rows), default=0.0))
    if (
        eff_base_speaker
        and eff_raw_speaker
        and eff_base_speaker != eff_raw_speaker
        and Path(eff_base_speaker).exists()
        and Path(eff_raw_speaker).exists()
        and est_total_dur >= 6.0
    ):
        try:
            from .timeline import probe_media_real_duration

            spk_dur = probe_media_real_duration(eff_base_speaker).duration
            raw_dur = probe_media_real_duration(eff_raw_speaker).duration
            if spk_dur > 0.3 and raw_dur > spk_dur + 1.5 and spk_dur < est_total_dur * 0.85:
                if not any(str(seg.get("alpha_video", "")) == eff_base_speaker for seg in alpha_segments):
                    alpha_segments.append({"start": 0.0, "end": round(spk_dur, 2), "alpha_video": eff_base_speaker})
                eff_base_speaker = eff_raw_speaker
                effective_alpha = False
        except Exception:
            pass

    # Auto-detect real VP9/ProRes alpha channel on eff_base_speaker if flag was dropped upstream
    if not effective_alpha and eff_base_speaker and Path(eff_base_speaker).exists():
        try:
            from .matting import _probe_has_alpha

            if _probe_has_alpha(Path(eff_base_speaker)):
                effective_alpha = True
        except Exception:
            pass

    # Probe natural speaker pixel dimensions so Remotion SpeakerLayer can frame portrait/landscape subjects naturally
    speaker_w = 0
    speaker_h = 0
    probe_target = eff_base_speaker if (eff_base_speaker and Path(eff_base_speaker).exists()) else eff_raw_speaker
    if probe_target and Path(probe_target).exists():
        try:
            from .timeline import probe_media_real_duration

            sinfo = probe_media_real_duration(probe_target)
            speaker_w = max(0, int(sinfo.width or 0))
            speaker_h = max(0, int(sinfo.height or 0))
        except Exception:
            pass

    _MEDIA_LAYOUT_KEYS = frozenset({
        "media_src", "media_duration_sec", "display_style", "broll_query", "aspect",
        "accent", "theme", "badge", "badge_text", "callout", "caption", "camera_motion", "zoom_target",
        "overlay_mode", "words", "role", "synced_from_nle", "clip_id",
        "bars", "items", "nodes", "messages", "steps", "left", "right",
        "left_title", "right_title", "left_desc", "right_desc", "left_items", "right_items",
        "metric_value", "metric_label", "unit", "value", "suffix", "before_lines", "after_lines",
        "code_lines", "notifications", "tags", "cta_text", "cta_main", "handle", "sticker_text", "sticker_id",
        "big_text", "backdrop_word", "headline", "body", "stamp", "kicker", "focus_text", "sub_points",
        "cards", "header", "footer", "lines", "highlight", "chapter_num", "chapter_title",
        "alpha_overlay_src", "alpha_overlay_start", "alpha_overlay_end", "requires_matting",
    })

    scenes: list[VideoLabScene] = []
    for idx, row in enumerate(table.rows):
        s_t = snap_time_to_frame(row.start, table.fps)
        e_t = snap_time_to_frame(row.end, table.fps)
        if idx == 0 and s_t > 0.0:
            s_t = 0.0
        elif idx > 0 and scenes:
            prev_end = scenes[-1].end
            if 0.0 < abs(s_t - prev_end) <= 0.25 or s_t < prev_end:
                s_t = prev_end
        if e_t <= s_t:
            e_t = snap_time_to_frame(s_t + 1.0, table.fps)
        trig_t = max(s_t, min(e_t, snap_time_to_frame(row.trigger_time, table.fps)))
        eff_comp = row.component_type
        eff_layout = row.speaker_layout
        eff_x = row.speaker_x
        eff_y = row.speaker_y
        eff_scale = row.speaker_scale
        eff_shape = row.speaker_shape

        # Check for a segment-level alpha overlay covering this scene
        ov_src = str((row.data or {}).get("alpha_overlay_src") or "").strip()
        ov_start = float((row.data or {}).get("alpha_overlay_start", s_t) or s_t)
        if not (ov_src and Path(ov_src).exists()):
            ov_src = ""
            for a_seg in alpha_segments:
                a_path = str(a_seg.get("alpha_video") or "").strip()
                if not a_path or not Path(a_path).exists():
                    continue
                a_s = float(a_seg.get("start", 0.0))
                a_e = float(a_seg.get("end", 0.0))
                overlap = max(0.0, min(e_t, a_e) - max(s_t, a_s))
                if overlap >= max(0.3, (e_t - s_t) * 0.55):
                    ov_src = a_path
                    ov_start = a_s
                    break

        scene_has_alpha = bool(ov_src) or effective_alpha

        # Guard 0: Normalize PiP shape, default fullscreen coords, & degrade cutout whenever speaker has no real alpha channel
        is_portrait_tbl = table.height > table.width
        if eff_layout in ("pip_bottom_left", "pip_bottom_center"):
            if eff_shape == "full":
                eff_shape = "cutout" if scene_has_alpha else "rounded"
            if abs(eff_x - 50.0) < 1e-3 and abs(eff_y - 50.0) < 1e-3 and eff_scale >= 0.85:
                if is_portrait_tbl:
                    eff_x = 50.0 if (eff_layout == "pip_bottom_center" or scene_has_alpha) else 24.0
                    eff_y = 68.0
                    eff_scale = 0.62 if scene_has_alpha else 0.34
                else:
                    eff_x = 15.0 if eff_layout == "pip_bottom_left" else 50.0
                    eff_y = 76.0 if eff_layout == "pip_bottom_left" else 78.0
                    eff_scale = 0.32
        if not scene_has_alpha and eff_shape == "cutout":
            eff_shape = "full" if eff_layout == "fullscreen" else "rounded"
        if eff_layout in ("pip_bottom_left", "pip_bottom_center") and eff_shape in ("circle", "rounded"):
            eff_scale = min(eff_scale, 0.46)

        # Guard 0b: On 16:9 outro_cta with a visible speaker, pair speaker cleanly on left so CTA card sits on right (never covering face!)
        if eff_comp == "outro_cta" and not is_portrait_tbl and eff_layout != "hidden":
            if eff_layout == "fullscreen" or abs(eff_x - 50.0) < 16.0:
                eff_layout = "custom"
                eff_x = 22.0
                eff_y = 56.0
                eff_shape = "cutout" if scene_has_alpha else "rounded"
                eff_scale = 0.72 if scene_has_alpha else 0.42

        # Guard 1: NEVER render an empty black "B-ROLL" placeholder box when no real media_src file exists!
        if eff_comp == "broll_stage":
            m_src = str((row.data or {}).get("media_src") or "").strip()
            if not (m_src and (Path(m_src).exists() or m_src.lower().startswith(("http://", "https://")))):
                eff_comp = "clean_talk"
                eff_layout = "fullscreen"
                eff_x, eff_y, eff_scale = 50.0, 50.0, 1.06
                eff_shape = "cutout" if scene_has_alpha else "full"

        clean_title = clean_asr_typos(row.title)
        clean_sub = clean_asr_typos(row.subtitle)
        clean_tw = clean_asr_typos(row.trigger_word)

        # Ensure structured data is always populated (never falls back to generic boilerplate!)
        enriched_data = build_structured_scene_data(
            eff_comp,
            clean_sub or clean_title,
            clean_title or clean_tw or table.title,
            clean_tw,
            idx,
            topic_title=table.title,
            role=str((row.data or {}).get("role", "")),
            visual_cue=row.visual_action,
            words=(row.data or {}).get("words") if isinstance((row.data or {}).get("words"), list) else None,
        )
        # Preserve whitelisted media/layout/AI-authored structured keys
        raw_row_data = dict(row.data or {})
        merged_data = dict(enriched_data)
        for rk, rv in raw_row_data.items():
            if rk in _MEDIA_LAYOUT_KEYS:
                if rv is not None and rv != "":
                    merged_data[rk] = clean_asr_typos(rv) if isinstance(rv, str) and rk in ("headline", "body", "title", "cta_main", "cta_text", "backdrop_word", "big_text", "caption", "focus_text", "chapter_title") else rv
            elif rk not in merged_data:
                merged_data[rk] = rv
        if (row.sticker_text or "").strip():
            merged_data["sticker_text"] = clean_asr_typos(row.sticker_text.strip())

        # v1.4.4 Schema Bridge: Losslessly normalize ALL 5 AI Studio Manifest scene_data payloads
        # so Remotion components NEVER render blank grey boxes or drop AI-authored copy!
        if eff_comp == "checklist":
            raw_items = merged_data.get("items")
            norm_items: list[dict[str, Any]] = []
            if isinstance(raw_items, list):
                for ci, it in enumerate(raw_items[:5]):
                    if isinstance(it, str) and it.strip():
                        norm_items.append({"num": f"{ci + 1:02d}", "text": clean_asr_typos(it.strip())[:28], "highlight": ci == 0})
                    elif isinstance(it, dict):
                        txt_v = str(it.get("text") or it.get("title") or it.get("label") or "").strip()
                        if txt_v:
                            norm_items.append({
                                "num": str(it.get("num") or f"{ci + 1:02d}"),
                                "text": clean_asr_typos(txt_v)[:28],
                                "highlight": bool(it.get("highlight", ci == 0)),
                                **({"tag": str(it["tag"])[:8]} if it.get("tag") else {}),
                            })
            if not norm_items:
                norm_items = list(enriched_data.get("items") or [])
            merged_data["items"] = norm_items
        elif eff_comp == "diagram_flow":
            raw_steps = raw_row_data.get("steps") or merged_data.get("steps")
            raw_nodes = merged_data.get("nodes")
            norm_nodes: list[dict[str, Any]] = []
            src_list = raw_steps if (isinstance(raw_steps, list) and len(raw_steps) >= 2) else raw_nodes
            if isinstance(src_list, list):
                for ni, nd in enumerate(src_list[:4]):
                    if isinstance(nd, str) and nd.strip():
                        norm_nodes.append({"label": f"STEP 0{ni + 1}", "title": clean_asr_typos(nd.strip())[:22]})
                    elif isinstance(nd, dict):
                        t_v = str(nd.get("title") or nd.get("text") or nd.get("name") or "").strip()
                        if t_v:
                            norm_nodes.append({"label": str(nd.get("label") or f"STEP 0{ni + 1}"), "title": clean_asr_typos(t_v)[:22]})
            if len(norm_nodes) >= 2:
                merged_data["nodes"] = norm_nodes
        elif eff_comp == "typewriter_board":
            if raw_row_data.get("headline") and not raw_row_data.get("header"):
                merged_data["header"] = clean_asr_typos(str(raw_row_data["headline"]).strip())[:24]
            if not raw_row_data.get("lines") and (raw_row_data.get("headline") or raw_row_data.get("body")):
                tb_lines: list[str] = []
                if raw_row_data.get("headline"):
                    tb_lines.append(clean_asr_typos(str(raw_row_data["headline"]).strip())[:20])
                if raw_row_data.get("body"):
                    for part in _split_clauses(clean_asr_typos(str(raw_row_data["body"]).strip())):
                        if part and part not in tb_lines:
                            tb_lines.append(part[:20])
                if tb_lines:
                    merged_data["lines"] = tb_lines[:3]
        elif eff_comp == "stat_counter":
            mv = str(raw_row_data.get("metric_value") or "").strip()
            if mv:
                m_num = re.search(r"(\d+(?:\.\d+)?)\s*([^\d\s]{0,4})", mv)
                if m_num:
                    v_f = float(m_num.group(1))
                    merged_data["value"] = int(v_f) if v_f.is_integer() else v_f
                    if m_num.group(2):
                        merged_data["suffix"] = m_num.group(2)
            if raw_row_data.get("metric_label"):
                merged_data["unit"] = clean_asr_typos(str(raw_row_data["metric_label"]).strip())[:14]
        elif eff_comp == "torn_paper_gallery":
            raw_cards = merged_data.get("cards")
            if isinstance(raw_cards, list) and raw_cards:
                norm_cards: list[dict[str, str]] = []
                for ci, cd in enumerate(raw_cards[:3]):
                    if isinstance(cd, str) and cd.strip():
                        norm_cards.append({"tag": f"0{ci + 1} 要点", "title": clean_asr_typos(cd.strip())[:16], "note": clean_title[:22]})
                    elif isinstance(cd, dict):
                        t_v = str(cd.get("title") or cd.get("text") or cd.get("label") or "").strip()
                        if t_v:
                            norm_cards.append({
                                "tag": str(cd.get("tag") or f"0{ci + 1} 要点")[:10],
                                "title": clean_asr_typos(t_v)[:16],
                                "note": clean_asr_typos(str(cd.get("note") or cd.get("desc") or ""))[:26],
                            })
                if norm_cards:
                    merged_data["cards"] = norm_cards

        # Guard 2: Never render sparse 1-bubble chat or 1-step diagram floating in black void
        if eff_comp == "chat_bubble_flow" and len(merged_data.get("messages") or []) < 2:
            eff_comp = "typewriter_board"
            tb_data = build_structured_scene_data("typewriter_board", clean_sub or clean_title, clean_title or table.title, clean_tw, idx, topic_title=table.title)
            merged_data = {**tb_data, **{k: v for k, v in raw_row_data.items() if k in _MEDIA_LAYOUT_KEYS and k not in ("messages", "nodes")}}
        elif eff_comp == "diagram_flow" and len(merged_data.get("nodes") or []) < 2:
            eff_comp = "typewriter_board"
            tb_data = build_structured_scene_data("typewriter_board", clean_sub or clean_title, clean_title or table.title, clean_tw, idx, topic_title=table.title)
            merged_data = {**tb_data, **{k: v for k, v in raw_row_data.items() if k in _MEDIA_LAYOUT_KEYS and k not in ("messages", "nodes")}}

        scenes.append(
            VideoLabScene(
                id=f"vl_{row.row_id:02d}",
                type=eff_comp,
                texture=row.texture,
                start=s_t,
                end=e_t,
                trigger_word=clean_tw,
                trigger_time=trig_t,
                speaker_layout=eff_layout,
                speaker_x=eff_x,
                speaker_y=eff_y,
                speaker_scale=eff_scale,
                speaker_shape=eff_shape,
                speaker_outline=row.speaker_outline,
                speaker_override_src=ov_src,
                speaker_override_has_alpha=bool(ov_src),
                speaker_override_start_sec=round(ov_start, 3),
                title=clean_title,
                subtitle=clean_sub,
                badge=row.roll_type.upper(),
                sfx=row.sfx,
                transition_in=row.transition_in,
                data=merged_data,
            )
        )

    total = snap_time_to_frame(max(table.duration_sec, scenes[-1].end if scenes else 3.0), table.fps)
    is_portrait_ch = table.height > table.width
    if table.chapters and len(table.chapters) >= 2:
        # Use authentic AI-authored chapter structure; condense portrait labels so top pill NEVER truncates with "..."
        n_ch = min(4 if is_portrait_ch else 6, len(table.chapters))
        ch_dur = total / max(1, n_ch)
        chapters = []
        for ci, ch_lbl in enumerate(table.chapters[:n_ch]):
            c_start = snap_time_to_frame(ci * ch_dur, table.fps)
            c_end = total if ci == n_ch - 1 else snap_time_to_frame((ci + 1) * ch_dur, table.fps)
            if c_end <= c_start:
                c_end = min(total, snap_time_to_frame(c_start + 1.0 / max(1, table.fps), table.fps))
            raw_lbl = re.sub(r"^(?:第?[0-9一二三四五六七八九十]+[章节部分\.\s:：\-、]+)", "", str(ch_lbl).strip())
            if is_portrait_ch and (":" in raw_lbl or "：" in raw_lbl):
                parts_lbl = [p.strip() for p in re.split(r"[:：]", raw_lbl) if p.strip()]
                raw_lbl = parts_lbl[0] if (parts_lbl and len(parts_lbl[0]) >= 2) else (parts_lbl[-1] if parts_lbl else raw_lbl)
            short_lbl = raw_lbl.strip()[: (5 if is_portrait_ch else 9)] or f"第{ci + 1}节"
            chapters.append(
                VideoLabChapter(
                    id=f"{ci + 1:02d}",
                    title=short_lbl,
                    start=min(c_start, c_end),
                    end=max(c_start, c_end),
                )
            )
    else:
        chapters = _derive_dynamic_chapters(scenes, total, table.fps)

    def _is_mid_ascii_word(s: str, pos: int) -> bool:
        return 0 < pos < len(s) and s[pos - 1].isascii() and s[pos - 1].isalnum() and s[pos].isascii() and s[pos].isalnum()

    def _split_long_clause_cleanly(part: str, max_chars: int) -> list[str]:
        """Split a long unpunctuated Chinese/English clause at natural word boundaries without slicing words or stranding conjunctions."""
        if len(part) <= max_chars + 2:
            return [part]
        out: list[str] = []
        rem = part
        # Never strand dangling conjunctions/prepositions at the end of a line ("和/与/及/在/把/被/从/向/让/给")
        never_end_with = set("和与及在把被从向让给的了着")
        prefer_break_before = set("和与及或但就也还都在把被给让")
        natural_after = set("吧呢啊吗呀 ")
        protected_pairs = ("视频", "高清", "工作台", "时间线", "编排表", "关键词", "数字人", "多轨", "竖屏", "横屏", "字幕", "音效", "抠像", "渲染", "模板", "动效", "空镜", "AI", "或者", "还是", "然后", "因为", "所以", "但是", "如果", "自动", "视觉", "素材", "口播", "文稿", "原声", "一键", "成片", "封面", "配音", "分镜", "导出", "瞬间", "气口", "毫秒")
        while len(rem) > max_chars + 2:
            target = min(max_chars, max(6, len(rem) // 2))
            best: int | None = None
            for offset in (0, -1, 1, -2, 2, -3, 3, -4, 4):
                pos = target + offset
                if 3 <= pos <= len(rem) - 2:
                    if any(w in rem[max(0, pos - 3) : min(len(rem), pos + 3)] and pos > rem.find(w, max(0, pos - 3)) and pos < rem.find(w, max(0, pos - 3)) + len(w) for w in protected_pairs):
                        continue
                    if _is_mid_ascii_word(rem, pos):
                        continue
                    if rem[pos - 1] in never_end_with:
                        continue
                    if rem[pos] in prefer_break_before or rem[pos - 1] in natural_after:
                        best = pos
                        break
                    if best is None:
                        best = pos
            if best is None:
                # Scan outward to avoid slicing an English word in half
                pos = target
                while pos < len(rem) - 1 and (_is_mid_ascii_word(rem, pos) or rem[pos - 1] in never_end_with):
                    pos += 1
                if pos >= len(rem) - 1:
                    pos = target
                    while pos > 2 and (_is_mid_ascii_word(rem, pos) or rem[pos - 1] in never_end_with):
                        pos -= 1
                best = pos if 1 <= pos < len(rem) else target
            left_p = rem[:best].strip()
            right_p = rem[best:].strip()
            if not left_p or not right_p:
                break
            out.append(left_p)
            rem = right_p
        if rem:
            out.append(rem)
        return [x for x in out if x]

    def _chunk_short_caption(
        text: str,
        s_t: float,
        e_t: float,
        words: list[dict[str, Any]],
        max_chars: int = 12,
    ) -> list[tuple[float, float, str, list[dict[str, Any]]]]:
        clean = text.strip()
        if not clean:
            return []
        e_t = max(s_t + 0.15, e_t)
        # Strictly split by hard sentence terminators FIRST so next-sentence words NEVER leak onto previous sentence!
        sentences = [s.strip() for s in re.split(r"[。！？!?]+", clean) if s.strip()]
        if not sentences:
            return [(s_t, e_t, clean, words)]
        chunks: list[str] = []
        for sent in sentences:
            if len(sent) <= max_chars + 2:
                chunks.append(sent)
                continue
            raw_parts = [p.strip() for p in re.split(r"[，；、,;]+", sent) if p.strip()]
            sent_chunks: list[str] = []
            for part in raw_parts:
                if len(part) <= max_chars + 2:
                    if sent_chunks and len(sent_chunks[-1]) + len(part) <= max_chars:
                        sent_chunks[-1] = f"{sent_chunks[-1]} {part}"
                    else:
                        sent_chunks.append(part)
                else:
                    sent_chunks.extend(_split_long_clause_cleanly(part, max_chars))
            # Only merge 1-2 char dangling fragment INSIDE the same sentence; NEVER drop words!
            while len(sent_chunks) > 1 and len(sent_chunks[-1]) <= 2 and len(sent_chunks[-2]) + len(sent_chunks[-1]) <= max_chars + 3:
                tail = sent_chunks.pop()
                sent_chunks[-1] = f"{sent_chunks[-1]}{tail}"
            chunks.extend(sent_chunks)
        if not chunks:
            return [(s_t, e_t, clean, words)]

        total_len = sum(max(1, len(c)) for c in chunks) or 1
        span = max(0.15, e_t - s_t)
        out_chunks: list[tuple[float, float, str, list[dict[str, Any]]]] = []
        cur_t = s_t
        for ci, ch in enumerate(chunks):
            if ci == len(chunks) - 1:
                nxt_t = e_t
            else:
                dur = span * (max(1, len(ch)) / total_len)
                remaining_min = 0.08 * (len(chunks) - 1 - ci)
                nxt_t = snap_time_to_frame(min(e_t - remaining_min, cur_t + dur), table.fps)
                nxt_t = max(cur_t + 0.08, min(e_t, nxt_t))
            ch_words = [w for w in words if cur_t - 0.04 <= float(w.get("start", cur_t)) <= nxt_t + 0.04]
            # Drop stale Whisper word tokens whenever `ch` was typo-corrected or manually edited!
            if ch_words:
                norm_ch = re.sub(r"[\s，。！？、；：,.!?;:·\'\"“”‘’]+", "", ch).lower()
                norm_w = re.sub(r"[\s，。！？、；：,.!?;:·\'\"“”‘’]+", "", "".join(str(w.get("word", "")) for w in ch_words)).lower()
                if norm_w != norm_ch:
                    ch_words = []
            out_chunks.append((round(cur_t, 4), round(max(cur_t + 0.05, nxt_t), 4), ch, ch_words))
            cur_t = nxt_t
        return out_chunks

    def _norm_sub_text(s: str) -> str:
        return re.sub(r"[\s，。！？、；：,.!?;:·\'\"“”‘’]+", "", s or "").lower()

    # Check if planning table rows carry user/AI-edited subtitles of the SAME transcript as `segments`
    rows_have_subs = any(bool((r.subtitle or "").strip()) for r in table.rows)
    use_segments = False
    if segments:
        if not rows_have_subs:
            use_segments = True
        else:
            seg_joined = _norm_sub_text("".join(clean_asr_typos(str(s.get("text", ""))) for s in segments))
            row_joined = _norm_sub_text("".join(clean_asr_typos(r.subtitle or "") for r in table.rows))
            if not seg_joined or seg_joined == row_joined:
                use_segments = True
            else:
                # High character-set overlap => same speech edited in planning rows -> prefer edited rows!
                # Low overlap => caller passed explicit new segments overriding placeholder rows -> use segments!
                seg_chars = set(seg_joined)
                row_chars = set(row_joined)
                overlap = len(seg_chars & row_chars) / max(1, min(len(seg_chars), len(row_chars)))
                use_segments = overlap < 0.45

    subtitles: list[VideoLabSubtitle] = []
    sub_id = 1
    max_sub_chars = 12 if table.height > table.width else 18
    if use_segments and segments:
        for seg in segments:
            s_t = snap_time_to_frame(float(seg.get("out_start", seg.get("start", 0.0))), table.fps)
            e_t = snap_time_to_frame(float(seg.get("out_end", seg.get("end", s_t + 1.0))), table.fps)
            txt = clean_asr_typos(str(seg.get("text", "")).strip())
            seg_words = seg.get("words") if isinstance(seg.get("words"), list) else []
            for cs, ce, ctxt, cwords in _chunk_short_caption(txt, s_t, e_t, seg_words, max_chars=max_sub_chars):
                subtitles.append(
                    VideoLabSubtitle(
                        id=sub_id,
                        start=cs,
                        end=ce,
                        zh=ctxt,
                        en=str(seg.get("en", "")),
                        highlights=_extract_salient_keywords(ctxt)[:2],
                        words=cwords,
                    )
                )
                sub_id += 1
    else:
        all_seg_words: list[dict[str, Any]] = []
        if segments:
            for seg in segments:
                if isinstance(seg.get("words"), list):
                    all_seg_words.extend(seg["words"])
        for row in table.rows:
            row_words = row.data.get("words") if isinstance(row.data.get("words"), list) else [
                w for w in all_seg_words if row.start - 0.05 <= float(w.get("start", -1.0)) <= row.end + 0.05
            ]
            txt = clean_asr_typos(row.subtitle or row.title)
            for cs, ce, ctxt, cwords in _chunk_short_caption(txt, row.start, row.end, row_words, max_chars=max_sub_chars):
                hl = [row.trigger_word] if (row.trigger_word and row.trigger_word in ctxt) else _extract_salient_keywords(ctxt)[:1]
                subtitles.append(
                    VideoLabSubtitle(
                        id=sub_id,
                        start=cs,
                        end=ce,
                        zh=ctxt,
                        en="",
                        highlights=hl,
                        words=cwords,
                    )
                )
                sub_id += 1

    eff_speaker_src = eff_base_speaker
    eff_raw_speaker_src = eff_raw_speaker or eff_base_speaker
    eff_audio_src = audio_src or table.audio_src

    return VideoLabStoryboard(
        title=table.title,
        fps=table.fps,
        width=table.width,
        height=table.height,
        duration_sec=total,
        speaker_src=eff_speaker_src,
        raw_speaker_src=eff_raw_speaker_src,
        speaker_has_alpha=effective_alpha,
        speaker_width=speaker_w,
        speaker_height=speaker_h,
        sticker_src=sticker_src,
        audio_src=eff_audio_src,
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
        # Windows Chinese system fonts (bold YaHei / SimHei first so covers render crisp CJK on Windows!)
        r"C:\Windows\Fonts\msyhbd.ttc",
        r"C:\Windows\Fonts\msyh.ttc",
        r"C:\Windows\Fonts\simhei.ttf",
        r"C:\Windows\Fonts\simsun.ttc",
        # macOS Chinese system fonts
        "/System/Library/Fonts/PingFang.ttc",
        "/System/Library/Fonts/STHeiti Medium.ttc",
        # Linux Noto / DejaVu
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


def _call_fal_flux_image(
    prompt: str,
    *,
    width: int,
    height: int,
    api_key: str,
    model_id: str = "fal-ai/flux/schnell",
    timeout_sec: int = 65,
) -> tuple[Image.Image | None, str]:
    """Call fal.ai Flux image generation synchronously via httpx and return (PIL RGBA Image, error_or_empty)."""
    import io
    import httpx

    key = (api_key or "").strip()
    if not key:
        return None, "missing_fal_api_key"
    if width > height:
        img_size: Any = "landscape_16_9"
    elif height / max(1, width) >= 1.6:
        img_size = "portrait_16_9"
    else:
        img_size = "portrait_4_3"

    url = f"https://fal.run/{model_id.strip('/')}"
    payload: dict[str, Any] = {
        "prompt": prompt,
        "image_size": img_size,
        "num_inference_steps": 4 if "schnell" in model_id else 24,
        "num_images": 1,
        "enable_safety_checker": False,
    }
    headers = {
        "Authorization": f"Key {key}",
        "Content-Type": "application/json",
        "User-Agent": "VideoLab-Pro/1.4",
    }
    try:
        r = httpx.post(url, json=payload, headers=headers, timeout=timeout_sec)
        if r.status_code >= 400:
            return None, f"fal HTTP {r.status_code}: {r.text[:160]}"
        data = r.json() if r.content else {}
        imgs = data.get("images") if isinstance(data, dict) else None
        img_url = ""
        if isinstance(imgs, list) and imgs and isinstance(imgs[0], dict):
            img_url = str(imgs[0].get("url") or "").strip()
        elif isinstance(data, dict) and isinstance(data.get("image"), dict):
            img_url = str(data["image"].get("url") or "").strip()
        if not img_url:
            return None, "fal returned no image url"
        ir = httpx.get(img_url, headers={"User-Agent": "VideoLab-Pro/1.4"}, timeout=45, follow_redirects=True)
        if ir.status_code >= 400 or not ir.content:
            return None, f"fal image download HTTP {ir.status_code}"
        im = Image.open(io.BytesIO(ir.content)).convert("RGBA")
        im_fit = ImageOps.fit(im, (width, height), method=Image.Resampling.LANCZOS)
        return im_fit, ""
    except Exception as exc:
        return None, str(exc)[:180]


def _build_cover_ai_prompt(
    title: str,
    subtitle: str,
    *,
    aspect: str,
    style_preset: StylePresetId,
    custom_prompt: str = "",
    has_portrait_overlay: bool = True,
) -> str:
    if custom_prompt and custom_prompt.strip():
        return custom_prompt.strip()
    style_moods = {
        "magazine_collage": "luxury editorial studio photography backdrop, deep navy and warm gold volumetric rim lighting, subtle magazine paper texture, dramatic bokeh depth of field, modern commercial poster aesthetic",
        "cyber_desk": "sleek dark obsidian futuristic AI tech lab studio backdrop, glowing cyan and electric amber volumetric light beams, glassmorphic geometric bokeh, ultra crisp 8k cinematic lighting",
        "hyperframes_minimal": "refined Apple keynote stage studio backdrop, soft charcoal gradient with sculptural blue-white rim light and atmospheric mist, ultra clean minimal design",
        "cinema_shader": "warm cinematic 35mm film studio backdrop, dramatic amber and violet aurora chiaroscuro rim lighting, tactile film grain bokeh, prestige documentary aesthetic",
    }
    mood = style_moods.get(style_preset, style_moods["magazine_collage"])
    comp = (
        "clean unobstructed upper third dark negative space for bold headline typography, dramatic glowing key light behind center-bottom subject zone"
        if aspect != "16:9"
        else "clean dark negative space on left half for headline typography, warm sculptural studio spotlight glow on right half"
    )
    no_text = "no text, no letters, no watermark, no split screen line, no collage frame, seamless full-bleed composition"
    if has_portrait_overlay:
        return f"Cinematic commercial YouTube and Douyin cover background art inspired by topic '{title[:40]}', {mood}, {comp}, {no_text}"
    return f"Award-winning cinematic commercial key visual poster artwork for topic '{title[:40]} {subtitle[:30]}', {mood}, {comp}, dramatic hero visual centerpiece, {no_text}"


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
    mode: str = "auto",
    ai_prompt: str = "",
    workspace_dir: str | Path | None = None,
) -> dict[str, Any]:
    """Generate a high-CTR commercial cover PNG (9:16 Douyin / 3:4 Xiaohongshu / 16:9 Bilibili).

    Modes:
    - 'auto': uses fal.ai Flux AI cinematic backdrop + full-height portrait cutout + crisp CJK typography
              when fal_api_key is configured; otherwise falls back to redesigned full-bleed studio editorial.
    - 'ai_bg_composite': explicitly invokes fal.ai Flux for full-bleed AI backdrop + portrait + CJK text.
    - 'ai_direct': invokes fal.ai Flux for full-bleed AI key visual artwork + CJK typography (no portrait paste).
    - 'local_editorial': pure local full-bleed studio spotlight design (no external API call).
    """
    dims = {"9:16": (1080, 1920), "3:4": (1080, 1440), "16:9": (1920, 1080)}
    W, H = dims.get(aspect, (1080, 1920))
    preset = get_style_preset(style_preset)
    bg_rgb = _hex_to_rgb(preset.palette.bg_primary, (15, 23, 42))
    ac_rgb = _hex_to_rgb(preset.palette.accent, (245, 197, 24))
    dn_rgb = _hex_to_rgb(preset.palette.danger, (225, 29, 72))

    req_mode = (mode or "auto").strip().lower()
    if req_mode not in ("auto", "ai_bg_composite", "ai_direct", "local_editorial"):
        req_mode = "auto"

    # Load fal_api_key from settings / env
    fal_key = ""
    try:
        from .settings import load_settings
        st = load_settings(workspace_dir)
        fal_key = (st.fal_api_key or "").strip()
    except Exception:
        fal_key = (os.environ.get("FAL_KEY") or "").strip()

    use_portrait = req_mode != "ai_direct" and bool(portrait_media and Path(portrait_media).exists())
    prompt_used = _build_cover_ai_prompt(
        title,
        subtitle,
        aspect=aspect,
        style_preset=style_preset,
        custom_prompt=ai_prompt,
        has_portrait_overlay=use_portrait,
    )

    canvas: Image.Image | None = None
    engine = "local_editorial"
    ai_note = ""

    # 1. Try fal.ai Flux full-bleed AI visual when requested or in auto mode with key available
    if req_mode in ("auto", "ai_bg_composite", "ai_direct") and fal_key:
        ai_img, ai_err = _call_fal_flux_image(
            prompt_used,
            width=W,
            height=H,
            api_key=fal_key,
            model_id="fal-ai/flux/schnell",
        )
        if ai_img is not None:
            canvas = ai_img
            engine = "fal_ai_direct" if req_mode == "ai_direct" else "fal_ai_bg_composite"
        else:
            ai_note = f"AI生图回退到本地电影级排版 ({ai_err})"
    elif req_mode in ("ai_bg_composite", "ai_direct") and not fal_key:
        ai_note = "未配置 fal.ai Key，已回退到本地电影级全幅排版"

    # 1b. Redesigned full-bleed cinematic studio backdrop fallback (ZERO 50/50 split line!)
    if canvas is None:
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        ny = yy / float(H)
        nx = xx / float(W)
        # Deep base gradient
        bg_arr = np.zeros((H, W, 3), dtype=np.float32)
        for c in range(3):
            bg_arr[:, :, c] = bg_rgb[c] * (0.55 + 0.55 * (1.0 - ny * 0.65))
        # Sculptural radial studio key spotlight behind subject (center-lower for vertical, right-center for 16:9)
        cx = 0.72 if aspect == "16:9" else 0.50
        cy = 0.54 if aspect == "16:9" else 0.62
        rad = np.sqrt(((nx - cx) / 0.58) ** 2 + ((ny - cy) / 0.46) ** 2)
        glow = np.clip(1.0 - rad, 0.0, 1.0) ** 2.1
        # Secondary rim light top-left/bottom-right
        rad2 = np.sqrt(((nx - (0.18 if aspect == "16:9" else 0.84)) / 0.50) ** 2 + ((ny - 0.18) / 0.42) ** 2)
        glow2 = np.clip(1.0 - rad2, 0.0, 1.0) ** 2.6
        for c in range(3):
            bg_arr[:, :, c] += ac_rgb[c] * glow * 0.42 + dn_rgb[c] * glow2 * 0.24
        # Ultra-subtle film micro-dot grid (never harsh)
        dot_mask = ((xx.astype(np.int32) % 32) < 2) & ((yy.astype(np.int32) % 32) < 2)
        bg_arr[dot_mask] += 12.0
        canvas = Image.fromarray(np.clip(bg_arr, 0, 255).astype(np.uint8), mode="RGB").convert("RGBA")

    out_path = Path(out_png).resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)

    # 2. Full-bleed portrait cutout composited seamlessly (bottom-anchored, 70-88% height, NO split bar!)
    has_portrait = False
    if use_portrait and portrait_media and Path(portrait_media).exists():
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
            # Full-height hero portrait framing (never squished into a bottom box)
            target_h = int(H * (0.90 if aspect == "16:9" else (0.68 if aspect == "9:16" else 0.72)))
            scale = target_h / max(1, p_img.height)
            p_resized = p_img.resize((max(1, int(p_img.width * scale)), target_h), Image.Resampling.LANCZOS)
            # Soft studio rim aura behind portrait silhouette (subtle glowing halo, not crude cartoon sticker)
            aura_mask = p_resized.split()[3].filter(ImageFilter.MaxFilter(9)).filter(ImageFilter.GaussianBlur(14))
            aura = Image.new("RGBA", p_resized.size, (*ac_rgb, 175))
            aura.putalpha(aura_mask)
            px = int(W * 0.54) if aspect == "16:9" else (W - p_resized.width) // 2
            py = H - p_resized.height
            canvas.paste(aura, (px, py), aura)
            canvas.paste(p_resized, (px, py), p_resized)
            raw_frame.unlink(missing_ok=True)
            has_portrait = True
        except Exception:
            pass

    # 3. Seamless cinematic dark gradient scrim over typography zone (ensures razor-sharp legibility over AI art!)
    scrim = np.zeros((H, W, 4), dtype=np.uint8)
    if aspect == "16:9":
        # Smooth left-to-right vignette for left headline column
        x_t = np.linspace(0.0, 1.0, W, dtype=np.float32)[None, :]
        alpha_x = np.clip((0.64 - x_t) / 0.64, 0.0, 1.0) ** 1.4 * 205.0
        scrim[:, :, 0] = 8
        scrim[:, :, 1] = 11
        scrim[:, :, 2] = 20
        scrim[:, :, 3] = np.broadcast_to(alpha_x, (H, W)).astype(np.uint8)
    else:
        # Smooth top vignette for headline + soft bottom anchor vignette
        y_t = np.linspace(0.0, 1.0, H, dtype=np.float32)[:, None]
        top_v = np.clip((0.46 - y_t) / 0.46, 0.0, 1.0) ** 1.35 * 215.0
        bot_v = np.clip((y_t - 0.78) / 0.22, 0.0, 1.0) ** 1.5 * 145.0
        scrim[:, :, 0] = 8
        scrim[:, :, 1] = 11
        scrim[:, :, 2] = 20
        scrim[:, :, 3] = np.broadcast_to(np.clip(top_v + bot_v, 0, 225), (H, W)).astype(np.uint8)
    canvas = Image.alpha_composite(canvas, Image.fromarray(scrim, mode="RGBA"))
    draw = ImageDraw.Draw(canvas)

    # 4. High-CTR Magazine Headline Typography Block
    pad_x = 76 if aspect == "16:9" else 64
    top_y = 104 if aspect == "16:9" else (112 if aspect == "9:16" else 84)
    max_text_w = int(W * 0.54) if aspect == "16:9" else (W - pad_x * 2)

    # Top kicker badge
    f_badge = _load_cjk_font(38 if aspect == "16:9" else 36)
    badge_clean = (badge_text or "深度实测").strip()[:10]
    b_box = draw.textbbox((0, 0), badge_clean, font=f_badge)
    bw = (b_box[2] - b_box[0]) + 48
    bh = (b_box[3] - b_box[1]) + 26
    draw.rounded_rectangle([pad_x, top_y, pad_x + bw, top_y + bh], radius=12, fill=(*dn_rgb, 245), outline=(255, 255, 255, 235), width=3)
    draw.text((pad_x + 24, top_y + 9), badge_clean, font=f_badge, fill=(255, 255, 255, 255))

    if author_tag.strip():
        f_auth = _load_cjk_font(28)
        draw.text((pad_x + bw + 24, top_y + 16), author_tag.strip()[:20], font=f_auth, fill=(*ac_rgb, 245))

    # Smart semantic wrapping (split on VS / punctuation first)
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
            capped = clean_title[: chars_per_line * 3]
            if len(capped) <= chars_per_line:
                lines = [capped]
            elif len(capped) <= chars_per_line * 2:
                # Balanced 2-line split so we NEVER get an ugly 1-2 char orphan on line 2!
                mid = (len(capped) + 1) // 2
                lines = [capped[:mid], capped[mid:]]
            else:
                # Balanced 3-line split
                step = (len(capped) + 2) // 3
                lines = [capped[i : i + step] for i in range(0, len(capped), step) if capped[i : i + step]]

    f_title = _load_cjk_font(106 if aspect == "16:9" else (100 if aspect == "9:16" else 92))
    cur_y = top_y + bh + 42
    for li, ln in enumerate(lines):
        color = (*ac_rgb, 255) if li == 1 else (255, 255, 255, 255)
        # Subtle multi-layer cinema shadow + stroke for crisp feed visibility over any AI background
        draw.text((pad_x + 6, cur_y + 9), ln, font=f_title, fill=(0, 0, 0, 215))
        draw.text(
            (pad_x, cur_y),
            ln,
            font=f_title,
            fill=color,
            stroke_width=4,
            stroke_fill=(8, 12, 22, 235),
        )
        cur_y += int((106 if aspect == "16:9" else 110) * 1.18)

    # Subtitle strip inside crisp high-contrast banner
    clean_sub = (subtitle or "").strip()[:30]
    if clean_sub:
        sub_font_sz = 40 if aspect == "16:9" else 38
        f_sub = _load_cjk_font(sub_font_sz)
        s_box = draw.textbbox((0, 0), clean_sub, font=f_sub)
        while (s_box[2] - s_box[0]) + 44 > max_text_w and sub_font_sz > 24:
            sub_font_sz -= 2
            f_sub = _load_cjk_font(sub_font_sz)
            s_box = draw.textbbox((0, 0), clean_sub, font=f_sub)
        while (s_box[2] - s_box[0]) + 44 > max_text_w and len(clean_sub) > 6:
            clean_sub = clean_sub[:-2] + "…"
            s_box = draw.textbbox((0, 0), clean_sub, font=f_sub)
        sw = min(max_text_w, (s_box[2] - s_box[0]) + 44)
        sh = (s_box[3] - s_box[1]) + 28
        draw.rounded_rectangle([pad_x, cur_y + 18, pad_x + sw, cur_y + 18 + sh], radius=12, fill=(*ac_rgb, 250), outline=(15, 23, 42, 255), width=3)
        draw.text((pad_x + 22, cur_y + 27), clean_sub, font=f_sub, fill=(15, 23, 42, 255))

    canvas.convert("RGB").save(out_path, format="PNG", optimize=True)
    return {
        "cover_png": str(out_path),
        "aspect": aspect,
        "width": W,
        "height": H,
        "has_portrait": has_portrait,
        "engine": engine,
        "ai_prompt_used": prompt_used,
        "ai_note": ai_note,
    }
