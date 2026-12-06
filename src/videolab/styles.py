"""Style Presets, Reference Video Style Cloner, and Shotcraft Recipe Library."""

from __future__ import annotations

import subprocess
import tempfile
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

from .schema import (
    ColorPalette,
    ShotcraftRecipe,
    StylePreset,
    StylePresetId,
    StyleRulePack,
)


STYLE_PRESETS: dict[StylePresetId, StylePreset] = {
    "magazine_collage": StylePreset(
        id="magazine_collage",
        name="商业杂志拼贴风 (Magazine Collage)",
        description="芥末黄 + 深藏青 + 暖朱红三色板，报纸网点 Halftone、撕纸贴片定格感、斜切 VS 与整屏红底章节冲击。",
        default_texture="spring_ui",
        avg_shot_sec=2.6,
        enable_halftone=True,
        enable_film_grain=False,
        enable_stop_motion_jitter=True,
        palette=ColorPalette(
            bg_primary="#0F172A",
            bg_secondary="#1E293B",
            primary_text="#FAF7F0",
            muted_text="#CBD5E1",
            accent="#F5C518",
            secondary_accent="#0F172A",
            danger="#E11D48",
        ),
    ),
    "cyber_desk": StylePreset(
        id="cyber_desk",
        name="深空科技控制台 (Cyber Cut Desk)",
        description="深邃炭黑底 + 单一琥珀金/赛博青强调色，六边形网格、HUD 进度条与结构化数据流卡片。",
        default_texture="2d_canvas",
        avg_shot_sec=3.0,
        enable_halftone=False,
        enable_film_grain=False,
        enable_stop_motion_jitter=False,
        palette=ColorPalette(
            bg_primary="#090A0D",
            bg_secondary="#14161D",
            primary_text="#F5F7FA",
            muted_text="#9CA3AF",
            accent="#F5C518",
            secondary_accent="#38BDF8",
            danger="#EF4444",
        ),
    ),
    "hyperframes_minimal": StylePreset(
        id="hyperframes_minimal",
        name="极简发布会动效 (HyperFrames Launch)",
        description="纯净高对比画布 + 弹簧 UI 卡片 + 干净大字距排版，适合产品发布片与 SaaS 演示。",
        default_texture="camera_3d",
        avg_shot_sec=2.8,
        enable_halftone=False,
        enable_film_grain=False,
        enable_stop_motion_jitter=False,
        palette=ColorPalette(
            bg_primary="#0B0F19",
            bg_secondary="#111827",
            primary_text="#FFFFFF",
            muted_text="#94A3B8",
            accent="#38BDF8",
            secondary_accent="#818CF8",
            danger="#FB7185",
        ),
    ),
    "cinema_shader": StylePreset(
        id="cinema_shader",
        name="胶片着色器叙事 (Cinema Shader FX)",
        description="胶片颗粒 Film Grain + 极光玻璃折射 + 发光脉冲与纵深运镜，打造电影感知识大片。",
        default_texture="shader_fx",
        avg_shot_sec=3.2,
        enable_halftone=False,
        enable_film_grain=True,
        enable_stop_motion_jitter=False,
        palette=ColorPalette(
            bg_primary="#09080C",
            bg_secondary="#18151F",
            primary_text="#FFFBEB",
            muted_text="#A8A29E",
            accent="#FB923C",
            secondary_accent="#A855F7",
            danger="#EF4444",
        ),
    ),
}


