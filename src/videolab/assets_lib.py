"""Rich Asset & Ammunition Library for VideoLab Pro:
- 64 curated vector SVG stickers across 8 categories (stamps, hand-drawn arrows, highlighters, magazine collage, speech bubbles, badges, data/comparison, reactions/AI)
- 14 high-craft procedural texture overlays (halftone, kraft paper, torn edge, 35mm film grain, leak, grid, CRT, aurora, riso, prism, vhs, etc.)
- 8 whole-video production templates (talking-head, product launch, comparison, AI tutorial, tech news flash, case study, listicle top5, SaaS feature drop)
- 6 typography / font packs with system font detection
- Unified B-roll Hub (Pexels / Pixabay / local vault + procedural animated motion B-roll generator)
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path
from typing import Any

import httpx

from .audio_fx import BGM_CATALOG, SFX_CATALOG


# ---------------- 64 Curated Vector SVG Stickers (8 Categories) ----------------

VECTOR_STICKERS: list[dict[str, str]] = [
    # 1. 红章印泥 (10)
    {"id": "stamp_pain", "name": "红章 · 核心痛点", "category": "红章印泥", "svg": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 240 96"><rect x="6" y="6" width="228" height="84" rx="10" fill="#E11D48" stroke="#FFFFFF" stroke-width="5"/><rect x="14" y="14" width="212" height="68" rx="6" fill="none" stroke="#FFFFFF" stroke-width="2" stroke-dasharray="6 4"/><text x="120" y="60" text-anchor="middle" font-family="sans-serif" font-size="34" font-weight="900" fill="#FFFFFF" letter-spacing="4">核心痛点</text></svg>'},
    {"id": "stamp_pitfall", "name": "红章 · 避坑指南", "category": "红章印泥", "svg": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 240 96"><rect x="6" y="6" width="228" height="84" rx="10" fill="#DC2626" stroke="#F5C518" stroke-width="5"/><text x="120" y="60" text-anchor="middle" font-family="sans-serif" font-size="34" font-weight="900" fill="#FFFFFF" letter-spacing="4">避坑指南</text></svg>'},
    {"id": "stamp_verified", "name": "绿章 · 真实实测", "category": "红章印泥", "svg": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 240 96"><rect x="6" y="6" width="228" height="84" rx="10" fill="#059669" stroke="#FFFFFF" stroke-width="5"/><text x="120" y="60" text-anchor="middle" font-family="sans-serif" font-size="34" font-weight="900" fill="#FFFFFF" letter-spacing="4">真实实测</text></svg>'},
    {"id": "stamp_warning", "name": "黄黑 · 高能预警", "category": "红章印泥", "svg": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 240 96"><rect x="6" y="6" width="228" height="84" rx="10" fill="#F5C518" stroke="#0F172A" stroke-width="6"/><text x="120" y="60" text-anchor="middle" font-family="sans-serif" font-size="34" font-weight="900" fill="#0F172A" letter-spacing="4">高能预警</text></svg>'},
    {"id": "stamp_exclusive", "name": "蓝底 · 独家干货", "category": "红章印泥", "svg": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 240 96"><rect x="6" y="6" width="228" height="84" rx="10" fill="#0F172A" stroke="#38BDF8" stroke-width="5"/><text x="120" y="60" text-anchor="middle" font-family="sans-serif" font-size="34" font-weight="900" fill="#38BDF8" letter-spacing="4">独家干货</text></svg>'},
    {"id": "stamp_recommend", "name": "圆章 · 强烈推荐", "category": "红章印泥", "svg": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 140 140"><circle cx="70" cy="70" r="62" fill="#E11D48" stroke="#FFFFFF" stroke-width="5"/><circle cx="70" cy="70" r="52" fill="none" stroke="#FFFFFF" stroke-width="2" stroke-dasharray="5 4"/><text x="70" y="64" text-anchor="middle" font-family="sans-serif" font-size="22" font-weight="900" fill="#FFFFFF">强烈</text><text x="70" y="92" text-anchor="middle" font-family="sans-serif" font-size="22" font-weight="900" fill="#F5C518">推荐</text></svg>'},
    {"id": "stamp_loss", "name": "红章 · 血亏慎入", "category": "红章印泥", "svg": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 240 96"><rect x="6" y="6" width="228" height="84" rx="8" fill="#991B1B" stroke="#FCA5A5" stroke-width="5"/><text x="120" y="60" text-anchor="middle" font-family="sans-serif" font-size="34" font-weight="900" fill="#FEF2F2" letter-spacing="4">血亏慎入</text></svg>'},
    {"id": "stamp_stay", "name": "黄章 · 别划走！", "category": "红章印泥", "svg": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 240 96"><rect x="6" y="6" width="228" height="84" rx="14" fill="#FACC15" stroke="#E11D48" stroke-width="6"/><text x="120" y="60" text-anchor="middle" font-family="sans-serif" font-size="34" font-weight="900" fill="#0F172A" letter-spacing="3">别划走！</text></svg>'},
    {"id": "stamp_mustbuy", "name": "翠章 · 闭眼直接冲", "category": "红章印泥", "svg": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 240 96"><rect x="6" y="6" width="228" height="84" rx="10" fill="#10B981" stroke="#0F172A" stroke-width="5"/><text x="120" y="60" text-anchor="middle" font-family="sans-serif" font-size="30" font-weight="900" fill="#0F172A" letter-spacing="2">闭眼直接冲</text></svg>'},
    {"id": "stamp_twist", "name": "紫章 · 结局反转", "category": "红章印泥", "svg": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 240 96"><rect x="6" y="6" width="228" height="84" rx="10" fill="#7C3AED" stroke="#F5C518" stroke-width="5"/><text x="120" y="60" text-anchor="middle" font-family="sans-serif" font-size="34" font-weight="900" fill="#FFFFFF" letter-spacing="4">结局反转</text></svg>'},
    # 2. 手绘箭头 (8)
    {"id": "arrow_curve_yellow", "name": "手绘弯箭头 · 黄", "category": "手绘箭头", "svg": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 180 120"><path d="M18 96 Q 78 18 152 46" fill="none" stroke="#F5C518" stroke-width="10" stroke-linecap="round"/><path d="M130 22 L160 48 L126 68" fill="none" stroke="#F5C518" stroke-width="10" stroke-linecap="round" stroke-linejoin="round"/></svg>'},
    {"id": "arrow_curve_red", "name": "手绘弯箭头 · 红", "category": "手绘箭头", "svg": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 180 120"><path d="M22 24 Q 78 104 154 70" fill="none" stroke="#E11D48" stroke-width="10" stroke-linecap="round"/><path d="M128 52 L160 68 L134 94" fill="none" stroke="#E11D48" stroke-width="10" stroke-linecap="round" stroke-linejoin="round"/></svg>'},
    {"id": "arrow_double", "name": "双向对比箭头", "category": "手绘箭头", "svg": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 80"><path d="M24 40 H176" stroke="#38BDF8" stroke-width="10" stroke-linecap="round"/><path d="M46 18 L20 40 L46 62 M154 18 L180 40 L154 62" fill="none" stroke="#38BDF8" stroke-width="10" stroke-linecap="round" stroke-linejoin="round"/></svg>'},
    {"id": "arrow_zigzag", "name": "闪电指向箭头", "category": "手绘箭头", "svg": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 180 100"><path d="M14 70 L68 24 L94 60 L156 26" fill="none" stroke="#F5C518" stroke-width="9" stroke-linecap="round" stroke-linejoin="round"/><path d="M132 14 L162 24 L148 52" fill="none" stroke="#F5C518" stroke-width="9" stroke-linecap="round" stroke-linejoin="round"/></svg>'},
    {"id": "arrow_down_bounce", "name": "向下重点指引", "category": "手绘箭头", "svg": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 140"><path d="M60 16 V112" stroke="#2BD49A" stroke-width="12" stroke-linecap="round"/><path d="M26 80 L60 118 L94 80" fill="none" stroke="#2BD49A" stroke-width="12" stroke-linecap="round" stroke-linejoin="round"/></svg>'},
    {"id": "arrow_loop", "name": "回旋绕圈箭头", "category": "手绘箭头", "svg": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 180 120"><path d="M22 92 C 40 20 110 20 96 68 C 86 98 134 96 156 54" fill="none" stroke="#FB923C" stroke-width="9" stroke-linecap="round"/><path d="M136 52 L160 48 L158 74" fill="none" stroke="#FB923C" stroke-width="9" stroke-linecap="round" stroke-linejoin="round"/></svg>'},
    {"id": "arrow_dashed", "name": "虚线流程指引", "category": "手绘箭头", "svg": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 80"><path d="M16 40 H156" stroke="#F5C518" stroke-width="8" stroke-dasharray="14 10" stroke-linecap="round"/><polygon points="150,20 188,40 150,60" fill="#F5C518"/></svg>'},
    {"id": "arrow_chevron_triple", "name": "三连推进箭头", "category": "手绘箭头", "svg": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 180 90"><path d="M24 18 L56 45 L24 72 M72 18 L104 45 L72 72 M120 18 L152 45 L120 72" fill="none" stroke="#38BDF8" stroke-width="11" stroke-linecap="round" stroke-linejoin="round"/></svg>'},
    # 3. 高亮标注 (8)
    {"id": "highlight_circle", "name": "荧光手绘圆圈", "category": "高亮标注", "svg": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 240 110"><ellipse cx="120" cy="56" rx="104" ry="40" fill="none" stroke="#F5C518" stroke-width="8" stroke-linecap="round" transform="rotate(-3 120 56)"/></svg>'},
    {"id": "highlight_underline", "name": "双笔荧光下划线", "category": "高亮标注", "svg": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 240 50"><path d="M12 22 Q120 8 228 20" fill="none" stroke="#F5C518" stroke-width="10" stroke-linecap="round"/><path d="M28 38 Q126 28 214 36" fill="none" stroke="#E11D48" stroke-width="6" stroke-linecap="round"/></svg>'},
    {"id": "highlight_box", "name": "手绘虚线重点框", "category": "高亮标注", "svg": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 240 100"><rect x="12" y="12" width="216" height="76" rx="10" fill="rgba(245,197,24,0.12)" stroke="#F5C518" stroke-width="6" stroke-dasharray="14 8"/></svg>'},
    {"id": "highlight_brackets", "name": "双括号金句夹", "category": "高亮标注", "svg": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 220 90"><path d="M36 12 H16 V78 H36 M184 12 H204 V78 H184" fill="none" stroke="#2BD49A" stroke-width="9" stroke-linecap="round" stroke-linejoin="round"/><text x="110" y="54" text-anchor="middle" font-family="sans-serif" font-size="24" font-weight="900" fill="#FFFFFF">划重点</text></svg>'},
    {"id": "highlight_marker_bar", "name": "荧光笔涂抹条", "category": "高亮标注", "svg": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 240 60"><polygon points="14,14 230,8 224,48 8,54" fill="#F5C518" fill-opacity="0.88"/><text x="120" y="38" text-anchor="middle" font-family="sans-serif" font-size="22" font-weight="900" fill="#0F172A">关键结论</text></svg>'},
    {"id": "highlight_wave", "name": "波浪强调底线", "category": "高亮标注", "svg": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 240 50"><path d="M10 28 Q 30 8 50 28 T 90 28 T 130 28 T 170 28 T 210 28 T 230 28" fill="none" stroke="#E11D48" stroke-width="8" stroke-linecap="round"/></svg>'},
    {"id": "highlight_star_burst", "name": "重点星标批注", "category": "高亮标注", "svg": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 120"><polygon points="60,8 73,42 110,44 80,66 90,104 60,82 30,104 40,66 10,44 47,42" fill="#F5C518" stroke="#0F172A" stroke-width="5"/></svg>'},
    {"id": "highlight_crosshair", "name": "瞄准镜锁定框", "category": "高亮标注", "svg": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 140 140"><circle cx="70" cy="70" r="46" fill="none" stroke="#E11D48" stroke-width="6"/><path d="M70 10 V34 M70 106 V130 M10 70 H34 M106 70 H130" stroke="#E11D48" stroke-width="6" stroke-linecap="round"/><circle cx="70" cy="70" r="8" fill="#F5C518"/></svg>'},
    # 4. 杂志拼贴 (8)
    {"id": "tape_kraft", "name": "杂志牛皮纸胶带", "category": "杂志拼贴", "svg": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 220 64"><polygon points="8,8 214,4 208,58 4,60" fill="#FDE68A" fill-opacity="0.88" stroke="#0F172A" stroke-width="2"/><line x1="20" y1="32" x2="200" y2="30" stroke="#D97706" stroke-opacity="0.3" stroke-width="2" stroke-dasharray="8 6"/></svg>'},
    {"id": "tape_hazard", "name": "黄黑警戒斜纹条", "category": "杂志拼贴", "svg": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 240 48"><rect width="240" height="48" rx="6" fill="#F5C518"/><path d="M-10 48 L24 0 H52 L18 48 Z M46 48 L80 0 H108 L74 48 Z M102 48 L136 0 H164 L130 48 Z M158 48 L192 0 H220 L186 48 Z" fill="#0F172A"/></svg>'},
    {"id": "icon_quote", "name": "杂志超大引号", "category": "杂志拼贴", "svg": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 140 100"><text x="70" y="88" text-anchor="middle" font-family="Georgia,serif" font-size="112" font-weight="900" fill="#F5C518">“</text></svg>'},
    {"id": "collage_sticky_note", "name": "手撕便利贴纸", "category": "杂志拼贴", "svg": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 180 140"><polygon points="10,12 170,8 166,126 14,132" fill="#FEF08A" stroke="#0F172A" stroke-width="4"/><rect x="58" y="2" width="64" height="18" fill="#E11D48" fill-opacity="0.85"/><text x="90" y="78" text-anchor="middle" font-family="sans-serif" font-size="22" font-weight="900" fill="#0F172A">实操笔记</text></svg>'},
    {"id": "collage_paperclip", "name": "金属回形针", "category": "杂志拼贴", "svg": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 140"><path d="M36 106 V36 C36 20 64 20 64 36 V100 C64 114 44 114 44 100 V46" fill="none" stroke="#CBD5E1" stroke-width="8" stroke-linecap="round"/></svg>'},
    {"id": "collage_barcode", "name": "报刊条形码标签", "category": "杂志拼贴", "svg": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 220 80"><rect width="220" height="80" rx="6" fill="#FAF7F0" stroke="#0F172A" stroke-width="4"/><g fill="#0F172A"><rect x="18" y="14" width="6" height="42"/><rect x="28" y="14" width="3" height="42"/><rect x="36" y="14" width="9" height="42"/><rect x="50" y="14" width="4" height="42"/><rect x="60" y="14" width="7" height="42"/><rect x="74" y="14" width="3" height="42"/><rect x="82" y="14" width="8" height="42"/><rect x="96" y="14" width="5" height="42"/><rect x="108" y="14" width="10" height="42"/><rect x="124" y="14" width="4" height="42"/><rect x="134" y="14" width="6" height="42"/><rect x="148" y="14" width="8" height="42"/><rect x="164" y="14" width="4" height="42"/><rect x="174" y="14" width="9" height="42"/><rect x="190" y="14" width="6" height="42"/></g><text x="110" y="72" text-anchor="middle" font-family="monospace" font-size="13" font-weight="700" fill="#0F172A">ISSUE #2026-PRO</text></svg>'},
    {"id": "collage_headline_strip", "name": "黑黄报刊头条条", "category": "杂志拼贴", "svg": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 240 70"><rect x="4" y="6" width="232" height="58" fill="#0F172A" stroke="#F5C518" stroke-width="4"/><rect x="10" y="12" width="56" height="46" fill="#E11D48"/><text x="38" y="42" text-anchor="middle" font-family="sans-serif" font-size="20" font-weight="900" fill="#FFFFFF">头条</text><text x="148" y="43" text-anchor="middle" font-family="sans-serif" font-size="22" font-weight="900" fill="#F5C518">深度拆解</text></svg>'},
    {"id": "collage_postage", "name": "复古邮票齿孔框", "category": "杂志拼贴", "svg": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 160 120"><rect x="10" y="10" width="140" height="100" fill="#FAF7F0" stroke="#E11D48" stroke-width="6" stroke-dasharray="10 6"/><text x="80" y="66" text-anchor="middle" font-family="monospace" font-size="22" font-weight="900" fill="#0F172A">AIR MAIL</text></svg>'},
    # 5. 口播气泡 (8)
    {"id": "bubble_comic_boom", "name": "漫画爆炸吐槽框", "category": "口播气泡", "svg": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 220 130"><polygon points="110,8 134,34 186,18 172,56 212,74 166,90 176,122 126,104 102,126 84,98 32,116 50,82 10,64 54,48 40,16 90,34" fill="#F5C518" stroke="#0F172A" stroke-width="5"/><text x="110" y="75" text-anchor="middle" font-family="sans-serif" font-size="28" font-weight="900" fill="#E11D48">炸裂!</text></svg>'},
    {"id": "bubble_wechat_l", "name": "评论提问气泡", "category": "口播气泡", "svg": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 240 88"><rect x="18" y="10" width="212" height="64" rx="16" fill="#FFFFFF" stroke="#0F172A" stroke-width="4"/><polygon points="18,46 4,56 20,62" fill="#FFFFFF" stroke="#0F172A" stroke-width="3"/><text x="124" y="50" text-anchor="middle" font-family="sans-serif" font-size="22" font-weight="800" fill="#0F172A">这真的靠谱吗？</text></svg>'},
    {"id": "bubble_wechat_r", "name": "绿底高赞回复泡", "category": "口播气泡", "svg": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 240 88"><rect x="10" y="10" width="212" height="64" rx="16" fill="#2BD49A" stroke="#0F172A" stroke-width="4"/><polygon points="222,46 236,56 220,62" fill="#2BD49A" stroke="#0F172A" stroke-width="3"/><text x="116" y="50" text-anchor="middle" font-family="sans-serif" font-size="22" font-weight="900" fill="#0F172A">实测直接省3小时</text></svg>'},
    {"id": "bubble_hot_search", "name": "热搜词条牌", "category": "口播气泡", "svg": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 240 72"><rect x="4" y="8" width="232" height="56" rx="28" fill="#1E293B" stroke="#FB923C" stroke-width="4"/><rect x="16" y="20" width="38" height="32" rx="8" fill="#E11D48"/><text x="35" y="43" text-anchor="middle" font-family="sans-serif" font-size="18" font-weight="900" fill="#FFFFFF">热</text><text x="142" y="44" text-anchor="middle" font-family="sans-serif" font-size="20" font-weight="800" fill="#FFFFFF">#AI全自动剪辑</text></svg>'},
    {"id": "bubble_danmaku", "name": "高能弹幕高亮条", "category": "口播气泡", "svg": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 240 62"><rect x="4" y="6" width="232" height="50" rx="25" fill="rgba(15,23,42,0.88)" stroke="#F5C518" stroke-width="3"/><text x="120" y="39" text-anchor="middle" font-family="sans-serif" font-size="20" font-weight="800" fill="#F5C518">前方高能 · 建议收藏</text></svg>'},
    {"id": "bubble_speech_shout", "name": "红边呐喊气泡", "category": "口播气泡", "svg": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 220 96"><rect x="8" y="8" width="204" height="62" rx="14" fill="#E11D48" stroke="#FFFFFF" stroke-width="4"/><polygon points="56,70 40,90 80,70" fill="#E11D48"/><text x="110" y="48" text-anchor="middle" font-family="sans-serif" font-size="24" font-weight="900" fill="#FFFFFF">千万别踩坑!</text></svg>'},
    {"id": "bubble_think", "name": "灵感思考泡泡", "category": "口播气泡", "svg": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 110"><ellipse cx="106" cy="46" rx="76" ry="34" fill="#0F172A" stroke="#38BDF8" stroke-width="4"/><circle cx="42" cy="86" r="9" fill="#38BDF8"/><circle cx="24" cy="98" r="5" fill="#38BDF8"/><text x="106" y="54" text-anchor="middle" font-family="sans-serif" font-size="22" font-weight="800" fill="#FFFFFF">底层逻辑?</text></svg>'},
    {"id": "bubble_sub_tag", "name": "口播金句角条", "category": "口播气泡", "svg": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 240 68"><rect x="4" y="8" width="232" height="52" rx="8" fill="#F5C518"/><rect x="4" y="8" width="12" height="52" fill="#E11D48"/><text x="128" y="42" text-anchor="middle" font-family="sans-serif" font-size="22" font-weight="900" fill="#0F172A">记住这句话！</text></svg>'},
    # 6. 角标徽章 (8)
    {"id": "badge_60fps", "name": "徽章 · 60FPS ULTRA", "category": "角标徽章", "svg": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 180 56"><rect x="3" y="3" width="174" height="50" rx="25" fill="#0F172A" stroke="#2BD49A" stroke-width="4"/><text x="90" y="36" text-anchor="middle" font-family="monospace" font-size="22" font-weight="900" fill="#2BD49A">60FPS PRO</text></svg>'},
    {"id": "badge_vs", "name": "徽章 · 闪电 VS", "category": "角标徽章", "svg": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 120"><circle cx="60" cy="60" r="52" fill="#E11D48" stroke="#FFFFFF" stroke-width="6"/><text x="60" y="76" text-anchor="middle" font-family="sans-serif" font-style="italic" font-size="48" font-weight="900" fill="#FFFFFF">VS</text></svg>'},
    {"id": "badge_new", "name": "徽章 · NEW 爆款", "category": "角标徽章", "svg": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 160 64"><rect x="4" y="4" width="152" height="56" rx="12" fill="#F5C518" stroke="#0F172A" stroke-width="5"/><text x="80" y="42" text-anchor="middle" font-family="monospace" font-size="28" font-weight="900" fill="#0F172A">NEW ★</text></svg>'},
    {"id": "badge_01", "name": "编号章 · 01", "category": "角标徽章", "svg": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100"><rect x="6" y="6" width="88" height="88" rx="16" fill="#0F172A" stroke="#F5C518" stroke-width="6"/><text x="50" y="68" text-anchor="middle" font-family="monospace" font-size="48" font-weight="900" fill="#F5C518">01</text></svg>'},
    {"id": "badge_4k", "name": "徽章 · 4K HDR", "category": "角标徽章", "svg": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 160 60"><rect x="4" y="4" width="152" height="52" rx="10" fill="#0F172A" stroke="#38BDF8" stroke-width="4"/><text x="80" y="38" text-anchor="middle" font-family="monospace" font-size="24" font-weight="900" fill="#38BDF8">4K · HDR</text></svg>'},
    {"id": "badge_top1", "name": "金冠 · TOP 1", "category": "角标徽章", "svg": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 160 68"><rect x="4" y="6" width="152" height="56" rx="28" fill="#F5C518" stroke="#FFFFFF" stroke-width="4"/><text x="80" y="43" text-anchor="middle" font-family="sans-serif" font-size="26" font-weight="900" fill="#0F172A">👑 TOP 1</text></svg>'},
    {"id": "badge_free", "name": "开源免费角标", "category": "角标徽章", "svg": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 180 60"><rect x="4" y="4" width="172" height="52" rx="12" fill="#059669" stroke="#FFFFFF" stroke-width="4"/><text x="90" y="38" text-anchor="middle" font-family="sans-serif" font-size="24" font-weight="900" fill="#FFFFFF">开源免费</text></svg>'},
    {"id": "badge_cta_triple", "name": "一键三连引导条", "category": "角标徽章", "svg": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 240 66"><rect x="4" y="6" width="232" height="54" rx="27" fill="#E11D48" stroke="#F5C518" stroke-width="4"/><text x="120" y="41" text-anchor="middle" font-family="sans-serif" font-size="22" font-weight="900" fill="#FFFFFF">👍 点赞 · ⭐ 收藏</text></svg>'},
    # 7. 数据对比 (6)
    {"id": "data_up_green", "name": "增长暴涨绿箭", "category": "数据对比", "svg": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 180 86"><rect x="4" y="6" width="172" height="74" rx="14" fill="#064E3B" stroke="#10B981" stroke-width="4"/><text x="90" y="54" text-anchor="middle" font-family="monospace" font-size="30" font-weight="900" fill="#34D399">▲ +320%</text></svg>'},
    {"id": "data_down_red", "name": "耗时暴降红牌", "category": "数据对比", "svg": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 180 86"><rect x="4" y="6" width="172" height="74" rx="14" fill="#7F1D1D" stroke="#F87171" stroke-width="4"/><text x="90" y="54" text-anchor="middle" font-family="monospace" font-size="30" font-weight="900" fill="#FCA5A5">▼ -90%</text></svg>'},
    {"id": "data_5stars", "name": "五星满分评星", "category": "数据对比", "svg": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 220 56"><rect x="2" y="4" width="216" height="48" rx="24" fill="#0F172A" stroke="#F5C518" stroke-width="3"/><text x="110" y="37" text-anchor="middle" font-family="sans-serif" font-size="26" fill="#F5C518">★★★★★</text></svg>'},
    {"id": "data_price_slash", "name": "价格划线对比签", "category": "数据对比", "svg": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 220 82"><rect x="4" y="6" width="212" height="70" rx="12" fill="#0F172A" stroke="#F5C518" stroke-width="4"/><text x="56" y="49" text-anchor="middle" font-family="monospace" font-size="22" fill="#94A3B8">¥999</text><line x1="22" y1="42" x2="90" y2="42" stroke="#E11D48" stroke-width="4"/><text x="154" y="51" text-anchor="middle" font-family="monospace" font-size="30" font-weight="900" fill="#F5C518">¥0</text></svg>'},
    {"id": "data_100pct", "name": "100分 满分体检章", "category": "数据对比", "svg": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 180 74"><rect x="4" y="6" width="172" height="62" rx="14" fill="#10B981" stroke="#FFFFFF" stroke-width="4"/><text x="90" y="47" text-anchor="middle" font-family="monospace" font-size="28" font-weight="900" fill="#FFFFFF">100 PASS</text></svg>'},
    {"id": "data_pk_badge", "name": "红蓝 PK 对决牌", "category": "数据对比", "svg": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 180 72"><rect x="4" y="6" width="84" height="60" rx="10" fill="#E11D48"/><rect x="92" y="6" width="84" height="60" rx="10" fill="#2563EB"/><text x="46" y="45" text-anchor="middle" font-family="sans-serif" font-size="24" font-weight="900" fill="#FFFFFF">旧法</text><text x="134" y="45" text-anchor="middle" font-family="sans-serif" font-size="24" font-weight="900" fill="#FFFFFF">AI版</text></svg>'},
    # 8. 情绪与AI (8)
    {"id": "icon_check", "name": "对勾 · 推荐做法", "category": "情绪与AI", "svg": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100"><circle cx="50" cy="50" r="44" fill="#10B981"/><path d="M28 52 L44 68 L74 34" fill="none" stroke="#FFFFFF" stroke-width="11" stroke-linecap="round" stroke-linejoin="round"/></svg>'},
    {"id": "icon_cross", "name": "红叉 · 避坑错误", "category": "情绪与AI", "svg": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100"><circle cx="50" cy="50" r="44" fill="#EF4444"/><path d="M32 32 L68 68 M68 32 L32 68" stroke="#FFFFFF" stroke-width="11" stroke-linecap="round"/></svg>'},
    {"id": "icon_spark", "name": "四角高光星芒", "category": "情绪与AI", "svg": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 120"><path d="M60 8 L72 48 L112 60 L72 72 L60 112 L48 72 L8 60 L48 48 Z" fill="#F5C518" stroke="#FFFFFF" stroke-width="4"/></svg>'},
    {"id": "icon_cursor", "name": "AI 多光标指针", "category": "情绪与AI", "svg": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 120"><polygon points="18,12 18,96 42,74 62,108 76,100 56,66 90,66" fill="#2BD49A" stroke="#0F172A" stroke-width="6" stroke-linejoin="round"/></svg>'},
    {"id": "icon_fire", "name": "热榜火焰标", "category": "情绪与AI", "svg": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 120"><path d="M64 12 C84 36 96 54 92 78 C88 98 72 108 58 108 C38 108 26 92 28 72 C30 56 42 46 44 34 C50 42 52 46 56 44 C54 30 58 20 64 12 Z" fill="#FB923C" stroke="#E11D48" stroke-width="5"/></svg>'},
    {"id": "icon_ai_chip", "name": "AI 芯片引擎标", "category": "情绪与AI", "svg": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 120"><rect x="24" y="24" width="72" height="72" rx="14" fill="#0F172A" stroke="#38BDF8" stroke-width="6"/><text x="60" y="70" text-anchor="middle" font-family="monospace" font-size="32" font-weight="900" fill="#38BDF8">AI</text></svg>'},
    {"id": "icon_bulb", "name": "灵感灯泡标", "category": "情绪与AI", "svg": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 120"><circle cx="60" cy="48" r="30" fill="#F5C518" stroke="#0F172A" stroke-width="5"/><rect x="46" y="78" width="28" height="22" rx="6" fill="#94A3B8" stroke="#0F172A" stroke-width="4"/></svg>'},
    {"id": "icon_alert_tri", "name": "黄黑警报三角", "category": "情绪与AI", "svg": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 110"><polygon points="60,10 110,98 10,98" fill="#F5C518" stroke="#0F172A" stroke-width="6" stroke-linejoin="round"/><text x="60" y="84" text-anchor="middle" font-family="sans-serif" font-size="48" font-weight="900" fill="#0F172A">!</text></svg>'},
]


# ---------------- 14 High-Craft Procedural Texture Overlays ----------------

TEXTURE_OVERLAYS: list[dict[str, str]] = [
    {"id": "newspaper_halftone", "name": "报纸网点 Halftone", "category": "杂志拼贴", "css_bg": "radial-gradient(rgba(245,197,24,0.22) 1.6px, transparent 1.6px)", "css_size": "14px 14px", "desc": "经典印刷网点纹理，商业杂志风标配"},
    {"id": "kraft_paper_grain", "name": "暖调牛皮纸纹", "category": "杂志拼贴", "css_bg": "repeating-linear-gradient(45deg, rgba(253,230,138,0.06) 0 2px, transparent 2px 8px)", "css_size": "24px 24px", "desc": "复古拼贴纸张纤维底纹"},
    {"id": "torn_paper_edge", "name": "手撕纸边蒙版", "category": "杂志拼贴", "css_bg": "linear-gradient(135deg, rgba(250,247,240,0.12) 25%, transparent 25%)", "css_size": "18px 18px", "desc": "锯齿感撕纸边缘，适合吐槽与图文拼贴"},
    {"id": "film_grain_35mm", "name": "35mm 胶片颗粒", "category": "电影质感", "css_bg": "repeating-radial-gradient(circle at 20% 30%, rgba(255,255,255,0.08) 0 1px, transparent 1px 5px)", "css_size": "12px 12px", "desc": "低噪点有机胶片颗粒，消除 AI 塑料感"},
    {"id": "anamorphic_leak", "name": "电影暖色漏光", "category": "电影质感", "css_bg": "radial-gradient(ellipse at 85% 20%, rgba(251,146,60,0.28), transparent 55%)", "css_size": "100% 100%", "desc": "角落温暖光学漏光，提升高级氛围"},
    {"id": "blueprint_grid", "name": "工程蓝图方格", "category": "科技界面", "css_bg": "linear-gradient(to right, rgba(56,189,248,0.12) 1px, transparent 1px), linear-gradient(to bottom, rgba(56,189,248,0.12) 1px, transparent 1px)", "css_size": "48px 48px", "desc": "精准对齐架构图与 AI 流程演示底网"},
    {"id": "crt_scanlines", "name": "复古 CRT 扫描线", "category": "赛博科技", "css_bg": "repeating-linear-gradient(0deg, rgba(255,255,255,0.05) 0 1px, transparent 1px 4px)", "css_size": "100% 4px", "desc": "极细监视器扫描线，适合代码与终端框"},
    {"id": "aurora_mesh", "name": "流体极光光斑", "category": "高级发布会", "css_bg": "radial-gradient(circle at 30% 30%, rgba(56,189,248,0.25), transparent 50%), radial-gradient(circle at 75% 70%, rgba(168,85,247,0.22), transparent 50%)", "css_size": "100% 100%", "desc": "HyperFrames 产品发布片柔和背景光晕"},
    {"id": "dot_matrix_cyan", "name": "赛博青点阵矩阵", "category": "赛博科技", "css_bg": "radial-gradient(rgba(56,189,248,0.28) 1.5px, transparent 1.5px)", "css_size": "16px 16px", "desc": "高精密科技界面点阵背景，适配数据面板"},
    {"id": "riso_print_noise", "name": "孔版印刷 Riso 颗粒", "category": "杂志拼贴", "css_bg": "radial-gradient(rgba(225,29,72,0.16) 1px, transparent 1px), radial-gradient(rgba(245,197,24,0.14) 1px, transparent 1px)", "css_size": "10px 10px", "desc": "红黄双色错版油墨质感，杂志风高阶叠层"},
    {"id": "vignette_cinema", "name": "影院暗角聚焦罩", "category": "电影质感", "css_bg": "radial-gradient(circle at center, transparent 48%, rgba(0,0,0,0.68) 100%)", "css_size": "100% 100%", "desc": "四周柔和压暗，瞬间把视线锁在屏幕中心"},
    {"id": "prism_rainbow", "name": "光学棱镜微色散", "category": "高级发布会", "css_bg": "linear-gradient(125deg, rgba(56,189,248,0.16) 0%, rgba(168,85,247,0.14) 45%, rgba(251,146,60,0.18) 100%)", "css_size": "100% 100%", "desc": "轻透光学折射氛围层，适合产品特写"},
    {"id": "paper_fold_crease", "name": "海报十字折痕线", "category": "杂志拼贴", "css_bg": "linear-gradient(to right, transparent 49.6%, rgba(255,255,255,0.14) 50%, transparent 50.4%), linear-gradient(to bottom, transparent 49.6%, rgba(255,255,255,0.14) 50%, transparent 50.4%)", "css_size": "100% 100%", "desc": "复古折叠印刷海报的真实纸面折痕感"},
    {"id": "vhs_tracking", "name": "VHS 磁带噪波条", "category": "赛博科技", "css_bg": "repeating-linear-gradient(0deg, rgba(43,212,154,0.06) 0 2px, transparent 2px 7px)", "css_size": "100% 7px", "desc": "复古录像带跟踪噪波，强化反转与科技评测"},
]


# ---------------- 8 Whole-Video Production Templates ----------------

VIDEO_TEMPLATES: list[dict[str, Any]] = [
    {
        "id": "viral_talking_head_30s",
        "name": "30 秒商业杂志爆款口播模板",
        "style_preset": "magazine_collage",
        "bgm_mood": "magazine_funk",
        "aspect": "9:16",
        "fps": 30,
        "duration_sec": 18.0,
        "desc": "芥末黄网点拼贴 + 关键词毫秒红章 + 斜切 VS + 聚光灯金句 + 关注引导片尾",
        "rows": [
            {"row_id": 1, "start": 0.0, "end": 3.0, "trigger_word": "炸裂", "trigger_time": 0.6, "roll_type": "B-roll", "component_type": "magazine_collage", "texture": "spring_ui", "speaker_layout": "pip_bottom_left", "speaker_shape": "rounded", "speaker_x": 24.0, "speaker_y": 64.0, "speaker_scale": 0.36, "title": "别再用旧方法手剪了", "subtitle": "0.6 秒首屏大标题 + 关键词红章砸屏", "sfx": "slam", "data": {"stamp": "核心痛点", "headline": "别再用旧方法手剪了", "body": "3 小时手剪的工作，现在 AI 19 秒直接交时间轴"}},
            {"row_id": 2, "start": 3.0, "end": 6.0, "trigger_word": "VS", "trigger_time": 4.2, "roll_type": "Split", "component_type": "vs_split", "texture": "spring_ui", "speaker_layout": "pip_bottom_left", "speaker_shape": "rounded", "speaker_x": 24.0, "speaker_y": 64.0, "speaker_scale": 0.36, "title": "效率直接拉满", "subtitle": "前后方案硬核对比", "sfx": "slam", "data": {"left_title": "传统手剪 3 小时", "left_desc": "切静音、对字幕、找贴纸", "right_title": "VideoLab 19 秒", "right_desc": "毫秒卡点 + 9条自动去坑", "vs_text": "VS"}},
            {"row_id": 3, "start": 6.0, "end": 9.0, "trigger_word": "第一", "trigger_time": 6.4, "roll_type": "A-roll", "component_type": "chapter_impact", "texture": "spring_ui", "speaker_layout": "hidden", "title": "三步直接抄作业", "subtitle": "整屏红底章节冲击", "sfx": "whoosh", "data": {"chapter_num": "01", "chapter_title": "对标拆解规则", "kicker": "STEP ONE"}},
            {"row_id": 4, "start": 9.0, "end": 12.0, "trigger_word": "数据", "trigger_time": 10.2, "roll_type": "B-roll", "component_type": "chart_reveal", "texture": "2d_canvas", "speaker_layout": "pip_bottom_left", "speaker_shape": "rounded", "speaker_x": 24.0, "speaker_y": 64.0, "speaker_scale": 0.36, "title": "实测完播率提升", "subtitle": "动态增长趋势曲线", "sfx": "tick", "data": {"bars": [{"label": "传统", "value": 24}, {"label": "粗剪", "value": 46}, {"label": "卡点", "value": 72}, {"label": "杂志风", "value": 94}], "unit": "%", "highlight_label": "+291% 提升"}},
            {"row_id": 5, "start": 12.0, "end": 15.0, "trigger_word": "聚焦", "trigger_time": 13.1, "roll_type": "B-roll", "component_type": "spotlight_focus", "texture": "shader_fx", "speaker_layout": "pip_bottom_left", "speaker_shape": "rounded", "speaker_x": 24.0, "speaker_y": 64.0, "speaker_scale": 0.36, "title": "聚光灯锁定唯一核心", "subtitle": "眼光比工具更值钱", "sfx": "sparkle", "data": {"kicker": "CORE RULE", "focus_text": "喂对标，AI 秒复刻", "sub_points": ["毫秒对齐关键词", "贴纸绝不遮挡人脸", "渲染后自动视觉 QA"]}},
            {"row_id": 6, "start": 15.0, "end": 18.0, "trigger_word": "收藏", "trigger_time": 15.8, "roll_type": "A-roll", "component_type": "outro_cta", "texture": "spring_ui", "speaker_layout": "pip_bottom_left", "speaker_shape": "rounded", "speaker_x": 24.0, "speaker_y": 64.0, "speaker_scale": 0.36, "title": "点赞收藏防走丢", "subtitle": "评论区扣 666 领同款工作台", "sfx": "chime", "data": {"cta_main": "一键三连 · 下期见", "tags": ["VideoLab Pro", "60FPS", "开源免费"], "handle": "@VIDEOLAB"}},
        ],
    },
    {
        "id": "product_launch_hyper",
        "name": "HyperFrames 极简产品发布会模板",
        "style_preset": "hyperframes_minimal",
        "bgm_mood": "launch_epic",
        "aspect": "16:9",
        "fps": 30,
        "duration_sec": 15.0,
        "desc": "苹果发布会质感：3D 透视产品墙 + 20 格动效矩阵 + 代码对比终端 + 增长曲线 + 片尾收束",
        "rows": [
            {"row_id": 1, "start": 0.0, "end": 3.0, "trigger_word": "发布", "trigger_time": 0.6, "roll_type": "B-roll", "component_type": "opener_wall", "texture": "camera_3d", "speaker_layout": "hidden", "title": "VideoLab Pro 2.0", "subtitle": "新一代 AI 导演自动化剪辑工作台", "sfx": "swoosh_deep", "data": {"cards": ["7轨避坑引擎", "24套60fps配方", "64款矢量贴纸", "关键帧视觉QA"], "sticker": "60FPS ULTRA"}},
            {"row_id": 2, "start": 3.0, "end": 6.0, "trigger_word": "20种", "trigger_time": 4.0, "roll_type": "B-roll", "component_type": "kinetic_wall", "texture": "2d_canvas", "speaker_layout": "hidden", "title": "20 格低内存动效矩阵", "subtitle": "8GB 内存流畅跑出 3D 质感", "sfx": "sparkle", "data": {"cols": 4, "rows": 3, "zoom_index": 5, "label": "2D MATH ENGINE"}},
            {"row_id": 3, "start": 6.0, "end": 9.0, "trigger_word": "命令", "trigger_time": 7.1, "roll_type": "B-roll", "component_type": "code_diff_terminal", "texture": "spring_ui", "speaker_layout": "hidden", "title": "一行指令直出成片", "subtitle": "MCP + CLI 双驱动", "sfx": "keyboard", "data": {"filename": "workflow.sh", "before": "# 手动切静音、逐帧拉关键帧、导出报错", "after": "videolab motion --recipe kinetic_20_wall --fps 60", "status": "ALL 16 TESTS PASSED"}},
            {"row_id": 4, "start": 9.0, "end": 12.0, "trigger_word": "翻倍", "trigger_time": 10.0, "roll_type": "B-roll", "component_type": "chart_reveal", "texture": "2d_canvas", "speaker_layout": "hidden", "title": "出片速度提升 10 倍", "subtitle": "端到端自动质检零返工", "sfx": "tick", "data": {"bars": [{"label": "脚本", "value": 18}, {"label": "粗剪", "value": 42}, {"label": "动效", "value": 78}, {"label": "成片", "value": 100}], "unit": "%", "highlight_label": "10× FASTER"}},
            {"row_id": 5, "start": 12.0, "end": 15.0, "trigger_word": "立即", "trigger_time": 12.8, "roll_type": "B-roll", "component_type": "outro_cta", "texture": "shader_fx", "speaker_layout": "hidden", "title": "立即体验 VideoLab Pro", "subtitle": "开源免费 · 开箱即用", "sfx": "chime", "data": {"cta_main": "pip install -e . && videolab serve", "tags": ["OpenReel NLE", "Shadcn Admin", "Remotion"], "handle": "github.com/dakuan317-ai/codex"}},
        ],
    },
    {
        "id": "before_after_review",
        "name": "硬核前后对比测评模板",
        "style_preset": "cyber_desk",
        "bgm_mood": "tension_cinematic",
        "aspect": "16:9",
        "fps": 30,
        "duration_sec": 12.0,
        "desc": "痛点评论瀑流 + 斜切 VS 对决 + 撕纸拼贴实证 + 数据结论",
        "rows": [
            {"row_id": 1, "start": 0.0, "end": 3.0, "trigger_word": "吐槽", "trigger_time": 0.8, "roll_type": "B-roll", "component_type": "chat_bubble_flow", "texture": "spring_ui", "speaker_layout": "pip_bottom_left", "speaker_shape": "rounded", "speaker_x": 16.0, "speaker_y": 64.0, "speaker_scale": 0.36, "title": "评论区都在问的坑", "subtitle": "真实痛点弹窗瀑流", "sfx": "notification", "data": {"messages": [{"user": "剪辑新手", "text": "转场总报 Nothing ends where this clip starts！", "side": "left"}, {"user": "AI 博主", "text": "8G 内存一开 3D 画布浏览器直接卡爆！", "side": "left"}, {"user": "VideoLab", "text": "9 条去坑守卫 + 2D 数学引擎一次全解决", "side": "right"}]}},
            {"row_id": 2, "start": 3.0, "end": 6.0, "trigger_word": "VS", "trigger_time": 4.2, "roll_type": "Split", "component_type": "vs_split", "texture": "spring_ui", "speaker_layout": "pip_bottom_left", "speaker_shape": "rounded", "speaker_x": 16.0, "speaker_y": 64.0, "speaker_scale": 0.36, "title": "真实对比", "subtitle": "踩坑版 vs 去坑工作台", "sfx": "slam", "data": {"left_title": "裸奔跑脚本", "left_desc": "帧错位 · 黑屏 · 挡脸", "right_title": "VideoLab 守卫", "right_desc": "整数帧 · 安全区 · QA 截图廊", "vs_text": "VS"}},
            {"row_id": 3, "start": 6.0, "end": 9.0, "trigger_word": "实证", "trigger_time": 7.1, "roll_type": "B-roll", "component_type": "torn_paper_gallery", "texture": "spring_ui", "speaker_layout": "pip_bottom_left", "speaker_shape": "rounded", "speaker_x": 16.0, "speaker_y": 64.0, "speaker_scale": 0.36, "title": "多维实测拼贴墙", "subtitle": "每一项都跑通真实测试", "sfx": "paper_rip", "data": {"cards": [{"tag": "01 多轨", "title": "7 轨自动分离 A1", "note": "彻底告别音轨丢块"}, {"tag": "02 卡点", "title": "毫秒级关键词触发", "note": "精准卡在吐字瞬间"}, {"tag": "03 质检", "title": "关键帧自动扫雷", "note": "空白帧与黑边零容忍"}]}},
            {"row_id": 4, "start": 9.0, "end": 12.0, "trigger_word": "100分", "trigger_time": 10.0, "roll_type": "B-roll", "component_type": "stat_counter", "texture": "2d_canvas", "speaker_layout": "pip_bottom_left", "speaker_shape": "rounded", "speaker_x": 16.0, "speaker_y": 64.0, "speaker_scale": 0.36, "title": "去坑体检满分通过", "subtitle": "开箱即用，告别返工", "sfx": "chime", "data": {"value": 100, "suffix": "%", "unit": "自动去坑覆盖", "kicker": "PREFLIGHT PASS"}},
        ],
    },
    {
        "id": "ai_tutorial_workflow",
        "name": "AI 工具实战与代码教程模板",
        "style_preset": "cinema_shader",
        "bgm_mood": "cyber_pulse",
        "aspect": "16:9",
        "fps": 30,
        "duration_sec": 12.0,
        "desc": "胶片极光质感：架构流程图 + 代码对比终端 + 聚光灯核心指令 + 关注收尾",
        "rows": [
            {"row_id": 1, "start": 0.0, "end": 3.0, "trigger_word": "全流程", "trigger_time": 0.8, "roll_type": "B-roll", "component_type": "diagram_flow", "texture": "camera_3d", "speaker_layout": "pip_bottom_left", "speaker_shape": "rounded", "speaker_x": 16.0, "speaker_y": 64.0, "speaker_scale": 0.36, "title": "AI 剪辑四步工作流", "subtitle": "从素材到成片全自动", "sfx": "whoosh", "data": {"nodes": ["ASR 词级对齐", "对标风格拆解", "24 套动效配方", "关键帧视觉 QA"], "center": "VideoLab Pro"}},
            {"row_id": 2, "start": 3.0, "end": 6.0, "trigger_word": "代码", "trigger_time": 4.1, "roll_type": "B-roll", "component_type": "code_diff_terminal", "texture": "spring_ui", "speaker_layout": "pip_bottom_left", "speaker_shape": "rounded", "speaker_x": 16.0, "speaker_y": 64.0, "speaker_scale": 0.36, "title": "终端一行跑通", "subtitle": "接入 Antigravity Neon", "sfx": "keyboard", "data": {"filename": "~/.zshrc", "before": "agy  # 每次手动确认、选模型", "after": "alias neon='agy --model gemini-4-neon-high --dangerously-skip-permissions'", "status": "READY TO RUN"}},
            {"row_id": 3, "start": 6.0, "end": 9.0, "trigger_word": "重点", "trigger_time": 7.0, "roll_type": "B-roll", "component_type": "spotlight_focus", "texture": "shader_fx", "speaker_layout": "pip_bottom_left", "speaker_shape": "rounded", "speaker_x": 16.0, "speaker_y": 64.0, "speaker_scale": 0.36, "title": "记住这一句提示词", "subtitle": "先审表，再渲染，最后自查截图", "sfx": "sparkle", "data": {"kicker": "GOLDEN PROMPT", "focus_text": "先出《视觉编排表》给我确认", "sub_points": ["每 2-3.5s 交替 A/B-roll", "所有动效卡在关键词毫秒点", "自动抽检 0.6s 首屏与黑边"]}},
            {"row_id": 4, "start": 9.0, "end": 12.0, "trigger_word": "开干", "trigger_time": 10.2, "roll_type": "A-roll", "component_type": "outro_cta", "texture": "shader_fx", "speaker_layout": "pip_bottom_left", "speaker_shape": "rounded", "speaker_x": 16.0, "speaker_y": 64.0, "speaker_scale": 0.36, "title": "马上搭一套试试", "subtitle": "完整代码已在工作台就绪", "sfx": "chime", "data": {"cta_main": "开始你的第一条 AI 大片", "tags": ["24 音效", "10 情绪 BGM", "64 贴纸", "24 配方"], "handle": "@VIDEOLAB PRO"}},
        ],
    },
    {
        "id": "tech_news_flash",
        "name": "60 秒 AI 热点快讯播报模板",
        "style_preset": "cyber_desk",
        "bgm_mood": "news_urgent",
        "aspect": "9:16",
        "fps": 30,
        "duration_sec": 12.0,
        "desc": "高节奏热点速递：突发红章开场 + 评论热议瀑流 + 核心数据跃升 + 总结金句",
        "rows": [
            {"row_id": 1, "start": 0.0, "end": 3.0, "trigger_word": "突发", "trigger_time": 0.5, "roll_type": "B-roll", "component_type": "chapter_impact", "texture": "spring_ui", "speaker_layout": "hidden", "title": "AI 剪辑圈刚刚变天", "subtitle": "突发快讯 · 30 秒看懂核心变化", "sfx": "boom_sub", "data": {"chapter_num": "HOT", "chapter_title": "AI 剪辑圈变天", "kicker": "BREAKING NEWS"}},
            {"row_id": 2, "start": 3.0, "end": 6.0, "trigger_word": "热议", "trigger_time": 4.0, "roll_type": "B-roll", "component_type": "chat_bubble_flow", "texture": "spring_ui", "speaker_layout": "pip_bottom_left", "speaker_shape": "rounded", "speaker_x": 24.0, "speaker_y": 64.0, "speaker_scale": 0.36, "title": "全网创作者都在刷", "subtitle": "一线真实反馈", "sfx": "notification", "data": {"messages": [{"user": "数码博主", "text": "以前剪一条 3 分钟口播要熬半夜！", "side": "left"}, {"user": "工作室导演", "text": "现在直接编排表+自动视觉 QA 批量出片", "side": "right"}]}},
            {"row_id": 3, "start": 6.0, "end": 9.0, "trigger_word": "暴涨", "trigger_time": 7.2, "roll_type": "B-roll", "component_type": "chart_reveal", "texture": "2d_canvas", "speaker_layout": "pip_bottom_left", "speaker_shape": "rounded", "speaker_x": 24.0, "speaker_y": 64.0, "speaker_scale": 0.36, "title": "单人日产能翻 5 倍", "subtitle": "实测数据曲线", "sfx": "coin_ping", "data": {"bars": [{"label": "Q1", "value": 20}, {"label": "Q2", "value": 45}, {"label": "Q3", "value": 78}, {"label": "Q4", "value": 100}], "unit": "%", "highlight_label": "5× OUTPUT"}},
            {"row_id": 4, "start": 9.0, "end": 12.0, "trigger_word": "关注", "trigger_time": 10.1, "roll_type": "A-roll", "component_type": "outro_cta", "texture": "spring_ui", "speaker_layout": "pip_bottom_left", "speaker_shape": "rounded", "speaker_x": 24.0, "speaker_y": 64.0, "speaker_scale": 0.36, "title": "关注不错过下期实测", "subtitle": "评论区留言你想测的 AI 工具", "sfx": "chime", "data": {"cta_main": "点个关注 · 每日快讯", "tags": ["AI热点", "效率革命"], "handle": "@AI_FLASH"}},
        ],
    },
    {
        "id": "story_case_study",
        "name": "商业案例深度拆解模板",
        "style_preset": "magazine_collage",
        "bgm_mood": "warm_acoustic",
        "aspect": "16:9",
        "fps": 30,
        "duration_sec": 12.0,
        "desc": "商业周刊叙事：撕纸案例墙 + 核心矛盾 VS + 聚光灯复盘结论 + 关注收尾",
        "rows": [
            {"row_id": 1, "start": 0.0, "end": 3.0, "trigger_word": "复盘", "trigger_time": 0.7, "roll_type": "B-roll", "component_type": "torn_paper_gallery", "texture": "camera_3d", "speaker_layout": "pip_bottom_left", "speaker_shape": "rounded", "speaker_x": 16.0, "speaker_y": 64.0, "speaker_scale": 0.36, "title": "一条百万播放是怎么炼成的", "subtitle": "拆解 3 个关键转折点", "sfx": "paper_rip", "data": {"cards": [{"tag": "HOOK", "title": "0.6秒视觉钩子", "note": "直接抛反常识痛点"}, {"tag": "PACE", "title": "2.6秒高频切换", "note": "绝不让镜头冷场"}, {"tag": "CTA", "title": "评论区自然转化", "note": "留存翻倍"}]}},
            {"row_id": 2, "start": 3.0, "end": 6.0, "trigger_word": "差距", "trigger_time": 4.2, "roll_type": "Split", "component_type": "vs_split", "texture": "spring_ui", "speaker_layout": "pip_bottom_left", "speaker_shape": "rounded", "speaker_x": 16.0, "speaker_y": 64.0, "speaker_scale": 0.36, "title": "普通视频 vs 爆款结构", "subtitle": "差就差在节奏密度", "sfx": "slam", "data": {"left_title": "干讲 20 秒", "left_desc": "3 秒划走率 82%", "right_title": "杂志卡点流", "right_desc": "完播率直接拉到 64%", "vs_text": "VS"}},
            {"row_id": 3, "start": 6.0, "end": 9.0, "trigger_word": "本质", "trigger_time": 7.1, "roll_type": "B-roll", "component_type": "spotlight_focus", "texture": "shader_fx", "speaker_layout": "pip_bottom_left", "speaker_shape": "rounded", "speaker_x": 16.0, "speaker_y": 64.0, "speaker_scale": 0.36, "title": "复盘唯一核心", "subtitle": "审美规则化，执行自动化", "sfx": "sparkle", "data": {"kicker": "TAKEAWAY", "focus_text": "把爆款结构沉淀成模板", "sub_points": ["固定三色板建立辨识度", "每条重点必配音效卡点"]}},
            {"row_id": 4, "start": 9.0, "end": 12.0, "trigger_word": "收藏", "trigger_time": 10.0, "roll_type": "A-roll", "component_type": "outro_cta", "texture": "spring_ui", "speaker_layout": "pip_bottom_left", "speaker_shape": "rounded", "speaker_x": 16.0, "speaker_y": 64.0, "speaker_scale": 0.36, "title": "收藏这套拆解框架", "subtitle": "下次做片直接套用", "sfx": "chime", "data": {"cta_main": "收藏备用 · 持续更新", "tags": ["案例拆解", "商业杂志风"], "handle": "@CASE_LAB"}},
        ],
    },
    {
        "id": "listicle_top5",
        "name": "盘点清单 TOP 榜干货模板",
        "style_preset": "magazine_collage",
        "bgm_mood": "trap_hype",
        "aspect": "9:16",
        "fps": 30,
        "duration_sec": 12.0,
        "desc": "高密度干货盘点：超大编号章节 + 清单卡片逐项打勾 + 高能反转结语",
        "rows": [
            {"row_id": 1, "start": 0.0, "end": 3.0, "trigger_word": "清单", "trigger_time": 0.6, "roll_type": "B-roll", "component_type": "magazine_collage", "texture": "spring_ui", "speaker_layout": "pip_bottom_left", "speaker_shape": "rounded", "speaker_x": 24.0, "speaker_y": 64.0, "speaker_scale": 0.36, "title": "2026 剪辑避坑 TOP 榜", "subtitle": "每一条都是真金白银换的", "sfx": "stamp_thud", "data": {"stamp": "必看清单", "headline": "剪辑避坑 TOP 榜", "body": "搞定这 5 条，废片率直接归零"}},
            {"row_id": 2, "start": 3.0, "end": 6.0, "trigger_word": "第一", "trigger_time": 3.8, "roll_type": "B-roll", "component_type": "checklist", "texture": "spring_ui", "speaker_layout": "pip_bottom_left", "speaker_shape": "rounded", "speaker_x": 24.0, "speaker_y": 64.0, "speaker_scale": 0.36, "title": "三条铁律直接照抄", "subtitle": "逐项勾选防踩坑", "sfx": "tick", "data": {"items": [{"num": "01", "text": "整数帧对齐杜绝转场报错", "highlight": True, "tag": "必查"}, {"num": "02", "text": "A1 独立抽离人声防丢块", "highlight": False, "tag": "音轨"}, {"num": "03", "text": "人脸安全区严禁贴纸遮挡", "highlight": False, "tag": "构图"}]}},
            {"row_id": 3, "start": 6.0, "end": 9.0, "trigger_word": "满分", "trigger_time": 7.0, "roll_type": "B-roll", "component_type": "stat_counter", "texture": "2d_canvas", "speaker_layout": "pip_bottom_left", "speaker_shape": "rounded", "speaker_x": 24.0, "speaker_y": 64.0, "speaker_scale": 0.36, "title": "64 款贴纸 + 24 套动效", "subtitle": "弹药库一次拉满", "sfx": "coin_ping", "data": {"value": 64, "suffix": "+", "unit": "高频爆款贴纸随时调用", "kicker": "AMMUNITION"}},
            {"row_id": 4, "start": 9.0, "end": 12.0, "trigger_word": "三连", "trigger_time": 10.0, "roll_type": "A-roll", "component_type": "outro_cta", "texture": "spring_ui", "speaker_layout": "pip_bottom_left", "speaker_shape": "rounded", "speaker_x": 24.0, "speaker_y": 64.0, "speaker_scale": 0.36, "title": "点赞收藏随时翻看", "subtitle": "下期继续盘点高阶技巧", "sfx": "chime", "data": {"cta_main": "一键三连 · 下期见", "tags": ["干货盘点", "避坑清单"], "handle": "@TOP_CUT"}},
        ],
    },
    {
        "id": "saas_feature_drop",
        "name": "SaaS / 独立开发新功能发布模板",
        "style_preset": "hyperframes_minimal",
        "bgm_mood": "retro_synthwave",
        "aspect": "16:9",
        "fps": 30,
        "duration_sec": 12.0,
        "desc": "独立开发者最爱：极简开场卡片墙 + 架构流 + 代码 Diff + CTA 落地页引导",
        "rows": [
            {"row_id": 1, "start": 0.0, "end": 3.0, "trigger_word": "上线", "trigger_time": 0.6, "roll_type": "B-roll", "component_type": "opener_wall", "texture": "camera_3d", "speaker_layout": "hidden", "title": "全新版本正式上线", "subtitle": "更快、更稳、更美观", "sfx": "laser_zap", "data": {"cards": ["Web Audio 试听", "7 轨实时剪辑", "24 套动效配方", "64 款矢量贴纸"], "sticker": "NEW RELEASE"}},
            {"row_id": 2, "start": 3.0, "end": 6.0, "trigger_word": "重构", "trigger_time": 4.0, "roll_type": "B-roll", "component_type": "code_diff_terminal", "texture": "spring_ui", "speaker_layout": "hidden", "title": "一行配置无缝升级", "subtitle": "零破坏性变更", "sfx": "typing_burst", "data": {"filename": "pipeline.py", "before": "legacy_render(manual=True)", "after": "videolab.export_with_qa(fps=60, bgm='retro_synthwave')", "status": "DEPLOYED"}},
            {"row_id": 3, "start": 6.0, "end": 9.0, "trigger_word": "体验", "trigger_time": 7.1, "roll_type": "B-roll", "component_type": "kinetic_wall", "texture": "2d_canvas", "speaker_layout": "hidden", "title": "全流程丝滑 60FPS", "subtitle": "所见即所得可视化工作台", "sfx": "sparkle", "data": {"cols": 4, "rows": 3, "zoom_index": 6, "label": "60FPS LIVE"}},
            {"row_id": 4, "start": 9.0, "end": 12.0, "trigger_word": "免费", "trigger_time": 10.0, "roll_type": "B-roll", "component_type": "outro_cta", "texture": "shader_fx", "speaker_layout": "hidden", "title": "现已全面开放体验", "subtitle": "Star 仓库获取持续更新", "sfx": "chime", "data": {"cta_main": "立即免费开用", "tags": ["SaaS Launch", "60FPS", "Open Source"], "handle": "@VIDEOLAB"}},
        ],
    },
]


# ---------------- 6 Curated Typography / Font Packs ----------------

FONT_PACKS: list[dict[str, str]] = [
    {"id": "editorial_bold", "name": "商业杂志黑体 (Editorial Sans)", "stack": '"Noto Sans CJK SC", "PingFang SC", "Microsoft YaHei", sans-serif', "desc": "高粗细对比，适合大字砸屏与网点卡片"},
    {"id": "tech_mono", "name": "极客等宽终端 (Tech Mono)", "stack": '"JetBrains Mono", "DejaVu Sans Mono", ui-monospace, monospace', "desc": "适合 HUD 时间码、数据跳动与代码对比"},
    {"id": "cinema_serif", "name": "电影叙事宋体 (Cinema Serif)", "stack": '"Noto Serif CJK SC", "Songti SC", Georgia, serif', "desc": "强人文高级感，适合胶片 Shader 金句"},
    {"id": "poster_impact", "name": "海报冲击体 (Poster Heavy)", "stack": '"Noto Sans CJK SC", Impact, "Arial Black", sans-serif', "desc": "超大字号章节 01 与红章冲击专用"},
    {"id": "minimal_grotesk", "name": "发布会无衬线 (Launch Grotesk)", "stack": 'Inter, "SF Pro Display", "Noto Sans CJK SC", sans-serif', "desc": "极简干净字距，适配 HyperFrames 发布会风"},
    {"id": "hand_note", "name": "杂志手写注记 (Comic / Note)", "stack": '"Kaiti SC", "STKaiti", cursive, sans-serif', "desc": "手写批注与贴纸旁白点缀"},
]


def get_full_asset_ammunition() -> dict[str, Any]:
    """Return the complete VideoLab asset ammunition catalog."""
    return {
        "sfx": SFX_CATALOG,
        "bgm": BGM_CATALOG,
        "stickers": VECTOR_STICKERS,
        "textures": TEXTURE_OVERLAYS,
        "templates": VIDEO_TEMPLATES,
        "fonts": FONT_PACKS,
        "counts": {
            "sfx": len(SFX_CATALOG),
            "bgm": len(BGM_CATALOG),
            "stickers": len(VECTOR_STICKERS),
            "textures": len(TEXTURE_OVERLAYS),
            "templates": len(VIDEO_TEMPLATES),
            "fonts": len(FONT_PACKS),
        },
    }


def export_sticker_svg(sticker_id: str, dest_dir: str | Path) -> Path:
    hit = next((s for s in VECTOR_STICKERS if s["id"] == sticker_id), None)
    if not hit:
        raise ValueError(f"未找到贴纸 ID: {sticker_id}")
    out_dir = Path(dest_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / f"{sticker_id}.svg"
    out.write_text(hit["svg"], encoding="utf-8")
    return out


def search_broll_hub(
    query: str,
    orientation: str = "landscape",
    count: int = 6,
    local_dir: str | Path = "assets/broll",
    *,
    pexels_key: str = "",
    pixabay_key: str = "",
) -> list[dict[str, Any]]:
    """Search B-roll across Pexels API, Pixabay API, and local asset vault."""
    results: list[dict[str, Any]] = []
    q = query.strip() or "technology workspace"
    target_count = max(1, int(count))

    # Build progressively broader query fallbacks so multi-word queries never silently return 0 hits
    q_tokens = [tok for tok in q.split() if tok]
    query_attempts: list[str] = [q]
    if len(q_tokens) > 2:
        query_attempts.append(" ".join(q_tokens[:2]))
    if len(q_tokens) > 1:
        query_attempts.append(q_tokens[0])
    if "technology" not in q.lower():
        query_attempts.append("technology workspace")
    query_attempts = list(dict.fromkeys(query_attempts))

    ua_headers = {"User-Agent": "VideoLabPro/1.3 (+https://github.com/dakuan317-ai/codex)"}

    # 1. Local vault matches first
    ldir = Path(local_dir)
    if ldir.exists():
        for p in sorted(ldir.glob("*")):
            if p.suffix.lower() in (".mp4", ".mov", ".webm", ".jpg", ".png", ".webp"):
                if not query.strip() or any(tok in p.stem.lower() for tok in q.lower().split()):
                    results.append(
                        {
                            "source": "local",
                            "title": p.stem,
                            "media_type": "image" if p.suffix.lower() in (".jpg", ".png", ".webp") else "video",
                            "local_path": str(p.resolve()),
                            "preview_url": "",
                            "download_url": "",
                        }
                    )

    # Resolve keys from explicit args -> env -> saved videolab_settings.json
    px_key = (pexels_key or os.getenv("PEXELS_API_KEY", "")).strip()
    pb_key = (pixabay_key or os.getenv("PIXABAY_API_KEY", "")).strip()
    if not px_key and not pb_key:
        try:
            from .settings import load_settings

            cfg = load_settings()
            px_key = px_key or cfg.pexels_api_key.strip()
            pb_key = pb_key or cfg.pixabay_api_key.strip()
        except Exception:
            pass

    # 2. Pexels API (when PEXELS_API_KEY configured)
    if px_key and len(results) < target_count:
        for attempt_q in query_attempts:
            if len(results) >= target_count:
                break
            try:
                resp = httpx.get(
                    "https://api.pexels.com/videos/search",
                    headers={"Authorization": px_key, **ua_headers},
                    params={"query": attempt_q, "orientation": orientation, "per_page": max(3, min(80, target_count))},
                    timeout=10,
                )
                if resp.status_code == 200:
                    added = 0
                    for v in resp.json().get("videos", []):
                        files = v.get("video_files", [])
                        best = next((f for f in files if f.get("quality") == "hd" and f.get("link")), None) or next(
                            (f for f in files if f.get("link")), None
                        )
                        if best:
                            results.append(
                                {
                                    "source": "pexels",
                                    "title": f"Pexels #{v.get('id')} ({attempt_q})",
                                    "media_type": "video",
                                    "duration": v.get("duration", 0),
                                    "preview_url": v.get("image", ""),
                                    "download_url": best.get("link", ""),
                                    "local_path": "",
                                }
                            )
                            added += 1
                    if added > 0:
                        break
            except Exception:
                break

    # 3. Pixabay API (when PIXABAY_API_KEY configured; Pixabay requires per_page in [3, 200]!)
    if pb_key and len(results) < target_count:
        pb_per_page = max(3, min(200, target_count))
        for attempt_q in query_attempts:
            if len(results) >= target_count:
                break
            try:
                resp = httpx.get(
                    "https://pixabay.com/api/videos/",
                    headers=ua_headers,
                    params={"key": pb_key, "q": attempt_q, "per_page": pb_per_page},
                    timeout=10,
                )
                if resp.status_code == 200:
                    added = 0
                    for hit in resp.json().get("hits", []):
                        vids = hit.get("videos") or {}
                        chosen = None
                        for sz in ("medium", "large", "small", "tiny"):
                            cand = vids.get(sz)
                            if isinstance(cand, dict) and str(cand.get("url") or "").startswith(("http://", "https://")):
                                chosen = cand
                                break
                        if chosen:
                            results.append(
                                {
                                    "source": "pixabay",
                                    "title": f"Pixabay #{hit.get('id')} ({str(hit.get('tags', attempt_q))[:24]})",
                                    "media_type": "video",
                                    "duration": hit.get("duration", 0),
                                    "preview_url": str(chosen.get("thumbnail") or ""),
                                    "download_url": str(chosen.get("url") or ""),
                                    "local_path": "",
                                }
                            )
                            added += 1
                    if added > 0:
                        break
            except Exception:
                break

    # 4. Always offer procedural offline B-roll presets so B-roll works 100% without API keys
    if len(results) < target_count:
        for theme_id, label in (
            ("tech_grid", f"程序化科技网格空镜 · {q}"),
            ("aurora_wave", f"程序化极光渐变空镜 · {q}"),
            ("magazine_dots", f"程序化杂志网点空镜 · {q}"),
        ):
            results.append(
                {
                    "source": "procedural",
                    "preset": theme_id,
                    "title": label,
                    "media_type": "video",
                    "duration": 4.0,
                    "preview_url": "",
                    "download_url": "",
                    "local_path": "",
                }
            )

    return results[:target_count]


def generate_procedural_broll(
    theme: str,
    out_mp4: str | Path,
    duration_sec: float = 4.0,
    width: int = 1280,
    height: int = 720,
    fps: int = 30,
) -> Path:
    """Generate a sleek animated procedural B-roll MP4 offline via FFmpeg lavfi/geq."""
    out = Path(out_mp4).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    dur = max(1.0, min(15.0, float(duration_sec)))

    if theme == "magazine_dots":
        src = f"color=c=#F5C518:s={width}x{height}:r={fps}"
        vf = "drawgrid=w=28:h=28:t=2:c=0x0F172A@0.22,drawbox=x='mod(t*180,iw)':y=0:w=180:h=ih:color=0xE11D48@0.22:t=fill"
    elif theme == "aurora_wave":
        src = f"gradients=s={width}x{height}:r={fps}:c0=#0B0F19:c1=#38BDF8:c2=#A855F7:nb_colors=3:speed=0.15"
        vf = "noise=alls=8:allf=t"
    else:  # tech_grid
        src = f"color=c=#0F172A:s={width}x{height}:r={fps}"
        vf = "drawgrid=w=64:h=64:t=1:c=0x2BD49A@0.22,drawbox=x='mod(t*220,iw)':y=ih/2-4:w=240:h=8:color=0x38BDF8@0.65:t=fill"

    try:
        subprocess.run(
            [
                "ffmpeg", "-y", "-v", "error",
                "-f", "lavfi", "-t", f"{dur:.2f}", "-i", src,
                "-vf", vf,
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p",
                str(out),
            ],
            check=True,
        )
    except subprocess.CalledProcessError:
        # Fallback if FFmpeg build lacks gradients filter
        subprocess.run(
            [
                "ffmpeg", "-y", "-v", "error",
                "-f", "lavfi", "-t", f"{dur:.2f}", "-i", f"color=c=#0F172A:s={width}x{height}:r={fps}",
                "-vf", "drawgrid=w=48:h=48:t=1:c=0xF5C518@0.25",
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p",
                str(out),
            ],
            check=True,
        )
    return out
