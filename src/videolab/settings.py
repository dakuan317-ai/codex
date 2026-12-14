"""Persistent local Settings & API Key Manager for VideoLab Pro.

Manages:
- Stock B-roll API Keys (Pexels, Pixabay)
- Unified LLM Director Engine settings (Provider router, OpenAI-compatible Base URL & API Key, Text & Vision models, Antigravity CLI model)
- 5 independent toggleable LLM pipeline stages
All secrets are stored locally in the workspace (excluded from git) and masked when returned to the UI.
"""

from __future__ import annotations

import json
import os
import uuid
from pathlib import Path
from typing import Any, Literal

import httpx
from pydantic import BaseModel, Field

LLMProviderMode = Literal["auto", "antigravity_cli", "chatgpt_oauth", "openai_api", "rules_only"]
MattingProviderMode = Literal["auto", "fal_bria", "replicate_rvm", "custom_http", "local"]
TTSProviderMode = Literal["auto", "minimax", "elevenlabs", "local_edge"]
AvatarProviderMode = Literal["fal_omnihuman", "fal_lipsync", "heygen", "custom_http", "local_demo"]


class VideoLabSettings(BaseModel):
    # Stock B-roll Keys
    pexels_api_key: str = ""
    pixabay_api_key: str = ""

    # Unified LLM Director Engine (Antigravity CLI agy / Codex ChatGPT OAuth / OpenAI-compatible API)
    llm_provider: LLMProviderMode = "auto"
    openai_api_key: str = ""
    openai_base_url: str = ""
    llm_model: str = "gemini-2.5-flash"
    vision_model: str = "gemini-2.5-flash"
    agy_model: str = "gemini-4-neon-high"
    codex_model: str = "gpt-5.3-codex"

    # Cloud Portrait Matting API ("字在人后" GPU Matting)
    matting_provider: MattingProviderMode = "auto"
    fal_api_key: str = ""
    replicate_api_token: str = ""
    matting_custom_url: str = ""
    matting_custom_key: str = ""
    matting_segments_only: bool = True

    # Section E: TTS Voice Cloning (MiniMax / ElevenLabs / Local) & Digital Human Avatar (fal.ai primary + HeyGen)
    tts_provider: TTSProviderMode = "auto"
    minimax_api_key: str = ""
    minimax_group_id: str = ""
    minimax_region: Literal["cn", "global"] = "cn"
    minimax_voice_id: str = "male-qn-qingse"
    minimax_speech_model: str = "speech-2.8-hd"
    elevenlabs_api_key: str = ""
    elevenlabs_voice_id: str = ""

    avatar_provider: AvatarProviderMode = "fal_omnihuman"
    fal_avatar_model: str = "fal-ai/bytedance/omnihuman"
    fal_lipsync_model: str = "fal-ai/sync-lipsync/v3"
    heygen_api_key: str = ""
    heygen_avatar_id: str = ""
    avatar_custom_url: str = ""
    avatar_green_screen: bool = True

    # Commercial Cost Budget Circuit Breaker
    daily_budget_usd: float = 20.0
    max_single_job_usd: float = 10.0

    # Commercial White-Label Branding & Export Mastering Defaults
    brand_author_tag: str = ""
    brand_disclaimer: str = ""
    show_corner_hud: bool = True
    show_chapter_bar: bool = True
    render_quality_preset: Literal["preview", "commercial"] = "commercial"

    # 5 Toggleable LLM Enhancement Stages
    enable_semantic_rough_cut: bool = True
    enable_ai_director_broll: bool = True
    enable_multimodal_style: bool = True
    enable_multimodal_qa: bool = True
    enable_subtitle_polish_copy: bool = True


SECRET_FIELDS = (
    "pexels_api_key",
    "pixabay_api_key",
    "openai_api_key",
    "fal_api_key",
    "replicate_api_token",
    "matting_custom_key",
    "minimax_api_key",
    "elevenlabs_api_key",
    "heygen_api_key",
)