SHOTCRAFT_RECIPES: list[ShotcraftRecipe] = [
    ShotcraftRecipe(
        id="kinetic_20_wall",
        name="20 格动效墙 (2D 数学低内存版)",
        category="开场 / 炫技矩阵",
        texture="2d_canvas",
        default_duration_sec=4.0,
        recommended_fps=60,
        low_memory_safe=True,
        description="单块 2D Canvas 用数学投影同时渲染 20 种动效（棱镜、线框地球、脉冲波、粒子、K线、像素矩阵），8GB 内存不爆。",
        default_params={"cols": 5, "rows": 4, "zoom_index": 6, "label": "KEYFRAMES"},
    ),
    ShotcraftRecipe(
        id="math_3d_globe_prism",
        name="2D 数学 3D 棱镜与线框地球",
        category="科技视觉 / 空间感",
        texture="2d_canvas",
        default_duration_sec=3.5,
        recommended_fps=60,
        low_memory_safe=True,
        description="无需 WebGL，使用 2D Canvas 3D 旋转矩阵绘制霓虹线框球体与折射棱镜，丝滑 60fps。",
        default_params={"lat_lines": 10, "lon_lines": 16, "spin_speed": 1.2},
    ),
    ShotcraftRecipe(
        id="data_race_chart",
        name="动态数据增长曲线 & K线柱图",
        category="数据可视化",
        texture="2d_canvas",
        default_duration_sec=3.2,
        recommended_fps=60,
        low_memory_safe=True,
        description="带弹簧阻尼的指标柱状图 + 实时折线脉冲 + 大数字计数跳动。",
        default_params={"bars": [28, 46, 63, 88, 124, 168], "unit": "效率提升%"},
    ),
    ShotcraftRecipe(
        id="magazine_collage_slam",
        name="商业杂志网点拼贴 + 红章砸屏",
        category="网感口播 / 吐槽讽刺",
        texture="spring_ui",
        default_duration_sec=3.0,
        recommended_fps=30,
        low_memory_safe=True,
        description="芥末黄报纸网点底 + 撕纸定格微抖 + 关键词出口瞬间朱红印章砸屏。",
        default_params={"stamp": "核心痛点", "jitter_fps": 6},
    ),
    ShotcraftRecipe(
        id="vs_diagonal_split",
        name="深藏青斜切双屏 VS 对决",
        category="方案对比 / 冲突感",
        texture="spring_ui",
        default_duration_sec=3.2,
        recommended_fps=30,
        low_memory_safe=True,
        description="上下或左右斜角分裂屏幕，中间巨型 VS 徽章弹射入场，专治对比句式。",
        default_params={"left_title": "传统手剪 3 小时", "right_title": "AI 导演 19 秒", "vs_text": "VS"},
    ),
    ShotcraftRecipe(
        id="chapter_red_impact",
        name="整屏朱红章节巨字冲击",
        category="章节切换 / 转折",
        texture="spring_ui",
        default_duration_sec=2.2,
        recommended_fps=30,
        low_memory_safe=True,
        description="全屏暖朱红冲击底 + 超大章节编号 01 + 动态声浪条，瞬间拉回注意力。",
        default_params={"chapter_num": "01", "chapter_title": "方法拆解"},
    ),
    ShotcraftRecipe(
        id="prompt_terminal_live",
        name="Agent 命令行实时执行框",
        category="AI 教程 / 提示词演示",
        texture="spring_ui",
        default_duration_sec=3.5,
        recommended_fps=60,
        low_memory_safe=True,
        description="终端/IDE 卡片 + 打字机逐字推进 + 工具调用状态标签弹出。",
        default_params={"cmd": "neon --auto-fix --qa", "status": "PASSED"},
    ),
    ShotcraftRecipe(
        id="halftone_cutout_sticker",
        name="网点人物抠图贴纸弹窗",
        category="口播增强 / 情绪反应",
        texture="spring_ui",
        default_duration_sec=2.5,
        recommended_fps=30,
        low_memory_safe=True,
        description="白边剪影网点贴纸在胸前/侧边安全区弹性弹出，严格避开人脸核心区。",
        default_params={"sticker_label": "真实踩坑", "safe_anchor": "chest_right"},
    ),
    ShotcraftRecipe(
        id="hyperframes_product_hero",
        name="3D 透视产品发布卡片墙",
        category="产品宣传 / 开场",
        texture="camera_3d",
        default_duration_sec=3.6,
        recommended_fps=60,
        low_memory_safe=True,
        description="CSS 3D 透视空间卡片矩阵配合推拉运镜与景深梯度遮罩。",
        default_params={"tilt_y": -14, "tilt_x": 7, "cards": ["0.6s 抓人", "60fps 渲染", "自动去坑", "视觉 QA"]},
    ),
    ShotcraftRecipe(
        id="camera_3d_orbit_cards",
        name="3D 空间环绕分镜流",
        category="流程架构 / 多步拆解",
        texture="camera_3d",
        default_duration_sec=3.5,
        recommended_fps=60,
        low_memory_safe=True,
        description="三维空间环绕轨道展示 4 个核心步骤卡片，高亮节点随镜头推进。",
        default_params={"nodes": ["素材探测", "毫秒卡点", "动效渲染", "视觉 QA"]},
    ),
    ShotcraftRecipe(
        id="glass_shader_aurora",
        name="极光玻璃折射 & 胶片颗粒",
        category="高级质感 / 金句",
        texture="shader_fx",
        default_duration_sec=3.5,
        recommended_fps=60,
        low_memory_safe=True,
        description="流体极光色斑 + 磨砂玻璃高光折射 + 动态胶片颗粒纹理 + 光晕文字。",
        default_params={"grain_opacity": 0.08, "glow_intensity": 0.75},
    ),
    ShotcraftRecipe(
        id="cyber_glitch_reveal",
        name="赛博色散故障切片转场",
        category="强节奏 / 反转",
        texture="shader_fx",
        default_duration_sec=2.4,
        recommended_fps=60,
        low_memory_safe=True,
        description="RGB 色道偏移 + 水平切片脉冲 + 高反差大字爆闪，适合反常识金句。",
        default_params={"headline": "别再手剪了", "sub": "GLITCH IMPACT"},
    ),
    ShotcraftRecipe(
        id="audio_radial_spectrum",
        name="音频环形频谱律动环",
        category="播客 / 声浪可视化",
        texture="2d_canvas",
        default_duration_sec=3.5,
        recommended_fps=60,
        low_memory_safe=True,
        description="64 频段环形均衡器随节拍律动 + 中心高频能量脉冲圆环。",
        default_params={"bars": 64, "label": "AUDIO SPECTRUM"},
    ),
    ShotcraftRecipe(
        id="neural_particle_mesh",
        name="粒子连线神经网络拓扑",
        category="AI 原理 / 科技背景",
        texture="2d_canvas",
        default_duration_sec=4.0,
        recommended_fps=60,
        low_memory_safe=True,
        description="2D 数学粒子星座图 + 动态距离连线 + 脉冲节点信号传播。",
        default_params={"nodes": 34, "label": "NEURAL GRAPH"},
    ),
    ShotcraftRecipe(
        id="radar_hex_metrics",
        name="六维能力雷达图 & 指标脉冲",
        category="测评打分 / 数据对比",
        texture="2d_canvas",
        default_duration_sec=3.2,
        recommended_fps=60,
        low_memory_safe=True,
        description="六边形能力雷达网格 + 弹簧扩张得分面积 + 对比标尺，适合工具横评。",
        default_params={"axes": ["画质", "卡点", "避坑", "速度", "素材", "审美"], "scores": [94, 98, 100, 96, 92, 95]},
    ),
    ShotcraftRecipe(
        id="chat_bubble_cascade",
        name="微信/评论区气泡瀑布流",
        category="痛点引入 / 真实吐槽",
        texture="spring_ui",
        default_duration_sec=3.4,
        recommended_fps=30,
        low_memory_safe=True,
        description="真实对话气泡依次弹性弹出 + 未读角标 + 高亮回复卡片。",
        default_params={"messages": ["转场总报帧错位怎么办？", "8G 内存开 3D 直接卡死！", "用 VideoLab 9 条守卫一次搞定"]},
    ),
    ShotcraftRecipe(
        id="highlighter_quote_card",
        name="荧光笔逐字划重点金句卡",
        category="知识干货 / 金句留存",
        texture="spring_ui",
        default_duration_sec=3.0,
        recommended_fps=30,
        low_memory_safe=True,
        description="杂志米白纸张卡片 + 芥末黄荧光笔逐行扫过关键词 + 超大引号。",
        default_params={"quote": "剪辑不是拼手速，是把好品味固化成规则", "highlight": "好品味固化成规则"},
    ),
    ShotcraftRecipe(
        id="code_diff_split_live",
        name="代码 Diff 红绿对比滚动框",
        category="程序员 / AI 实战",
        texture="spring_ui",
        default_duration_sec=3.5,
        recommended_fps=60,
        low_memory_safe=True,
        description="红删绿增 Diff 对比视图 + 行号扫描高亮 + PASS 状态徽章。",
        default_params={"file": "director.py", "removed": "- manual_cut(hours=3, errors=12)", "added": "+ videolab.run(auto_fix=True, qa=True)"},
    ),
    ShotcraftRecipe(
        id="torn_paper_3d_gallery",
        name="3D 翻页撕纸画廊拼贴墙",
        category="案例展示 / 多图轮播",
        texture="camera_3d",
        default_duration_sec=3.6,
        recommended_fps=60,
        low_memory_safe=True,
        description="多张错落撕纸风杂志卡片在 3D 空间依次翻转聚焦，带牛皮纸胶带。",
        default_params={"cards": ["01 对标拆解", "02 毫秒卡点", "03 自动视觉QA"]},
    ),
    ShotcraftRecipe(
        id="depth_tunnel_kinetic",
        name="纵深隧道大字穿梭运镜",
        category="高燃开场 / 视觉冲击",
        texture="camera_3d",
        default_duration_sec=3.2,
        recommended_fps=60,
        low_memory_safe=True,
        description="多层透视线框隧道迎面推进 + 空间 Z 轴大字穿过镜头。",
        default_params={"word": "60FPS ULTRA"},
    ),
    ShotcraftRecipe(
        id="multi_device_showcase",
        name="Mac+iPhone 多端斜角展示台",
        category="产品宣传 / App 演示",
        texture="camera_3d",
        default_duration_sec=3.6,
        recommended_fps=60,
        low_memory_safe=True,
        description="桌面端大屏 + 移动端竖屏斜角悬浮同框，带实时动态界面与高光扫过。",
        default_params={"desktop": "OpenReel NLE", "mobile": "9:16 竖屏成片"},
    ),
    ShotcraftRecipe(
        id="spotlight_sweep_focus",
        name="电影聚光灯扫光聚焦",
        category="悬念揭晓 / 核心观点",
        texture="shader_fx",
        default_duration_sec=3.2,
        recommended_fps=60,
        low_memory_safe=True,
        description="暗场舞台光锥横扫画面，精准照亮唯一核心金句并伴随漂浮光尘。",
        default_params={"focus": "0.6 秒锁住观众注意力"},
    ),
    ShotcraftRecipe(
        id="crt_retro_monitor",
        name="CRT 复古监视器信号扫描",
        category="赛博复古 / 科技评测",
        texture="shader_fx",
        default_duration_sec=3.0,
        recommended_fps=60,
        low_memory_safe=True,
        description="荧光绿/琥珀 CRT 扫描线 + 信号跟踪条 + REC 红点时间码。",
        default_params={"tag": "REC ● CAM-01"},
    ),
    ShotcraftRecipe(
        id="film_burn_leak_transition",
        name="暖色胶片烧灼漏光转场",
        category="电影叙事 / 情绪转场",
        texture="shader_fx",
        default_duration_sec=2.6,
        recommended_fps=60,
        low_memory_safe=True,
        description="35mm 橙红胶片光学漏光漫延 + 胶片齿孔边框 + 有机颗粒。",
        default_params={"reel": "KODAK 5219 // 35MM"},
    ),
]


