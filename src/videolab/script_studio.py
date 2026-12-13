"""Creative Script Studio & Human-in-the-Loop Approval Gate.

Directly loads battle-tested upstream Agent Skills from `src/videolab/vendor_skills/`:
- alchaincyf/huashu-skills: huashu-douyin-script, huashu-script-polish, huashu-proofreading
- MiniMax-AI/skills: minimax-multimodal-toolkit
- fal-ai-community/skills: fal-video-generation, fal-ugc
- heygen-com/skills: heygen-video, heygen-avatar

Workflow state machine:
  draft -> approved (locked) -> tts_ready -> avatar_rendering -> avatar_ready -> nle_imported
"""

from __future__ import annotations

import json
import os
import re
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal

import httpx
from pydantic import BaseModel, Field

from .settings import load_settings

DraftStatus = Literal["draft", "approved", "tts_ready", "avatar_rendering", "avatar_ready", "nle_imported"]
SegmentRole = Literal["hook", "pain", "insight", "proof", "cta"]


def _resolve_vendor_skills_dir() -> Path:
    local_dir = Path(__file__).resolve().parent / "vendor_skills"
    if local_dir.exists():
        return local_dir
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        bundled = Path(meipass) / "videolab" / "vendor_skills"
        if bundled.exists():
            return bundled
    return local_dir


VENDOR_SKILLS_DIR = _resolve_vendor_skills_dir()

# Chinese Douyin/Xiaohongshu spoken-word compliance & AI-flavor guardrails (from huashu-proofreading)
_BANNED_WORDS = ("绝对", "国家级", "第一名", "全网最低", "100%有效", "根治", "包治百病", "顶级唯一", "最便宜")
_AI_CLICHES = (
    ("总而言之", "说白了"),
    ("综上所述", "记住这一句就行"),
    ("不言而喻", "你肯定遇到过"),
    ("毋庸置疑", "实测下来"),
    ("值得注意的是", "但有个坑"),
    ("赋能", "直接帮到"),
    ("底层逻辑", "真正原因"),
    ("抓手", "核心办法"),
    ("显著提升", "直接翻倍"),
)

_ROLE_LABELS: dict[str, str] = {
    "hook": "黄金前3秒钩子",
    "pain": "痛点拆解",
    "insight": "核心方法/反转",
    "proof": "数据实测证据",
    "cta": "互动收尾 CTA",
}

_ROLE_COMPONENTS: dict[str, str] = {
    "hook": "magazine_collage",
    "pain": "vs_split",
    "insight": "behind_head",
    "proof": "stat_counter",
    "cta": "notify_stack",
}


class ScriptSegment(BaseModel):
    seg_id: str = Field(default_factory=lambda: f"seg_{uuid.uuid4().hex[:6]}")
    role: SegmentRole = "insight"
    label: str = "核心观点"
    text: str
    keyword: str = ""
    visual_cue: str = ""
    est_duration_sec: float = 0.0
    polish_notes: str = ""


class ProofreadIssue(BaseModel):
    seg_id: str
    severity: Literal["warning", "error"] = "warning"
    category: Literal["compliance", "ai_flavor", "pacing"] = "ai_flavor"
    message: str
    suggestion: str = ""


class ScriptDraft(BaseModel):
    draft_id: str = Field(default_factory=lambda: f"draft_{uuid.uuid4().hex[:8]}")
    idea: str
    title: str = ""
    persona: str = "干货拆解"
    target_duration_sec: int = 45
    aspect: Literal["9:16", "16:9"] = "9:16"
    status: DraftStatus = "draft"
    version: int = 1
    approved_at: str = ""
    updated_at: str = ""
    skills_used: list[str] = Field(default_factory=list)
    segments: list[ScriptSegment] = Field(default_factory=list)
    proofread_issues: list[ProofreadIssue] = Field(default_factory=list)
    # Downstream production artifacts
    audio_path: str = ""
    audio_duration_sec: float = 0.0
    audio_provider: str = ""
    audio_waveform: list[float] = Field(default_factory=list)
    word_timestamps: list[dict[str, Any]] = Field(default_factory=list)
    avatar_video_path: str = ""
    avatar_provider: str = ""
    avatar_green_screen: bool = True
    avatar_job: dict[str, Any] = Field(default_factory=dict)
    avatar_segments: list[dict[str, Any]] = Field(default_factory=list)
    imported_project_id: str = ""


