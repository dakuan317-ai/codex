"""Render Bridge for VideoLabStoryboard -> Remotion MP4 + Pro Sound Skill + Auto Visual QA."""

from __future__ import annotations

import hashlib
import os
import platform
import re
import shutil
import subprocess

_SUBPROC_FLAGS = getattr(subprocess, 'CREATE_NO_WINDOW', 0) if os.name == 'nt' else 0
import threading
from pathlib import Path
from typing import Any, Callable

from .audio_fx import enhance_voice_broadcast, mix_events_audio
from .schema import VideoLabStoryboard, VisualQAReport
from .visual_qa import audit_storyboard_video

_BUNDLE_LOCK = threading.Lock()
_HW_PROBE_CACHE: dict[str, Any] | None = None


def _resolve_studio_dir() -> Path:
    env_dir = os.getenv("VIDEOLAB_STUDIO_DIR", "") or os.getenv("AUTOCUT_STUDIO_DIR", "")
    if env_dir.strip() and Path(env_dir.strip()).exists():
        return Path(env_dir.strip())
    return Path(__file__).resolve().parents[2] / "studio"


def _detect_system_ram_gb() -> float:
    try:
        sys_name = platform.system()
        if sys_name == "Linux" and Path("/proc/meminfo").exists():
            for line in Path("/proc/meminfo").read_text(encoding="utf-8").splitlines():
                if line.startswith("MemTotal:"):
                    kb = int(line.split()[1])
                    return round(kb / (1024 * 1024), 2)
        elif sys_name == "Darwin":
            res = subprocess.run(["sysctl", "-n", "hw.memsize"], capture_output=True, text=True, timeout=2)
            if res.returncode == 0 and res.stdout.strip().isdigit():
                return round(int(res.stdout.strip()) / (1024**3), 2)
        elif sys_name == "Windows":
            import ctypes

            class _MemStat(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_ulong),
                    ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong),
                    ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong),
                    ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong),
                    ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]

            st = _MemStat()
            st.dwLength = ctypes.sizeof(_MemStat)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(st)):  # type: ignore[attr-defined]
                return round(st.ullTotalPhys / (1024**3), 2)
    except Exception:
        pass
    return 8.0


def _probe_raw_hardware() -> dict[str, Any]:
    global _HW_PROBE_CACHE
    if _HW_PROBE_CACHE is not None:
        return dict(_HW_PROBE_CACHE)

    cpu_count = os.cpu_count() or 2
    ram_gb = _detect_system_ram_gb()
    gpu_name = ""
    vram_mb = 0
    has_gpu = False

    nvsmi = shutil.which("nvidia-smi")
    if nvsmi:
        try:
            r = subprocess.run(
                [nvsmi, "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"],
                capture_output=True,
                text=True,
                timeout=2,
            )
            if r.returncode == 0 and r.stdout.strip():
                first = r.stdout.strip().splitlines()[0]
                parts = [p.strip() for p in first.split(",")]
                if parts:
                    gpu_name = parts[0]
                    has_gpu = True
                if len(parts) >= 2 and parts[1].isdigit():
                    vram_mb = int(parts[1])
        except Exception:
            pass

    if not has_gpu and platform.system() == "Darwin" and platform.machine() == "arm64":
        has_gpu = True
        gpu_name = "Apple Silicon GPU"
        vram_mb = int(ram_gb * 1024 * 0.6)

    _HW_PROBE_CACHE = {
        "cpu_count": cpu_count,
        "ram_gb": ram_gb,
        "has_gpu": has_gpu,
        "gpu_name": gpu_name,
        "vram_mb": vram_mb,
        "system": platform.system(),
    }
    return dict(_HW_PROBE_CACHE)


