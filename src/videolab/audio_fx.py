"""Pro Sound Skill: 24 studio procedural SFX + 10 royalty-free multi-mood BGM tracks + millisecond beat mixer."""

from __future__ import annotations

import math
import os
import subprocess
import uuid
import wave
from pathlib import Path
from typing import Any

import numpy as np


SFX_CATALOG: list[dict[str, str]] = [
    {"id": "pop", "name": "清脆弹窗 Pop", "category": "UI 交互", "desc": "90ms 温暖马林巴质感弹窗音"},
    {"id": "whoosh", "name": "空气挥扫 Whoosh", "category": "转场过渡", "desc": "240ms 带通滤波平滑切镜风声"},
    {"id": "swoosh_deep", "name": "低频重扫 Deep Swoosh", "category": "大片转场", "desc": "380ms 电影感厚重低频推镜扫频"},
    {"id": "tick", "name": "数字跳动 Tick", "category": "数据动效", "desc": "45ms 机械计步与数据滚动滴答"},
    {"id": "chime", "name": "双音确认 Chime", "category": "完成提示", "desc": "280ms 柔和和弦高亮提示"},
    {"id": "slam", "name": "重锤砸屏 Slam", "category": "强节奏卡点", "desc": "260ms 超低频冲击 + 瞬态击打，适合红章与 VS"},
    {"id": "stamp_thud", "name": "印章落纸 Stamp Thud", "category": "杂志拼贴", "desc": "180ms 干脆厚实盖章闷响"},
    {"id": "paper_rip", "name": "报纸撕纸 Paper Rip", "category": "杂志拼贴", "desc": "210ms 拟真纸张撕裂质感噪音"},
    {"id": "glitch", "name": "赛博故障 Glitch", "category": "科技反转", "desc": "160ms FM 调频切片电流声"},
    {"id": "riser", "name": "紧张上升 Riser", "category": "高潮铺垫", "desc": "450ms 指数级上扬氛围推升"},
    {"id": "shutter", "name": "定格快门 Shutter", "category": "定格拼贴", "desc": "70ms 相机双瓣机械快门咔嚓"},
    {"id": "keyboard", "name": "终端打字 Keyboard", "category": "代码演示", "desc": "140ms 机械键盘三连敲击"},
    {"id": "notification", "name": "气泡消息 Notify", "category": "弹窗对话", "desc": "190ms 清亮上升双音微信/系统弹窗"},
    {"id": "sparkle", "name": "高光闪烁 Sparkle", "category": "金句亮点", "desc": "320ms 泛音列星光闪烁音"},
    {"id": "error_buzz", "name": "避坑警示 Buzz", "category": "反常识踩坑", "desc": "200ms 低沉双脉冲提醒音"},
    {"id": "countdown_beep", "name": "节拍提示 Beep", "category": "开场倒数", "desc": "120ms 精准正弦节拍标"},
    {"id": "boom_sub", "name": "电影次低音 Boom", "category": "强节奏卡点", "desc": "480ms 影院级 48Hz 超低音轰鸣，适合大章节入场"},
    {"id": "laser_zap", "name": "赛博激光 Zap", "category": "科技反转", "desc": "150ms 高频下扫脉冲激光，适合高亮/切换"},
    {"id": "camera_flash", "name": "闪光灯充能 Flash", "category": "定格拼贴", "desc": "220ms 相机快门 + 电容高频微啸"},
    {"id": "coin_ping", "name": "收益金币 Coin", "category": "数据动效", "desc": "200ms 明亮双跳金属音，适合涨粉/营收数据"},
    {"id": "scratch_dj", "name": "黑胶急停 Scratch", "category": "反常识踩坑", "desc": "190ms 搓盘反转急停，适合口播突然吐槽"},
    {"id": "heartbeat", "name": "悬念心跳 Heartbeat", "category": "高潮铺垫", "desc": "360ms 双搏动低频心跳，拉满揭晓前紧张感"},
    {"id": "typing_burst", "name": "高频连打 Burst", "category": "代码演示", "desc": "280ms 极速终端指令六连敲击"},
    {"id": "alarm_blip", "name": "雷达预警 Radar", "category": "反常识踩坑", "desc": "240ms 三连短促高音预警声"},
]