_SECRET_ENV_MAP = {
    "pexels_api_key": "PEXELS_API_KEY",
    "pixabay_api_key": "PIXABAY_API_KEY",
    "openai_api_key": "OPENAI_API_KEY",
    "fal_api_key": "FAL_KEY",
    "replicate_api_token": "REPLICATE_API_TOKEN",
    "matting_custom_key": "VIDEOLAB_MATTING_CUSTOM_KEY",
    "minimax_api_key": "MINIMAX_API_KEY",
    "elevenlabs_api_key": "ELEVENLABS_API_KEY",
    "heygen_api_key": "HEYGEN_API_KEY",
}


_FIELD_ENV_MAP = {
    "openai_base_url": "OPENAI_BASE_URL",
    "matting_custom_url": "VIDEOLAB_MATTING_CUSTOM_URL",
    "minimax_group_id": "MINIMAX_GROUP_ID",
    "minimax_voice_id": "MINIMAX_VOICE_ID",
    "elevenlabs_voice_id": "ELEVENLABS_VOICE_ID",
    "heygen_avatar_id": "HEYGEN_AVATAR_ID",
    "avatar_custom_url": "VIDEOLAB_AVATAR_CUSTOM_URL",
}


def _settings_path(workspace_dir: str | Path | None = None) -> Path:
    if workspace_dir:
        base = Path(workspace_dir).resolve()
    else:
        repo_root = Path(__file__).resolve().parents[2]
        base = Path(os.getenv("VIDEOLAB_WORKSPACE", str(repo_root / "output" / "videolab_workspace"))).resolve()
    base.mkdir(parents=True, exist_ok=True)
    return base / "videolab_settings.json"


def _mask_secret(val: str) -> str:
    s = (val or "").strip()
    if not s:
        return ""
    if len(s) <= 8:
        return "*" * len(s)
    return f"{s[:4]}****{s[-4:]}"


def apply_settings_to_env(settings: VideoLabSettings) -> None:
    """Propagate saved settings into current process env so all subsystems pick them up immediately."""
    mapping = {
        "PEXELS_API_KEY": settings.pexels_api_key,
        "PIXABAY_API_KEY": settings.pixabay_api_key,
        "OPENAI_API_KEY": settings.openai_api_key,
        "OPENAI_BASE_URL": settings.openai_base_url,
        "VIDEOLAB_LLM_PROVIDER": settings.llm_provider,
        "VIDEOLAB_LLM_MODEL": settings.llm_model,
        "VIDEOLAB_VISION_MODEL": settings.vision_model,
        "VIDEOLAB_AGY_MODEL": settings.agy_model,
        "VIDEOLAB_MATTING_PROVIDER": settings.matting_provider,
        "FAL_KEY": settings.fal_api_key,
        "REPLICATE_API_TOKEN": settings.replicate_api_token,
        "VIDEOLAB_MATTING_CUSTOM_URL": settings.matting_custom_url,
        "VIDEOLAB_MATTING_CUSTOM_KEY": settings.matting_custom_key,
        "VIDEOLAB_MATTING_SEGMENTS_ONLY": "1" if settings.matting_segments_only else "0",
        "VIDEOLAB_TTS_PROVIDER": settings.tts_provider,
        "MINIMAX_API_KEY": settings.minimax_api_key,
        "MINIMAX_GROUP_ID": settings.minimax_group_id,
        "MINIMAX_REGION": settings.minimax_region,
        "MINIMAX_VOICE_ID": settings.minimax_voice_id,
        "MINIMAX_SPEECH_MODEL": settings.minimax_speech_model,
        "ELEVENLABS_API_KEY": settings.elevenlabs_api_key,
        "ELEVENLABS_VOICE_ID": settings.elevenlabs_voice_id,
        "VIDEOLAB_AVATAR_PROVIDER": settings.avatar_provider,
        "VIDEOLAB_FAL_AVATAR_MODEL": settings.fal_avatar_model,
        "VIDEOLAB_FAL_LIPSYNC_MODEL": settings.fal_lipsync_model,
        "HEYGEN_API_KEY": settings.heygen_api_key,
        "HEYGEN_AVATAR_ID": settings.heygen_avatar_id,
        "VIDEOLAB_AVATAR_CUSTOM_URL": settings.avatar_custom_url,
        "VIDEOLAB_AVATAR_GREEN_SCREEN": "1" if settings.avatar_green_screen else "0",
    }
    for env_key, val in mapping.items():
        clean = (val or "").strip()
        if clean:
            os.environ[env_key] = clean


