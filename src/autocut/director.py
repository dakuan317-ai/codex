"""AI Director: converts cleaned EDL transcript into a richly paced Remotion Storyboard.
Uses OpenAI / Anthropic when configured, with a high-craft rule-based fallback.
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any

from .broll import fetch_broll_clip
from .config import load_director_skill
from .schema import Chapter, EDL, SceneBlock, Storyboard, SubtitleCue, ThemeSpec


def _extract_highlights(zh: str) -> list[str]:
    """Pick 1-2 salient English terms, numbers, or quoted phrases to highlight."""
    hits: list[str] = []
    for m in re.findall(r"[A-Za-z][A-Za-z0-9_-]{1,20}", zh):
        if m not in hits:
            hits.append(m)
    for m in re.findall(r"「([^」]+)」|“([^”]+)”", zh):
        tok = m[0] or m[1]
        if tok and tok not in hits:
            hits.append(tok)
    for m in re.findall(r"\d+(?:\.\d+)?(?:%|秒|倍|个|条|亿|万|s|ms)?", zh):
        if m not in hits and len(m) >= 2:
            hits.append(m)
    return hits[:2]


def _pick_headline(zh: str, fallback: str = "核心拆解") -> str:
    clean = re.sub(r"^(好[，,]?\s*)?(大家好|哈喽大家好|兄弟们)[，,\s]*", "", zh).strip()
    clauses = [c.strip() for c in re.split(r"[，。！？、,.!?:;\"'“”‘’]+", clean) if c.strip()]
    if not clauses:
        return fallback
    best = max(clauses, key=len)
    if len(best) <= 6:
        return best
    # Trim trailing digits if cut right before a unit
    return re.sub(r"\d+$", "", best[:6]) or best[:6]


def _pick_subtitle(zh: str) -> str:
    clauses = [c.strip() for c in re.split(r"[，。！？；]+", zh) if c.strip()]
    if not clauses:
        return ""
    out = clauses[0]
    for c in clauses[1:]:
        if len(out) + len(c) + 1 <= 24:
            out = f"{out} · {c}"
        else:
            break
    return out[:28]


def _build_llm_prompt(edl: EDL, skill_text: str, aspect: str) -> str:
    kept = [s for s in edl.segments if s.keep]
    lines = [f"[{s.out_start:.2f}-{s.out_end:.2f}s] {s.text}" for s in kept]
    return f"""你是顶级知识口播视频导演。请严格遵守以下《视觉导演操作手册》，将已粗剪好的口播逐字稿编排为 Remotion 分镜脚本 JSON。

《视觉导演操作手册》：
{skill_text}

目标画幅：{aspect}
视频总时长：{edl.duration_out:.2f} 秒

逐字稿（已对齐成片时间轴）：
{chr(10).join(lines)}

输出严格 JSON（不要 markdown 代码块外多余文字），Schema 如下：
{{
  "title": "视频主标题（8-14字）",
  "chapters": [
    {{"id": "01", "title": "开场", "start": 0.0, "end": 12.0}}
  ],
  "scenes": [
    {{
      "id": "sc_01",
      "type": "opener_wall | behind_head | checklist | timeline | prompt_box | stat_counter | diagram_flow | notify_stack | broll_stage",
      "start": 0.0,
      "end": 3.5,
      "speaker_layout": "fullscreen | pip_bottom_left",
      "title": "主标题",
      "subtitle": "副标题",
      "badge": "角标文字",
      "sfx": "whoosh | pop | tick | chime | none",
      "data": {{
        // opener_wall: {{"cards": ["标题1","标题2","标题3","标题4"], "sticker": "同款包装"}}
        // behind_head: {{"big_text": "3到5字大字", "kicker": "小标签"}}
        // checklist: {{"items": [{{"num":"01","text":"要点","highlight":true,"tag":"重点"}}]}}
        // timeline: {{"tracks": [{{"label":"方案A","bar_start":0.1,"bar_end":0.4,"tag":"0.4s"}}], "callout": "结论"}}
        // prompt_box: {{"header": "AI 指令", "prompt": "文本内容"}}
        // stat_counter: {{"value": 140, "suffix": "+", "unit": "动效组件", "kicker": "累计沉淀"}}
        // diagram_flow: {{"nodes": ["输入素材","AI 拆解","Remotion 渲染"], "center": "核心引擎"}}
        // notify_stack: {{"items": [{{"badge":"评","title":"标题","desc":"说明","active":true}}]}}
        // broll_stage: {{"query": "english search query for pexels", "caption": "中文说明"}}
      }}
    }}
  ],
  "subtitles": [
    {{"id": 1, "start": 0.0, "end": 2.4, "zh": "中文字幕", "en": "English subtitle", "highlights": ["关键词"]}}
  ]
}}

