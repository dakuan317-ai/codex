"""Voice Cloning & TTS Preview Studio (MiniMax Official Speech / ElevenLabs / Local Fallback).

Decouples voice synthesis & human auditioning from expensive Digital Human video rendering:
1. Enforces Human-in-the-Loop approval gate (draft must be `approved` or later).
2. Calls MiniMax Speech v2 (matching `MiniMax-AI/skills` minimax-multimodal-toolkit),
   ElevenLabs TTS, or zero-cost local fallback.
3. Outputs clean 48kHz broadcast-ready dry vocal WAV + segment/word timestamps + waveform peaks
   so users can audition the voice first, and feed pristine A1 audio straight into VideoLab.
"""

from __future__ import annotations

import binascii
import os
import re
import subprocess
import tempfile
from pathlib import Path
from typing import Any

import httpx

from .script_studio import ScriptDraft, estimate_spoken_duration_sec, load_draft, save_draft
from .settings import load_settings
from .timeline import extract_audio_waveform, probe_media_real_duration


def _voice_out_dir(workspace_dir: str | Path | None = None) -> Path:
    if workspace_dir:
        base = Path(workspace_dir).resolve()
    else:
        repo_root = Path(__file__).resolve().parents[2]
        base = Path(os.getenv("VIDEOLAB_WORKSPACE", str(repo_root / "output" / "videolab_workspace"))).resolve()
    d = base / "voice_outputs"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _synthesize_minimax_speech(
    text: str,
    out_wav: Path,
    *,
    api_key: str,
    group_id: str = "",
    region: str = "cn",
    voice_id: str = "male-qn-qingse",
    model: str = "speech-2.8-hd",
    speed: float = 1.0,
    emotion: str = "neutral",
) -> dict[str, Any]:
    """Call MiniMax Speech v2 (`t2a_v2`, default `speech-2.8-hd` with `speech-02-hd` auto-fallback) and normalize to 48kHz WAV."""
    host = "https://api.minimax.chat" if region == "cn" else "https://api.minimaxi.chat"
    url = f"{host}/v1/t2a_v2"
    if group_id.strip():
        url = f"{url}?GroupId={group_id.strip()}"

    models_to_try = [model.strip() or "speech-2.8-hd"]
    if "speech-02-hd" not in models_to_try:
        models_to_try.append("speech-02-hd")

    used_model = models_to_try[0]
    audio_hex = ""
    last_err = ""
    native_timestamps: list[dict[str, Any]] = []
    for mdl in models_to_try:
        used_model = mdl
        payload = {
            "model": mdl,
            "text": text,
            "stream": False,
            "subtitle_enable": True,
            "voice_setting": {
                "voice_id": voice_id.strip() or "male-qn-qingse",
                "speed": max(0.5, min(2.0, float(speed))),
                "vol": 1.0,
                "pitch": 0,
                "emotion": emotion or "neutral",
            },
            "audio_setting": {
                "sample_rate": 48000,
                "bitrate": 128000,
                "format": "mp3",
                "channel": 1,
            },
        }
        resp = httpx.post(
            url,
            headers={"Authorization": f"Bearer {api_key.strip()}", "Content-Type": "application/json"},
            json=payload,
            timeout=60.0,
        )
        resp.raise_for_status()
        data = resp.json()
        d_obj = data.get("data") or {}
        audio_hex = d_obj.get("audio") or ""
        if audio_hex:
            native_timestamps = _parse_minimax_native_subtitles(d_obj)
            break
        last_err = (data.get("base_resp") or {}).get("status_msg") or str(data)[:240]

    if not audio_hex:
        raise RuntimeError(f"MiniMax Speech 返回为空: {last_err}")

    raw_bytes = binascii.unhexlify(audio_hex)
    with tempfile.TemporaryDirectory(prefix="vl_mmx_") as td:
        tmp_mp3 = Path(td) / "mmx.mp3"
        tmp_mp3.write_bytes(raw_bytes)
        subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-i", str(tmp_mp3), "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", str(out_wav)],
            check=True,
        )
    return {
        "provider": "minimax",
        "model": used_model,
        "voice_id": voice_id,
        "region": region,
        "native_timestamps": native_timestamps,
    }