BGM_CATALOG: list[dict[str, Any]] = [
    {"id": "magazine_funk", "name": "杂志律动 Funk (112 BPM)", "mood": "网感口播 / 商业杂志", "bpm": 112, "desc": "轻快电钢和弦 + 弹性贝斯 + 干脆踩镲，最配商业杂志拼贴风"},
    {"id": "cyber_pulse", "name": "赛博脉冲 Arpeggio (124 BPM)", "mood": "AI 教程 / 科技控制台", "bpm": 124, "desc": "暗黑合成器琶音 + 律动低音，科技感十足不抢人声"},
    {"id": "lofi_focus", "name": "暖调 Lo-Fi Rhodes (84 BPM)", "mood": "深度拆解 / 知识干货", "bpm": 84, "desc": "温暖七和弦电钢 + 柔和底鼓，长时间口播耐听不累"},
    {"id": "launch_epic", "name": "发布会清透 Pluck (118 BPM)", "mood": "产品发布 / HyperFrames", "bpm": 118, "desc": "明亮清透合成拨弦 + 空气感铺底，苹果发布会同款高级感"},
    {"id": "tension_cinematic", "name": "悬念对比 Pulse (96 BPM)", "mood": "前后对比 / 避坑警示", "bpm": 96, "desc": "电影感脉冲低频 + 紧张和声铺底，拉满 VS 对决张力"},
    {"id": "minimal_ambient", "name": "极简氛围床 Minimal Pad (76 BPM)", "mood": "纯干声增强 / 访谈", "bpm": 76, "desc": "极低侵入度空灵和声垫底，自动侧链压低后近乎无感托底"},
    {"id": "trap_hype", "name": "高燃卡点 Trap (136 BPM)", "mood": "炫技混剪 / 快节奏", "bpm": 136, "desc": "强 808 低音脉冲 + 密集十六分踩镲，适合 20 格动效与高能开场"},
    {"id": "news_urgent", "name": "快讯播报 News Pulse (128 BPM)", "mood": "AI 新闻 / 热点解读", "bpm": 128, "desc": "利落合成器节拍 + 紧迫感跳音，适合资讯速递与热点吐槽"},
    {"id": "warm_acoustic", "name": "暖阳轻快 Pluck (104 BPM)", "mood": "案例故事 / 复盘", "bpm": 104, "desc": "大调明亮和弦 + 温暖清脆拨弦，适合经验分享与干货复盘"},
    {"id": "retro_synthwave", "name": "复古合成波 Synthwave (116 BPM)", "mood": "赛博美学 / 创意实验", "bpm": 116, "desc": "80s 复古模拟合成器厚重铺底 + 霓虹琶音，辨识度极高"},
]


def _write_wav_stereo(path: Path, left: np.ndarray, right: np.ndarray | None = None, sr: int = 48000) -> None:
    r = left if right is None else right
    lc = np.clip(left, -1.0, 1.0)
    rc = np.clip(r, -1.0, 1.0)
    pcm = np.column_stack([(lc * 32767.0).astype(np.int16), (rc * 32767.0).astype(np.int16)]).ravel()
    path = Path(path)
    tmp = path.with_name(f".{path.stem}.{uuid.uuid4().hex[:8]}.tmp")
    try:
        with wave.open(str(tmp), "wb") as wf:
            wf.setnchannels(2)
            wf.setsampwidth(2)
            wf.setframerate(sr)
            wf.writeframes(pcm.tobytes())
        try:
            os.replace(tmp, path)
        except PermissionError:
            # Windows: target locked by a concurrent reader/playback; identical content already exists
            if not path.exists():
                raise
    finally:
        tmp.unlink(missing_ok=True)