def list_installed_vendor_skills() -> list[dict[str, Any]]:
    """List official upstream SKILL.md files vendored inside VideoLab."""
    meta = [
        ("huashu-douyin-script", "alchaincyf/huashu-skills", "2.4k★", "中文抖音/口播爆款脚本公式"),
        ("huashu-script-polish", "alchaincyf/huashu-skills", "2.4k★", "口播去书面腔与自然断句润色"),
        ("huashu-proofreading", "alchaincyf/huashu-skills", "2.4k★", "三遍去 AI 味审校与违禁词检查"),
        ("minimax-multimodal-toolkit", "MiniMax-AI/skills", "14.0k★", "MiniMax 官方高拟真配音与声音克隆"),
        ("fal-video-generation", "fal-ai-community/skills", "292★", "fal.ai 云端视频生成与数字人驱动"),
        ("fal-ugc", "fal-ai-community/skills", "292★", "fal.ai UGC 真人口播与唇形同步"),
        ("heygen-video", "heygen-com/skills", "588★", "HeyGen 官方数字人口播备选通道"),
    ]
    out: list[dict[str, Any]] = []
    for folder, repo, stars, role in meta:
        p = VENDOR_SKILLS_DIR / folder / "SKILL.md"
        out.append(
            {
                "id": folder,
                "upstream_repo": repo,
                "stars": stars,
                "role": role,
                "installed": p.exists(),
                "path": str(p) if p.exists() else "",
                "bytes": p.stat().st_size if p.exists() else 0,
            }
        )
    return out


def load_vendor_skill_excerpt(skill_id: str, max_chars: int = 2400) -> str:
    """Read upstream SKILL.md body (stripped of YAML frontmatter) for LLM prompt injection."""
    p = VENDOR_SKILLS_DIR / skill_id / "SKILL.md"
    if not p.exists():
        return ""
    raw = p.read_text(encoding="utf-8", errors="ignore")
    if raw.startswith("---"):
        parts = raw.split("---", 2)
        if len(parts) == 3:
            raw = parts[2].strip()
    return raw[:max_chars]


def estimate_spoken_duration_sec(text: str, chars_per_sec: float = 4.4) -> float:
    """Estimate natural Chinese spoken-word duration (4.4 chars/sec + pause punctuation)."""
    clean = re.sub(r"\s+", "", text or "")
    if not clean:
        return 0.0
    pauses = len(re.findall(r"[，。！？、；：,.!?;:]", clean))
    spoken_chars = len(re.sub(r"[，。！？、；：,.!?;:「」『』《》\"'()（）]", "", clean))
    dur = spoken_chars / max(2.5, chars_per_sec) + pauses * 0.14
    return round(max(1.2, dur), 2)


def _drafts_dir(workspace_dir: str | Path | None = None) -> Path:
    if workspace_dir:
        base = Path(workspace_dir).resolve()
    else:
        repo_root = Path(__file__).resolve().parents[2]
        base = Path(os.getenv("VIDEOLAB_WORKSPACE", str(repo_root / "output" / "videolab_workspace"))).resolve()
    d = base / "script_drafts"
    d.mkdir(parents=True, exist_ok=True)
    return d


_SAFE_DRAFT_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_\-]{0,100}$")


def _check_draft_id(draft_id: str) -> str:
    if not isinstance(draft_id, str) or not _SAFE_DRAFT_ID.match(draft_id):
        raise ValueError(f"非法草稿 ID: {draft_id!r}")
    return draft_id


def save_draft(draft: ScriptDraft, workspace_dir: str | Path | None = None) -> ScriptDraft:
    _check_draft_id(draft.draft_id)
    for seg in draft.segments:
        seg.est_duration_sec = estimate_spoken_duration_sec(seg.text)
    draft.updated_at = datetime.now(timezone.utc).isoformat()
    path = _drafts_dir(workspace_dir) / f"{draft.draft_id}.json"
    tmp_path = path.with_suffix(f".{uuid.uuid4().hex[:6]}.tmp")
    tmp_path.write_text(draft.model_dump_json(indent=2), encoding="utf-8")
    os.replace(tmp_path, path)
    return draft