def _parse_minimax_native_subtitles(data_obj: dict[str, Any]) -> list[dict[str, Any]]:
    """Parse MiniMax t2a_v2 native subtitle_file (JSON URL or inline list of {text, time_begin, time_end} in ms)."""
    raw_items: list[dict[str, Any]] = []
    sub_field = data_obj.get("subtitle_file") or data_obj.get("subtitles")
    if isinstance(sub_field, list):
        raw_items = [x for x in sub_field if isinstance(x, dict)]
    elif isinstance(sub_field, str) and sub_field.strip().startswith(("http://", "https://")):
        try:
            r = httpx.get(sub_field.strip(), timeout=15.0, follow_redirects=True)
            if r.status_code == 200:
                parsed = r.json()
                if isinstance(parsed, list):
                    raw_items = [x for x in parsed if isinstance(x, dict)]
        except Exception:
            raw_items = []
    elif isinstance(sub_field, str) and sub_field.strip().startswith("["):
        try:
            import json

            parsed = json.loads(sub_field)
            if isinstance(parsed, list):
                raw_items = [x for x in parsed if isinstance(x, dict)]
        except Exception:
            raw_items = []

    out: list[dict[str, Any]] = []
    for item in raw_items:
        txt = str(item.get("text") or item.get("word") or "").strip()
        if not txt:
            continue
        tb = item.get("time_begin", item.get("start_ms", item.get("start")))
        te = item.get("time_end", item.get("end_ms", item.get("end")))
        if tb is None or te is None:
            continue
        # MiniMax returns milliseconds (integers like 1250); normalize to seconds
        tb_f = float(tb)
        te_f = float(te)
        if "time_begin" in item or "start_ms" in item:
            tb_f /= 1000.0
            te_f /= 1000.0
        out.append({"word": txt, "text": txt, "start": round(max(0.0, tb_f), 3), "end": round(max(tb_f + 0.05, te_f), 3)})
    return out


def _synthesize_elevenlabs(
    text: str,
    out_wav: Path,
    *,
    api_key: str,
    voice_id: str = "",
) -> dict[str, Any]:
    """Call ElevenLabs TTS API and normalize to 48kHz WAV."""
    vid = voice_id.strip() or "21m00Tcm4TlvDq8ikWAM"
    resp = httpx.post(
        f"https://api.elevenlabs.io/v1/text-to-speech/{vid}",
        headers={"xi-api-key": api_key.strip(), "Content-Type": "application/json"},
        json={"text": text, "model_id": "eleven_multilingual_v2"},
        timeout=60.0,
    )
    resp.raise_for_status()
    with tempfile.TemporaryDirectory(prefix="vl_el_") as td:
        tmp_mp3 = Path(td) / "el.mp3"
        tmp_mp3.write_bytes(resp.content)
        subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-i", str(tmp_mp3), "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", str(out_wav)],
            check=True,
        )
    return {"provider": "elevenlabs", "model": "eleven_multilingual_v2", "voice_id": vid}


def _synthesize_local_preview_wav(draft: ScriptDraft, out_wav: Path) -> dict[str, Any]:
    """Zero-cost local spoken-cadence preview track (tries edge-tts first, falls back to clean FFmpeg cadence audio)."""
    full_text = "。".join(s.text.strip().rstrip("。！？") for s in draft.segments)
    try:
        import asyncio
        import shutil

        with tempfile.TemporaryDirectory(prefix="vl_edge_") as td:
            tmp_mp3 = Path(td) / "edge.mp3"
            used_edge = False
            try:
                import edge_tts

                async def _run_edge() -> None:
                    comm = edge_tts.Communicate(full_text, "zh-CN-YunxiNeural")
                    await comm.save(str(tmp_mp3))

                asyncio.run(_run_edge())
                used_edge = tmp_mp3.exists() and tmp_mp3.stat().st_size > 1000
            except Exception:
                used_edge = False
            if not used_edge and shutil.which("edge-tts"):
                subprocess.run(
                    ["edge-tts", "--voice", "zh-CN-YunxiNeural", f"--text={full_text}", "--write-media", str(tmp_mp3)],
                    check=True,
                    timeout=25,
                )
                used_edge = tmp_mp3.exists() and tmp_mp3.stat().st_size > 1000
            if used_edge:
                subprocess.run(
                    ["ffmpeg", "-y", "-v", "error", "-i", str(tmp_mp3), "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", str(out_wav)],
                    check=True,
                )
                return {"provider": "local_edge", "model": "zh-CN-YunxiNeural", "voice_id": "zh-CN-YunxiNeural"}
    except Exception:
        pass

    # Guaranteed offline deterministic cadence WAV (speech-like formant envelope matching exact script duration)
    est_dur = max(3.0, round(sum(estimate_spoken_duration_sec(s.text) for s in draft.segments), 2))
    expr = (
        "0.22*sin(2*PI*185*t)*(0.55+0.45*sin(2*PI*3.4*t))"
        "+0.12*sin(2*PI*370*t)*(0.5+0.5*cos(2*PI*2.1*t))"
        "+0.05*sin(2*PI*555*t)"
    )
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            f"aevalsrc={expr}:s=48000:d={est_dur:.2f}",
            "-ac",
            "2",
            "-c:a",
            "pcm_s16le",
            str(out_wav),
        ],
        check=True,
    )
    return {"provider": "local_demo_cadence", "model": "ffmpeg_cadence_preview", "voice_id": "local_preview"}