def load_settings(workspace_dir: str | Path | None = None) -> VideoLabSettings:
    """Load persisted settings merged with existing environment variables."""
    p = _settings_path(workspace_dir)
    raw: dict[str, Any] = {}
    if p.exists():
        try:
            raw = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            raw = {}

    # Backfill from environment if not saved yet
    env_defaults = {
        "pexels_api_key": os.getenv("PEXELS_API_KEY", ""),
        "pixabay_api_key": os.getenv("PIXABAY_API_KEY", ""),
        "openai_api_key": os.getenv("OPENAI_API_KEY", ""),
        "openai_base_url": os.getenv("OPENAI_BASE_URL", ""),
        "llm_provider": os.getenv("VIDEOLAB_LLM_PROVIDER", "auto") or "auto",
        "llm_model": os.getenv("VIDEOLAB_LLM_MODEL", "gemini-2.5-flash") or "gemini-2.5-flash",
        "vision_model": os.getenv("VIDEOLAB_VISION_MODEL", "gemini-2.5-flash") or "gemini-2.5-flash",
        "agy_model": os.getenv("VIDEOLAB_AGY_MODEL", "gemini-4-neon-high") or "gemini-4-neon-high",
        "matting_provider": os.getenv("VIDEOLAB_MATTING_PROVIDER", "auto") or "auto",
        "fal_api_key": os.getenv("FAL_KEY", ""),
        "replicate_api_token": os.getenv("REPLICATE_API_TOKEN", ""),
        "matting_custom_url": os.getenv("VIDEOLAB_MATTING_CUSTOM_URL", ""),
        "matting_custom_key": os.getenv("VIDEOLAB_MATTING_CUSTOM_KEY", ""),
        "matting_segments_only": os.getenv("VIDEOLAB_MATTING_SEGMENTS_ONLY", "1") != "0",
        "tts_provider": os.getenv("VIDEOLAB_TTS_PROVIDER", "auto") or "auto",
        "minimax_api_key": os.getenv("MINIMAX_API_KEY", ""),
        "minimax_group_id": os.getenv("MINIMAX_GROUP_ID", ""),
        "minimax_region": os.getenv("MINIMAX_REGION", "cn") or "cn",
        "minimax_voice_id": os.getenv("MINIMAX_VOICE_ID", "male-qn-qingse") or "male-qn-qingse",
        "minimax_speech_model": os.getenv("MINIMAX_SPEECH_MODEL", "speech-2.8-hd") or "speech-2.8-hd",
        "elevenlabs_api_key": os.getenv("ELEVENLABS_API_KEY", ""),
        "elevenlabs_voice_id": os.getenv("ELEVENLABS_VOICE_ID", ""),
        "avatar_provider": os.getenv("VIDEOLAB_AVATAR_PROVIDER", "fal_omnihuman") or "fal_omnihuman",
        "fal_avatar_model": os.getenv("VIDEOLAB_FAL_AVATAR_MODEL", "fal-ai/bytedance/omnihuman") or "fal-ai/bytedance/omnihuman",
        "fal_lipsync_model": os.getenv("VIDEOLAB_FAL_LIPSYNC_MODEL", "fal-ai/sync-lipsync/v3") or "fal-ai/sync-lipsync/v3",
        "heygen_api_key": os.getenv("HEYGEN_API_KEY", ""),
        "heygen_avatar_id": os.getenv("HEYGEN_AVATAR_ID", ""),
        "avatar_custom_url": os.getenv("VIDEOLAB_AVATAR_CUSTOM_URL", ""),
        "avatar_green_screen": os.getenv("VIDEOLAB_AVATAR_GREEN_SCREEN", "1") != "0",
        "daily_budget_usd": float(os.getenv("VIDEOLAB_DAILY_BUDGET_USD", "20.0") or "20.0"),
        "max_single_job_usd": float(os.getenv("VIDEOLAB_MAX_SINGLE_JOB_USD", "10.0") or "10.0"),
    }
    merged = {**env_defaults, **{k: v for k, v in raw.items() if v is not None}}
    settings = VideoLabSettings.model_validate(merged)
    apply_settings_to_env(settings)
    return settings