def detect_render_hardware(
    quality_preset: str = "commercial",
    *,
    override_probe: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Compute safe Remotion render concurrency, GL backend, and HW video encoder settings.
    Tuned for both CPU-only servers and mid-range 6GB VRAM GPUs (e.g. GTX 1660 Ti Turing NVENC):
    never exhausts 6GB VRAM or 8GB RAM while unlocking full GPU rasterization + NVENC when present.
    """
    hw = dict(override_probe) if override_probe is not None else _probe_raw_hardware()
    cpu_count = max(1, int(hw.get("cpu_count", 2)))
    ram_gb = float(hw.get("ram_gb", 8.0))
    has_gpu = bool(hw.get("has_gpu", False))
    vram_mb = int(hw.get("vram_mb", 0))
    sys_name = str(hw.get("system", platform.system()))

    # Dual RAM + VRAM + CPU guardrails (prevents OOM on 8GB RAM or 6GB VRAM cards like GTX 1660 Ti)
    ram_cap = 2 if ram_gb < 10.0 else (3 if ram_gb < 18.0 else 4)
    if has_gpu and vram_mb > 0:
        vram_cap = 2 if vram_mb <= 4500 else (3 if vram_mb <= 7000 else 4)
    else:
        vram_cap = 4
    cpu_cap = 2 if cpu_count <= 2 else min(4, max(2, cpu_count // 2))
    concurrency = max(1, min(ram_cap, vram_cap, cpu_cap))

    env_conc = os.getenv("VIDEOLAB_RENDER_CONCURRENCY", "").strip()
    if env_conc.isdigit() and int(env_conc) >= 1:
        concurrency = min(8, int(env_conc))

    env_gl = os.getenv("VIDEOLAB_RENDER_GL", "").strip()
    if env_gl:
        gl = env_gl
    elif has_gpu:
        if sys_name in ("Windows", "Darwin"):
            gl = "angle"
        else:
            gl = "angle-egl" if (Path("/dev/nvidia0").exists() or Path("/dev/dri").exists()) else "auto"
    else:
        gl = "auto"

    env_hw = os.getenv("VIDEOLAB_HW_ACCEL", "").strip()
    if env_hw in ("if-possible", "disable", "required"):
        hw_accel = env_hw
    elif has_gpu:
        hw_accel = "if-possible"
    else:
        hw_accel = "disable"

    return {
        "cpu_count": cpu_count,
        "ram_gb": ram_gb,
        "has_gpu": has_gpu,
        "gpu_name": hw.get("gpu_name", ""),
        "vram_mb": vram_mb,
        "concurrency": concurrency,
        "gl": gl,
        "hardware_acceleration": hw_accel,
        "quality_preset": quality_preset,
    }


def _compute_studio_src_fingerprint(studio_dir: Path) -> str:
    h = hashlib.sha1()
    src_dir = studio_dir / "src"
    if src_dir.exists():
        for p in sorted(src_dir.rglob("*")):
            if p.is_file() and p.suffix in (".ts", ".tsx", ".css", ".json"):
                st = p.stat()
                h.update(f"{p.relative_to(studio_dir)}:{st.st_mtime_ns}:{st.st_size}\n".encode("utf-8"))
    pub_dir = studio_dir / "public"
    if pub_dir.exists():
        for p in sorted(pub_dir.iterdir()):
            # Include static studio assets like grain_256.png while skipping transient per-run public/assets/
            if p.is_file():
                st = p.stat()
                h.update(f"{p.relative_to(studio_dir)}:{st.st_mtime_ns}:{st.st_size}\n".encode("utf-8"))
    pkg = studio_dir / "package.json"
    if pkg.exists():
        st = pkg.stat()
        h.update(f"package.json:{st.st_mtime_ns}:{st.st_size}\n".encode("utf-8"))
    return h.hexdigest()


def _resolve_node_bin() -> str | None:
    env_node = os.getenv("VIDEOLAB_NODE_PATH", "").strip() or os.getenv("AUTOCUT_NODE_PATH", "").strip()
    if env_node and Path(env_node).exists():
        return env_node
    return shutil.which("node")


def _resolve_browser_executable(studio_dir: Path) -> str | None:
    """Resolve browser executable for Remotion on Linux/macOS/Windows without requiring Google downloads.
    1. Explicit VIDEOLAB_CHROMIUM_PATH / AUTOCUT_CHROMIUM_PATH override.
    2. If Remotion's pre-bundled chrome-headless-shell is present under studio/node_modules/.remotion,
       return None so Remotion uses its own bundled offline headless shell directly.
    3. Otherwise probe PATH and standard Windows Chrome/Edge install paths (every Win10/11 PC has Edge).
    """
    explicit = os.getenv("VIDEOLAB_CHROMIUM_PATH", "").strip() or os.getenv("AUTOCUT_CHROMIUM_PATH", "").strip()
    if explicit and Path(explicit).is_file():
        return explicit

    remotion_browser_dir = studio_dir / "node_modules" / ".remotion"
    if remotion_browser_dir.exists():
        for exe_name in ("chrome-headless-shell.exe", "chrome-headless-shell"):
            if any(p.is_file() for p in remotion_browser_dir.rglob(exe_name)):
                return None

    for candidate in ("google-chrome", "chromium", "chrome", "msedge"):
        found = shutil.which(candidate)
        if found and Path(found).is_file():
            return found

    if os.name == "nt":
        win_roots = [
            os.getenv("PROGRAMFILES", r"C:\Program Files"),
            os.getenv("PROGRAMFILES(X86)", r"C:\Program Files (x86)"),
            os.getenv("LOCALAPPDATA", ""),
        ]
        rel_candidates = (
            r"Google\Chrome\Application\chrome.exe",
            r"Microsoft\Edge\Application\msedge.exe",
            r"Chromium\Application\chrome.exe",
        )
        for root in win_roots:
            if not root:
                continue
            for rel in rel_candidates:
                p = Path(root) / rel
                if p.is_file():
                    return str(p)
    return None


def _sync_prebuilt_bundle_to_writable(prebuilt: Path, writable_dir: Path) -> Path:
    """Copy read-only pre-built Remotion bundle (e.g. under C:\\Program Files) once into writable AppData
    so per-run public/assets/run_xxx staging never hits Windows Access Denied errors.
    """
    sig_parts = []
    for rel in ("index.html", "bundle.js", "public/grain_256.png"):
        p = prebuilt / rel
        if p.exists():
            st = p.stat()
            sig_parts.append(f"{rel}:{st.st_mtime_ns}:{st.st_size}")
    sig = hashlib.sha1("\n".join(sig_parts).encode("utf-8")).hexdigest()
    marker = writable_dir / ".prebuilt_sig"
    if (writable_dir / "index.html").exists() and marker.exists():
        if marker.read_text(encoding="utf-8").strip() == sig:
            (writable_dir / "public" / "assets").mkdir(parents=True, exist_ok=True)
            return writable_dir
    # Stage into a versioned writable directory first so active Windows file locks never break sync
    target = writable_dir
    if target.exists():
        try:
            shutil.rmtree(target)
        except OSError:
            # Windows file lock on old bundle: use fresh versioned sibling dir instead of falling back to read-only Program Files!
            target = writable_dir.with_name(f"{writable_dir.name}_{sig[:8]}")
            if (target / "index.html").exists() and (target / ".prebuilt_sig").exists():
                (target / "public" / "assets").mkdir(parents=True, exist_ok=True)
                return target
            shutil.rmtree(target, ignore_errors=True)
    shutil.copytree(prebuilt, target)
    (target / "public" / "assets").mkdir(parents=True, exist_ok=True)
    (target / ".prebuilt_sig").write_text(sig, encoding="utf-8")
    return target


def _get_or_build_studio_bundle(studio_dir: Path, base_cmd: list[str]) -> Path | None:
    """Cache pre-built Remotion Webpack bundle keyed by studio/src/ fingerprint,
    or sync packaged read-only VIDEOLAB_STUDIO_BUNDLE into a writable AppData directory on Windows.
    """
    import tempfile

    if os.getenv("VIDEOLAB_DISABLE_BUNDLE_CACHE", "").strip() == "1":
        return None

    env_bundle = os.getenv("VIDEOLAB_STUDIO_BUNDLE", "").strip() or os.getenv("AUTOCUT_STUDIO_BUNDLE", "").strip()
    writable_override = os.getenv("VIDEOLAB_WRITABLE_BUNDLE_DIR", "").strip()
    with _BUNDLE_LOCK:
        if env_bundle:
            prebuilt = Path(env_bundle)
            if (prebuilt / "index.html").exists():
                target_writable = (
                    Path(writable_override)
                    if writable_override
                    else Path(tempfile.gettempdir()) / "videolab_studio_bundle"
                )
                return _sync_prebuilt_bundle_to_writable(prebuilt, target_writable)

        bundle_dir = studio_dir / "dist-bundle"
        hash_file = bundle_dir / ".src_hash"
        fp = _compute_studio_src_fingerprint(studio_dir)
        try:
            if (bundle_dir / "index.html").exists() and hash_file.exists():
                if hash_file.read_text(encoding="utf-8").strip() == fp:
                    if writable_override:
                        return _sync_prebuilt_bundle_to_writable(bundle_dir, Path(writable_override))
                    return bundle_dir
            # Build into a fresh staging directory first so a failed build NEVER leaves a broken or stale bundle
            staging_dir = studio_dir / f".dist-bundle-staging-{uuid.uuid4().hex[:6]}"
            try:
                subprocess.run(
                    [*base_cmd, "bundle", "src/index.ts", "--out-dir", str(staging_dir), "--bundle-cache", "--quiet"],
                    cwd=str(studio_dir),
                    check=True,
                    capture_output=True,
                )
                if (staging_dir / "index.html").exists():
                    (staging_dir / ".src_hash").write_text(fp, encoding="utf-8")
                    # Preserve any active per-run staged assets in existing bundle_dir/public/assets
                    existing_assets = bundle_dir / "public" / "assets"
                    if existing_assets.exists():
                        (staging_dir / "public" / "assets").mkdir(parents=True, exist_ok=True)
                        for child in existing_assets.iterdir():
                            dest_child = staging_dir / "public" / "assets" / child.name
                            if not dest_child.exists():
                                try:
                                    shutil.copytree(child, dest_child) if child.is_dir() else shutil.copy2(child, dest_child)
                                except OSError:
                                    pass
                    if bundle_dir.exists():
                        try:
                            shutil.rmtree(bundle_dir)
                            staging_dir.rename(bundle_dir)
                        except OSError:
                            # If Windows locked old bundle_dir, serve directly from staging_dir
                            bundle_dir = staging_dir
                    else:
                        staging_dir.rename(bundle_dir)
                    if writable_override:
                        return _sync_prebuilt_bundle_to_writable(bundle_dir, Path(writable_override))
                    return bundle_dir
            finally:
                if staging_dir.exists() and staging_dir != bundle_dir:
                    shutil.rmtree(staging_dir, ignore_errors=True)
        except Exception:
            # Never return a stale/mismatched bundle on failed rebuild — let Remotion render from src/index.ts cleanly
            return None
    return None


def _stage_file(src: str | Path, dest_dir: Path, stem: str, prefix: str = "assets") -> str:
    p = Path(src)
    dest_dir.mkdir(parents=True, exist_ok=True)
    name = f"{stem}{p.suffix}"
    dest = dest_dir / name
    if dest.exists():
        try:
            dest.unlink()
        except OSError:
            pass
    try:
        # Instant zero-copy hardlink when on the same drive/filesystem (saves copying hundreds of MB on every still preview!)
        os.link(p, dest)
    except OSError:
        shutil.copy2(p, dest)
    return f"{prefix.rstrip('/')}/{name}"


def _ensure_studio_tsconfig(studio_dir: Path) -> Path:
    """Defense-in-depth: Remotion CLI fails in 1s if tsconfig.json is missing from the studio directory."""
    tsc_json = studio_dir / "tsconfig.json"
    if studio_dir.exists() and not tsc_json.exists():
        try:
            tsc_json.write_text(
                '{\n  "compilerOptions": {\n    "target": "ES2022",\n    "module": "commonjs",\n    "jsx": "react-jsx",\n    "strict": false,\n    "esModuleInterop": true,\n    "skipLibCheck": true\n  }\n}\n',
                encoding="utf-8",
            )
        except OSError:
            pass
    return tsc_json


def _stage_storyboard_assets(
    storyboard: VideoLabStoryboard,
    public_assets: Path,
    asset_prefix: str,
    work_dir: Path,
    *,
    master_wav: Path | None = None,
    on_progress: Callable[[int, str], None] | None = None,
    only_frame_index: int | None = None,
) -> VideoLabStoryboard:
    """Single source of truth for staging storyboard media into an isolated Remotion public folder.
    Used by BOTH full MP4 render and single-frame still preview (ensures green-screen -> VP9-Alpha parity,
    segment-level alpha overrides, and accurate B-roll clip duration probing for seamless looping).
    """
    from .timeline import probe_media_real_duration

    sb_copy = storyboard.model_copy(deep=True)
    sb_copy.audio_src = _stage_file(master_wav, public_assets, "master_audio", asset_prefix) if master_wav else ""
    if storyboard.speaker_src and Path(storyboard.speaker_src).exists():
        speaker_path = Path(storyboard.speaker_src)
        if storyboard.speaker_has_alpha:
            from .matting import _normalize_to_vp9_alpha, _probe_has_alpha

            if not _probe_has_alpha(speaker_path):
                # Only run 0x00FF00 chromakey if the video actually has a green-screen backdrop!
                is_green_screen = False
                try:
                    import numpy as np
                    from PIL import Image

                    probe_jpg = work_dir / "_alpha_green_check.jpg"
                    subprocess.run(
                        ["ffmpeg", "-y", "-v", "error", "-i", str(speaker_path), "-frames:v", "1", "-vf", "scale=160:-2", str(probe_jpg)],
                        check=False,
                        creationflags=_SUBPROC_FLAGS,
                    )
                    if probe_jpg.exists():
                        arr = np.asarray(Image.open(probe_jpg).convert("RGB"), dtype=np.int16)
                        h_a, w_a = arr.shape[:2]
                        border = np.concatenate([
                            arr[: max(2, h_a // 8), :, :].reshape(-1, 3),
                            arr[:, : max(2, w_a // 8), :].reshape(-1, 3),
                            arr[:, -max(2, w_a // 8) :, :].reshape(-1, 3),
                        ], axis=0)
                        green_mask = (border[:, 1] > 140) & ((border[:, 1] - np.maximum(border[:, 0], border[:, 2])) > 45)
                        is_green_screen = float(green_mask.mean()) >= 0.25
                        probe_jpg.unlink(missing_ok=True)
                except Exception:
                    is_green_screen = False

                if is_green_screen:
                    if on_progress:
                        on_progress(14, "检测到绿幕视频无透明通道，正在自动转 VP9-Alpha...")
                    keyed_webm = work_dir / "speaker_keyed_alpha.webm"
                    speaker_path = _normalize_to_vp9_alpha(speaker_path, keyed_webm, bg_color_hex="0x00FF00")
                else:
                    if on_progress:
                        on_progress(14, "当前口播视频未生成透明通道，已自动回退原画构图避免背景遮挡文字")
                    sb_copy.speaker_has_alpha = False
        sb_copy.speaker_src = _stage_file(speaker_path, public_assets, "speaker", asset_prefix)
    else:
        # Missing / empty speaker file: never leak the raw local path into staticFile().
        sb_copy.speaker_src = ""
        sb_copy.speaker_has_alpha = False

    if storyboard.sticker_src and Path(storyboard.sticker_src).exists():
        sb_copy.sticker_src = _stage_file(storyboard.sticker_src, public_assets, "sticker", asset_prefix)
    else:
        sb_copy.sticker_src = ""

    only_sec = (float(only_frame_index) / max(1, sb_copy.fps)) if only_frame_index is not None else None
    staged_overrides: dict[str, str] = {}

    for idx, sc in enumerate(sb_copy.scenes):
        is_target_scene = only_sec is None or (sc.start - 0.5 <= only_sec <= sc.end + 0.5)

        # Stage per-scene segment alpha speaker override (keeps full-length speaker_src intact for all other scenes!)
        ov_src = str(sc.speaker_override_src or "").strip()
        if ov_src and not ov_src.lower().startswith(("http://", "https://")):
            if is_target_scene and Path(ov_src).exists():
                if ov_src not in staged_overrides:
                    staged_overrides[ov_src] = _stage_file(Path(ov_src), public_assets, f"speaker_ov_{idx}", asset_prefix)
                sc.speaker_override_src = staged_overrides[ov_src]
            else:
                sc.speaker_override_src = ""
                sc.speaker_override_has_alpha = False

        eff_alpha = bool(sc.speaker_override_has_alpha) if sc.speaker_override_src else bool(sb_copy.speaker_has_alpha)
        if not eff_alpha and sc.speaker_shape == "cutout":
            if sc.speaker_layout == "fullscreen":
                sc.speaker_shape = "full"
            elif sc.speaker_layout in ("pip_bottom_left", "pip_bottom_center"):
                sc.speaker_shape = "rounded"
            else:
                sc.speaker_shape = "circle"

        media = sc.data.get("media_src")
        if media and str(media).lower().startswith(("http://", "https://")):
            continue
        if media and not Path(str(media)).exists():
            sc.data["media_src"] = ""
            media = ""
        if media and Path(str(media)).exists():
            if not is_target_scene:
                sc.data["media_src"] = ""
                continue
            mp = Path(str(media))
            if mp.suffix.lower() not in (".jpg", ".jpeg", ".png", ".webp") and not sc.data.get("media_duration_sec"):
                try:
                    sc.data["media_duration_sec"] = round(max(1.0, probe_media_real_duration(mp).duration), 2)
                except Exception:
                    pass
            sc.data["media_src"] = _stage_file(mp, public_assets, f"broll_{idx}", asset_prefix)

    return sb_copy


def render_videolab_storyboard(
    storyboard: VideoLabStoryboard,
    out_mp4: str | Path,
    work_dir: str | Path,
    bgm_path: str = "",
    bgm_volume: float = 0.06,
    sfx_volume: float = 0.90,
    auto_enhance_voice: bool = True,
    quality_preset: str = "commercial",
    run_visual_qa: bool = True,
    on_progress: Callable[[int, str], None] | None = None,
) -> dict[str, Any]:
    """Mix -16 LUFS broadcast-mastered voice + keyword-millisecond SFX + sidechain-ducked BGM,
    render via Remotion VideoLabShow (commercial CRF 17/192k or fast preview CRF 24),
    and optionally run automated Keyframe Visual QA (concurrency-safe per-run asset staging).
    """
    import uuid
    from .timeline import probe_media_real_duration

    out_mp4 = Path(out_mp4).resolve()
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    work_dir = Path(work_dir).resolve()
    work_dir.mkdir(parents=True, exist_ok=True)

    # 1. Build keyword-exact SFX event list (use trigger_time when present!)
    sfx_events: list[tuple[float, str]] = []
    for sc in storyboard.scenes:
        if sc.sfx and sc.sfx != "none":
            ev_t = sc.trigger_time if (sc.trigger_time > sc.start and sc.trigger_time < sc.end) else sc.start
            sfx_events.append((ev_t, sc.sfx))

    # 1b. Broadcast -16 LUFS Voice Mastering with automatic speaker-video audio fallback!
    # Never silently render a voiceless video when audio_src was omitted but speaker_src/raw_speaker_src has audio!
    raw_voice: str | None = None
    if storyboard.audio_src and Path(storyboard.audio_src).exists():
        raw_voice = storyboard.audio_src
    else:
        for cand in (storyboard.speaker_src, storyboard.raw_speaker_src):
            if cand and Path(cand).exists():
                try:
                    if probe_media_real_duration(cand).has_audio:
                        extracted_wav = work_dir / "voice_extracted_from_speaker.wav"
                        subprocess.run(
                            [
                                "ffmpeg", "-y", "-v", "error",
                                "-i", str(cand),
                                "-vn", "-ac", "2", "-ar", "48000",
                                str(extracted_wav),
                            ],
                            check=True,
                            creationflags=_SUBPROC_FLAGS,
                        )
                        if extracted_wav.exists() and extracted_wav.stat().st_size > 128:
                            raw_voice = str(extracted_wav)
                            break
                except Exception:
                    continue

    effective_voice = raw_voice
    voice_mastered = False
    if raw_voice and auto_enhance_voice:
        if on_progress:
            on_progress(6, "正在执行广播级 -16 LUFS 人声母带（高通+降噪+压限+响度标准）...")
        try:
            mastered_wav = enhance_voice_broadcast(raw_voice, work_dir / "voice_mastered_16lufs.wav", target_lufs=-16.0)
            if mastered_wav.exists() and mastered_wav.stat().st_size > 128:
                effective_voice = str(mastered_wav)
                voice_mastered = True
        except Exception:
            effective_voice = raw_voice

    has_custom_bgm = bool(bgm_path and Path(bgm_path).exists())
    bgm_enabled = float(bgm_volume) > 0.001
    bgm_source = "none" if not bgm_enabled else ("custom" if has_custom_bgm else ("procedural" if storyboard.bgm_mood else "none"))

    if on_progress:
        bgm_desc = "已关闭 BGM" if not bgm_enabled else ("真实商用曲库" if has_custom_bgm else "内置轻伴奏")
        on_progress(10, f"正在混音 48kHz 广播级人声 + 清脆卡点音效 + {bgm_desc}...")
    master_wav = mix_events_audio(
        duration_sec=storyboard.duration_sec,
        out_wav=work_dir / "master_audio.wav",
        work_dir=work_dir,
        sfx_events=sfx_events,
        voice_path=effective_voice,
        bgm_path=(bgm_path if (has_custom_bgm and bgm_enabled) else None),
        bgm_mood=(storyboard.bgm_mood if bgm_enabled else ""),
        bgm_volume=float(bgm_volume),
        sfx_volume=float(sfx_volume),
    )

    # 2. Resolve cached Webpack bundle + Stage media assets into ISOLATED per-run folder
    studio_dir = _resolve_studio_dir()
    _ensure_studio_tsconfig(studio_dir)
    node_bin = _resolve_node_bin()
    remotion_cli_js = studio_dir / "node_modules" / "@remotion" / "cli" / "remotion-cli.js"
    if node_bin and remotion_cli_js.exists():
        base_cmd = [node_bin, str(remotion_cli_js)]
    else:
        base_cmd = [shutil.which("npx") or "npx", "remotion"]

    hw = detect_render_hardware(quality_preset)
    bundle_dir = _get_or_build_studio_bundle(studio_dir, base_cmd)
    serve_target = str(bundle_dir) if bundle_dir is not None else "src/index.ts"
    serve_root = (bundle_dir / "public") if bundle_dir is not None else (studio_dir / "public")

    run_tag = f"run_{uuid.uuid4().hex[:10]}"
    public_assets = serve_root / "assets" / run_tag
    public_assets.mkdir(parents=True, exist_ok=True)
    asset_prefix = f"assets/{run_tag}"

    try:
        sb_copy = _stage_storyboard_assets(
            storyboard,
            public_assets,
            asset_prefix,
            work_dir,
            master_wav=master_wav,
            on_progress=on_progress,
        )

        props_path = work_dir / "videolab_props.json"
        props_path.write_text(sb_copy.model_dump_json(indent=2), encoding="utf-8")

        comp = "VideoLabPortrait" if sb_copy.height > sb_copy.width else "VideoLabLandscape"
        is_master = quality_preset != "preview"
        crf_val = "17" if is_master else "24"
        audio_br = "192k" if is_master else "128k"
        x264_preset = "medium" if is_master else "veryfast"

        chrome_bin = _resolve_browser_executable(studio_dir)

        def _build_render_cmd(gl_mode: str, hw_accel_mode: str) -> list[str]:
            c = [
                *base_cmd,
                "render",
                serve_target,
                comp,
                str(out_mp4),
                "--props",
                str(props_path),
                "--codec",
                "h264",
                "--pixel-format",
                "yuv420p",
                "--color-space",
                "bt709",
                "--x264-preset",
                x264_preset,
                "--crf",
                crf_val,
                "--audio-bitrate",
                audio_br,
                "--concurrency",
                str(hw["concurrency"]),
                "--hardware-acceleration",
                hw_accel_mode,
            ]
            if gl_mode and gl_mode != "auto":
                c.extend(["--gl", gl_mode])
            if bundle_dir is None:
                c.append("--bundle-cache")
            if chrome_bin and Path(chrome_bin).exists():
                c.extend(["--browser-executable", chrome_bin])
            return c

        def _exec_render(cmd_args: list[str]) -> tuple[int, list[str]]:
            from .commercial_ops import (
                JobCanceledError,
                is_current_job_canceled,
                register_job_process,
                unregister_job_process,
            )

            if is_current_job_canceled():
                raise JobCanceledError("用户已取消渲染")
            if on_progress is None:
                r = subprocess.run(
                    cmd_args,
                    cwd=str(studio_dir),
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    creationflags=_SUBPROC_FLAGS,
                )
                return r.returncode, (r.stdout + "\n" + r.stderr).splitlines()
            gpu_label = f" · GPU({hw['gpu_name']})" if hw["has_gpu"] else f" · CPU×{hw['concurrency']}"
            on_progress(18, f"正在启动 Remotion ({comp} · {'母带 CRF17' if is_master else '预览 CRF24'}{gpu_label})...")
            proc = subprocess.Popen(
                cmd_args,
                cwd=str(studio_dir),
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                creationflags=_SUBPROC_FLAGS,
            )
            register_job_process(proc)
            out_lines: list[str] = []
            try:
                assert proc.stdout is not None
                for raw in proc.stdout:
                    if is_current_job_canceled():
                        proc.terminate()
                        raise JobCanceledError("用户已取消渲染")
                    line = raw.strip()
                    if line:
                        out_lines.append(line)
                        m = re.search(r"Rendered\s+(\d+)/(\d+)", line)
                        if m:
                            done, tot = int(m.group(1)), max(1, int(m.group(2)))
                            on_progress(min(94, 18 + int(done * 74 / tot)), f"Remotion 帧渲染 {done}/{tot}")
                rc_val = proc.wait()
                if is_current_job_canceled():
                    raise JobCanceledError("用户已取消渲染")
                return rc_val, out_lines
            finally:
                unregister_job_process(proc)

        rc, lines = _exec_render(_build_render_cmd(hw["gl"], hw["hardware_acceleration"]))
        # Automatic seamless GPU -> CPU fallback if a local graphics driver rejects ANGLE/NVENC
        if rc != 0 and (hw["gl"] != "auto" or hw["hardware_acceleration"] != "disable"):
            if on_progress:
                on_progress(20, "检测到 GPU 驱动不兼容，自动切换 CPU 稳定模式重试渲染...")
            hw = {**hw, "gl": "auto", "hardware_acceleration": "disable", "gpu_fallback": True}
            rc, lines = _exec_render(_build_render_cmd("auto", "disable"))
        if rc != 0:
            raise RuntimeError(f"VideoLab Remotion render failed (code={rc}): " + "\n".join(lines[-15:]))
        if on_progress:
            on_progress(96, "正在执行关键帧视觉与音轨完整度 QA 验收...")
    finally:
        shutil.rmtree(public_assets, ignore_errors=True)

    qa_report: VisualQAReport | None = None
    if run_visual_qa:
        qa_report = audit_storyboard_video(out_mp4, storyboard, work_dir / "qa_keyframes")
    if on_progress:
        on_progress(100, "Remotion 商业成片渲染与质检完成")

    return {
        "out_mp4": str(out_mp4),
        "composition": comp,
        "quality_preset": "commercial" if is_master else "preview",
        "crf": int(crf_val),
        "voice_mastered": voice_mastered,
        "bgm_source": bgm_source,
        "bundle_cached": bundle_dir is not None,
        "hardware_profile": hw,
        "visual_qa": qa_report.model_dump() if qa_report else None,
    }


def render_videolab_still(
    storyboard: VideoLabStoryboard,
    out_png: str | Path,
    frame_index: int,
    work_dir: str | Path,
) -> dict[str, Any]:
    """Render a single WYSIWYG PNG keyframe via `remotion still` in ~2-3s (cached bundle + shared asset/alpha staging)."""
    import uuid

    out_png = Path(out_png).resolve()
    out_png.parent.mkdir(parents=True, exist_ok=True)
    work_dir = Path(work_dir).resolve()
    work_dir.mkdir(parents=True, exist_ok=True)

    studio_dir = _resolve_studio_dir()
    _ensure_studio_tsconfig(studio_dir)
    node_bin = _resolve_node_bin()
    remotion_cli_js = studio_dir / "node_modules" / "@remotion" / "cli" / "remotion-cli.js"
    base_cmd = [node_bin, str(remotion_cli_js)] if (node_bin and remotion_cli_js.exists()) else [shutil.which("npx") or "npx", "remotion"]

    hw = detect_render_hardware("preview")
    bundle_dir = _get_or_build_studio_bundle(studio_dir, base_cmd)
    serve_target = str(bundle_dir) if bundle_dir is not None else "src/index.ts"
    serve_root = (bundle_dir / "public") if bundle_dir is not None else (studio_dir / "public")

    run_tag = f"still_{uuid.uuid4().hex[:10]}"
    public_assets = serve_root / "assets" / run_tag
    public_assets.mkdir(parents=True, exist_ok=True)
    asset_prefix = f"assets/{run_tag}"

    max_f = max(0, int(round(storyboard.duration_sec * storyboard.fps)) - 1)
    safe_f = max(0, min(max_f, int(frame_index)))

    try:
        sb_copy = _stage_storyboard_assets(
            storyboard,
            public_assets,
            asset_prefix,
            work_dir,
            master_wav=None,
            only_frame_index=safe_f,
        )

        props_path = work_dir / "still_props.json"
        props_path.write_text(sb_copy.model_dump_json(indent=2), encoding="utf-8")

        comp = "VideoLabPortrait" if sb_copy.height > sb_copy.width else "VideoLabLandscape"

        chrome_bin = _resolve_browser_executable(studio_dir)

        def _build_still_cmd(gl_mode: str) -> list[str]:
            c = [
                *base_cmd,
                "still",
                serve_target,
                comp,
                str(out_png),
                "--frame",
                str(safe_f),
                "--props",
                str(props_path),
            ]
            if gl_mode and gl_mode != "auto":
                c.extend(["--gl", gl_mode])
            if bundle_dir is None:
                c.append("--bundle-cache")
            if chrome_bin and Path(chrome_bin).exists():
                c.extend(["--browser-executable", chrome_bin])
            return c

        r = subprocess.run(
            _build_still_cmd(hw["gl"]),
            cwd=str(studio_dir),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            creationflags=_SUBPROC_FLAGS,
        )
        if r.returncode != 0 and hw["gl"] != "auto":
            r = subprocess.run(
                _build_still_cmd("auto"),
                cwd=str(studio_dir),
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                creationflags=_SUBPROC_FLAGS,
            )
        if r.returncode != 0:
            err_tail = ((r.stderr or "") + "\n" + (r.stdout or "")).strip().splitlines()[-12:]
            raise RuntimeError(f"Remotion 单帧预览渲染失败 (code={r.returncode}): " + " | ".join(err_tail))
    finally:
        shutil.rmtree(public_assets, ignore_errors=True)

    return {
        "out_png": str(out_png),
        "composition": comp,
        "frame_index": safe_f,
        "timestamp_sec": round(safe_f / max(1, storyboard.fps), 2),
        "bundle_cached": bundle_dir is not None,
    }