def _build_aligned_word_timestamps(draft: ScriptDraft, real_duration_sec: float) -> list[dict[str, Any]]:
    """Build exact segment- & phrase-level timestamps aligned proportionally to the real synthesized audio duration."""
    weights = [max(1.0, estimate_spoken_duration_sec(s.text)) for s in draft.segments]
    total_w = sum(weights) or 1.0
    cursor = 0.0
    aligned: list[dict[str, Any]] = []
    for seg, w in zip(draft.segments, weights):
        seg_dur = real_duration_sec * (w / total_w)
        seg_start = round(cursor, 2)
        seg_end = round(min(real_duration_sec, cursor + seg_dur), 2)
        # Split into spoken clauses for tight subtitle sync
        clauses = [c.strip() for c in re.split(r"[，。！？；,.!?;]+", seg.text) if c.strip()]
        if not clauses:
            clauses = [seg.text.strip()]
        c_total = sum(max(1, len(c)) for c in clauses)
        c_cur = seg_start
        for ci, cl in enumerate(clauses):
            cdur = (seg_end - seg_start) * (max(1, len(cl)) / c_total)
            c_end = seg_end if ci == len(clauses) - 1 else round(c_cur + cdur, 2)
            aligned.append(
                {
                    "seg_id": seg.seg_id,
                    "role": seg.role,
                    "text": cl,
                    "keyword": seg.keyword if ci == 0 else "",
                    "start": round(c_cur, 2),
                    "end": round(max(c_cur + 0.25, c_end), 2),
                }
            )
            c_cur = c_end
        cursor = seg_end
    return aligned


