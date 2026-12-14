"""Unified LLM Brain Router with Antigravity CLI (agy), ChatGPT Plus OAuth,
OpenAI-compatible API, and full call observability tracing.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

from .codex_oauth import call_codex_responses, get_codex_status
from .schema import ModelCallTrace


def find_antigravity_cli() -> str | None:
    """Locate Google Antigravity CLI (`agy`) on PATH or standard install dirs."""
    env_agy = os.getenv("AGY_PATH", "").strip().strip('"')
    if env_agy and Path(env_agy).exists():
        return str(Path(env_agy))
    found = shutil.which("agy.exe") or shutil.which("agy.cmd") or shutil.which("agy")
    if found:
        return found
    if sys.platform == "win32":
        local_app = Path(os.getenv("LOCALAPPDATA") or (Path.home() / "AppData" / "Local"))
        roaming_app = Path(os.getenv("APPDATA") or (Path.home() / "AppData" / "Roaming"))
        prog_files = Path(os.getenv("ProgramFiles") or "C:/Program Files")
        for cand in (
            local_app / "agy" / "bin" / "agy.exe",
            local_app / "agy" / "agy.exe",
            Path.home() / ".local" / "bin" / "agy.exe",
            Path.home() / ".antigravity" / "bin" / "agy.exe",
            Path.home() / ".agy" / "bin" / "agy.exe",
            local_app / "Programs" / "Antigravity" / "bin" / "agy.exe",
            local_app / "Programs" / "Antigravity" / "bin" / "agy.cmd",
            local_app / "Programs" / "Antigravity" / "agy.exe",
            local_app / "Antigravity" / "bin" / "agy.exe",
            local_app / "Antigravity" / "agy.exe",
            prog_files / "Antigravity" / "bin" / "agy.exe",
            prog_files / "Antigravity" / "agy.exe",
            roaming_app / "npm" / "agy.cmd",
            roaming_app / "npm" / "agy.exe",
        ):
            if cand.exists():
                return str(cand)
    else:
        for cand in (
            Path.home() / ".local" / "bin" / "agy",
            Path("/usr/local/bin/agy"),
        ):
            if cand.exists():
                return str(cand)
    return None


def _load_runtime_videolab_settings() -> Any | None:
    try:
        from videolab.settings import load_settings

        return load_settings()
    except Exception:
        return None


def _normalize_openai_base_url(raw_url: str) -> str | None:
    base = (raw_url or "").strip().rstrip("/")
    if not base:
        return None
    if base.endswith("/chat/completions"):
        base = base[: -len("/chat/completions")].rstrip("/")
    return base or None


def get_brain_availability() -> dict[str, Any]:
    agy_bin = find_antigravity_cli()
    codex_st = get_codex_status()
    vl_s = _load_runtime_videolab_settings()
    openai_key = bool(
        (getattr(vl_s, "openai_api_key", "") or "").strip()
        or os.getenv("OPENAI_API_KEY", "").strip()
    )
    base_url = (
        (getattr(vl_s, "openai_base_url", "") or "").strip()
        or os.getenv("OPENAI_BASE_URL", "").strip()
    )
    return {
        "antigravity_cli": {"available": bool(agy_bin), "path": agy_bin or ""},
        "chatgpt_oauth": codex_st,
        "openai_api": {"available": openai_key, "base_url": base_url},
    }


def _extract_json_object(text: str) -> dict[str, Any]:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", cleaned, flags=re.S).strip()

    # Try direct parse first
    if cleaned.startswith("{"):
        try:
            obj = json.loads(cleaned)
            if isinstance(obj, dict):
                return obj
        except Exception:
            pass

    # Scan for the first valid JSON object using JSONDecoder.raw_decode (avoids greedy regex traps)
    dec = json.JSONDecoder()
    idx = 0
    while True:
        pos = cleaned.find("{", idx)
        if pos < 0:
            break
        try:
            obj, _ = dec.raw_decode(cleaned, pos)
            if isinstance(obj, dict):
                return obj
        except Exception:
            pass
        idx = pos + 1

    raise ValueError("模型未返回有效 JSON 对象")


_AGY_ENVELOPE_META_KEYS = {
    "session_id",
    "stats",
    "usage",
    "is_error",
    "duration_ms",
    "cost_usd",
    "total_cost_usd",
    "num_turns",
    "subtype",
    "type",
    "model",
    "error",
}
_AGY_ENVELOPE_VALUE_KEYS = ("response", "result", "output", "message", "text")


def _unwrap_agy_output(raw: str) -> str:
    """Unwrap Antigravity CLI `--output-format json` envelope without destroying valid domain JSON payloads
    that happen to contain a `"text"` key (e.g. `{"text": "...", "note": "..."}`).
    """
    text = raw.strip()
    if not text.startswith("{"):
        return text
    try:
        env_obj = json.loads(text)
    except Exception:
        return text
    if not isinstance(env_obj, dict):
        return text

    keys = set(env_obj.keys())
    has_envelope_meta = bool(keys & _AGY_ENVELOPE_META_KEYS)
    is_single_wrapper = len(keys) == 1 and next(iter(keys)) in ("response", "result", "output")

    if not has_envelope_meta and not is_single_wrapper:
        # Domain JSON object (e.g. {"text": "...", "note": "..."}) — preserve intact!
        return text

    for key in _AGY_ENVELOPE_VALUE_KEYS:
        val = env_obj.get(key)
        if isinstance(val, str) and val.strip():
            # Only unwrap "text"/"message" when envelope metadata is present AND inner string looks wrapped
            # or keys are strictly envelope keys (no domain keys alongside).
            if key in ("text", "message") and not (
                "{" in val or (keys - {key}) <= _AGY_ENVELOPE_META_KEYS
            ):
                continue
            return val.strip()
        if isinstance(val, dict) and key in ("response", "result", "output"):
            return json.dumps(val, ensure_ascii=False)
    return text


def _resolve_cmd_shim_to_node(agy_bin: str) -> list[str] | None:
    """On Windows, unwrap npm `.cmd`/`.bat` shims to `[node_exe, entry.js]` so subprocess never invokes `cmd.exe`."""
    p = Path(agy_bin)
    if p.suffix.lower() not in (".cmd", ".bat") or not p.exists():
        return None
    try:
        content = p.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return None
    base_dir = p.parent
    # Match common npm shim patterns like "%dp0%\node_modules\...\cli.js" or "%~dp0\..."
    matches = re.findall(r'"?%(?:~?dp0)%[\\/]([^"\r\n]+?\.(?:c?js|mjs))"?', content, flags=re.I)
    for rel in matches:
        candidate = (base_dir / rel.replace("\\", "/")).resolve()
        if candidate.exists() and candidate.is_file():
            node_local = base_dir / ("node.exe" if os.name == "nt" else "node")
            node_exe = str(node_local) if node_local.exists() else (shutil.which("node") or "")
            if node_exe:
                return [node_exe, str(candidate)]
    return None


def _call_antigravity_cli(prompt: str, model: str = "", *, timeout: int = 150) -> tuple[dict[str, Any], str]:
    agy_bin = find_antigravity_cli()
    if not agy_bin:
        raise RuntimeError("未检测到本机 Antigravity CLI (agy)")
    import tempfile

    is_cmd_shim = agy_bin.lower().endswith((".cmd", ".bat"))
    unwrapped = _resolve_cmd_shim_to_node(agy_bin) if is_cmd_shim else None
    exec_prefix = unwrapped if unwrapped else [agy_bin]
    still_cmd_shim = is_cmd_shim and unwrapped is None

    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
    env = {**os.environ, "AGY_CLI_DISABLE_AUTO_UPDATE": "true"}
    clean_model = (model or "").strip()
    model_args = ["--model", clean_model] if clean_model else []

    with tempfile.TemporaryDirectory(prefix="autocut_agy_") as empty_cwd:
        # Never pass raw user prompt as CLI args to a Windows .cmd/.bat shim (prevents cmd.exe injection & 8191-char limit).
        # Prefer stdin when prompt > 2500 chars to keep Windows command-line arguments compact & fast.
        use_stdin_primary = still_cmd_shim or len(prompt) > 2500

        invocations: list[tuple[list[str], str | None, str]] = []
        if use_stdin_primary:
            invocations.append(([*exec_prefix, *model_args, "--mode", "plan", "--output-format", "json"], prompt, clean_model or "default"))
            if clean_model:
                invocations.append(([*exec_prefix, "--mode", "plan", "--output-format", "json"], prompt, "default"))
            invocations.append(([*exec_prefix, *model_args], prompt, clean_model or "default"))
            if not still_cmd_shim and len(prompt) <= 24000:
                invocations.append(([*exec_prefix, "-p", prompt, *model_args, "--output-format", "json"], None, clean_model or "default"))
                if clean_model:
                    invocations.append(([*exec_prefix, "-p", prompt, "--output-format", "json"], None, "default"))
        else:
            invocations.append(([*exec_prefix, "-p", prompt, *model_args, "--mode", "plan", "--output-format", "json"], None, clean_model or "default"))
            if clean_model:
                # If a hardcoded/stale model alias fails or times out, fall back cleanly to agy's native default model
                invocations.append(([*exec_prefix, "-p", prompt, "--mode", "plan", "--output-format", "json"], None, "default"))
            invocations.append(([*exec_prefix, "-p", prompt, *model_args, "--output-format", "json"], None, clean_model or "default"))
            invocations.append(([*exec_prefix, "-p", prompt], None, "default"))

        last_err = ""
        for idx, (cmd, stdin_text, used_model) in enumerate(invocations):
            run_kw: dict[str, Any] = {
                "cwd": empty_cwd,
                "env": env,
                "capture_output": True,
                "text": True,
                "timeout": timeout,
                "encoding": "utf-8",
                "errors": "replace",
                "creationflags": creationflags,
            }
            if stdin_text is not None:
                run_kw["input"] = stdin_text
            else:
                run_kw["stdin"] = subprocess.DEVNULL

            try:
                res = subprocess.run(cmd, **run_kw)
            except subprocess.TimeoutExpired:
                last_err = (
                    f"agy 执行超时 ({timeout}s，模型={used_model})："
                    "请检查本机 agy 是否已完成登录/可响应，或在「Key/模型」中将 agy 模型留空或切换 Codex OAuth"
                )
                # Try next fallback variant (e.g. default model without --mode plan) on first timeout only if budget allows
                if idx == 0 and len(invocations) > 1 and timeout >= 30:
                    continue
                raise RuntimeError(last_err) from None

            if res.returncode == 0:
                raw = _unwrap_agy_output(res.stdout)
                if raw.strip():
                    return _extract_json_object(raw), raw
                last_err = f"agy 返回为空 (模型={used_model})"
                if idx + 1 < len(invocations):
                    continue
                raise RuntimeError(last_err)
            err = (res.stderr or res.stdout or "").strip()
            last_err = f"agy 执行失败 (code={res.returncode}, 模型={used_model}): {err[:240]}"
            retryable = any(
                tok in err.lower()
                for tok in (
                    "unknown flag", "not defined", "invalid argument", "unrecognized",
                    "missing required", "expected", "model", "not found", "unsupported",
                )
            )
            if idx + 1 < len(invocations) and (retryable or stdin_text is not None or bool(clean_model)):
                continue
            raise RuntimeError(last_err)

        raise RuntimeError(last_err or "agy 执行失败")


def probe_antigravity_cli(model: str = "", *, timeout: int = 22) -> dict[str, Any]:
    """Run a real lightweight JSON round-trip against local agy CLI so connectivity tests aren't false positives."""
    agy_bin = find_antigravity_cli()
    if not agy_bin:
        return {"ok": False, "path": "", "message": "本机未检测到 Antigravity CLI (agy)"}
    t0 = time.perf_counter()
    try:
        parsed, _ = _call_antigravity_cli(
            'Reply ONLY with valid JSON: {"ok": true}',
            model=model,
            timeout=timeout,
        )
        ms = int((time.perf_counter() - t0) * 1000)
        return {
            "ok": isinstance(parsed, dict),
            "path": agy_bin,
            "duration_ms": ms,
            "message": f"本机 agy 实测连通成功（{agy_bin} · {ms}ms）",
        }
    except Exception as exc:
        return {
            "ok": False,
            "path": agy_bin,
            "message": f"已检测到 {agy_bin}，但实测调用失败：{str(exc)[:180]}",
        }