def load_draft(draft_id: str, workspace_dir: str | Path | None = None) -> ScriptDraft:
    _check_draft_id(draft_id)
    path = _drafts_dir(workspace_dir) / f"{draft_id}.json"
    if not path.exists():
        raise FileNotFoundError(f"找不到口播稿草稿: {draft_id}")
    return ScriptDraft.model_validate(json.loads(path.read_text(encoding="utf-8")))


def list_drafts(workspace_dir: str | Path | None = None) -> list[ScriptDraft]:
    d = _drafts_dir(workspace_dir)
    items: list[ScriptDraft] = []
    for f in sorted(d.glob("*.json"), key=lambda x: x.stat().st_mtime, reverse=True):
        try:
            items.append(ScriptDraft.model_validate(json.loads(f.read_text(encoding="utf-8"))))
        except Exception:
            continue
    return items


def _call_llm_json(system_prompt: str, user_prompt: str, workspace_dir: str | Path | None = None) -> dict[str, Any] | None:
    """Delegate to unified VideoLab LLM router (Antigravity CLI `agy` -> ChatGPT OAuth -> OpenAI-compatible API -> rules fallback)."""
    from .ai_pipeline import call_text_llm_json

    s = load_settings(workspace_dir)
    combined_prompt = f"{system_prompt}\n\n---\n{user_prompt}"
    parsed, _trace = call_text_llm_json(stage="script_studio", prompt=combined_prompt, settings=s)
    return parsed if isinstance(parsed, dict) else None


def _build_rule_segments(idea: str, target_duration_sec: int, persona: str) -> tuple[str, list[ScriptSegment]]:
    """Deterministic huashu-style Chinese viral talking-head script builder (zero-key fallback)."""
    topic = (idea or "AI 自动剪辑口播工作流").strip()
    short_topic = topic[:18] + ("…" if len(topic) > 18 else "")
    title = f"别再硬熬了！{short_topic}，3 步直接跑通"

    segs = [
        ScriptSegment(
            seg_id="seg_hook",
            role="hook",
            label=_ROLE_LABELS["hook"],
            text=f"先别划走！关于「{short_topic}」，90% 的人第一步就做反了，白白多花三倍时间。",
            keyword="别再做反",
            visual_cue="杂志拼贴大字 + 红章弹出 + 人声重音叮",
        ),
        ScriptSegment(
            seg_id="seg_pain",
            role="pain",
            label=_ROLE_LABELS["pain"],
            text="以前大家总是闷头硬写、反复重录、再一点点手剪对齐字幕，光折腾一条六十秒的视频，半天就没了。",
            keyword="传统手剪痛点",
            visual_cue="左右分屏对比：手剪 3 小时 VS AI 流水线",
        ),
        ScriptSegment(
            seg_id="seg_insight",
            role="insight",
            label=_ROLE_LABELS["insight"],
            text=f"其实只要拆成三步：先按「{persona}」框架出口播稿并人工把关锁稿，再克隆人声试听改顺口，最后一键驱动数字人进多轨精修。",
            keyword="三步直接抄作业",
            visual_cue="字在人后大标题 + 三步编号卡片逐条弹出",
        ),
        ScriptSegment(
            seg_id="seg_proof",
            role="proof",
            label=_ROLE_LABELS["proof"],
            text="我们实测跑完一整套流程，从给一个创意到带着字在人后、实拍空镜和广播级人声成片导出，时间直接砍掉八成。",
            keyword="实测效率翻倍",
            visual_cue="增长曲线动画 + 绿章实测角标",
        ),
        ScriptSegment(
            seg_id="seg_cta",
            role="cta",
            label=_ROLE_LABELS["cta"],
            text="如果你也想把这套流程直接用到自己账号上，点赞收藏，评论区扣个「流程」，我把模板发你。",
            keyword="点赞收藏抄作业",
            visual_cue="结尾行动号召卡片 + 箭头指向关注",
        ),
    ]
    if target_duration_sec <= 30:
        segs = [segs[0], segs[2], segs[4]]
    for s in segs:
        s.est_duration_sec = estimate_spoken_duration_sec(s.text)
    return title, segs


