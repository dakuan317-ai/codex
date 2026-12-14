"""OpenAI Codex OAuth (ChatGPT Plus / Pro) authentication and responses client.
Supports:
1. Browser PKCE OAuth flow on localhost:1455
2. Importing existing Codex CLI credentials from ~/.codex/auth.json
3. Automatic token refresh before expiry
4. Calling https://chatgpt.com/backend-api/codex/responses
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import secrets
import threading
import time
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Any

import httpx

from .config import _resolve_env_path

AUTH_URL = "https://auth.openai.com/oauth/authorize"
TOKEN_URL = "https://auth.openai.com/oauth/token"
CODEX_ENDPOINT = "https://chatgpt.com/backend-api/codex/responses"
DEFAULT_CLIENT_ID = "app_EMoamEEZ73f0CkXaXp7hrann"
REDIRECT_URI = "http://localhost:1455/auth/callback"
SCOPES = "openid profile email offline_access api.connectors.read api.connectors.invoke"

_LOGIN_LOCK = threading.Lock()
_ACTIVE_SERVER: HTTPServer | None = None
_LAST_LOGIN_ERROR: str = ""


def _auth_store_path() -> Path:
    env_file = _resolve_env_path()
    return env_file.parent / "codex_auth.json"


def _local_codex_cli_path() -> Path:
    codex_home = os.getenv("CODEX_HOME", "").strip()
    if codex_home:
        return Path(codex_home) / "auth.json"
    return Path.home() / ".codex" / "auth.json"


def _decode_jwt_claims(token: str) -> dict[str, Any]:
    try:
        parts = token.split(".")
        if len(parts) < 2:
            return {}
        payload = parts[1] + "=" * (-len(parts[1]) % 4)
        return json.loads(base64.urlsafe_b64decode(payload.encode("ascii")).decode("utf-8"))
    except Exception:
        return {}


def _parse_codex_auth_file(path: Path) -> dict[str, Any] | None:
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        tokens = raw.get("tokens") or raw
        access_token = str(tokens.get("access_token") or "").strip()
        if not access_token:
            return None
        claims = _decode_jwt_claims(tokens.get("id_token") or access_token)
        exp = float(claims.get("exp") or (time.time() + 3600))
        auth_claims = claims.get("https://api.openai.com/auth") or {}
        return {
            "access_token": access_token,
            "refresh_token": str(tokens.get("refresh_token") or ""),
            "id_token": str(tokens.get("id_token") or ""),
            "account_id": str(tokens.get("account_id") or auth_claims.get("chatgpt_account_id", "")),
            "email": str(claims.get("email") or ""),
            "plan": str(auth_claims.get("chatgpt_plan_type") or "plus"),
            "expires_at": exp,
            "source": "imported_codex_cli",
            "updated_at": time.time(),
        }
    except Exception:
        return None


def _load_tokens() -> dict[str, Any] | None:
    store = _auth_store_path()
    if store.exists():
        try:
            data = json.loads(store.read_text(encoding="utf-8"))
            if data.get("logged_out"):
                return None
            if data.get("access_token"):
                return data
        except Exception:
            pass
    # Auto-detect & reuse existing local Codex CLI login (~/.codex/auth.json) seamlessly on first run
    local_cli = _local_codex_cli_path()
    if local_cli.exists():
        parsed = _parse_codex_auth_file(local_cli)
        if parsed:
            try:
                _save_tokens(parsed)
            except Exception:
                pass
            return parsed
    return None


def _save_tokens(data: dict[str, Any]) -> None:
    store = _auth_store_path()
    store.parent.mkdir(parents=True, exist_ok=True)
    store.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def import_local_codex_cli() -> dict[str, Any]:
    """Import credentials from ~/.codex/auth.json if present."""
    src = _local_codex_cli_path()
    if not src.exists():
        raise FileNotFoundError(f"未找到本机 Codex 登录文件：{src}")
    raw = json.loads(src.read_text(encoding="utf-8"))
    tokens = raw.get("tokens") or raw
    access_token = tokens.get("access_token", "")
    refresh_token = tokens.get("refresh_token", "")
    if not access_token:
        raise ValueError("Codex auth.json 中缺少 access_token，请先登录。")

    claims = _decode_jwt_claims(tokens.get("id_token") or access_token)
    exp = float(claims.get("exp") or (time.time() + 3600))
    auth_claims = claims.get("https://api.openai.com/auth") or {}
    saved = {
        "access_token": access_token,
        "refresh_token": refresh_token,
        "id_token": tokens.get("id_token", ""),
        "account_id": tokens.get("account_id") or auth_claims.get("chatgpt_account_id", ""),
        "email": claims.get("email", ""),
        "plan": auth_claims.get("chatgpt_plan_type", "plus"),
        "expires_at": exp,
        "source": "imported_codex_cli",
        "updated_at": time.time(),
    }
    _save_tokens(saved)
    return get_codex_status()


def logout_codex() -> None:
    if _local_codex_cli_path().exists():
        _save_tokens({"logged_out": True, "updated_at": time.time()})
    else:
        store = _auth_store_path()
        if store.exists():
            store.unlink()


def get_codex_status() -> dict[str, Any]:
    data = _load_tokens()
    local_cli_exists = _local_codex_cli_path().exists()
    if not data:
        return {
            "logged_in": False,
            "email": "",
            "plan": "",
            "expires_at": 0,
            "has_local_codex": local_cli_exists,
            "last_error": _LAST_LOGIN_ERROR,
        }
    return {
        "logged_in": True,
        "email": data.get("email", ""),
        "plan": data.get("plan", "chatgpt"),
        "account_id": data.get("account_id", ""),
        "expires_at": data.get("expires_at", 0),
        "source": data.get("source", "oauth"),
        "has_local_codex": local_cli_exists,
        "last_error": _LAST_LOGIN_ERROR,
    }


def start_codex_browser_login(open_browser: bool = True) -> dict[str, str]:
    """Start localhost:1455 PKCE callback listener and open OpenAI OAuth login page."""
    global _ACTIVE_SERVER, _LAST_LOGIN_ERROR

    with _LOGIN_LOCK:
        _LAST_LOGIN_ERROR = ""
        if _ACTIVE_SERVER is not None:
            try:
                _ACTIVE_SERVER.shutdown()
                _ACTIVE_SERVER.server_close()
            except Exception:
                pass
            _ACTIVE_SERVER = None

        verifier = base64.urlsafe_b64encode(secrets.token_bytes(48)).decode("ascii").rstrip("=")
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest()).decode("ascii").rstrip("=")
        state = secrets.token_urlsafe(24)
        client_id = os.getenv("AUTOCUT_CODEX_CLIENT_ID", DEFAULT_CLIENT_ID).strip()

        params = {
            "response_type": "code",
            "client_id": client_id,
            "redirect_uri": REDIRECT_URI,
            "scope": SCOPES,
            "code_challenge": challenge,
            "code_challenge_method": "S256",
            "state": state,
            "id_token_add_organizations": "true",
            "codex_cli_simplified_flow": "true",
        }
        auth_url = f"{AUTH_URL}?{urllib.parse.urlencode(params)}"

        class CallbackHandler(BaseHTTPRequestHandler):
            def log_message(self, format: str, *args: Any) -> None:
                return

            def do_GET(self) -> None:  # noqa: N802
                global _LAST_LOGIN_ERROR
                parsed = urllib.parse.urlparse(self.path)
                if parsed.path != "/auth/callback":
                    self.send_response(404)
                    self.end_headers()
                    return

                qs = urllib.parse.parse_qs(parsed.query)
                got_state = (qs.get("state") or [""])[0]
                code = (qs.get("code") or [""])[0]
                err = (qs.get("error_description") or qs.get("error") or [""])[0]

                if err or not code or got_state != state:
                    _LAST_LOGIN_ERROR = err or "OAuth state 校验失败或缺少授权码"
                    body = f"<html><body style='background:#090A0D;color:#EF4444;font-family:sans-serif;padding:40px'><h2>授权失败</h2><p>{_LAST_LOGIN_ERROR}</p></body></html>"
                    self.send_response(400)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.end_headers()
                    self.wfile.write(body.encode("utf-8"))
                    threading.Thread(target=self.server.shutdown, daemon=True).start()
                    return

                try:
                    resp = httpx.post(
                        TOKEN_URL,
                        data={
                            "grant_type": "authorization_code",
                            "client_id": client_id,
                            "code": code,
                            "code_verifier": verifier,
                            "redirect_uri": REDIRECT_URI,
                        },
                        timeout=30,
                    )
                    resp.raise_for_status()
                    tok = resp.json()
                    claims = _decode_jwt_claims(tok.get("id_token") or tok.get("access_token", ""))
                    auth_claims = claims.get("https://api.openai.com/auth") or {}
                    expires_in = float(tok.get("expires_in", 3600))
                    saved = {
                        "access_token": tok["access_token"],
                        "refresh_token": tok.get("refresh_token", ""),
                        "id_token": tok.get("id_token", ""),
                        "account_id": auth_claims.get("chatgpt_account_id", ""),
                        "email": claims.get("email", ""),
                        "plan": auth_claims.get("chatgpt_plan_type", "plus"),
                        "expires_at": time.time() + expires_in,
                        "source": "browser_oauth",
                        "updated_at": time.time(),
                    }
                    _save_tokens(saved)
                    body = (
                        "<html><body style='background:#090A0D;color:#F5C518;font-family:sans-serif;display:flex;flex-direction:column;align-items:center;justify-content:center;height:100vh;margin:0'>"
                        "<h2>ChatGPT 账号授权成功</h2>"
                        "<p style='color:#E5E7EB'>可以关闭此浏览器标签页，回到 AutoCut Studio 继续操作。</p>"
                        "</body></html>"
                    )
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.end_headers()
                    self.wfile.write(body.encode("utf-8"))
                except Exception as exc:
                    _LAST_LOGIN_ERROR = str(exc)
                    self.send_response(500)
                    self.end_headers()
                    self.wfile.write(f"Token exchange error: {exc}".encode("utf-8"))
                finally:
                    threading.Thread(target=self.server.shutdown, daemon=True).start()

        class _ReuseAddrHTTPServer(HTTPServer):
            allow_reuse_address = True

        server = _ReuseAddrHTTPServer(("127.0.0.1", 1455), CallbackHandler)
        _ACTIVE_SERVER = server

        def serve_with_timeout() -> None:
            global _ACTIVE_SERVER
            try:
                server.serve_forever()
            finally:
                try:
                    server.server_close()
                except Exception:
                    pass
                if _ACTIVE_SERVER is server:
                    _ACTIVE_SERVER = None

        threading.Thread(target=serve_with_timeout, daemon=True).start()
        if open_browser:
            webbrowser.open(auth_url)
        return {"auth_url": auth_url, "redirect_uri": REDIRECT_URI}


def _ensure_fresh_token() -> dict[str, Any]:
    data = _load_tokens()
    if not data:
        raise RuntimeError("尚未登录 ChatGPT 账号")

    # Refresh with 5-minute safety margin
    if time.time() >= float(data.get("expires_at", 0)) - 300:
        refresh_tok = data.get("refresh_token", "")
        if not refresh_tok:
            return data
        client_id = os.getenv("AUTOCUT_CODEX_CLIENT_ID", DEFAULT_CLIENT_ID).strip()
        resp = httpx.post(
            TOKEN_URL,
            data={
                "grant_type": "refresh_token",
                "client_id": client_id,
                "refresh_token": refresh_tok,
            },
            timeout=30,
        )
        resp.raise_for_status()
        tok = resp.json()
        data["access_token"] = tok["access_token"]
        if tok.get("refresh_token"):
            data["refresh_token"] = tok["refresh_token"]
        data["expires_at"] = time.time() + float(tok.get("expires_in", 3600))
        data["updated_at"] = time.time()
        _save_tokens(data)

    return data


CODEX_CLI_VERSION = "0.159.2"
CODEX_MODELS_ENDPOINT = f"https://chatgpt.com/backend-api/codex/models?client_version={CODEX_CLI_VERSION}"
CODEX_FALLBACK_MODELS = (
    "gpt-5.3-codex",
    "gpt-5.4",
    "gpt-5.4-mini",
    "gpt-5.6-sol",
    "gpt-5.1-codex",
)
_MODELS_CACHE: dict[str, tuple[float, list[dict[str, Any]]]] = {}


def _normalize_codex_model(model: str) -> str:
    m = (model or "").strip()
    if not m or m == "gpt-5.2-codex":
        return "gpt-5.3-codex"
    return m


def _codex_headers(creds: dict[str, Any], *, lite: bool = False) -> dict[str, str]:
    headers = {
        "Authorization": f"Bearer {creds['access_token']}",
        "Content-Type": "application/json",
        "Accept": "text/event-stream",
        "OpenAI-Beta": "responses=experimental",
        "originator": "codex_cli_rs",
        "User-Agent": f"codex_cli_rs/{CODEX_CLI_VERSION}",
        "version": CODEX_CLI_VERSION,
    }
    if creds.get("account_id"):
        headers["ChatGPT-Account-Id"] = str(creds["account_id"])
    if lite:
        headers["x-openai-internal-codex-responses-lite"] = "true"
    return headers


def _fetch_codex_model_catalog(creds: dict[str, Any]) -> list[dict[str, Any]]:
    cache_key = str(creds.get("account_id") or "default")
    cached = _MODELS_CACHE.get(cache_key)
    if cached and time.time() - cached[0] < 300:
        return cached[1]
    try:
        headers = {
            "Authorization": f"Bearer {creds['access_token']}",
            "Accept": "application/json",
            "originator": "codex_cli_rs",
            "User-Agent": f"codex_cli_rs/{CODEX_CLI_VERSION}",
            "version": CODEX_CLI_VERSION,
        }
        if creds.get("account_id"):
            headers["ChatGPT-Account-Id"] = str(creds["account_id"])
        with httpx.Client(timeout=15) as client:
            resp = client.get(CODEX_MODELS_ENDPOINT, headers=headers)
            if resp.status_code != 200:
                return []
            payload = resp.json()
        raw_models = payload.get("models") if isinstance(payload, dict) else []
        if not isinstance(raw_models, list):
            return []
        parsed: list[dict[str, Any]] = []
        for item in raw_models:
            if not isinstance(item, dict):
                continue
            slug = str(item.get("slug") or item.get("id") or "").strip()
            if not slug:
                continue
            if item.get("supported_in_api") is False or item.get("visibility") == "hide":
                continue
            parsed.append(
                {
                    "slug": slug,
                    "use_responses_lite": bool(item.get("use_responses_lite", False)),
                }
            )
        if parsed:
            _MODELS_CACHE[cache_key] = (time.time(), parsed)
        return parsed
    except Exception:
        return []


def list_codex_models() -> list[str]:
    """Return available Codex model slugs for the logged-in ChatGPT account."""
    try:
        creds = _ensure_fresh_token()
    except Exception:
        return list(CODEX_FALLBACK_MODELS)
    catalog = _fetch_codex_model_catalog(creds)
    if catalog:
        return [m["slug"] for m in catalog]
    return list(CODEX_FALLBACK_MODELS)


def _extract_codex_error_detail(resp: httpx.Response) -> str:
    try:
        raw = resp.read().decode("utf-8", errors="replace").strip()
    except Exception:
        raw = ""
    if not raw:
        return f"HTTP {resp.status_code} {resp.reason_phrase}"
    try:
        data = json.loads(raw)
        if isinstance(data, dict):
            if isinstance(data.get("detail"), str):
                return data["detail"]
            err = data.get("error")
            if isinstance(err, dict) and err.get("message"):
                return str(err["message"])
    except Exception:
        pass
    return raw[:400]


def call_codex_responses(prompt: str, model: str = "gpt-5.3-codex") -> str:
    """Call ChatGPT Codex backend using the user's OAuth subscription token."""
    creds = _ensure_fresh_token()
    catalog = _fetch_codex_model_catalog(creds)
    lite_map = {m["slug"]: bool(m.get("use_responses_lite")) for m in catalog}
    catalog_slugs = [m["slug"] for m in catalog]

    primary = _normalize_codex_model(model)
    candidates: list[str] = []
    for m in [primary, *catalog_slugs, *CODEX_FALLBACK_MODELS]:
        if m and m not in candidates:
            candidates.append(m)

    instructions_text = "You are a precise JSON generator. Return only valid JSON without extra commentary."
    errors: list[str] = []

    for candidate_model in candidates:
        use_lite = lite_map.get(candidate_model, False) or candidate_model.endswith(("-sol", "-luna", "-terra"))
        headers = _codex_headers(creds, lite=use_lite)
        if use_lite:
            payload: dict[str, Any] = {
                "model": candidate_model,
                "input": [
                    {
                        "type": "message",
                        "role": "developer",
                        "content": [{"type": "input_text", "text": instructions_text}],
                    },
                    {
                        "type": "message",
                        "role": "user",
                        "content": [{"type": "input_text", "text": prompt}],
                    },
                ],
                "parallel_tool_calls": False,
                "store": False,
                "stream": True,
            }
        else:
            payload = {
                "model": candidate_model,
                "instructions": instructions_text,
                "input": [
                    {
                        "type": "message",
                        "role": "user",
                        "content": [{"type": "input_text", "text": prompt}],
                    }
                ],
                "store": False,
                "stream": True,
            }

        chunks: list[str] = []
        with httpx.stream("POST", CODEX_ENDPOINT, headers=headers, json=payload, timeout=90) as resp:
            if resp.status_code >= 400:
                detail = _extract_codex_error_detail(resp)
                errors.append(f"{candidate_model}: HTTP {resp.status_code} {detail}")
                low = detail.lower()
                is_recoverable = resp.status_code in (400, 404) and (
                    "not supported" in low or "model" in low or "not found" in low
                )
                if is_recoverable:
                    continue
                raise RuntimeError("；".join(errors))

            for raw_line in resp.iter_lines():
                if not raw_line or not raw_line.startswith("data:"):
                    continue
                body = raw_line[5:].strip()
                if body == "[DONE]":
                    break
                try:
                    ev = json.loads(body)
                except Exception:
                    continue
                ev_type = ev.get("type", "")
                if ev_type == "response.output_text.delta":
                    chunks.append(ev.get("delta", ""))
                elif ev_type == "response.output_item.done" and not chunks:
                    item = ev.get("item", {})
                    for content in item.get("content", []):
                        if content.get("text"):
                            chunks.append(content["text"])
                elif ev_type == "response.completed" and not chunks:
                    for item in ev.get("response", {}).get("output", []):
                        for content in item.get("content", []):
                            if content.get("text"):
                                chunks.append(content["text"])

        return "".join(chunks).strip()

    raise RuntimeError("；".join(errors) if errors else "ChatGPT OAuth Codex request failed")
