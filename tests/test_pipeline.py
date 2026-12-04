"""Unit tests for AutoCut EDL, rough cut, director storyboard, and SFX mixer."""

from pathlib import Path
import tempfile

from autocut.config import load_config
from autocut.director import create_storyboard
from autocut.rough_cut import build_edl
from autocut.schema import TranscriptSegment, WordTimestamp
from autocut.sfx import generate_ui_sfx


def test_rough_cut_filters_fillers_and_retakes():
    cfg = load_config()
    segs = [
        TranscriptSegment(
            id=1, start=0.2, end=1.0, text="嗯",
            words=[WordTimestamp(word="嗯", start=0.2, end=0.9)],
        ),
        TranscriptSegment(
            id=2, start=1.5, end=3.2, text="今天我们聊聊自动化",
            words=[
                WordTimestamp(word="今天", start=1.5, end=1.9),
                WordTimestamp(word="我们聊聊自动化", start=1.9, end=3.2),
            ],
        ),
        TranscriptSegment(
            id=3, start=4.5, end=7.0, text="今天我们聊聊自动化剪辑的实战流程",
            words=[
                WordTimestamp(word="今天", start=4.5, end=4.9),
                WordTimestamp(word="我们聊聊自动化剪辑的实战流程", start=4.9, end=7.0),
            ],
        ),
        TranscriptSegment(
            id=4, start=7.5, end=10.2, text="第一条规律是0.6秒内出大标题",
            words=[
                WordTimestamp(word="第一条规律是0.6秒内出大标题", start=7.5, end=10.2),
            ],
        ),
    ]
    edl = build_edl("dummy.mp4", segs, duration_src=11.0, width=1920, height=1080, fps=30.0, cfg=cfg)
    kept = [s for s in edl.segments if s.keep]
    # Segment 1 (filler "嗯") and Segment 2 (retake prefix of Segment 3) should be dropped
    assert [s.id for s in kept] == [3, 4]
    assert kept[0].out_start == 0.0
    assert kept[1].out_start > kept[0].out_end
    assert edl.duration_out > 4.0


def test_director_creates_landscape_and_portrait_storyboards():
    cfg = load_config()
    segs = [
        TranscriptSegment(id=1, start=0.0, end=3.5, text="欢迎来到AI自动剪辑实战"),
        TranscriptSegment(id=2, start=3.8, end=7.5, text="第一条规律是开头3秒抓人"),
        TranscriptSegment(id=3, start=7.8, end=11.5, text="我们累计沉淀了140个组件"),
    ]
    edl = build_edl("dummy.mp4", segs, duration_src=12.0, width=1920, height=1080, fps=30.0, cfg=cfg)
    edl.clean_video = "dummy_clean.mp4"

    sb_16_9 = create_storyboard(edl, cfg, aspect="16:9", title_hint="AI 剪辑自由")
    assert sb_16_9.width == 1920 and sb_16_9.height == 1080
    assert sb_16_9.scenes[0].type == "opener_wall"
    assert len(sb_16_9.chapters) >= 2
    assert len(sb_16_9.subtitles) == 3

    sb_9_16 = create_storyboard(edl, cfg, aspect="9:16", title_hint="AI 剪辑自由")
    assert sb_9_16.width == 1080 and sb_9_16.height == 1920


def test_sfx_generation():
    with tempfile.TemporaryDirectory() as tmp:
        bank = generate_ui_sfx(tmp)
        assert set(bank.keys()) == {"pop", "whoosh", "tick", "chime"}
        for p in bank.values():
            assert Path(p).exists() and Path(p).stat().st_size > 1000


def test_mcp_server_registers_tools():
    import asyncio
    from autocut.mcp_server import mcp

    tools = asyncio.run(mcp.list_tools())
    names = {t.name for t in tools}
    assert {
        "prepare_media_for_edit",
        "apply_rough_cut_and_get_timeline",
        "fetch_broll",
        "render_storyboard",
        "auto_run_all",
    }.issubset(names)


def test_ui_server_endpoints():
    from fastapi.testclient import TestClient
    from autocut.ui_server import app

    client = TestClient(app)
    r_home = client.get("/")
    assert r_home.status_code == 200
    assert "AutoCut Studio" in r_home.text

    r_health = client.get("/api/health")
    assert r_health.status_code == 200
    assert r_health.json()["status"] == "ok"

    r_settings = client.get("/api/settings")
    assert r_settings.status_code == 200
    assert "mcp_config" in r_settings.json()
    assert "mcp_clients" in r_settings.json()