def call_json_brain(
    *,
    stage: str,
    prompt: str,
    cfg: dict[str, Any],
) -> tuple[dict[str, Any] | None, ModelCallTrace]:
    """Route a structured JSON task through the highest-priority available LLM brain.
    Respects runtime VideoLab settings (API key, base_url, provider, model) without being clobbered by .env.
    Returns (parsed_json_or_None, trace). Never raises so deterministic fallbacks can take over cleanly.
    """
    dir_cfg = cfg.get("director", {})
    vl_s = _load_runtime_videolab_settings()

    preferred = str(dir_cfg.get("provider", "auto")).strip()
    if preferred != "rules":
        rt_prov = (
            (getattr(vl_s, "llm_provider", "") or "").strip()
            or os.getenv("VIDEOLAB_LLM_PROVIDER", "").strip()
        )
        if preferred in ("", "auto") and rt_prov:
            prov_map = {
                "rules_only": "rules",
                "antigravity_cli": "antigravity",
                "chatgpt_oauth": "chatgpt_oauth",
                "openai_api": "openai_api",
                "auto": "auto",
            }
            preferred = prov_map.get(rt_prov, preferred or "auto")

    agy_model = (
        str(dir_cfg.get("antigravity_model", "")).strip()
        or (getattr(vl_s, "agy_model", "") or "").strip()
        or os.getenv("VIDEOLAB_AGY_MODEL", "").strip()
    )
    raw_codex_model = (
        str(dir_cfg.get("codex_model", "")).strip()
        or (getattr(vl_s, "codex_model", "") or "").strip()
        or os.getenv("VIDEOLAB_CODEX_MODEL", "").strip()
        or "gpt-5.3-codex"
    )
    codex_model = "gpt-5.3-codex" if not raw_codex_model or raw_codex_model == "gpt-5.2-codex" else raw_codex_model

    cfg_openai_model = str(dir_cfg.get("openai_model", "")).strip()
    rt_llm_model = (
        (getattr(vl_s, "llm_model", "") or "").strip()
        or os.getenv("VIDEOLAB_LLM_MODEL", "").strip()
    )
    if cfg_openai_model and cfg_openai_model != "gpt-4o-mini":
        openai_model = cfg_openai_model
    else:
        openai_model = rt_llm_model or cfg_openai_model or "gpt-4o-mini"

    if preferred == "rules":
        return None, ModelCallTrace(
            stage=stage,
            provider="rules_fallback",
            model="local-rule-engine",
            status="fallback",
            duration_ms=0,
            prompt_chars=len(prompt),
            response_preview="配置指定使用本地规则引擎",
        )

    order = (
        [preferred]
        if preferred in ("antigravity", "chatgpt_oauth", "openai_api")
        else ["antigravity", "chatgpt_oauth", "openai_api"]
    )

    errors: list[str] = []
    for prov in order:
        t0 = time.perf_counter()
        if prov == "antigravity":
            if not find_antigravity_cli():
                errors.append("Antigravity: 未检测到 agy CLI（请确认已安装且位于 PATH 或 %LOCALAPPDATA%\\agy\\bin）")
                continue
            try:
                parsed, raw = _call_antigravity_cli(prompt, agy_model)
                ms = int((time.perf_counter() - t0) * 1000)
                return parsed, ModelCallTrace(
                    stage=stage,
                    provider="antigravity_cli",
                    model=agy_model or "antigravity-default",
                    status="success",
                    duration_ms=ms,
                    prompt_chars=len(prompt),
                    response_preview=raw[:600],
                )
            except Exception as exc:
                errors.append(f"Antigravity: {exc}")

        elif prov == "chatgpt_oauth":
            if not get_codex_status().get("logged_in"):
                errors.append("ChatGPT OAuth: 尚未登录")
                continue
            try:
                raw = call_codex_responses(prompt, model=codex_model)
                parsed = _extract_json_object(raw)
                ms = int((time.perf_counter() - t0) * 1000)
                return parsed, ModelCallTrace(
                    stage=stage,
                    provider="chatgpt_oauth",
                    model=codex_model,
                    status="success",
                    duration_ms=ms,
                    prompt_chars=len(prompt),
                    response_preview=raw[:600],
                )
            except Exception as exc:
                errors.append(f"ChatGPT OAuth: {exc}")

        elif prov == "openai_api":
            api_key = (
                (getattr(vl_s, "openai_api_key", "") or "").strip()
                or os.getenv("OPENAI_API_KEY", "").strip()
            )
            if not api_key:
                continue
            base_url = _normalize_openai_base_url(
                (getattr(vl_s, "openai_base_url", "") or "").strip()
                or os.getenv("OPENAI_BASE_URL", "").strip()
            )
            try:
                from openai import OpenAI

                client = OpenAI(api_key=api_key, base_url=base_url)
                resp = client.chat.completions.create(
                    model=openai_model,
                    temperature=0.2,
                    response_format={"type": "json_object"},
                    messages=[{"role": "user", "content": prompt}],
                )
                raw = resp.choices[0].message.content or "{}"
                parsed = _extract_json_object(raw)
                ms = int((time.perf_counter() - t0) * 1000)
                return parsed, ModelCallTrace(
                    stage=stage,
                    provider="openai_api",
                    model=openai_model,
                    status="success",
                    duration_ms=ms,
                    prompt_chars=len(prompt),
                    response_preview=raw[:600],
                )
            except Exception as exc:
                errors.append(f"OpenAI API: {exc}")

    reason = "；".join(errors) if errors else "未登录 Antigravity CLI / ChatGPT OAuth，也未配置 API Key"
    return None, ModelCallTrace(
        stage=stage,
        provider="rules_fallback",
        model="local-rule-engine",
        status="fallback",
        duration_ms=0,
        prompt_chars=len(prompt),
        response_preview="已自动降级为本地确定性规则引擎",
        error=reason,
    )