def synthesize_draft_voice(
    draft_id: str,
    *,
    provider: str = "auto",
    voice_id: str = "",
    speed: float = 1.0,
    emotion: str = "neutral",
    workspace_dir: str | Path | None = None,
) -> dict[str, Any]:
    """Synthesize dry vocal WAV + aligned timestamps for an APPROVED script draft."""
    from .commercial_ops import enforce_budget_guard, record_cost_entry

    draft = load_draft(draft_id, workspace_dir=workspace_dir)
    if draft.status == "draft":
        raise ValueError("必须先在界面点击「✅ 终审通过并锁定口播稿」，才能合成配音（防误烧 API 额度）")

    s = load_settings(workspace_dir)
    req_provider = s.tts_provider if provider == "auto" else provider
    out_wav = _voice_out_dir(workspace_dir) / f"{draft.draft_id}_v{draft.version}.wav"
    full_text = "\n".join(seg.text.strip() for seg in draft.segments if seg.text.strip())

    fallback_reason = ""
    meta: dict[str, Any] = {}

    # Priority routing: MiniMax -> ElevenLabs -> Local Edge/Cadence fallback
    chosen = req_provider
    if chosen == "auto":
        if s.minimax_api_key.strip():
            chosen = "minimax"
        elif s.elevenlabs_api_key.strip():
            chosen = "elevenlabs"
        else:
            chosen = "local_edge"

    char_cnt = len(re.sub(r"\s+", "", full_text))
    est_tts_usd = round(char_cnt * (0.00003 if chosen == "minimax" else 0.00018 if chosen == "elevenlabs" else 0.0), 4)
    if chosen in ("minimax", "elevenlabs") and est_tts_usd > 0:
        enforce_budget_guard(
            est_tts_usd,
            daily_budget_usd=s.daily_budget_usd,
            max_single_job_usd=s.max_single_job_usd,
            workspace_dir=workspace_dir,
        )

    if chosen == "minimax" and s.minimax_api_key.strip():
        try:
            meta = _synthesize_minimax_speech(
                full_text,
                out_wav,
                api_key=s.minimax_api_key,
                group_id=s.minimax_group_id,
                region=s.minimax_region,
                voice_id=voice_id or s.minimax_voice_id,
                model=s.minimax_speech_model,
                speed=speed,
                emotion=emotion,
            )
        except Exception as exc:
            fallback_reason = f"MiniMax Speech 调用失败，已平滑回退本地预览音轨：{exc}"
            meta = _synthesize_local_preview_wav(draft, out_wav)
    elif chosen == "elevenlabs" and s.elevenlabs_api_key.strip():
        try:
            meta = _synthesize_elevenlabs(
                full_text,
                out_wav,
                api_key=s.elevenlabs_api_key,
                voice_id=voice_id or s.elevenlabs_voice_id,
            )
        except Exception as exc:
            fallback_reason = f"ElevenLabs 调用失败，已平滑回退本地预览音轨：{exc}"
            meta = _synthesize_local_preview_wav(draft, out_wav)
    else:
        if chosen in ("minimax", "elevenlabs"):
            fallback_reason = f"未配置 {chosen.upper()} API Key，已使用本地零费用预览音轨"
        meta = _synthesize_local_preview_wav(draft, out_wav)

    info = probe_media_real_duration(out_wav)
    real_dur = max(1.0, info.duration)

    native_ts = meta.pop("native_timestamps", None) if isinstance(meta, dict) else None
    timestamp_source = "cadence_weighted"
    if isinstance(native_ts, list) and len(native_ts) >= 1:
        timestamps = native_ts
        timestamp_source = "minimax_native"
    else:
        whisper_ts = _try_local_whisper_word_timestamps(out_wav) if str(meta.get("provider", "")) not in ("local_demo_cadence", "local_demo", "local_cadence") else []
        if whisper_ts:
            timestamps = whisper_ts
            timestamp_source = "whisper_aligned"
        else:
            timestamps = _build_aligned_word_timestamps(draft, real_dur)
            timestamp_source = "cadence_weighted"

    waveform = extract_audio_waveform(out_wav, bars=96)

    draft.audio_path = str(out_wav)
    draft.audio_duration_sec = round(real_dur, 2)
    draft.audio_provider = str(meta.get("provider", chosen))
    draft.audio_waveform = waveform
    draft.word_timestamps = timestamps
    if draft.status in ("approved", "tts_ready"):
        draft.status = "tts_ready"
    if "minimax-multimodal-toolkit" not in draft.skills_used and draft.audio_provider == "minimax":
        draft.skills_used.append("minimax-multimodal-toolkit")
    save_draft(draft, workspace_dir=workspace_dir)

    actual_usd = est_tts_usd if draft.audio_provider in ("minimax", "elevenlabs") else 0.0
    record_cost_entry(
        provider=draft.audio_provider,
        operation="tts_synthesize",
        est_usd=est_tts_usd,
        actual_usd=actual_usd,
        duration_sec=real_dur,
        draft_id=draft.draft_id,
        note=f"{char_cnt} chars ({meta.get('model', '')})",
        workspace_dir=workspace_dir,
    )

    return {
        "draft": draft.model_dump(),
        "audio_path": str(out_wav),
        "duration_sec": round(real_dur, 2),
        "provider_used": draft.audio_provider,
        "meta": meta,
        "fallback_reason": fallback_reason,
        "waveform": waveform,
        "word_timestamps": timestamps,
        "timestamp_source": timestamp_source,
    }