def test_mcp_install_writes_json_and_toml(monkeypatch, tmp_path):
    import json
    from fastapi.testclient import TestClient
    import autocut.ui_server as ui

    agy_cfg = tmp_path / "mcp_config.json"
    toml_cfg = tmp_path / "config.toml"
    monkeypatch.setattr(
        ui,
        "_mcp_client_targets",
        lambda: {
            "antigravity": {"label": "Antigravity", "path": agy_cfg, "format": "json"},
            "codex": {"label": "Codex CLI", "path": toml_cfg, "format": "toml"},
        },
    )
    client = TestClient(ui.app)
    resp = client.post("/api/mcp/install", json={"clients": ["antigravity", "codex"]})
    assert resp.status_code == 200
    assert len(resp.json()["installed"]) == 2
    assert "autocut" in json.loads(agy_cfg.read_text())["mcpServers"]
    assert "[mcp_servers.autocut]" in toml_cfg.read_text()


def test_llm_brain_trace_and_auth_endpoints(monkeypatch, tmp_path):
    import json
    from fastapi.testclient import TestClient
    from autocut.llm_brain import call_json_brain
    from autocut.codex_oauth import import_local_codex_cli, get_codex_status, logout_codex
    import autocut.ui_server as ui

    # Test rules fallback trace
    cfg = load_config()
    cfg["director"]["provider"] = "rules"
    parsed, trace = call_json_brain(stage="测试阶段", prompt="hello", cfg=cfg)
    assert parsed is None
    assert trace.provider == "rules_fallback"
    assert trace.status == "fallback"

    # Test Codex CLI auth import + status
    fake_codex = tmp_path / "codex_auth.json"
    fake_store = tmp_path / "stored_auth.json"
    fake_codex.write_text(json.dumps({"tokens": {"access_token": "tok_123", "refresh_token": "ref_456"}}))
    monkeypatch.setattr("autocut.codex_oauth._local_codex_cli_path", lambda: fake_codex)
    monkeypatch.setattr("autocut.codex_oauth._auth_store_path", lambda: fake_store)

    st = import_local_codex_cli()
    assert st["logged_in"] is True
    logout_codex()
    assert get_codex_status()["logged_in"] is False

    # Test /api/auth/status
    client = TestClient(ui.app)
    r_auth = client.get("/api/auth/status")
    assert r_auth.status_code == 200
    assert "brains" in r_auth.json()


def test_codex_oauth_payload_and_model_fallback(monkeypatch):
    import json
    from autocut import codex_oauth

    monkeypatch.setattr(
        codex_oauth,
        "_ensure_fresh_token",
        lambda: {"access_token": "tok_abc", "account_id": "acc_1"},
    )
    monkeypatch.setattr(
        codex_oauth,
        "_fetch_codex_model_catalog",
        lambda creds: [
            {"slug": "gpt-5.3-codex", "use_responses_lite": False},
            {"slug": "gpt-5.6-sol", "use_responses_lite": True},
        ],
    )

    seen_models: list[str] = []
    seen_payloads: list[dict] = []
    seen_headers: list[dict] = []

    class FakeStreamResp:
        def __init__(self, status_code: int, body_bytes: bytes = b"", lines: list[str] | None = None):
            self.status_code = status_code
            self.reason_phrase = "Bad Request" if status_code >= 400 else "OK"
            self._body = body_bytes
            self._lines = lines or []

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self) -> bytes:
            return self._body

        def iter_lines(self):
            return iter(self._lines)

    def fake_stream(method, url, headers=None, json=None, timeout=90):
        seen_models.append(json["model"])
        seen_payloads.append(json)
        seen_headers.append(headers or {})
        if json["model"] == "gpt-5.3-codex":
            return FakeStreamResp(400, body_bytes=b'{"detail":"model gpt-5.3-codex not supported"}')
        return FakeStreamResp(
            200,
            lines=[
                'data: {"type":"response.output_text.delta","delta":"{\\"ok\\": true}"}',
                "data: [DONE]",
            ],
        )

    monkeypatch.setattr(codex_oauth.httpx, "stream", fake_stream)
    out = codex_oauth.call_codex_responses("return json", model="gpt-5.2-codex")
    assert out == '{"ok": true}'
    # Legacy gpt-5.2-codex upgrades to gpt-5.3-codex first, then uses live catalog gpt-5.6-sol (Lite)
    assert seen_models == ["gpt-5.3-codex", "gpt-5.6-sol"]
    assert seen_payloads[0]["input"][0]["content"][0] == {"type": "input_text", "text": "return json"}
    assert seen_headers[1].get("x-openai-internal-codex-responses-lite") == "true"
    assert seen_payloads[1]["input"][0]["role"] == "developer"