def generate_pro_sfx_bank(sfx_dir: str | Path) -> dict[str, Path]:
    """Generate 24 crisp procedural studio SFX WAV files."""
    sfx_dir = Path(sfx_dir)
    sfx_dir.mkdir(parents=True, exist_ok=True)
    sr = 48000
    rng = np.random.default_rng(2026)
    out: dict[str, Path] = {}

    def save(name: str, sig: np.ndarray, sig_r: np.ndarray | None = None) -> None:
        p = sfx_dir / f"{name}.wav"
        l_arr = np.asarray(sig, dtype=np.float32)
        r_arr = l_arr if sig_r is None else np.asarray(sig_r, dtype=np.float32)
        peak = max(float(np.max(np.abs(l_arr))), float(np.max(np.abs(r_arr))), 1e-4)
        gain = 0.85 / peak
        _write_wav_stereo(p, l_arr * gain, r_arr * gain, sr)
        out[name] = p

    # 1. pop
    t = np.linspace(0, 0.09, int(sr * 0.09), endpoint=False)
    save("pop", 0.32 * np.sin(2 * math.pi * np.cumsum(740 * np.exp(-15 * t) + 210) / sr) * np.exp(-34 * t))

    # 2. whoosh
    n = int(sr * 0.24)
    noise = rng.normal(0, 1, n)
    smooth = np.convolve(noise, np.ones(16) / 16.0, mode="same")
    env = np.sin(np.linspace(0, math.pi, n)) ** 1.6
    save("whoosh", 0.25 * smooth * env, 0.25 * np.roll(smooth, 18) * env)

    # 3. swoosh_deep
    n3 = int(sr * 0.38)
    t3d = np.linspace(0, 0.38, n3, endpoint=False)
    n_low = np.convolve(rng.normal(0, 1, n3), np.ones(48) / 48.0, mode="same")
    sub_sw = 0.26 * np.sin(2 * math.pi * np.cumsum(90 + 180 * np.sin(math.pi * t3d / 0.38)) / sr)
    env3 = np.sin(np.linspace(0, math.pi, n3)) ** 1.4
    save("swoosh_deep", (0.34 * n_low + sub_sw) * env3)

    # 4. tick
    t4 = np.linspace(0, 0.045, int(sr * 0.045), endpoint=False)
    save("tick", 0.24 * np.sin(2 * math.pi * 1420 * t4) * np.exp(-82 * t4))

    # 5. chime
    t5 = np.linspace(0, 0.28, int(sr * 0.28), endpoint=False)
    save("chime", (0.17 * np.sin(2 * math.pi * 880 * t5) + 0.15 * np.sin(2 * math.pi * 1318.5 * t5)) * np.exp(-10 * t5))

    # 6. slam
    t6 = np.linspace(0, 0.26, int(sr * 0.26), endpoint=False)
    sub = 0.50 * np.sin(2 * math.pi * np.cumsum(165 * np.exp(-18 * t6) + 46) / sr) * np.exp(-11 * t6)
    snap = 0.24 * rng.normal(0, 1, len(t6)) * np.exp(-75 * t6)
    save("slam", sub + snap)

    # 7. stamp_thud
    t7 = np.linspace(0, 0.18, int(sr * 0.18), endpoint=False)
    thud = 0.44 * np.sin(2 * math.pi * np.cumsum(120 * np.exp(-26 * t7) + 52) / sr) * np.exp(-20 * t7)
    tap = 0.18 * np.convolve(rng.normal(0, 1, len(t7)), np.ones(8) / 8.0, mode="same") * np.exp(-65 * t7)
    save("stamp_thud", thud + tap)

    # 8. paper_rip
    n8 = int(sr * 0.21)
    t8 = np.linspace(0, 0.21, n8, endpoint=False)
    raw = rng.normal(0, 1, n8)
    hp = raw - np.convolve(raw, np.ones(10) / 10.0, mode="same")
    flutter = 0.6 + 0.4 * np.sin(2 * math.pi * 42 * t8)
    env8 = np.sin(np.linspace(0, math.pi, n8)) ** 0.8
    save("paper_rip", 0.26 * hp * flutter * env8)

    # 9. glitch
    t9 = np.linspace(0, 0.16, int(sr * 0.16), endpoint=False)
    mod = np.sin(2 * math.pi * 95 * t9)
    carrier = np.sin(2 * math.pi * (620 + 440 * mod) * t9)
    gate = (np.sin(2 * math.pi * 32 * t9) > 0).astype(np.float32)
    save("glitch", 0.24 * carrier * gate * np.exp(-8 * t9))

    # 10. riser
    t10 = np.linspace(0, 0.45, int(sr * 0.45), endpoint=False)
    freq_r = 180 + 960 * (t10 / 0.45) ** 2
    save("riser", 0.22 * np.sin(2 * math.pi * np.cumsum(freq_r) / sr) * (t10 / 0.45) ** 1.4)

    # 11. shutter
    t11 = np.linspace(0, 0.07, int(sr * 0.07), endpoint=False)
    save("shutter", 0.28 * rng.normal(0, 1, len(t11)) * (np.exp(-90 * t11) + 0.55 * np.exp(-90 * np.abs(t11 - 0.028))))

    # 12. keyboard (3 crisp key clicks)
    t12 = np.linspace(0, 0.14, int(sr * 0.14), endpoint=False)
    kb = np.zeros_like(t12)
    for off, f0 in ((0.0, 2200), (0.045, 2500), (0.09, 2050)):
        dt = np.maximum(0.0, t12 - off)
        mask = t12 >= off
        kb += mask * (0.20 * np.sin(2 * math.pi * f0 * dt) + 0.14 * rng.normal(0, 1, len(t12))) * np.exp(-140 * dt)
    save("keyboard", kb)

    # 13. notification (pleasant two-step upward chime)
    t13 = np.linspace(0, 0.19, int(sr * 0.19), endpoint=False)
    n_a = 0.22 * np.sin(2 * math.pi * 784 * t13) * np.exp(-26 * t13)
    dt_b = np.maximum(0.0, t13 - 0.065)
    n_b = (t13 >= 0.065) * 0.24 * np.sin(2 * math.pi * 1046.5 * dt_b) * np.exp(-18 * dt_b)
    save("notification", n_a + n_b)

    # 14. sparkle (arpeggiated shimmer)
    t14 = np.linspace(0, 0.32, int(sr * 0.32), endpoint=False)
    sp = np.zeros_like(t14)
    for idx_f, freq in enumerate((1046.5, 1318.5, 1568.0, 2093.0)):
        off = idx_f * 0.045
        dt = np.maximum(0.0, t14 - off)
        sp += (t14 >= off) * 0.12 * np.sin(2 * math.pi * freq * dt) * np.exp(-14 * dt)
    save("sparkle", sp, np.roll(sp, 220))

    # 15. error_buzz (double low pulse for pitfall alert)
    t15 = np.linspace(0, 0.20, int(sr * 0.20), endpoint=False)
    saw = 0.18 * (np.sin(2 * math.pi * 165 * t15) + 0.5 * np.sin(2 * math.pi * 330 * t15))
    pulse = ((t15 < 0.08) | ((t15 >= 0.11) & (t15 < 0.19))).astype(np.float32)
    save("error_buzz", saw * pulse)

    # 16. countdown_beep
    t16 = np.linspace(0, 0.12, int(sr * 0.12), endpoint=False)
    save("countdown_beep", 0.22 * np.sin(2 * math.pi * 1000 * t16) * np.exp(-24 * t16))

    # 17. boom_sub
    t17 = np.linspace(0, 0.48, int(sr * 0.48), endpoint=False)
    save("boom_sub", 0.55 * np.sin(2 * math.pi * np.cumsum(92 * np.exp(-12 * t17) + 42) / sr) * np.exp(-5.5 * t17))

    # 18. laser_zap
    t18 = np.linspace(0, 0.15, int(sr * 0.15), endpoint=False)
    save("laser_zap", 0.26 * np.sin(2 * math.pi * np.cumsum(2100 * np.exp(-22 * t18) + 180) / sr) * np.exp(-14 * t18))

    # 19. camera_flash
    t19 = np.linspace(0, 0.22, int(sr * 0.22), endpoint=False)
    click = 0.26 * rng.normal(0, 1, len(t19)) * np.exp(-95 * t19)
    whine = 0.08 * np.sin(2 * math.pi * np.cumsum(1600 + 2800 * (t19 / 0.22)) / sr) * (t19 / 0.22) * np.exp(-8 * t19)
    save("camera_flash", click + whine)

    # 20. coin_ping
    t20 = np.linspace(0, 0.20, int(sr * 0.20), endpoint=False)
    c_a = 0.20 * np.sin(2 * math.pi * 987.8 * t20) * (t20 < 0.065)
    dt20 = np.maximum(0.0, t20 - 0.065)
    c_b = (t20 >= 0.065) * 0.24 * np.sin(2 * math.pi * 1318.5 * dt20) * np.exp(-14 * dt20)
    save("coin_ping", c_a + c_b)

    # 21. scratch_dj
    t21 = np.linspace(0, 0.19, int(sr * 0.19), endpoint=False)
    f_sc = 880 * np.exp(-14 * t21) * (1 + 0.45 * np.sin(2 * math.pi * 24 * t21))
    save("scratch_dj", 0.25 * np.sin(2 * math.pi * np.cumsum(f_sc) / sr) * np.sin(math.pi * t21 / 0.19))

    # 22. heartbeat
    t22 = np.linspace(0, 0.36, int(sr * 0.36), endpoint=False)
    b1 = 0.45 * np.sin(2 * math.pi * 62 * t22) * np.exp(-32 * t22)
    dt22 = np.maximum(0.0, t22 - 0.14)
    b2 = (t22 >= 0.14) * 0.36 * np.sin(2 * math.pi * 54 * dt22) * np.exp(-26 * dt22)
    save("heartbeat", b1 + b2)

    # 23. typing_burst
    t23 = np.linspace(0, 0.28, int(sr * 0.28), endpoint=False)
    tb = np.zeros_like(t23)
    for k in range(6):
        off = k * 0.042
        dt = np.maximum(0.0, t23 - off)
        tb += (t23 >= off) * (0.18 * np.sin(2 * math.pi * (2000 + k * 140) * dt) + 0.12 * rng.normal(0, 1, len(t23))) * np.exp(-150 * dt)
    save("typing_burst", tb)

    # 24. alarm_blip
    t24 = np.linspace(0, 0.24, int(sr * 0.24), endpoint=False)
    gate24 = (((t24 % 0.08) < 0.045)).astype(np.float32)
    save("alarm_blip", 0.22 * np.sin(2 * math.pi * 1480 * t24) * gate24)

    return out