def save_settings(patch: dict[str, Any], workspace_dir: str | Path | None = None) -> VideoLabSettings:
    """Merge incoming patch into persisted settings.

    Empty or masked secret fields (containing '****') keep the previously saved secret unless
    an explicit `clear_<field>: true` flag is passed.
    """
    cur = load_settings(workspace_dir)
    data = cur.model_dump()

    clear_targets: list[str] = []
    cf = patch.get("clear_fields")
    if isinstance(cf, (list, tuple, set)):
        clear_targets.extend(str(x) for x in cf)
    for key, val in patch.items():
        if key.startswith("clear_") and key != "clear_fields" and val is True:
            clear_targets.append(key[len("clear_") :])
    for target in clear_targets:
        if target in data and target in SECRET_FIELDS:
            data[target] = ""
            env_name = _SECRET_ENV_MAP.get(target)
            if env_name:
                os.environ.pop(env_name, None)
        elif target in data and isinstance(data[target], str):
            data[target] = ""
            env_name = _FIELD_ENV_MAP.get(target)
            if env_name:
                os.environ.pop(env_name, None)
    for key, val in patch.items():
        if key.startswith("clear_"):
            continue
        if key in clear_targets:
            continue
        if key not in data:
            continue
        if key in SECRET_FIELDS:
            sval = str(val or "").strip()
            if not sval or "****" in sval:
                continue
            data[key] = sval
        else:
            data[key] = val

    settings = VideoLabSettings.model_validate(data)
    p = _settings_path(workspace_dir)
    tmp = p.with_name(f"{p.name}.{uuid.uuid4().hex[:8]}.tmp")
    try:
        tmp.write_text(settings.model_dump_json(indent=2), encoding="utf-8")
        try:
            os.chmod(tmp, 0o600)
        except OSError:
            pass
        os.replace(tmp, p)
    finally:
        tmp.unlink(missing_ok=True)
    apply_settings_to_env(settings)
    return settings