def generate_script_draft(
    idea: str,
    *,
    target_duration_sec: int = 45,
    persona: str = "干货拆解",
    aspect: str = "9:16",
    reference_copy: str = "",
    workspace_dir: str | Path | None = None,
) -> ScriptDraft:
    """Generate a structured Chinese talking-head script draft using upstream `huashu-douyin-script` rules."""
    idea_clean = (idea or "").strip()
    if not idea_clean:
        raise ValueError("请先输入视频创意或主题")

    skill_rules = load_vendor_skill_excerpt("huashu-douyin-script", max_chars=2200)
    polish_rules = load_vendor_skill_excerpt("huashu-script-polish", max_chars=900)
    skills_used = ["huashu-douyin-script", "huashu-script-polish"]

    sys_prompt = (
        "你是资深中文短视频口播编导，严格遵循以下开源爆款脚本 Skill 规范：\n"
        f"{skill_rules}\n\n口语化要求：\n{polish_rules}\n\n"
        "请只输出 JSON：{\"title\": \"...\", \"segments\": [{\"role\": \"hook|pain|insight|proof|cta\", "
        "\"text\": \"口播正文(口语化短句)\", \"keyword\": \"2-6字视觉卡点词\", \"visual_cue\": \"画面/分镜建议\"}]}"
    )
    user_prompt = (
        f"创意主题：{idea_clean}\n目标时长：{target_duration_sec} 秒（约 {int(target_duration_sec * 4.4)} 字）\n"
        f"视频画幅：{'9:16 竖屏抖音/小红书' if aspect == '9:16' else '16:9 横屏 B站/YouTube'}\n"
        f"口播人设风格：{persona}\n"
        + (f"对标参考文案：{reference_copy[:600]}\n" if reference_copy.strip() else "")
        + "请拆成 4～5 段（hook/pain/insight/proof/cta），每段适合直接念出声，禁止书面腔和 AI 套话。"
    )

    llm_data = _call_llm_json(sys_prompt, user_prompt, workspace_dir=workspace_dir)
    if llm_data and isinstance(llm_data.get("segments"), list) and llm_data["segments"]:
        title = str(llm_data.get("title") or idea_clean[:24])
        segments: list[ScriptSegment] = []
        for idx, raw in enumerate(llm_data["segments"][:6]):
            role_raw = str(raw.get("role", "insight")).lower()
            role: SegmentRole = role_raw if role_raw in _ROLE_LABELS else "insight"  # type: ignore[assignment]
            txt = str(raw.get("text", "")).strip()
            if not txt:
                continue
            segments.append(
                ScriptSegment(
                    seg_id=f"seg_{idx + 1}_{uuid.uuid4().hex[:4]}",
                    role=role,
                    label=_ROLE_LABELS[role],
                    text=txt,
                    keyword=str(raw.get("keyword") or txt[:6]),
                    visual_cue=str(raw.get("visual_cue") or _ROLE_COMPONENTS[role]),
                    est_duration_sec=estimate_spoken_duration_sec(txt),
                )
            )
        if not segments:
            title, segments = _build_rule_segments(idea_clean, target_duration_sec, persona)
    else:
        title, segments = _build_rule_segments(idea_clean, target_duration_sec, persona)

    norm_aspect: Literal["9:16", "16:9"] = "16:9" if aspect == "16:9" else "9:16"
    draft = ScriptDraft(
        idea=idea_clean,
        title=title,
        persona=persona,
        target_duration_sec=int(target_duration_sec),
        aspect=norm_aspect,
        status="draft",
        version=1,
        skills_used=skills_used,
        segments=segments,
    )
    draft.proofread_issues = _run_proofread_rules(draft)
    return save_draft(draft, workspace_dir=workspace_dir)


def _run_proofread_rules(draft: ScriptDraft) -> list[ProofreadIssue]:
    """Deterministic pass of `huashu-proofreading` (compliance + AI flavor + spoken pacing)."""
    issues: list[ProofreadIssue] = []
    for seg in draft.segments:
        txt = seg.text or ""
        for bw in _BANNED_WORDS:
            if bw in txt:
                issues.append(
                    ProofreadIssue(
                        seg_id=seg.seg_id,
                        severity="error",
                        category="compliance",
                        message=f"包含平台高风险极限/违禁词「{bw}」",
                        suggestion=f"建议把「{bw}」改为「实测」「口碑靠前」「大多数情况」等客观表达",
                    )
                )
        for cliche, repl in _AI_CLICHES:
            if cliche in txt:
                issues.append(
                    ProofreadIssue(
                        seg_id=seg.seg_id,
                        severity="warning",
                        category="ai_flavor",
                        message=f"检测到书面/AI味表达「{cliche}」",
                        suggestion=f"按 huashu-script-polish 建议口语化替换为「{repl}」",
                    )
                )
        # Check overly long breath units (>28 chars without punctuation)
        chunks = re.split(r"[，。！？、；：,.!?;:]", txt)
        long_chunk = next((c for c in chunks if len(c.strip()) > 28), "")
        if long_chunk:
            issues.append(
                ProofreadIssue(
                    seg_id=seg.seg_id,
                    severity="warning",
                    category="pacing",
                    message=f"单口气过长（{len(long_chunk)} 字无停顿），数字人念起来易喘气/断句生硬",
                    suggestion="建议在中间加逗号或拆成两个短句",
                )
            )
    return issues


