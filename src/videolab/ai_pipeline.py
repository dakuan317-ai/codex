"""5-Stage Toggleable LLM & Multimodal Vision Director Pipeline for VideoLab Pro.

Stages (every stage falls back cleanly to deterministic local rules when disabled or offline):
1. Semantic Rough Cut (去 NG 重录、口癖废词、挑出最强前 3 秒钩子)
2. AI Director Planning + B-roll English Query & Pexels/Pixabay Auto-Fetch
3. Multimodal Reference Video Style Breakdown (6-frame contact sheet -> Vision LLM rules)
4. Multimodal Visual QA Review (keyframe PNG screenshots -> Vision LLM layout/occlusion check)
5. Subtitle Proper-Noun Polish + Viral Cover Titles & Social Copy Packaging
"""

from __future__ import annotations

import base64
import json
import os
import re
import subprocess
import tempfile
from pathlib import Path
from typing import Any

import httpx
from PIL import Image

from .assets_lib import search_broll_hub
from .schema import StyleRulePack, VisualPlanningTable, VisualQAReport
from .settings import VideoLabSettings, load_settings


# ---------------- Unified Text & Vision LLM Callers ----------------


def _extract_json(text: str) -> dict[str, Any]:
    raw = text.strip()
    if raw.startswith("```"):
        raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw, flags=re.S).strip()
    m = re.search(r"\{.*\}", raw, re.S)
    if not m:
        raise ValueError("模型未返回有效 JSON 对象")
    return json.loads(m.group(0))


def call_text_llm_json(
    stage: str,
    prompt: str,
    settings: VideoLabSettings | None = None,
) -> tuple[dict[str, Any] | None, dict[str, Any]]:
    """Invoke text LLM via configured provider (OpenAI-compatible API / Antigravity CLI / ChatGPT OAuth)."""
    cfg = settings or load_settings()
    if cfg.llm_provider == "rules_only":
        return None, {"stage": stage, "provider": "rules_only", "status": "skipped_by_setting"}

    # 1. Explicit OpenAI-compatible API (or auto when OPENAI_API_KEY is configured and agy not forced)
    if cfg.llm_provider == "openai_api" and cfg.openai_api_key.strip():
        return _call_openai_compat(stage, prompt, cfg, images=None)

    # 2. Try unified autocut brain (Antigravity CLI -> ChatGPT OAuth -> OpenAI API)
    if cfg.llm_provider in ("auto", "antigravity_cli"):
        try:
            from autocut.config import load_config
            from autocut.llm_brain import call_json_brain

            ac_cfg = load_config()
            if cfg.llm_provider == "antigravity_cli":
                ac_cfg = {**ac_cfg, "llm": {**ac_cfg.get("llm", {}), "provider": "antigravity_cli", "model": cfg.agy_model}}
            parsed, trace = call_json_brain(stage=stage, prompt=prompt, cfg=ac_cfg)
            if parsed:
                return parsed, trace.model_dump()
        except Exception:
            pass

    # 3. Direct OpenAI-compatible API fallback when key is present
    if cfg.openai_api_key.strip():
        return _call_openai_compat(stage, prompt, cfg, images=None)

    return None, {"stage": stage, "provider": "rules_fallback", "status": "fallback", "note": "未配置大模型 Key/CLI，已自动回退本地规则引擎"}


def call_vision_llm_json(
    stage: str,
    prompt: str,
    image_paths: list[str | Path],
    settings: VideoLabSettings | None = None,
) -> tuple[dict[str, Any] | None, dict[str, Any]]:
    """Invoke multimodal vision LLM with base64-encoded PNG/JPEG images (OpenAI-compatible vision API)."""
    cfg = settings or load_settings()
    if cfg.llm_provider == "rules_only":
        return None, {"stage": stage, "provider": "rules_only", "status": "skipped_by_setting"}
    valid_imgs = [Path(p) for p in image_paths if p and Path(p).exists()]
    if not valid_imgs:
        return None, {"stage": stage, "provider": "rules_fallback", "status": "no_images"}
    if not cfg.openai_api_key.strip():
        return None, {"stage": stage, "provider": "rules_fallback", "status": "fallback", "note": "多模态看图需配置 OpenAI 兼容视觉模型 Key（如 Gemini / GPT-4o）"}
    return _call_openai_compat(stage, prompt, cfg, images=valid_imgs[:4])