def get_style_preset(preset_id: str) -> StylePreset:
    return STYLE_PRESETS.get(preset_id, STYLE_PRESETS["magazine_collage"])  # type: ignore[arg-type]


def list_style_presets() -> list[StylePreset]:
    return list(STYLE_PRESETS.values())


def list_shotcraft_recipes(texture: str | None = None) -> list[ShotcraftRecipe]:
    if texture:
        return [r for r in SHOTCRAFT_RECIPES if r.texture == texture]
    return list(SHOTCRAFT_RECIPES)


def _rgb_to_hex(rgb: tuple[int, int, int]) -> str:
    return "#{:02X}{:02X}{:02X}".format(
        max(0, min(255, int(rgb[0]))),
        max(0, min(255, int(rgb[1]))),
        max(0, min(255, int(rgb[2]))),
    )


def analyze_reference_video(
    video_path: str | Path,
    preset_hint: StylePresetId = "magazine_collage",
) -> StyleRulePack:
    """Analyze a reference video locally using FFmpeg frame sampling + Pillow/NumPy
    to extract cut pacing, dominant 3-color palette, and motion energy into an actionable StyleRulePack.
    """
    p = Path(video_path)
    if not p.exists():
        raise FileNotFoundError(f"对标视频不存在: {video_path}")

    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        # Sample 2 frames per second at small resolution for fast color & cut detection
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-v",
                "error",
                "-i",
                str(p),
                "-vf",
                "fps=2,scale=160:90",
                str(tmp_dir / "f_%04d.png"),
            ],
            check=True,
        )
        frames = sorted(tmp_dir.glob("f_*.png"))
        if not frames:
            preset = get_style_preset(preset_hint)
            return StyleRulePack(
                source_name=p.name,
                preset_id=preset.id,
                palette=preset.palette,
                avg_shot_sec=preset.avg_shot_sec,
                rules=["未能提取有效帧，已应用默认风格规则包"],
            )

        arrays: list[np.ndarray] = []
        for fp in frames[:120]:
            img = Image.open(fp).convert("RGB")
            arrays.append(np.asarray(img, dtype=np.float32))

        # Estimate shot cuts by frame-to-frame L1 difference at 2fps
        diffs: list[float] = []
        cuts = 1
        for i in range(1, len(arrays)):
            d = float(np.mean(np.abs(arrays[i] - arrays[i - 1])))
            diffs.append(d)
            if d > 22.0:
                cuts += 1

        duration_est = max(1.0, len(arrays) / 2.0)
        avg_shot_sec = round(max(1.5, min(5.0, duration_est / max(1, cuts))), 2)
        cuts_per_min = round(cuts * (60.0 / duration_est), 1)
        motion_energy = round(min(1.0, (float(np.mean(diffs)) if diffs else 12.0) / 35.0), 2)

        # Extract dominant dark bg, vibrant accent, and light text colors
        stacked = np.concatenate([a.reshape(-1, 3) for a in arrays[::max(1, len(arrays) // 12)]], axis=0)
        luma = 0.2126 * stacked[:, 0] + 0.7152 * stacked[:, 1] + 0.0722 * stacked[:, 2]
        sat = np.max(stacked, axis=1) - np.min(stacked, axis=1)

        dark_pixels = stacked[luma < 65]
        bg_rgb = tuple(np.median(dark_pixels, axis=0)) if len(dark_pixels) > 20 else (15, 23, 42)

        light_pixels = stacked[luma > 200]
        text_rgb = tuple(np.median(light_pixels, axis=0)) if len(light_pixels) > 20 else (250, 247, 240)

        vivid_pixels = stacked[(sat > 85) & (luma > 60)]
        if len(vivid_pixels) > 20:
            # Quantize to 16 bins to find most frequent vivid accent
            quant = (vivid_pixels // 24).astype(int)
            vals, counts = np.unique(quant, axis=0, return_counts=True)
            top_idx = int(np.argmax(counts))
            mask = np.all(quant == vals[top_idx], axis=1)
            accent_rgb = tuple(np.mean(vivid_pixels[mask], axis=0))
        else:
            accent_rgb = (245, 197, 24)

        preset = get_style_preset(preset_hint)
        palette = ColorPalette(
            bg_primary=_rgb_to_hex(bg_rgb),
            bg_secondary=preset.palette.bg_secondary,
            primary_text=_rgb_to_hex(text_rgb),
            muted_text=preset.palette.muted_text,
            accent=_rgb_to_hex(accent_rgb),
            secondary_accent=preset.palette.secondary_accent,
            danger=preset.palette.danger,
        )

        rules = [
            f"色板锁定：主背景 {palette.bg_primary} + 高亮强调 {palette.accent} + 警示撞色 {palette.danger}",
            f"节奏密度：平均每 {avg_shot_sec} 秒切镜一次（约 {cuts_per_min} 次/分钟），禁止超过 4.5 秒无视觉变化",
            "A-roll / B-roll 交替：全屏出镜与信息拼贴/B-roll 每 2–3.5 秒交替，同类型不连续超过 2 个",
            "毫秒级卡点：所有弹字、红章、转场音效严格对齐关键词说出的毫秒时刻，而非句首",
            "安全区规范：贴纸与组件仅放在胸前或角落安全区，绝对不遮挡人脸核心区域",
        ]

        pack = StyleRulePack(
            source_name=p.name,
            preset_id=preset_hint,
            palette=palette,
            avg_shot_sec=avg_shot_sec,
            ab_alternation_max_streak=2,
            sticker_safe_zone="chest_or_bottom_corner_no_face",
            rules=rules,
            detected_cuts_per_min=cuts_per_min,
            motion_energy=motion_energy,
        )
        try:
            from .ai_pipeline import multimodal_enhance_style_rules

            pack, _ = multimodal_enhance_style_rules(p, pack)
        except Exception:
            pass
        return pack