def get_masked_settings(workspace_dir: str | Path | None = None) -> dict[str, Any]:
    """Return UI-safe settings payload with masked secrets and live local provider status."""
    s = load_settings(workspace_dir)
    agy_available = False
    agy_path = ""
    oauth_available = False
    try:
        from autocut.llm_brain import get_brain_availability

        avail = get_brain_availability()
        agy_available = bool(avail.get("antigravity_cli", {}).get("available"))
        agy_path = str(avail.get("antigravity_cli", {}).get("path", ""))
        oauth_available = bool(avail.get("chatgpt_oauth", {}).get("logged_in"))
    except Exception:
        pass

    return {
        "pexels_api_key_masked": _mask_secret(s.pexels_api_key),
        "pexels_configured": bool(s.pexels_api_key.strip()),
        "pixabay_api_key_masked": _mask_secret(s.pixabay_api_key),
        "pixabay_configured": bool(s.pixabay_api_key.strip()),
        "openai_api_key_masked": _mask_secret(s.openai_api_key),
        "openai_configured": bool(s.openai_api_key.strip()),
        "openai_base_url": s.openai_base_url,
        "llm_provider": s.llm_provider,
        "llm_model": s.llm_model,
        "vision_model": s.vision_model,
        "agy_model": s.agy_model,
        "codex_model": s.codex_model,
        "matting_provider": s.matting_provider,
        "fal_api_key_masked": _mask_secret(s.fal_api_key),
        "fal_configured": bool(s.fal_api_key.strip()),
        "replicate_api_token_masked": _mask_secret(s.replicate_api_token),
        "replicate_configured": bool(s.replicate_api_token.strip()),
        "matting_custom_url": s.matting_custom_url,
        "matting_custom_key_masked": _mask_secret(s.matting_custom_key),
        "matting_custom_configured": bool(s.matting_custom_url.strip()),
        "matting_segments_only": s.matting_segments_only,
        "tts_provider": s.tts_provider,
        "minimax_api_key_masked": _mask_secret(s.minimax_api_key),
        "minimax_configured": bool(s.minimax_api_key.strip()),
        "minimax_group_id": s.minimax_group_id,
        "minimax_region": s.minimax_region,
        "minimax_voice_id": s.minimax_voice_id,
        "minimax_speech_model": s.minimax_speech_model,
        "elevenlabs_api_key_masked": _mask_secret(s.elevenlabs_api_key),
        "elevenlabs_configured": bool(s.elevenlabs_api_key.strip()),
        "elevenlabs_voice_id": s.elevenlabs_voice_id,
        "avatar_provider": s.avatar_provider,
        "fal_avatar_model": s.fal_avatar_model,
        "fal_lipsync_model": s.fal_lipsync_model,
        "heygen_api_key_masked": _mask_secret(s.heygen_api_key),
        "heygen_configured": bool(s.heygen_api_key.strip()),
        "heygen_avatar_id": s.heygen_avatar_id,
        "avatar_custom_url": s.avatar_custom_url,
        "avatar_green_screen": s.avatar_green_screen,
        "daily_budget_usd": s.daily_budget_usd,
        "max_single_job_usd": s.max_single_job_usd,
        "brand_author_tag": s.brand_author_tag,
        "brand_disclaimer": s.brand_disclaimer,
        "show_corner_hud": s.show_corner_hud,
        "show_chapter_bar": s.show_chapter_bar,
        "render_quality_preset": s.render_quality_preset,
        "enable_semantic_rough_cut": s.enable_semantic_rough_cut,
        "enable_ai_director_broll": s.enable_ai_director_broll,
        "enable_multimodal_style": s.enable_multimodal_style,
        "enable_multimodal_qa": s.enable_multimodal_qa,
        "enable_subtitle_polish_copy": s.enable_subtitle_polish_copy,
        "providers_status": {
            "antigravity_cli": {"available": agy_available, "path": agy_path},
            "chatgpt_oauth": {"available": oauth_available},
            "openai_api": {"available": bool(s.openai_api_key.strip()), "base_url": s.openai_base_url or "https://api.openai.com/v1"},
            "pexels": {"available": bool(s.pexels_api_key.strip())},
            "pixabay": {"available": bool(s.pixabay_api_key.strip())},
            "fal_bria": {"available": bool(s.fal_api_key.strip())},
            "replicate_rvm": {"available": bool(s.replicate_api_token.strip())},
            "custom_matting": {"available": bool(s.matting_custom_url.strip()), "url": s.matting_custom_url},
            "minimax_tts": {"available": bool(s.minimax_api_key.strip()), "region": s.minimax_region},
            "elevenlabs_tts": {"available": bool(s.elevenlabs_api_key.strip())},
            "fal_avatar": {"available": bool(s.fal_api_key.strip()), "model": s.fal_avatar_model},
            "heygen_avatar": {"available": bool(s.heygen_api_key.strip())},
        },
        "settings_file": str(_settings_path(workspace_dir)),
    }