def _call_openai_compat(
    stage: str,
    prompt: str,
    cfg: VideoLabSettings,
    images: list[Path] | None,
) -> tuple[dict[str, Any] | None, dict[str, Any]]:
    base = (cfg.openai_base_url.strip() or "https://api.openai.com/v1").rstrip("/")
    model = (cfg.vision_model if images else cfg.llm_model) or "gpt-4o-mini"
    content: Any
    if images:
        parts: list[dict[str, Any]] = [{"type": "text", "text": prompt}]
        for img_p in images:
            b64 = base64.b64encode(img_p.read_bytes()).decode("ascii")
            mime = "image/jpeg" if img_p.suffix.lower() in (".jpg", ".jpeg") else "image/png"
            parts.append({"type": "image_url", "image_url": {"url": f"data:{mime};base64,{b64}"}})
        content = parts
    else:
        content = prompt

    try:
        resp = httpx.post(
            f"{base}/chat/completions",
            headers={"Authorization": f"Bearer {cfg.openai_api_key.strip()}", "Content-Type": "application/json"},
            json={
                "model": model,
                "messages": [
                    {"role": "system", "content": "你是专业短视频剪辑导演，请严格返回合法 JSON，不要附带多余解释。"},
                    {"role": "user", "content": content},
                ],
                "temperature": 0.3,
            },
            timeout=45,
        )
        resp.raise_for_status()
        body = resp.json()
        txt = body["choices"][0]["message"]["content"]
        parsed = _extract_json(txt)
        return parsed, {"stage": stage, "provider": "openai_compat", "model": model, "status": "ok"}
    except Exception as exc:
        return None, {"stage": stage, "provider": "openai_compat", "model": model, "status": "fallback", "error": str(exc)}


# ---------------- Stage 1: Semantic Rough Cut (去 NG / 废词 / 钩子) ----------------

_FILLER_RE = re.compile(r"^(?:(?:呃+|嗯+|啊+|那个+|就是说?|然后呢?|我重说一遍|重来|卡一下|等一下)[，。、,\.\s]*)+$")