def test_find_antigravity_cli_checks_official_windows_dir(monkeypatch, tmp_path):
    from autocut import llm_brain

    monkeypatch.setattr(llm_brain.shutil, "which", lambda _: None)
    monkeypatch.setattr(llm_brain.sys, "platform", "win32")
    local_app = tmp_path / "LocalAppData"
    agy_exe = local_app / "agy" / "bin" / "agy.exe"
    agy_exe.parent.mkdir(parents=True)
    agy_exe.write_text("stub")
    monkeypatch.setenv("LOCALAPPDATA", str(local_app))

    found = llm_brain.find_antigravity_cli()
    assert found == str(agy_exe)


def test_antigravity_cli_uses_isolated_cwd_and_json_mode(monkeypatch):
    import json
    from pathlib import Path
    from types import SimpleNamespace
    from autocut import llm_brain

    monkeypatch.setattr(llm_brain, "find_antigravity_cli", lambda: "agy")
    captured: dict[str, object] = {}

    def fake_run(cmd, **kwargs):
        captured["cmd"] = cmd
        captured["cwd"] = kwargs.get("cwd")
        captured["timeout"] = kwargs.get("timeout")
        return SimpleNamespace(
            returncode=0,
            stdout=json.dumps({"response": '{"keep_ids": [1, 2]}'}),
            stderr="",
        )

    monkeypatch.setattr(llm_brain.subprocess, "run", fake_run)
    parsed, raw = llm_brain._call_antigravity_cli("test prompt")
    assert parsed == {"keep_ids": [1, 2]}
    assert raw == '{"keep_ids": [1, 2]}'
    assert "--mode" in captured["cmd"] and "plan" in captured["cmd"]
    assert "--output-format" in captured["cmd"] and "json" in captured["cmd"]
    assert captured["cwd"] != str(Path.home())
    assert captured["timeout"] == 60


def test_render_stages_assets_inside_writable_bundle_dir(monkeypatch, tmp_path):
    from autocut import render as render_mod
    from autocut.schema import Storyboard

    studio_dir = tmp_path / "studio"
    bundle_src = studio_dir / "dist-bundle"
    bundle_src.mkdir(parents=True)
    (bundle_src / "index.html").write_text("<html></html>")
    (bundle_src / "bundle.js").write_text("console.log(1)")

    speaker_mp4 = tmp_path / "clean_speaker.mp4"
    speaker_mp4.write_bytes(b"mp4bytes")
    audio_wav = tmp_path / "clean.wav"
    audio_wav.write_bytes(b"wavbytes")
    work_dir = tmp_path / "work"
    work_dir.mkdir()
    out_mp4 = tmp_path / "out.mp4"

    monkeypatch.setenv("AUTOCUT_STUDIO_DIR", str(studio_dir))
    monkeypatch.setenv("AUTOCUT_STUDIO_BUNDLE", str(bundle_src))
    monkeypatch.setattr(render_mod, "mix_storyboard_audio", lambda sb, wd, cfg: audio_wav)

    observed: dict[str, object] = {}

    def fake_run(cmd, cwd=None, check=False):
        target_bundle = work_dir / "bundle"
        observed["cmd"] = cmd
        observed["speaker_staged"] = (target_bundle / "public" / "assets" / "speaker.mp4").exists()
        observed["audio_staged"] = (target_bundle / "public" / "assets" / "master_audio.wav").exists()

    monkeypatch.setattr(render_mod.subprocess, "run", fake_run)

    sb = Storyboard(
        title="Test Show",
        width=1920,
        height=1080,
        duration_sec=5.0,
        speaker_src=str(speaker_mp4),
        audio_src=str(audio_wav),
        scenes=[],
        chapters=[],
        subtitles=[],
    )
    render_mod.render_with_remotion(sb, out_mp4, work_dir, load_config())

    assert observed["speaker_staged"] is True
    assert observed["audio_staged"] is True
    assert str((work_dir / "bundle").resolve()) in observed["cmd"]
    # Temporary writable bundle directory is cleaned up after render
    assert not (work_dir / "bundle").exists()