def proofread_script_draft(draft_id: str, workspace_dir: str | Path | None = None) -> ScriptDraft:
    """Run `huashu-proofreading` 3-pass check on the draft and persist findings."""
    draft = load_draft(draft_id, workspace_dir=workspace_dir)
    draft.proofread_issues = _run_proofread_rules(draft)
    if "huashu-proofreading" not in draft.skills_used:
        draft.skills_used.append("huashu-proofreading")
    return save_draft(draft, workspace_dir=workspace_dir)


def polish_script_segment(
    draft_id: str,
    seg_id: str,
    *,
    instruction: str = "更口语化、去掉AI书面腔、适合镜头前一口气说完",
    workspace_dir: str | Path | None = None,
) -> ScriptDraft:
    """Polish a single segment using `huashu-script-polish` rules (requires unlocked draft)."""
    draft = load_draft(draft_id, workspace_dir=workspace_dir)
    if draft.status != "draft":
        raise ValueError("口播稿已终审锁定，请先点击「解锁修订」再修改文案")

    seg = next((s for s in draft.segments if s.seg_id == seg_id), None)
    if seg is None:
        raise ValueError(f"找不到分段: {seg_id}")

    polish_rules = load_vendor_skill_excerpt("huashu-script-polish", max_chars=1500)
    llm_data = _call_llm_json(
        f"严格遵循以下口语化润色 Skill：\n{polish_rules}\n只输出 JSON：{{\"text\": \"润色后的口播句\", \"note\": \"改了什么\"}}",
        f"原句：{seg.text}\n修改要求：{instruction}",
        workspace_dir=workspace_dir,
    )
    if llm_data and str(llm_data.get("text", "")).strip():
        seg.text = str(llm_data["text"]).strip()
        seg.polish_notes = str(llm_data.get("note") or "已按 huashu-script-polish 去 AI 味润色")
    else:
        # Deterministic spoken-language cleanup fallback
        new_txt = seg.text
        replaced: list[str] = []
        for cliche, repl in _AI_CLICHES:
            if cliche in new_txt:
                new_txt = new_txt.replace(cliche, repl)
                replaced.append(f"{cliche}→{repl}")
        for bw in _BANNED_WORDS:
            if bw in new_txt:
                new_txt = new_txt.replace(bw, "实测")
                replaced.append(f"替换违禁词「{bw}」")
        # Break overlong clauses gently
        if len(new_txt) > 34 and "，" not in new_txt and "," not in new_txt:
            mid = len(new_txt) // 2
            new_txt = new_txt[:mid] + "，" + new_txt[mid:]
            replaced.append("插入自然换气停顿")
        seg.text = new_txt
        seg.polish_notes = ("已口语化润色：" + "、".join(replaced)) if replaced else "已核验口语流畅度（无书面套话）"

    seg.est_duration_sec = estimate_spoken_duration_sec(seg.text)
    draft.version += 1
    draft.proofread_issues = _run_proofread_rules(draft)
    return save_draft(draft, workspace_dir=workspace_dir)