def generate_procedural_bgm(
    mood: str,
    out_wav: str | Path,
    duration_sec: float = 16.0,
) -> Path:
    """Synthesize a clean, musical, 100% royalty-free stereo BGM loop matching the chosen mood."""
    out_path = Path(out_wav).resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    sr = 48000
    dur = max(4.0, min(90.0, float(duration_sec)))
    n = int(sr * dur)
    t = np.linspace(0, dur, n, endpoint=False)
    rng = np.random.default_rng(abs(hash(mood)) % 100000)

    configs: dict[str, dict[str, Any]] = {
        "magazine_funk": {"bpm": 112, "chords": [(261.6, 329.6, 392.0, 493.9), (220.0, 261.6, 329.6, 392.0), (174.6, 220.0, 261.6, 329.6), (196.0, 246.9, 293.7, 392.0)], "bass": [65.4, 55.0, 87.3, 98.0], "drums": True, "arp": False},
        "cyber_pulse": {"bpm": 124, "chords": [(220.0, 261.6, 329.6), (196.0, 246.9, 293.7), (174.6, 220.0, 261.6), (164.8, 196.0, 246.9)], "bass": [55.0, 49.0, 43.7, 41.2], "drums": True, "arp": True},
        "lofi_focus": {"bpm": 84, "chords": [(293.7, 349.2, 440.0, 523.3), (246.9, 293.7, 392.0, 493.9), (261.6, 329.6, 392.0, 493.9), (220.0, 261.6, 329.6, 392.0)], "bass": [73.4, 61.7, 65.4, 55.0], "drums": True, "arp": False},
        "launch_epic": {"bpm": 118, "chords": [(261.6, 329.6, 392.0), (293.7, 369.9, 440.0), (220.0, 261.6, 329.6), (196.0, 246.9, 293.7)], "bass": [65.4, 73.4, 55.0, 49.0], "drums": False, "arp": True},
        "tension_cinematic": {"bpm": 96, "chords": [(220.0, 261.6, 329.6), (220.0, 261.6, 311.1), (174.6, 220.0, 261.6), (164.8, 207.7, 246.9)], "bass": [55.0, 55.0, 43.7, 41.2], "drums": True, "arp": False},
        "minimal_ambient": {"bpm": 76, "chords": [(261.6, 392.0, 493.9), (220.0, 329.6, 440.0), (174.6, 261.6, 349.2), (196.0, 293.7, 392.0)], "bass": [65.4, 55.0, 43.7, 49.0], "drums": False, "arp": False},
        "trap_hype": {"bpm": 136, "chords": [(196.0, 233.1, 293.7), (174.6, 207.7, 261.6), (155.6, 196.0, 233.1), (146.8, 174.6, 220.0)], "bass": [49.0, 43.7, 38.9, 36.7], "drums": True, "arp": True},
        "news_urgent": {"bpm": 128, "chords": [(293.7, 349.2, 440.0), (261.6, 329.6, 392.0), (233.1, 293.7, 349.2), (220.0, 277.2, 329.6)], "bass": [73.4, 65.4, 58.3, 55.0], "drums": True, "arp": True},
        "warm_acoustic": {"bpm": 104, "chords": [(261.6, 329.6, 392.0), (196.0, 246.9, 293.7), (220.0, 261.6, 329.6), (174.6, 220.0, 261.6)], "bass": [65.4, 49.0, 55.0, 43.7], "drums": True, "arp": False},
        "retro_synthwave": {"bpm": 116, "chords": [(220.0, 261.6, 329.6, 392.0), (174.6, 220.0, 261.6, 329.6), (261.6, 329.6, 392.0, 493.9), (196.0, 246.9, 293.7, 392.0)], "bass": [55.0, 43.7, 65.4, 49.0], "drums": True, "arp": True},
    }
    cfg = configs.get(mood, configs["magazine_funk"])
    beat_sec = 60.0 / cfg["bpm"]
    bar_sec = beat_sec * 4.0

    left = np.zeros(n, dtype=np.float32)
    right = np.zeros(n, dtype=np.float32)

    bar_idx = (t / bar_sec).astype(int) % len(cfg["chords"])
    bar_pos = (t % bar_sec) / bar_sec
    beat_pos = (t % beat_sec) / beat_sec

    # Warm stereo chord pad / Rhodes layer
    for bi, chord in enumerate(cfg["chords"]):
        mask = bar_idx == bi
        if not np.any(mask):
            continue
        tm = t[mask]
        env = np.minimum(1.0, bar_pos[mask] * 14.0) * np.exp(-1.1 * bar_pos[mask])
        if mood == "minimal_ambient":
            env = np.sin(math.pi * bar_pos[mask]) ** 0.7
        pad_l = np.zeros_like(tm)
        pad_r = np.zeros_like(tm)
        for ci, freq in enumerate(chord):
            det = 1.0 + (0.0025 if ci % 2 == 0 else -0.0025)
            pad_l += 0.08 * np.sin(2 * math.pi * freq * tm)
            pad_r += 0.08 * np.sin(2 * math.pi * freq * det * tm)
        left[mask] += (pad_l * env).astype(np.float32)
        right[mask] += (pad_r * env).astype(np.float32)

        # Pulsed bassline
        bfreq = cfg["bass"][bi]
        b_env = np.exp(-4.0 * beat_pos[mask]) if cfg["drums"] else 0.7
        bass_sig = (0.14 * np.sin(2 * math.pi * bfreq * tm) + 0.04 * np.sin(4 * math.pi * bfreq * tm)) * b_env
        left[mask] += bass_sig.astype(np.float32)
        right[mask] += bass_sig.astype(np.float32)

        # Optional 16th-note bright synth pluck arpeggio
        if cfg["arp"]:
            step16 = (tm / (beat_sec / 4.0)).astype(int)
            pos16 = (tm % (beat_sec / 4.0)) / (beat_sec / 4.0)
            note_freqs = np.array([chord[s % len(chord)] * 2.0 for s in step16])
            arp_sig = 0.085 * np.sin(2 * math.pi * note_freqs * tm) * np.exp(-7.5 * pos16)
            pan = 0.5 + 0.35 * np.sin(tm * 2.2)
            left[mask] += (arp_sig * (1.0 - pan)).astype(np.float32)
            right[mask] += (arp_sig * pan).astype(np.float32)

    # Optional clean kick + crisp closed hi-hat groove
    if cfg["drums"]:
        kick_env = np.exp(-26.0 * beat_pos)
        kick_f = 52.0 + 110.0 * np.exp(-38.0 * beat_pos)
        kick = 0.22 * np.sin(2 * math.pi * kick_f * (t % beat_sec)) * kick_env
        half_pos = (t % (beat_sec / 2.0)) / (beat_sec / 2.0)
        hat_noise = rng.normal(0, 1, n).astype(np.float32)
        hat_hp = hat_noise - np.convolve(hat_noise, np.ones(6, dtype=np.float32) / 6.0, mode="same")
        hat = 0.045 * hat_hp * np.exp(-42.0 * half_pos)
        left += kick.astype(np.float32) + hat * 0.9
        right += kick.astype(np.float32) + hat * 1.1

    # Gentle fade in/out so looping is seamless
    fade_n = min(int(sr * 0.4), n // 4)
    if fade_n > 1:
        ramp = np.linspace(0, 1, fade_n, dtype=np.float32)
        left[:fade_n] *= ramp
        right[:fade_n] *= ramp
        left[-fade_n:] *= ramp[::-1]
        right[-fade_n:] *= ramp[::-1]

    # Soft normalize peak to ~0.78
    peak = max(float(np.max(np.abs(left))), float(np.max(np.abs(right))), 1e-4)
    scale = 0.78 / peak
    _write_wav_stereo(out_path, left * scale, right * scale, sr)
    return out_path


def _has_audio_stream(path: str | Path) -> bool:
    try:
        r = subprocess.run(
            ["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries", "stream=codec_type", "-of", "csv=p=0", str(path)],
            capture_output=True, text=True, timeout=30,
        )
        return "audio" in (r.stdout or "")
    except Exception:
        return True


def mix_events_audio(
    duration_sec: float,
    out_wav: str | Path,
    work_dir: str | Path,
    sfx_events: list[tuple[float, str]],
    voice_path: str | Path | None = None,
    bgm_path: str | Path | None = None,
    bgm_mood: str = "",
    bgm_volume: float = 0.06,
    sfx_volume: float = 0.90,
) -> Path:
    """Mix optional voice + keyword-millisecond SFX events + optional sidechain-ducked BGM (file or procedural mood)."""
    out_wav = Path(out_wav).resolve()
    work_dir = Path(work_dir)
    work_dir.mkdir(parents=True, exist_ok=True)
    out_wav.parent.mkdir(parents=True, exist_ok=True)

    sfx_bank = generate_pro_sfx_bank(work_dir / "sfx_bank")
    # Allow real recorded studio Foley WAV/MP3 overrides from VIDEOLAB_SFX_DIR or <workspace>/custom_sfx/
    custom_sfx_dirs: list[Path] = []
    env_sfx = os.getenv("VIDEOLAB_SFX_DIR", "").strip()
    if env_sfx:
        custom_sfx_dirs.append(Path(env_sfx))
    ws_env = os.getenv("VIDEOLAB_WORKSPACE", "").strip()
    if ws_env:
        custom_sfx_dirs.append(Path(ws_env) / "custom_sfx")
    for cdir in custom_sfx_dirs:
        if cdir.exists():
            for ext in (".wav", ".mp3", ".flac", ".m4a"):
                for fp in cdir.glob(f"*{ext}"):
                    sfx_bank[fp.stem.lower()] = fp

    valid_events = [(max(0.0, float(t)), k) for t, k in sfx_events if k in sfx_bank and 0.0 <= t <= duration_sec][:40]

    bgm_vol = max(0.0, min(0.35, float(bgm_volume)))
    resolved_bgm: Path | None = None
    if bgm_vol > 0.001:
        if bgm_path and Path(bgm_path).exists():
            resolved_bgm = Path(bgm_path)
        elif bgm_mood and any(b["id"] == bgm_mood for b in BGM_CATALOG):
            resolved_bgm = generate_procedural_bgm(bgm_mood, work_dir / f"bgm_{bgm_mood}.wav", duration_sec=max(8.0, duration_sec + 1.0))

    has_voice = bool(voice_path and Path(voice_path).exists() and _has_audio_stream(voice_path))
    has_bgm = resolved_bgm is not None and bgm_vol > 0.001

    inputs: list[str] = []
    filter_parts: list[str] = []
    mix_labels: list[str] = []
    idx = 0

    if has_voice:
        inputs.extend(["-i", str(voice_path)])
        filter_parts.append(f"[{idx}:a]aformat=sample_rates=48000:channel_layouts=stereo[voice]")
        idx += 1
    else:
        inputs.extend(["-f", "lavfi", "-t", f"{duration_sec:.3f}", "-i", "anullsrc=r=48000:cl=stereo"])
        filter_parts.append(f"[{idx}:a]aformat=sample_rates=48000:channel_layouts=stereo[voice]")
        idx += 1

    if has_bgm and resolved_bgm is not None:
        inputs.extend(["-stream_loop", "-1", "-i", str(resolved_bgm)])
        bgm_idx = idx
        idx += 1
        fade_in_d = min(0.5, max(0.08, duration_sec * 0.12))
        fade_out_d = min(1.2, max(0.15, duration_sec * 0.2))
        fade_out_st = max(0.0, duration_sec - fade_out_d)
        bgm_fade = (
            f"atrim=0:{duration_sec:.3f},asetpts=PTS-STARTPTS,"
            f"afade=t=in:st=0:d={fade_in_d:.2f},"
            f"afade=t=out:st={fade_out_st:.2f}:d={fade_out_d:.2f}"
        )
        if has_voice:
            # Broadcast vocal pocket: cut muddy sub-120Hz rumble & carve gentle 1.8kHz vocal space + tight sidechain ducking
            filter_parts.append(
                f"[{bgm_idx}:a]aformat=sample_rates=48000:channel_layouts=stereo,{bgm_fade},"
                f"highpass=f=120,equalizer=f=1800:t=q:w=1.2:g=-4,volume={bgm_vol:.3f}[bgm_raw];"
                f"[voice]asplit=2[v_main][v_sc];"
                f"[bgm_raw][v_sc]sidechaincompress=threshold=0.015:ratio=8:attack=15:release=260[bgm_ducked]"
            )
            mix_labels.extend(["[v_main]", "[bgm_ducked]"])
        else:
            # Never blast BGM at 0.35 when voice is absent — stay gentle and tasteful
            solo_vol = min(0.16, max(bgm_vol, 0.08))
            filter_parts.append(
                f"[{bgm_idx}:a]aformat=sample_rates=48000:channel_layouts=stereo,{bgm_fade},"
                f"highpass=f=90,volume={solo_vol:.3f}[bgm_only]"
            )
            mix_labels.extend(["[voice]", "[bgm_only]"])
    else:
        mix_labels.append("[voice]")

    sfx_gain = max(0.0, min(1.5, float(sfx_volume)))
    if sfx_gain > 0.001:
        for i, (t_sec, kind) in enumerate(valid_events):
            inputs.extend(["-i", str(sfx_bank[kind])])
            delay_ms = max(0, int(round(t_sec * 1000)))
            lbl = f"[sx{i}]"
            filter_parts.append(
                f"[{idx}:a]aformat=sample_rates=48000:channel_layouts=stereo,highpass=f=45,lowpass=f=14500,volume={sfx_gain:.3f},adelay={delay_ms}|{delay_ms}{lbl}"
            )
            mix_labels.append(lbl)
            idx += 1

    amix_in = "".join(mix_labels)
    filter_parts.append(
        f"{amix_in}amix=inputs={len(mix_labels)}:duration=first:normalize=0,alimiter=limit=0.95[out]"
    )

    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-v",
            "error",
            *inputs,
            "-filter_complex",
            ";".join(filter_parts),
            "-map",
            "[out]",
            "-t",
            f"{duration_sec:.3f}",
            "-ar",
            "48000",
            "-ac",
            "2",
            str(out_wav),
        ],
        check=True,
    )
    return out_wav