def semantic_rough_cut_segments(
    segments: list[dict[str, Any]],
    settings: VideoLabSettings | None = None,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Stage 1: Remove NG retakes & filler-only segments, identify strongest hook segment."""
    cfg = settings or load_settings()
    if not cfg.enable_semantic_rough_cut or len(segments) <= 1:
        return segments, {"stage": "Stage 1 语义去NG粗剪", "removed_count": 0, "hook_segment_id": segments[0].get("id", 0) if segments else 0, "provider": "disabled_or_short"}

    # Try LLM first
    listing = "\n".join(
        f"[{i}] ({float(s.get('out_start', 0)):.2f}s-{float(s.get('out_end', 0)):.2f}s) {s.get('text', '')}"
        for i, s in enumerate(segments)
    )
    prompt = (
        "你是口播粗剪导演。请分析以下口播分段，找出应该删掉的废段（如说错重录的前一遍 NG、纯语气词「呃/那个」、无效重复），"
        "并推荐 1 条最适合做前 3 秒黄金钩子的索引。\n"
        '严格返回 JSON：{"drop_indices": [0], "hook_index": 1, "reasons": {"0": "重录NG"}}\n\n'
        + listing
    )
    parsed, trace = call_text_llm_json("Stage 1 语义去NG粗剪", prompt, cfg)
    drop_set: set[int] = set()
    hook_idx = 0
    reasons: dict[str, str] = {}

    if parsed and isinstance(parsed.get("drop_indices"), list):
        for idx in parsed["drop_indices"]:
            if isinstance(idx, int) and 0 <= idx < len(segments):
                drop_set.add(idx)
        if isinstance(parsed.get("hook_index"), int) and 0 <= parsed["hook_index"] < len(segments):
            hook_idx = parsed["hook_index"]
        reasons = {str(k): str(v) for k, v in (parsed.get("reasons") or {}).items()}
    else:
        # Deterministic local NG/filler heuristic fallback
        for i, seg in enumerate(segments):
            txt = str(seg.get("text", "")).strip()
            if _FILLER_RE.match(txt) or "重说一遍" in txt or "重来" in txt:
                drop_set.add(i)
                reasons[str(i)] = "本地规则检测为口癖/重录 NG"
            elif i + 1 < len(segments):
                nxt = str(segments[i + 1].get("text", "")).strip()
                if len(txt) >= 6 and nxt.startswith(txt[:6]) and len(nxt) >= len(txt):
                    drop_set.add(i)
                    reasons[str(i)] = "与下一句高度重复，保留更顺畅的后一遍"

    # Never drop everything
    if len(drop_set) >= len(segments):
        drop_set.clear()

    kept = [s for i, s in enumerate(segments) if i not in drop_set]
    return kept, {
        **trace,
        "removed_count": len(drop_set),
        "dropped_indices": sorted(drop_set),
        "hook_index": hook_idx,
        "reasons": reasons,
    }


# ---------------- Stage 2: AI Director + Auto Pexels/Pixabay B-roll ----------------

_CN_TO_EN_BROLL = [
    (("手剪", "剪辑", "时间轴", "视频"), "video editing studio timeline"),
    (("代码", "终端", "命令行", "程序", "AI", "模型"), "coding laptop neon workspace"),
    (("数据", "增长", "翻倍", "曲线", "效率", "赚钱"), "analytics growth chart business"),
    (("吐槽", "痛点", "踩坑", "割韭菜", "避坑"), "stressed office worker laptop"),
    (("发布会", "产品", "科技", "3D", "动效"), "minimalist futuristic tech studio"),
    (("手机", "竖屏", "抖音", "小红书", "评论"), "smartphone social media creator"),
]


def _infer_broll_query(text: str) -> str:
    for kws, en_q in _CN_TO_EN_BROLL:
        if any(k in text for k in kws):
            return en_q
    return "modern creative workspace desk"


def download_broll_candidate(
    candidate: dict[str, Any],
    cache_dir: str | Path,
) -> Path | None:
    """Download/resolve a real Pexels/Pixabay/local B-roll candidate into local cache for Remotion rendering."""
    import hashlib

    local_p = str(candidate.get("local_path") or "").strip()
    if local_p and Path(local_p).exists():
        return Path(local_p).resolve()

    dl_url = str(candidate.get("download_url") or "").strip()
    if not dl_url or not dl_url.startswith(("http://", "https://")):
        return None

    cdir = Path(cache_dir).resolve()
    cdir.mkdir(parents=True, exist_ok=True)
    ext = ".jpg" if candidate.get("media_type") == "image" else ".mp4"
    url_hash = hashlib.sha1(dl_url.encode("utf-8")).hexdigest()[:12]
    out_file = cdir / f"broll_{candidate.get('source', 'stock')}_{url_hash}{ext}"
    if out_file.exists() and out_file.stat().st_size > 1024:
        return out_file

    try:
        with httpx.stream("GET", dl_url, timeout=45.0, follow_redirects=True) as resp:
            resp.raise_for_status()
            with out_file.open("wb") as fh:
                for chunk in resp.iter_bytes():
                    fh.write(chunk)
        if out_file.exists() and out_file.stat().st_size > 1024:
            return out_file
    except Exception:
        out_file.unlink(missing_ok=True)
    return None


def ai_director_and_auto_broll(
    table: VisualPlanningTable,
    *,
    auto_fetch_broll: bool = True,
    materialize_broll: bool = True,
    workspace_dir: str | Path | None = None,
    settings: VideoLabSettings | None = None,
) -> tuple[VisualPlanningTable, dict[str, Any]]:
    """Stage 2: Enrich headlines/components/transitions, search Pexels/Pixabay/local B-roll,
    download real stock clips into `row.data['media_src']`, and wire `broll_stage` scenes for rendering.
    """
    cfg = settings or load_settings(workspace_dir)
    trace: dict[str, Any] = {
        "stage": "Stage 2 AI导演编排+自动配实拍空镜",
        "provider": "rules_only",
        "broll_matched_rows": 0,
        "broll_downloaded_rows": 0,
    }

    if cfg.enable_ai_director_broll:
        lines = [
            f"Row {r.row_id} [{r.start:.2f}-{r.end:.2f}s] word={r.trigger_word}@{r.trigger_time:.2f}s comp={r.component_type} title={r.title} sub={r.subtitle}"
            for r in table.rows
        ]
        prompt = (
            "你是顶级商业杂志与科技口播视频导演。请优化《视觉编排表》每行的：\n"
            "1) title: 6-12字更有网感的大标题\n"
            "2) component_type: 从 magazine_collage, vs_split, chapter_impact, kinetic_wall, halftone_sticker, spotlight_focus, code_diff_terminal, chart_reveal, chat_bubble_flow, torn_paper_gallery, outro_cta, opener_wall, behind_head, checklist, stat_counter, diagram_flow, prompt_box, broll_stage 选最契合的\n"
            "3) transition_in: cut / crossfade / wipe_left / zoom_punch / slam / glitch\n"
            "4) broll_query: 2-4个精准英文关键词，用于去 Pexels/Pixabay 搜索最贴题的高清实拍空镜\n"
            '严格返回 JSON：{"title": "总标题", "rows": [{"row_id": 1, "title": "新标题", "component_type": "broll_stage", "transition_in": "slam", "broll_query": "video editing desk"}]}\n\n'
            + "\n".join(lines)
        )
        parsed, llm_trace = call_text_llm_json("Stage 2 AI导演编排+自动配空镜", prompt, cfg)
        trace.update(llm_trace)
        if parsed and isinstance(parsed.get("rows"), list):
            if parsed.get("title"):
                table.title = str(parsed["title"])[:24]
            by_id = {int(x["row_id"]): x for x in parsed["rows"] if "row_id" in x}
            for r in table.rows:
                upd = by_id.get(r.row_id)
                if not upd:
                    continue
                if upd.get("title"):
                    r.title = str(upd["title"])[:20]
                if upd.get("component_type"):
                    try:
                        r.component_type = upd["component_type"]  # type: ignore[assignment]
                    except Exception:
                        pass
                if upd.get("transition_in"):
                    try:
                        r.transition_in = upd["transition_in"]  # type: ignore[assignment]
                    except Exception:
                        pass
                if upd.get("broll_query"):
                    r.data["broll_query"] = str(upd["broll_query"])[:64]

    # Always ensure every row has an English broll_query, search Pexels/Pixabay/local, and materialize real footage!
    orientation = "portrait" if table.height > table.width else "landscape"
    if workspace_dir:
        cache_dir = Path(workspace_dir).resolve() / "broll_cache"
    else:
        cache_dir = Path(os.getenv("VIDEOLAB_WORKSPACE", str(Path(__file__).resolve().parents[2] / "output" / "videolab_workspace"))).resolve() / "broll_cache"

    matched = 0
    downloaded = 0
    broll_slots_used = 0
    for idx, r in enumerate(table.rows):
        q = str(r.data.get("broll_query") or _infer_broll_query(f"{r.title} {r.subtitle}"))
        r.data["broll_query"] = q
        if auto_fetch_broll:
            items = search_broll_hub(q, orientation=orientation, count=2)
            if items:
                r.data["broll_candidates"] = items
                matched += 1
                if materialize_broll:
                    real_cand = next(
                        (it for it in items if it.get("source") in ("local", "pexels", "pixabay") and (it.get("local_path") or it.get("download_url"))),
                        None,
                    )
                    if real_cand is not None:
                        local_media = download_broll_candidate(real_cand, cache_dir)
                        if local_media and local_media.exists():
                            r.data["media_src"] = str(local_media)
                            r.data["broll_source"] = str(real_cand.get("source", "stock"))
                            r.data["query"] = q
                            r.data["caption"] = r.title
                            if real_cand.get("duration"):
                                r.data["media_duration_sec"] = float(real_cand["duration"])
                            downloaded += 1
                            # Automatically render real stock footage on broll_stage or alternating B-roll slots
                            if r.component_type == "broll_stage" or (
                                r.roll_type == "B-roll"
                                and r.component_type not in ("vs_split", "chart_reveal", "outro_cta", "chapter_impact", "behind_head")
                                and broll_slots_used % 2 == 0
                            ):
                                r.component_type = "broll_stage"
                                if table.height > table.width and r.speaker_layout == "pip_bottom_left":
                                    r.speaker_layout = "split"
                            broll_slots_used += 1
    trace["broll_matched_rows"] = matched
    trace["broll_downloaded_rows"] = downloaded
    return table, trace


# ---------------- Stage 3: Multimodal Reference Style Breakdown ----------------


def _build_contact_sheet(video_path: Path, out_jpg: Path, cols: int = 3, rows: int = 2) -> Path | None:
    """Extract 6 evenly-spaced frames from reference video and stitch into a 3x2 contact sheet."""
    total_shots = cols * rows
    with tempfile.TemporaryDirectory(prefix="vl_sheet_") as td:
        tdir = Path(td)
        frames: list[Image.Image] = []
        for idx in range(total_shots):
            ts = 0.4 + idx * 0.8
            out_f = tdir / f"f_{idx}.jpg"
            subprocess.run(
                ["ffmpeg", "-y", "-ss", f"{ts:.2f}", "-i", str(video_path), "-frames:v", "1", "-vf", "scale=420:-1", str(out_f)],
                capture_output=True,
                check=False,
            )
            if out_f.exists():
                frames.append(Image.open(out_f).convert("RGB"))
        if not frames:
            return None
        w, h = frames[0].size
        sheet = Image.new("RGB", (w * cols, h * rows), (12, 14, 18))
        for i, im in enumerate(frames[:total_shots]):
            sheet.paste(im.resize((w, h)), ((i % cols) * w, (i // cols) * h))
        sheet.save(out_jpg, quality=85)
        return out_jpg


def multimodal_enhance_style_rules(
    video_path: str | Path,
    rules_pack: StyleRulePack,
    settings: VideoLabSettings | None = None,
) -> tuple[StyleRulePack, dict[str, Any]]:
    """Stage 3: Send 6-frame contact sheet of reference video to Vision LLM to extract deep editorial style rules."""
    cfg = settings or load_settings()
    if not cfg.enable_multimodal_style:
        return rules_pack, {"stage": "Stage 3 多模态对标拆解", "status": "disabled_by_setting"}
    vp = Path(video_path)
    if not vp.exists():
        return rules_pack, {"stage": "Stage 3 多模态对标拆解", "status": "no_video"}

    with tempfile.TemporaryDirectory(prefix="vl_style_vis_") as td:
        sheet = _build_contact_sheet(vp, Path(td) / "sheet.jpg")
        if not sheet:
            return rules_pack, {"stage": "Stage 3 多模态对标拆解", "status": "sheet_failed"}
        prompt = (
            "你是顶级商业短视频视觉导演。这是一条对标参考视频的 6 帧关键画面拼图。\n"
            "请总结它的审美基因（字号层级、留白比例、贴纸习惯、A/B-roll 节奏），给出 3-5 条可直接执行的中文视觉规则。\n"
            '严格返回 JSON：{"rules": ["规则1", "规则2", "规则3"], "typography_note": "排版总结"}'
        )
        parsed, trace = call_vision_llm_json("Stage 3 多模态对标拆解", prompt, [sheet], cfg)
        if parsed and isinstance(parsed.get("rules"), list):
            for r in parsed["rules"][:5]:
                s_rule = f"[Vision AI] {str(r).strip()}"
                if s_rule not in rules_pack.rules:
                    rules_pack.rules.append(s_rule)
        return rules_pack, trace


# ---------------- Stage 4: Multimodal Visual QA Review ----------------


def multimodal_review_visual_qa(
    report: VisualQAReport,
    settings: VideoLabSettings | None = None,
) -> tuple[VisualQAReport, dict[str, Any]]:
    """Stage 4: Send rendered keyframe PNGs to Vision LLM to check face occlusion, typography overflow & contrast."""
    cfg = settings or load_settings()
    if not cfg.enable_multimodal_qa:
        return report, {"stage": "Stage 4 多模态看图审片QA", "status": "disabled_by_setting"}
    imgs = [a.image_path for a in report.audits if a.image_path and Path(a.image_path).exists()][:4]
    if not imgs:
        return report, {"stage": "Stage 4 多模态看图审片QA", "status": "no_images"}

    prompt = (
        "你是严格的视频视觉质检员。请检查这几张刚渲染出来的关键帧截图，重点排查：\n"
        "1) 文字有没有超出画布、重叠或换行极丑\n"
        "2) 贴纸或卡片有没有遮挡说话人面部核心区\n"
        "3) 文字与背景对比度是否清晰\n"
        '严格返回 JSON：{"passed": true, "score": 95, "issues": [], "suggestions": ["建议1"]}'
    )
    parsed, trace = call_vision_llm_json("Stage 4 多模态看图审片QA", prompt, imgs, cfg)
    if parsed:
        ai_issues = [str(x) for x in (parsed.get("issues") or []) if str(x).strip()]
        if ai_issues and report.audits:
            report.audits[0].issues.extend([f"[Vision QA] {x}" for x in ai_issues[:3]])
        sugg = parsed.get("suggestions") or []
        if sugg:
            report.summary += f" ｜ Vision AI 复审：{'; '.join(str(x) for x in sugg[:2])}"
    return report, trace


# ---------------- Stage 5: Subtitle Proper-Noun Polish + Cover/Social Packaging ----------------

_COMMON_FIXES = {
    "瑞莫神": "Remotion",
    "反重力": "Antigravity",
    "吉米尼": "Gemini",
    "克劳德": "Claude",
    "派森": "Python",
    "爱抚爱抚": "FFmpeg",
}


def polish_subtitles_and_packaging(
    segments: list[dict[str, Any]],
    topic_hint: str = "",
    settings: VideoLabSettings | None = None,
) -> dict[str, Any]:
    """Stage 5: Correct Whisper proper-noun typos without altering timestamps + generate 3 viral covers & social copy."""
    cfg = settings or load_settings()
    polished = [dict(s) for s in segments]

    if cfg.enable_subtitle_polish_copy and polished:
        script_lines = "\n".join(f"[{i}] {s.get('text', '')}" for i, s in enumerate(polished))
        prompt = (
            "你是短视频字幕精校专家与爆款运营。请完成两件事：\n"
            "1) 仅修正以下口播字幕中的同音错别字和英文专有名词（如 Antigravity/Remotion/FFmpeg/Gemini/Claude/Cursor），严格保持原句长度与顺序不变。\n"
            "2) 基于整篇口播，生成 3 个高点击率封面大字（6-12字）、一段适合抖音/小红书/B站的发布文案、5 个精准话题标签。\n"
            '严格返回 JSON：{"corrected": {"0": "修正后文本"}, "cover_titles": ["封面1","封面2","封面3"], "social_caption": "发布文案", "hashtags": ["#AI剪辑","#效率工具"]}\n\n'
            + script_lines
        )
        parsed, trace = call_text_llm_json("Stage 5 字幕精校+封面文案", prompt, cfg)
        if parsed:
            corr = parsed.get("corrected") or {}
            for k, v in corr.items():
                try:
                    idx = int(k)
                    if 0 <= idx < len(polished) and str(v).strip():
                        polished[idx]["text"] = str(v).strip()
                except Exception:
                    pass
            return {
                "segments": polished,
                "cover_titles": [str(x) for x in (parsed.get("cover_titles") or [])[:3]] or _fallback_covers(polished, topic_hint),
                "social_caption": str(parsed.get("social_caption") or _fallback_caption(polished, topic_hint)),
                "hashtags": [str(x) for x in (parsed.get("hashtags") or [])[:6]] or ["#AI剪辑", "#口播干货", "#效率工具", "#VideoLab"],
                "trace": trace,
            }

    # Deterministic fallback polish + packaging
    for seg in polished:
        txt = str(seg.get("text", ""))
        for bad, good in _COMMON_FIXES.items():
            txt = txt.replace(bad, good)
        seg["text"] = txt
    return {
        "segments": polished,
        "cover_titles": _fallback_covers(polished, topic_hint),
        "social_caption": _fallback_caption(polished, topic_hint),
        "hashtags": ["#AI自动剪辑", "#口播视频", "#商业杂志风", "#效率工具", "#自媒体干货"],
        "trace": {"stage": "Stage 5 字幕精校+封面文案", "provider": "rules_fallback", "status": "fallback"},
    }


def _fallback_covers(segments: list[dict[str, Any]], topic_hint: str) -> list[str]:
    lead = (topic_hint or (segments[0].get("text", "") if segments else "AI全自动口播剪辑")).strip()[:12]
    return [
        f"别再手剪了！{lead[:8]}",
        "3小时缩到19秒的剪辑秘密",
        "实测零踩坑：AI导演工作台",
    ]


def _fallback_caption(segments: list[dict[str, Any]], topic_hint: str) -> str:
    joined = " ".join(str(s.get("text", "")) for s in segments[:3]).strip()[:90]
    return f"{topic_hint or 'AI 自动剪辑实测'}：{joined}。全套 7 轨避坑 + 毫秒卡点编排表，建议点赞收藏慢慢看！"
