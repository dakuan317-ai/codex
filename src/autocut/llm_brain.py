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


def get_brain_availability() -> dict[str, Any]:
    agy_bin = find_antigravity_cli()
    codex_st = get_codex_status()
    openai_key = bool(os.getenv("OPENAI_API_KEY", "").strip())
    return {
        "antigravity_cli": {"available": bool(agy_bin), "path": agy_bin or ""},
        "chatgpt_oauth": codex_st,
        "openai_api": {"available": openai_key, "base_url": os.getenv("OPENAI_BASE_URL", "")},
    }


def _extract_json_object(text: str) -> dict[str, Any]:
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.S).strip()
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        raise ValueError("模型未返回有效 JSON 对象")
    return json.loads(m.group(0))


def _unwrap_agy_output(raw: str) -> str:
    text = raw.strip()
    if text.startswith("{"):
        try:
            env_obj = json.loads(text)
            if isinstance(env_obj, dict):
                for key in ("response", "result", "text", "output", "message"):
                    val = env_obj.get(key)
                    if isinstance(val, str) and val.strip():
                        return val.strip()
        except Exception:
            pass
    return text


def _call_antigravity_cli(prompt: str, model: str = "") -> tuple[dict[str, Any], str]:
    agy_bin = find_antigravity_cli()
    if not agy_bin:
        raise RuntimeError("未检测到本机 Antigravity CLI (agy)")
    import tempfile

    arg_prompt = " ".join(prompt.splitlines()) if agy_bin.lower().endswith((".cmd", ".bat")) else prompt
    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
    env = {**os.environ, "AGY_CLI_DISABLE_AUTO_UPDATE": "true"}

    with tempfile.TemporaryDirectory(prefix="autocut_agy_") as empty_cwd:
        base_cmd = [agy_bin, "-p", arg_prompt]
        if model:
            base_cmd.extend(["--model", model])

        # Try headless plan + json mode first so agy never scans user home or waits on tool approvals
        cmd_variants = [
            [*base_cmd, "--mode", "plan", "--output-format", "json"],
            base_cmd,
        ]
        last_err = ""
        for idx, cmd in enumerate(cmd_variants):
            res = subprocess.run(
                cmd,
                stdin=subprocess.DEVNULL,
                cwd=empty_cwd,
                env=env,
                capture_output=True,
                text=True,
                timeout=60,
                encoding="utf-8",
                errors="replace",
                creationflags=creationflags,
            )
            if res.returncode == 0:
                raw = _unwrap_agy_output(res.stdout)
                return _extract_json_object(raw), raw
            err = (res.stderr or res.stdout or "").strip()
            last_err = f"agy 执行失败 (code={res.returncode}): {err[:240]}"
            flag_unsupported = any(tok in err.lower() for tok in ("unknown flag", "not defined", "invalid argument", "unrecognized"))
            if idx == 0 and flag_unsupported:
                continue
            raise RuntimeError(last_err)

        raise RuntimeError(last_err or "agy 执行失败")


def call_json_brain(
    *,
    stage: str,
    prompt: str,
    cfg: dict[str, Any],
) -> tuple[dict[str, Any] | None, ModelCallTrace]:
    """Route a structured JSON task through the highest-priority available LLM brain.
    Returns (parsed_json_or_None, trace). Never raises so deterministic fallbacks can take over cleanly.
    """
    dir_cfg = cfg.get("director", {})
    preferred = str(dir_cfg.get("provider", "auto")).strip()
    agy_model = str(dir_cfg.get("antigravity_model", "")).strip()
    raw_codex_model = str(dir_cfg.get("codex_model", "gpt-5.3-codex")).strip()
    codex_model = "gpt-5.3-codex" if not raw_codex_model or raw_codex_model == "gpt-5.2-codex" else raw_codex_model
    openai_model = str(dir_cfg.get("openai_model", "gpt-4o-mini")).strip()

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
            api_key = os.getenv("OPENAI_API_KEY", "").strip()
            if not api_key:
                continue
            try:
                from openai import OpenAI
                client = OpenAI(api_key=api_key, base_url=os.getenv("OPENAI_BASE_URL") or None)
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