def enhance_voice_broadcast(
    in_media: str | Path,
    out_wav: str | Path,
    *,
    denoise_nf: float = -25.0,
    target_lufs: float = -16.0,
) -> Path:
    """Broadcast-grade talking-head voice preprocessing chain:
    85Hz highpass -> FFT denoise -> 4-band broadcast vocal EQ + gentle de-esser
    -> gentle 3:1 vocal compressor -> EBU R128 -16 LUFS loudnorm.
    """
    src = Path(in_media).resolve()
    if not src.exists():
        raise FileNotFoundError(f"人声预处理输入文件不存在: {in_media}")
    out_path = Path(out_wav).resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)

    af = (
        f"highpass=f=85,"
        f"afftdn=nf={denoise_nf:.1f}:tn=1,"
        f"equalizer=f=180:t=q:w=1.2:g=2.0,"
        f"equalizer=f=350:t=q:w=1.4:g=-2.5,"
        f"equalizer=f=3400:t=q:w=1.3:g=2.5,"
        f"equalizer=f=6800:t=q:w=2.0:g=-2.0,"
        f"acompressor=threshold=-18dB:ratio=3:attack=8:release=120,"
        f"loudnorm=I={target_lufs:.1f}:TP=-1.5:LRA=11"
    )
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-v",
            "error",
            "-i",
            str(src),
            "-vn",
            "-af",
            af,
            "-ar",
            "48000",
            "-ac",
            "2",
            "-c:a",
            "pcm_s16le",
            str(out_path),
        ],
        check=True,
    )
    return out_path