要求：
1. scenes 必须无缝覆盖 [0.0, {edl.duration_out:.2f}]，每个场景时长控制在 2.5–5.5 秒。
2. 第一个场景必须是 opener_wall（0.0–3.2s左右），0.5s 内亮出大标题。
3. 每 2–3 个信息卡片场景后，穿插 1 个 fullscreen 的 behind_head（2.0–3.2s）调节呼吸感。
4. 尽量覆盖多种组件类型，数据充分填充真实内容，不要留空占位符。
5. subtitles 与逐字稿时间段对应，给出准确自然的英文翻译和 1–2 个 highlights 关键词。
"""


def _direct_via_llm(edl: EDL, cfg: dict[str, Any], aspect: str) -> dict[str, Any] | None:
    skill = load_director_skill()
    prompt = _build_llm_prompt(edl, skill, aspect)
    dir_cfg = cfg.get("director", {})
    provider = dir_cfg.get("provider", "auto")
    openai_key = os.getenv("OPENAI_API_KEY", "").strip()
    anthropic_key = os.getenv("ANTHROPIC_API_KEY", "").strip()

    try:
        if provider in ("auto", "anthropic") and anthropic_key:
            import anthropic
            client = anthropic.Anthropic(api_key=anthropic_key)
            resp = client.messages.create(
                model=dir_cfg.get("anthropic_model", "claude-3-5-sonnet-latest"),
                max_tokens=4096,
                temperature=0.3,
                messages=[{"role": "user", "content": prompt}],
            )
            txt = resp.content[0].text
            m = re.search(r"\{.*\}", txt, re.S)
            if m:
                return json.loads(m.group(0))

        if provider in ("auto", "openai") and openai_key:
            from openai import OpenAI
            client = OpenAI(api_key=openai_key, base_url=os.getenv("OPENAI_BASE_URL") or None)
            resp = client.chat.completions.create(
                model=dir_cfg.get("openai_model", "gpt-4o-mini"),
                temperature=0.3,
                response_format={"type": "json_object"},
                messages=[{"role": "user", "content": prompt}],
            )
            return json.loads(resp.choices[0].message.content or "{}")

        if provider in ("auto", "claude_cli"):
            import shutil, subprocess
            claude_bin = shutil.which("claude.cmd") or shutil.which("claude")
            if claude_bin:
                res = subprocess.run(
                    [claude_bin, "-p", prompt, "--output-format", "text"],
                    capture_output=True, text=True, timeout=90, encoding="utf-8", errors="replace",
                )
                if res.returncode == 0:
                    m = re.search(r"\{.*\}", res.stdout, re.S)
                    if m:
                        return json.loads(m.group(0))
    except Exception:
        return None
    return None


def _direct_via_rules(edl: EDL, title_hint: str) -> dict[str, Any]:
    """Deterministic director implementing the distilled visual rules."""
    kept = [s for s in edl.segments if s.keep]
    total = max(edl.duration_out, 1.0)
    first_text = kept[0].text if kept else title_hint
    main_title = title_hint or _pick_headline(first_text, "AI 自动剪辑")

    # Group kept segments into ~3-4s scene windows
    scenes: list[dict[str, Any]] = []
    idx = 0
    cursor = 0.0
    scene_count = 0

    def _chunk_text(start_t: float, end_t: float) -> str:
        parts = [s.text for s in kept if s.out_end > start_t and s.out_start < end_t]
        return " ".join(parts).strip() or main_title

    # 1. Opener (0 - ~3.5s)
    opener_end = min(3.6, total)
    scenes.append(
        {
            "id": "sc_01",
            "type": "opener_wall",
            "start": 0.0,
            "end": round(opener_end, 3),
            "speaker_layout": "pip_bottom_left",
            "title": main_title,
            "subtitle": "全自动粗剪 · 规则驱动包装",
            "badge": "OPEN DISTILL",
            "sfx": "whoosh",
            "data": {
                "cards": [
                    "0.6s 首屏大标题",
                    "卡片撑起节奏",
                    "单强调色视觉",
                    "结构化动效组件",
                ],
                "sticker": "同款包装效果",
            },
        }
    )
    cursor = opener_end
    scene_count = 1

    cycle_types = [
        "behind_head",
        "checklist",
        "diagram_flow",
        "stat_counter",
        "behind_head",
        "prompt_box",
        "timeline",
        "notify_stack",
    ]

    while cursor < total - 0.15:
        scene_count += 1
        step = min(3.8, total - cursor)
        if total - (cursor + step) < 1.2:
            step = total - cursor
        end_t = round(cursor + step, 3)
        txt = _chunk_text(cursor, end_t)

        # Smart component choice based on text cues, else cycle
        num_match = re.search(r"(\d+(?:\.\d+)?)\s*(?:多)?\s*([%倍个条亿万秒分钟]{0,2}[\u4e00-\u9fa5]{1,5})?", txt)
        if scene_count == 2:
            stype = "behind_head"
        elif num_match and scene_count % 3 == 0:
            stype = "stat_counter"
        elif any(k in txt for k in ("第一", "第二", "规则", "步骤", "要点", "清单")):
            stype = "checklist"
        elif any(k in txt for k in ("提示词", "指令", "跟AI说", "Prompt")):
            stype = "prompt_box"
        else:
            stype = cycle_types[(scene_count - 2) % len(cycle_types)]

        is_full = stype == "behind_head"
        sid = f"sc_{scene_count:02d}"

        if stype == "behind_head":
            data = {"big_text": _pick_headline(txt, "核心要点"), "kicker": "KEY INSIGHT"}
        elif stype == "stat_counter":
            val = float(num_match.group(1)) if num_match else 140
            raw_unit = (num_match.group(2) or "").strip() if num_match else "动效组件"
            unit = raw_unit.lstrip("个条") or "项指标"
            data = {"value": int(val) if val.is_integer() else val, "suffix": "+", "unit": unit, "kicker": "核心量化"}
        elif stype == "checklist":
            phrases = [p.strip() for p in re.split(r"[，。、；]+", txt) if p.strip()][:4]
            while len(phrases) < 3:
                phrases.append("结构化输出可执行规则")
            data = {
                "items": [
                    {"num": f"0{i+1}", "text": p[:18], "highlight": i == 0, "tag": "重点" if i == 0 else ""}
                    for i, p in enumerate(phrases)
                ]
            }
        elif stype == "prompt_box":
            data = {"header": "Agent 执行指令", "prompt": txt[:80]}
        elif stype == "timeline":
            data = {
                "tracks": [
                    {"label": "传统手工", "bar_start": 0.05, "bar_end": 0.85, "tag": "耗时费力", "alert": True},
                    {"label": "AI 粗剪", "bar_start": 0.05, "bar_end": 0.35, "tag": "自动对齐"},
                    {"label": "Remotion", "bar_start": 0.35, "bar_end": 0.65, "tag": "模板渲染"},
                ],
                "callout": "0.6s 抓住注意力",
            }
        elif stype == "diagram_flow":
            data = {
                "nodes": ["口播/数字人", "智能粗剪 EDL", "LLM 导演", "Remotion 成片"],
                "center": "自动化引擎",
            }
        else:  # notify_stack
            data = {
                "items": [
                    {"badge": "拆", "title": _pick_headline(txt, "重点总结"), "desc": txt[:26], "active": True},
                    {"badge": "用", "title": "一键复用模板", "desc": "横屏 16:9 & 竖屏 9:16 自适应", "active": False},
                ]
            }

        scenes.append(
            {
                "id": sid,
                "type": stype,
                "start": round(cursor, 3),
                "end": end_t,
                "speaker_layout": "fullscreen" if is_full else "pip_bottom_left",
                "title": _pick_headline(txt, main_title),
                "subtitle": _pick_subtitle(txt),
                "badge": "RULES",
                "sfx": "whoosh" if is_full else ("tick" if stype == "stat_counter" else "pop"),
                "data": data,
            }
        )
        cursor = end_t

    # Chapters (divide into 3-5 clean chapters)
    n_chap = min(5, max(2, int(total // 12) + 2))
    chap_names = ["开场", "痛点拆解", "核心方法", "组件编排", "总结行动"][:n_chap]
    chap_dur = total / n_chap
    chapters = [
        {
            "id": f"0{i+1}",
            "title": chap_names[i],
            "start": round(i * chap_dur, 3),
            "end": round((i + 1) * chap_dur if i + 1 < n_chap else total, 3),
        }
        for i in range(n_chap)
    ]

    subtitles = [
        {
            "id": i + 1,
            "start": round(s.out_start, 3),
            "end": round(s.out_end, 3),
            "zh": s.text,
            "en": "",
            "highlights": _extract_highlights(s.text),
        }
        for i, s in enumerate(kept)
    ]
    return {"title": main_title, "chapters": chapters, "scenes": scenes, "subtitles": subtitles}


def create_storyboard(
    edl: EDL,
    cfg: dict[str, Any],
    aspect: str = "16:9",
    title_hint: str = "",
    assets_dir: str | Path | None = None,
) -> Storyboard:
    video_cfg = cfg.get("video", {})
    fps = int(video_cfg.get("fps", 30))
    if aspect == "9:16":
        dim = video_cfg.get("portrait", {"width": 1080, "height": 1920})
        orientation = "portrait"
    else:
        dim = video_cfg.get("landscape", {"width": 1920, "height": 1080})
        orientation = "landscape"

    plan = _direct_via_llm(edl, cfg, aspect)
    if not plan or not plan.get("scenes"):
        plan = _direct_via_rules(edl, title_hint)

    theme_cfg = cfg.get("theme", {})
    proj_cfg = cfg.get("project", {})
    theme = ThemeSpec(
        accent=theme_cfg.get("accent", "#F5C518"),
        accent_soft=theme_cfg.get("accent_soft", "rgba(245, 197, 24, 0.16)"),
        danger=theme_cfg.get("danger", "#EF4444"),
        bg_primary=theme_cfg.get("bg_primary", "#090A0D"),
        bg_card=theme_cfg.get("bg_card", "#14161D"),
        text_primary=theme_cfg.get("text_primary", "#F5F7FA"),
        text_muted=theme_cfg.get("text_muted", "#9CA3AF"),
        show_hud=bool(theme_cfg.get("show_hud", True)),
        show_chapter_bar=bool(theme_cfg.get("show_chapter_bar", True)),
        show_hex_grid=bool(theme_cfg.get("show_hex_grid", True)),
        author_tag=proj_cfg.get("author_tag", "CUT DESK"),
        disclaimer=proj_cfg.get("disclaimer", "AI 辅助剪辑成片 · 自动编排"),
    )

    scenes = [SceneBlock(**sc) for sc in plan.get("scenes", [])]
    # Fetch B-roll media if any scene uses broll_stage
    if assets_dir:
        broll_idx = 0
        for sc in scenes:
            if sc.type == "broll_stage":
                q = str(sc.data.get("query") or sc.title or "technology abstract")
                clip = fetch_broll_clip(q, Path(assets_dir) / "broll", cfg, orientation=orientation, idx=broll_idx)
                if clip:
                    sc.data["media_src"] = clip
                broll_idx += 1

    chapters = [Chapter(**c) for c in plan.get("chapters", [])]
    subtitles = [SubtitleCue(**sub) for sub in plan.get("subtitles", [])]

    return Storyboard(
        title=str(plan.get("title") or title_hint or "AI 自动包装成片"),
        fps=fps,
        width=int(dim.get("width", 1920)),
        height=int(dim.get("height", 1080)),
        duration_sec=round(max(edl.duration_out, 1.0), 3),
        speaker_src=edl.alpha_video if (edl.has_alpha and edl.alpha_video) else (edl.clean_video or edl.source_video),
        speaker_has_alpha=bool(edl.has_alpha and edl.alpha_video),
        audio_src=edl.clean_audio or edl.clean_video or edl.source_video,
        theme=theme,
        chapters=chapters,
        scenes=scenes,
        subtitles=subtitles,
    )