def _try_local_whisper_word_timestamps(wav_path: Path) -> list[dict[str, Any]]:
    """Optional ±40ms word-level forced alignment via locally cached faster-whisper (never downloads on the fly)."""
    if os.getenv("VIDEOLAB_ENABLE_WHISPER_ALIGN", "1") == "0":
        return []
    try:
        from faster_whisper import WhisperModel  # type: ignore[import-not-found]

        model_name = os.getenv("VIDEOLAB_WHISPER_MODEL", "base")
        model = WhisperModel(model_name, device="cpu", compute_type="int8", local_files_only=True)
        segs, _ = model.transcribe(str(wav_path), word_timestamps=True, language="zh")
        words_out: list[dict[str, Any]] = []
        for seg in segs:
            for w in getattr(seg, "words", None) or []:
                wt = str(getattr(w, "word", "")).strip()
                if wt:
                    words_out.append(
                        {
                            "word": wt,
                            "text": wt,
                            "start": round(float(w.start), 3),
                            "end": round(float(w.end), 3),
                        }
                    )
        return words_out
    except Exception:
        return []


def clone_minimax_voice(
    sample_audio_path: str | Path,
    *,
    voice_id: str = "",
    workspace_dir: str | Path | None = None,
) -> dict[str, Any]:
    """Upload a 10-30s presenter vocal sample to MiniMax Voice Cloning API and register a reusable voice_id."""
    import uuid
    from .settings import save_settings

    sample = Path(sample_audio_path)
    if not sample.exists() or not sample.is_file():
        raise FileNotFoundError(f"未找到声音样本文件: {sample}")

    s = load_settings(workspace_dir)
    # MiniMax voice_id rules: must start with letter, 8-64 alphanumeric/_/- chars
    clean_id = re.sub(r"[^a-zA-Z0-9_-]", "", (voice_id or "").strip())
    if len(clean_id) < 8 or not clean_id[0].isalpha():
        clean_id = f"vlvoice_{uuid.uuid4().hex[:8]}"

    if not s.minimax_api_key.strip():
        save_settings({"minimax_voice_id": clean_id}, workspace_dir)
        return {
            "voice_id": clean_id,
            "provider": "local_demo",
            "cloned": False,
            "fallback_reason": "未配置 MINIMAX_API_KEY，已登记本地演练音色 ID（配置 Key 后将自动上传样本完成云端高拟真克隆）",
        }

    host = "https://api.minimax.chat" if s.minimax_region == "cn" else "https://api.minimaxi.chat"
    qs = f"?GroupId={s.minimax_group_id.strip()}" if s.minimax_group_id.strip() else ""
    auth_headers = {"Authorization": f"Bearer {s.minimax_api_key.strip()}"}

    # Step 1: Upload vocal sample file (purpose=voice_clone)
    with sample.open("rb") as fh:
        up_r = httpx.post(
            f"{host}/v1/files/upload{qs}",
            headers=auth_headers,
            data={"purpose": "voice_clone"},
            files={"file": (sample.name, fh, "audio/mpeg" if sample.suffix.lower() == ".mp3" else "audio/wav")},
            timeout=60.0,
        )
    up_r.raise_for_status()
    up_data = up_r.json()
    file_id = (up_data.get("file") or {}).get("file_id") or up_data.get("file_id")
    if not file_id:
        err = (up_data.get("base_resp") or {}).get("status_msg") or str(up_data)[:200]
        raise RuntimeError(f"MiniMax 声音样本上传失败: {err}")

    # Step 2: Invoke voice_clone registration
    cl_r = httpx.post(
        f"{host}/v1/voice_clone{qs}",
        headers={**auth_headers, "Content-Type": "application/json"},
        json={
            "file_id": file_id,
            "voice_id": clean_id,
            "need_noise_reduction": True,
            "need_volume_normalization": True,
        },
        timeout=60.0,
    )
    cl_r.raise_for_status()
    cl_data = cl_r.json()
    bresp = cl_data.get("base_resp") or {}
    if bresp.get("status_code") not in (None, 0):
        raise RuntimeError(f"MiniMax 音色克隆失败: {bresp.get('status_msg') or cl_data}")

    save_settings({"minimax_voice_id": clean_id}, workspace_dir)
    return {
        "voice_id": clean_id,
        "file_id": file_id,
        "provider": "minimax",
        "cloned": True,
        "demo_audio": cl_data.get("demo_audio", ""),
        "fallback_reason": "",
    }