def test_settings_connections(
    workspace_dir: str | Path | None = None,
    overrides: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Run lightweight, non-destructive connectivity checks for configured keys & providers.

    `overrides` lets the UI test unsaved form values (masked/empty secrets are ignored).
    """
    s = load_settings(workspace_dir)
    if overrides:
        data = s.model_dump()
        for k, v in overrides.items():
            if k not in data or k.startswith("clear_"):
                continue
            if k in SECRET_FIELDS:
                sv = str(v or "").strip()
                if not sv or "****" in sv:
                    continue
                data[k] = sv
            else:
                data[k] = v
        try:
            s = VideoLabSettings.model_validate(data)
        except Exception:
            pass
    results: dict[str, dict[str, Any]] = {}

    # 1. Pexels test
    if s.pexels_api_key.strip():
        try:
            r = httpx.get(
                "https://api.pexels.com/videos/search",
                headers={"Authorization": s.pexels_api_key.strip()},
                params={"query": "studio", "per_page": 1},
                timeout=8,
            )
            results["pexels"] = {
                "ok": r.status_code == 200,
                "status_code": r.status_code,
                "message": "Pexels 高清视频库连接成功" if r.status_code == 200 else f"HTTP {r.status_code}（请检查 Key）",
            }
        except Exception as exc:
            results["pexels"] = {"ok": False, "message": f"网络不可达或请求超时：{exc}"}
    else:
        results["pexels"] = {"ok": False, "message": "未配置 PEXELS_API_KEY"}

    # 2. Pixabay test
    if s.pixabay_api_key.strip():
        try:
            r = httpx.get(
                "https://pixabay.com/api/videos/",
                params={"key": s.pixabay_api_key.strip(), "q": "studio", "per_page": 3},
                timeout=8,
            )
            results["pixabay"] = {
                "ok": r.status_code == 200,
                "status_code": r.status_code,
                "message": "Pixabay 高清视频库连接成功" if r.status_code == 200 else f"HTTP {r.status_code}（请检查 Key）",
            }
        except Exception as exc:
            results["pixabay"] = {"ok": False, "message": f"网络不可达或请求超时：{exc}"}
    else:
        results["pixabay"] = {"ok": False, "message": "未配置 PIXABAY_API_KEY"}

    # 3. OpenAI-compatible LLM test
    if s.openai_api_key.strip():
        base = (s.openai_base_url.strip() or "https://api.openai.com/v1").rstrip("/")
        if base.endswith("/chat/completions"):
            base = base[: -len("/chat/completions")].rstrip("/")
        try:
            r = httpx.get(
                f"{base}/models",
                headers={"Authorization": f"Bearer {s.openai_api_key.strip()}"},
                timeout=8,
            )
            msg = "大模型 API 通道可用" if r.status_code == 200 else f"HTTP {r.status_code}（端点响应）"
            ok_flag = r.status_code == 200
            if r.status_code == 200:
                try:
                    models_data = r.json().get("data") or []
                    avail_ids = {str(m.get("id", "")).strip() for m in models_data if isinstance(m, dict) and m.get("id")}
                    if avail_ids:
                        warns: list[str] = []
                        lm = (s.llm_model or "").strip()
                        vm = (s.vision_model or "").strip()
                        if lm and lm not in avail_ids:
                            warns.append(f"文本模型 {lm} 不在列表")
                        if vm and vm not in avail_ids:
                            vis_cands = sorted([x for x in avail_ids if any(k in x.lower() for k in ("vision", "vl", "4o", "gemini", "claude-3", "claude-4", "qwen2.5-vl", "glm-4v"))])[:4]
                            hint = f"（可选视觉模型：{', '.join(vis_cands)}）" if vis_cands else ""
                            warns.append(f"视觉模型 {vm} 不在列表{hint}")
                        if warns:
                            msg = f"通道已连上（共 {len(avail_ids)} 个模型），注意：" + "；".join(warns)
                        else:
                            msg = f"大模型与视觉模型均已校验可用（{lm} / {vm}）"
                except Exception:
                    pass
            results["openai_api"] = {
                "ok": ok_flag,
                "status_code": r.status_code,
                "message": msg,
            }
        except Exception as exc:
            results["openai_api"] = {"ok": False, "message": f"无法连接 {base}：{exc}"}
    else:
        results["openai_api"] = {"ok": False, "message": "未配置 OpenAI 兼容 API Key"}

    # 4. Antigravity CLI check
    try:
        from autocut.llm_brain import find_antigravity_cli

        agy_bin = find_antigravity_cli()
        results["antigravity_cli"] = {
            "ok": bool(agy_bin),
            "message": f"已检测到本机 agy：{agy_bin}" if agy_bin else "本机未检测到 Antigravity CLI (agy)",
        }
    except Exception:
        results["antigravity_cli"] = {"ok": False, "message": "未检测到 Antigravity CLI"}

    # 4b. Codex / ChatGPT Plus OAuth check
    try:
        from autocut.codex_oauth import get_codex_status

        cx = get_codex_status()
        logged_in = bool(cx.get("logged_in"))
        email = str(cx.get("email") or "").strip()
        results["chatgpt_oauth"] = {
            "ok": logged_in,
            "email": email,
            "message": (
                f"已登录 Codex OAuth（{email or 'ChatGPT Plus'} · 模型 {s.codex_model or 'gpt-5.3-codex'}）"
                if logged_in
                else "本机未检测到 Codex OAuth 登录凭证（可在终端运行 codex login 登录后自动复用）"
            ),
        }
    except Exception as exc:
        results["chatgpt_oauth"] = {"ok": False, "message": f"Codex OAuth 检测失败：{exc}"}

    # 5. Cloud Matting API checks (fal.ai Bria VRMBG / Replicate RVM / Custom HTTP)
    if s.fal_api_key.strip():
        fal_key = s.fal_api_key.strip()
        try:
            r = httpx.post(
                "https://rest.alpha.fal.ai/storage/auth/token",
                params={"storage_type": "fal-cdn-v3"},
                headers={"Authorization": f"Key {fal_key}", "Content-Type": "application/json"},
                json={},
                timeout=8,
            )
            if r.status_code in (404, 405):
                r = httpx.get(
                    "https://api.fal.ai/v1/models",
                    params={"limit": 1},
                    headers={"Authorization": f"Key {fal_key}"},
                    timeout=8,
                )
            ok_fal = r.status_code == 200
            if ok_fal:
                fal_msg = "fal.ai 密钥有效（云端抠像 Bria 3.0 & 数字人可用）"
            elif r.status_code in (401, 403):
                fal_msg = f"fal.ai 密钥无效或已吊销 (HTTP {r.status_code})，请检查 FAL_KEY 是否完整"
            else:
                fal_msg = f"fal.ai 响应 HTTP {r.status_code}"
            results["fal_bria"] = {
                "ok": ok_fal,
                "status_code": r.status_code,
                "message": fal_msg,
            }
        except Exception as exc:
            results["fal_bria"] = {"ok": False, "message": f"fal.ai 网络不可达：{exc}"}
    else:
        results["fal_bria"] = {"ok": False, "message": "未配置 FAL_KEY（字在人后云端抠像将回退本地）"}

    if s.replicate_api_token.strip():
        try:
            r = httpx.get(
                "https://api.replicate.com/v1/account",
                headers={"Authorization": f"Bearer {s.replicate_api_token.strip()}"},
                timeout=8,
            )
            results["replicate_rvm"] = {
                "ok": r.status_code == 200,
                "status_code": r.status_code,
                "message": "Replicate RVM 账号验证成功" if r.status_code == 200 else f"Replicate HTTP {r.status_code}",
            }
        except Exception as exc:
            results["replicate_rvm"] = {"ok": False, "message": f"Replicate 网络不可达：{exc}"}
    else:
        results["replicate_rvm"] = {"ok": False, "message": "未配置 REPLICATE_API_TOKEN"}

    if s.matting_custom_url.strip():
        try:
            headers = {}
            if s.matting_custom_key.strip():
                headers["Authorization"] = f"Bearer {s.matting_custom_key.strip()}"
            r = httpx.options(s.matting_custom_url.strip(), headers=headers, timeout=6)
            results["custom_matting"] = {
                "ok": r.status_code < 400 or r.status_code == 405,
                "status_code": r.status_code,
                "message": f"自定义抠像端点可达 (HTTP {r.status_code})",
            }
        except Exception as exc:
            results["custom_matting"] = {"ok": False, "message": f"无法连接自定义抠像端点：{exc}"}

    # 6. Section E: TTS (MiniMax) & Digital Human Avatar (fal.ai primary + HeyGen)
    if s.minimax_api_key.strip():
        host = "https://api.minimax.chat" if s.minimax_region == "cn" else "https://api.minimaxi.chat"
        url = f"{host}/v1/get_voice"
        if s.minimax_group_id.strip():
            url = f"{url}?GroupId={s.minimax_group_id.strip()}"
        try:
            r = httpx.post(
                url,
                headers={"Authorization": f"Bearer {s.minimax_api_key.strip()}", "Content-Type": "application/json"},
                json={"voice_type": "system"},
                timeout=8,
            )
            body = {}
            try:
                body = r.json()
            except Exception:
                body = {}
            bresp = body.get("base_resp") or {}
            bcode = bresp.get("status_code")
            bmsg = str(bresp.get("status_msg") or "")
            is_ok = r.status_code == 200 and (bcode in (None, 0))
            results["minimax_tts"] = {
                "ok": is_ok,
                "status_code": r.status_code,
                "message": (
                    f"MiniMax Speech 鉴权通过 ({s.minimax_region} · 音色={s.minimax_voice_id or 'default'})"
                    if is_ok
                    else f"MiniMax 鉴权失败 (HTTP {r.status_code} / code={bcode}): {bmsg or '请检查 API Key 或 GroupId'}"
                ),
                "host": host,
            }
        except Exception as exc:
            results["minimax_tts"] = {
                "ok": False,
                "message": f"MiniMax 网络不可达或超时 ({host})：{exc}",
                "host": host,
            }
    else:
        results["minimax_tts"] = {
            "ok": False,
            "message": "未配置 MINIMAX_API_KEY（配音试听将回退本地兜底音轨）",
        }

    if s.fal_api_key.strip():
        results["fal_avatar"] = {
            "ok": results.get("fal_bria", {}).get("ok", True),
            "message": f"fal.ai 数字人共用 FAL_KEY · 默认模型 {s.fal_avatar_model}",
        }
    else:
        results["fal_avatar"] = {
            "ok": False,
            "message": "未配置 FAL_KEY（可在 D 区配置，一次填写同时用于云端抠像 + fal.ai 数字人）",
        }

    if s.heygen_api_key.strip():
        try:
            r = httpx.get(
                "https://api.heygen.com/v2/avatars",
                headers={"X-Api-Key": s.heygen_api_key.strip()},
                timeout=8,
            )
            results["heygen_avatar"] = {
                "ok": r.status_code == 200,
                "status_code": r.status_code,
                "message": "HeyGen API 连接成功" if r.status_code == 200 else f"HeyGen HTTP {r.status_code}",
            }
        except Exception as exc:
            results["heygen_avatar"] = {"ok": False, "message": f"HeyGen 网络不可达：{exc}"}
    else:
        results["heygen_avatar"] = {"ok": False, "message": "未配置 HEYGEN_API_KEY（当前首选 fal.ai 数字人）"}

    return results