def update_script_segments(
    draft_id: str,
    segments: list[dict[str, Any]],
    *,
    title: str | None = None,
    workspace_dir: str | Path | None = None,
) -> ScriptDraft:
    """Save human manual edits to script segments (enforces lock when approved)."""
    draft = load_draft(draft_id, workspace_dir=workspace_dir)
    if draft.status != "draft":
        raise ValueError("口播稿已终审锁定，请先点击「解锁修订」后再编辑")
    if title is not None:
        draft.title = title.strip() or draft.title
    updated: list[ScriptSegment] = []
    for idx, raw in enumerate(segments):
        role_raw = str(raw.get("role", "insight")).lower()
        role: SegmentRole = role_raw if role_raw in _ROLE_LABELS else "insight"  # type: ignore[assignment]
        txt = str(raw.get("text", "")).strip()
        if not txt:
            continue
        updated.append(
            ScriptSegment(
                seg_id=str(raw.get("seg_id") or f"seg_{idx + 1}"),
                role=role,
                label=str(raw.get("label") or _ROLE_LABELS[role]),
                text=txt,
                keyword=str(raw.get("keyword") or txt[:6]),
                visual_cue=str(raw.get("visual_cue") or _ROLE_COMPONENTS[role]),
                est_duration_sec=estimate_spoken_duration_sec(txt),
                polish_notes=str(raw.get("polish_notes") or ""),
            )
        )
    if not updated:
        raise ValueError("口播稿至少需要保留 1 个非空分段")
    draft.segments = updated
    draft.version += 1
    draft.proofread_issues = _run_proofread_rules(draft)
    return save_draft(draft, workspace_dir=workspace_dir)


def approve_script_draft(
    draft_id: str,
    *,
    approved: bool = True,
    workspace_dir: str | Path | None = None,
) -> ScriptDraft:
    """Human-in-the-Loop hard approval gate: lock script before spending TTS / Digital Human credits."""
    draft = load_draft(draft_id, workspace_dir=workspace_dir)
    if not approved and draft.status == "avatar_rendering":
        raise ValueError("数字人渲染进行中，禁止解锁口播稿（请先取消渲染任务）")
    if approved:
        issues = _run_proofread_rules(draft)
        draft.proofread_issues = issues
        if not draft.segments:
            raise ValueError("空口播稿不能终审通过")
        draft.status = "approved"
        draft.approved_at = datetime.now(timezone.utc).isoformat()
    else:
        draft.status = "draft"
        draft.approved_at = ""
    return save_draft(draft, workspace_dir=workspace_dir)


def estimate_production_cost(
    draft: ScriptDraft,
    *,
    tts_provider: str = "minimax",
    avatar_provider: str = "fal_omnihuman",
    workspace_dir: str | Path | None = None,
) -> dict[str, Any]:
    """Transparent pre-flight cost & latency estimator before triggering cloud TTS or Digital Human APIs."""
    if tts_provider == "auto" or avatar_provider == "auto":
        try:
            _s = load_settings(workspace_dir)
            if tts_provider == "auto":
                tts_provider = _s.tts_provider if _s.tts_provider != "auto" else (
                    "minimax" if _s.minimax_api_key.strip() else "elevenlabs" if _s.elevenlabs_api_key.strip() else "local_edge"
                )
            if avatar_provider == "auto":
                avatar_provider = _s.avatar_provider
        except Exception:
            pass
    full_text = "".join(s.text for s in draft.segments)
    char_count = len(re.sub(r"\s+", "", full_text))
    est_sec = round(sum(estimate_spoken_duration_sec(s.text) for s in draft.segments), 1)
    # Approximate unit rates (USD)
    tts_usd = round(char_count * 0.00003, 4) if tts_provider == "minimax" else (round(char_count * 0.00018, 4) if tts_provider == "elevenlabs" else 0.0)
    avatar_rate_map = {
        "fal_omnihuman": 0.05,   # ~$0.05/sec on fal.ai
        "fal_lipsync": 0.03,     # ~$0.03/sec on fal.ai sync-lipsync
        "heygen": 0.08,          # ~$0.08/sec commercial credit equivalent
        "custom_http": 0.01,
        "local_demo": 0.0,
    }
    avatar_usd = round(est_sec * avatar_rate_map.get(avatar_provider, 0.05), 2)
    return {
        "char_count": char_count,
        "est_duration_sec": est_sec,
        "tts_provider": tts_provider,
        "avatar_provider": avatar_provider,
        "est_tts_usd": tts_usd,
        "est_avatar_usd": avatar_usd,
        "est_total_usd": round(tts_usd + avatar_usd, 2),
        "est_total_cny": round((tts_usd + avatar_usd) * 7.2, 2),
        "approval_required": draft.status == "draft",
        "timestamp": int(time.time()),
    }
