"""Pillar 2: Vibe Motion 4-Texture Engine & HyperFrames-Style 60fps Frame Renderer.

Supports 4 motion textures:
1. 2d_canvas  - Low-memory math projections (20-cell kinetic grid, 3D wireframe globe, charts)
2. spring_ui  - Spring-physics UI cards, magazine collage slams, terminal typing
3. camera_3d  - CSS 3D perspective card walls, orbiting camera push-ins
4. shader_fx  - Aurora glass refraction, film grain, RGB chromatic glitch pulses

Renders frame-accurately via Playwright Chromium (`window.__VIDEOLAB_SEEK__`) + FFmpeg -> MP4,
plus optional Sound Skill SFX mixing.
"""

from __future__ import annotations

import html
import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

from .audio_fx import mix_events_audio
from .schema import MotionScene


def _safe_json_for_script(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False).replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")


def build_motion_html(scene: MotionScene, low_memory_2d: bool = True) -> str:
    """Compile a MotionScene (built-in recipe or custom HTML/Canvas code) into a
    deterministic frame-driven HTML5 page controlled by window.__VIDEOLAB_SEEK__(frame, fps, totalFrames).
    """
    if scene.custom_html.strip():
        # Wrap custom HTML with deterministic seek hook fallback if not defined
        custom = scene.custom_html
        if "__VIDEOLAB_SEEK__" in custom:
            return custom
        hook_script = """<script>
window.__VIDEOLAB_SEEK__ = window.__VIDEOLAB_SEEK__ || function(frame, fps, total){
  document.documentElement.dataset.frame = String(frame);
};
</script>"""
        if "</body>" in custom:
            return custom.replace("</body>", f"{hook_script}</body>", 1)
        return f"{custom}\n{hook_script}"

    pal = scene.palette
    params_json = _safe_json_for_script(scene.params or {})
    title_esc = html.escape(scene.title or "Vibe Motion Studio")
    sub_esc = html.escape(scene.subtitle or f"{scene.texture.upper()} · {scene.fps}FPS")
    recipe = scene.recipe_id
    texture = "2d_canvas" if (low_memory_2d and recipe in ("kinetic_20_wall", "math_3d_globe_prism", "data_race_chart")) else scene.texture
    pill_esc = html.escape(f"{texture.upper()} · {recipe}")

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8" />
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  html, body {{
    width: {scene.width}px;
    height: {scene.height}px;
    overflow: hidden;
    background: {pal.bg_primary};
    color: {pal.primary_text};
    font-family: "Noto Sans CJK SC", "Microsoft YaHei", "PingFang SC", "Inter", system-ui, sans-serif;
  }}
  #stage {{
    position: relative;
    width: 100%;
    height: 100%;
    overflow: hidden;
  }}
  canvas#c2d {{
    position: absolute;
    inset: 0;
    width: 100%;
    height: 100%;
    display: block;
  }}
  #overlay {{
    position: absolute;
    inset: 0;
    pointer-events: none;
    display: flex;
    flex-direction: column;
    justify-content: space-between;
    padding: 48px 64px;
  }}
  .hud-top {{
    display: flex;
    justify-content: space-between;
    align-items: center;
    font-family: ui-monospace, SFMono-Regular, monospace;
    font-size: 16px;
    letter-spacing: 2px;
    color: {pal.muted_text};
  }}
  .pill {{
    background: rgba(255,255,255,0.06);
    border: 1px solid {pal.accent}66;
    color: {pal.accent};
    padding: 6px 14px;
    border-radius: 999px;
    font-weight: 700;
  }}
  .title-block {{
    max-width: 78%;
  }}
  .title-block h1 {{
    font-size: 74px;
    font-weight: 900;
    line-height: 1.08;
    letter-spacing: 1px;
    text-shadow: 0 10px 32px rgba(0,0,0,0.65);
  }}
  .title-block p {{
    margin-top: 14px;
    font-size: 28px;
    font-weight: 700;
    color: {pal.accent};
  }}
  #card3d-layer {{
    position: absolute;
    inset: 0;
    display: flex;
    align-items: center;
    justify-content: center;
    perspective: 1200px;
  }}
</style>
</head>
<body>
<div id="stage">
  <canvas id="c2d" width="{scene.width}" height="{scene.height}"></canvas>
  <div id="card3d-layer"></div>
  <div id="overlay">
    <div class="hud-top">
      <span class="pill">{pill_esc}</span>
      <span id="tc">00:00.00 · F000</span>
    </div>
    <div class="title-block" id="titleBlock">
      <h1>{title_esc}</h1>
      <p>{sub_esc}</p>
    </div>
  </div>
</div>
<script>
const W = {scene.width};
const H = {scene.height};
const RECIPE = {_safe_json_for_script(recipe)};
const TEXTURE = {_safe_json_for_script(texture)};
const PAL = {{
  bg: {_safe_json_for_script(pal.bg_primary)},
  bg2: {_safe_json_for_script(pal.bg_secondary)},
  fg: {_safe_json_for_script(pal.primary_text)},
  muted: {_safe_json_for_script(pal.muted_text)},
  accent: {_safe_json_for_script(pal.accent)},
  sec: {_safe_json_for_script(pal.secondary_accent)},
  danger: {_safe_json_for_script(pal.danger)}
}};
const PARAMS = {params_json};
const canvas = document.getElementById('c2d');
const ctx = canvas.getContext('2d');
const cardLayer = document.getElementById('card3d-layer');
const titleBlock = document.getElementById('titleBlock');
const tcEl = document.getElementById('tc');

function escHtml(s) {{
  return String(s ?? '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;').replace(/'/g, '&#39;');
}}

function springVal(p) {{
  if (p <= 0) return 0;
  if (p >= 1) return 1;
  return 1 - Math.exp(-7 * p) * Math.cos(11 * p);
}}

function drawKinetic20Wall(t, p) {{
  const cols = PARAMS.cols || 5;
  const rows = PARAMS.rows || 4;
  const padX = 56, padY = 120, gap = 16;
  const cw = (W - padX * 2 - gap * (cols - 1)) / cols;
  const ch = (H - padY * 2 - gap * (rows - 1)) / rows;

  // Zoom into zoom_index in last 40% of clip
  const zoomIdx = (PARAMS.zoom_index ?? 6) % (cols * rows);
  const zc = zoomIdx % cols, zr = Math.floor(zoomIdx / cols);
  const zx = padX + zc * (cw + gap) + cw / 2;
  const zy = padY + zr * (ch + gap) + ch / 2;
  const zp = Math.max(0, (p - 0.55) / 0.35);
  const zoomScale = 1 + springVal(Math.min(1, zp)) * 1.45;

  ctx.save();
  ctx.translate(W / 2, H / 2);
  ctx.scale(zoomScale, zoomScale);
  ctx.translate(
    -(W / 2 + (zx - W / 2) * springVal(Math.min(1, zp)) * 0.72),
    -(H / 2 + (zy - H / 2) * springVal(Math.min(1, zp)) * 0.72)
  );

  for (let r = 0; r < rows; r++) {{
    for (let c = 0; c < cols; c++) {{
      const idx = r * cols + c;
      const x = padX + c * (cw + gap);
      const y = padY + r * (ch + gap);
      ctx.save();
      ctx.beginPath();
      ctx.roundRect(x, y, cw, ch, 14);
      ctx.fillStyle = idx === zoomIdx ? PAL.bg2 : '#111624';
      ctx.fill();
      ctx.lineWidth = idx === zoomIdx ? 3 : 1.2;
      ctx.strokeStyle = idx === zoomIdx ? PAL.accent : 'rgba(255,255,255,0.12)';
      ctx.stroke();
      ctx.clip();

      const cx = x + cw / 2, cy = y + ch / 2;
      const mode = idx % 5;
      if (mode === 0) {{
        // Math 3D rotating cube/prism
        const a = t * 2.1 + idx;
        const rad = Math.min(cw, ch) * 0.28;
        ctx.strokeStyle = PAL.accent;
        ctx.lineWidth = 2.2;
        for (let k = 0; k < 4; k++) {{
          const ang = a + k * Math.PI / 2;
          const x1 = cx + Math.cos(ang) * rad;
          const y1 = cy + Math.sin(ang) * rad * 0.45;
          const x2 = cx + Math.cos(ang + Math.PI / 2) * rad;
          const y2 = cy + Math.sin(ang + Math.PI / 2) * rad * 0.45;
          ctx.beginPath(); ctx.moveTo(x1, y1 - 24); ctx.lineTo(x2, y2 - 24);
          ctx.lineTo(x2, y2 + 24); ctx.lineTo(x1, y1 + 24); ctx.closePath(); ctx.stroke();
        }}
      }} else if (mode === 1) {{
        // Sine equalizer bars
        const bars = 9;
        for (let b = 0; b < bars; b++) {{
          const bh = (0.2 + 0.7 * Math.abs(Math.sin(t * 4.5 + b * 0.6 + idx))) * ch * 0.55;
          ctx.fillStyle = b % 2 === 0 ? PAL.accent : PAL.fg;
          ctx.fillRect(x + 24 + b * ((cw - 48) / bars), cy + ch * 0.25 - bh, (cw - 64) / bars, bh);
        }}
      }} else if (mode === 2) {{
        // Concentric radar pulses
        for (let k = 0; k < 3; k++) {{
          const rr = ((t * 0.7 + k * 0.33) % 1) * Math.min(cw, ch) * 0.42;
          ctx.beginPath();
          ctx.arc(cx, cy, rr, 0, Math.PI * 2);
          ctx.strokeStyle = k === 0 ? PAL.danger : PAL.accent;
          ctx.lineWidth = 2;
          ctx.stroke();
        }}
      }} else if (mode === 3) {{
        // 2D Wireframe Globe
        const R = Math.min(cw, ch) * 0.3;
        ctx.strokeStyle = PAL.accent;
        ctx.lineWidth = 1.6;
        ctx.beginPath(); ctx.arc(cx, cy, R, 0, Math.PI * 2); ctx.stroke();
        for (let m = -2; m <= 2; m++) {{
          const rx = Math.abs(Math.cos(t * 1.4 + m * 0.5)) * R;
          ctx.beginPath(); ctx.ellipse(cx, cy, Math.max(2, rx), R, 0, 0, Math.PI * 2); ctx.stroke();
        }}
      }} else {{
        // Kinetic typography & progress gauge
        ctx.fillStyle = PAL.fg;
        ctx.font = '800 22px monospace';
        ctx.textAlign = 'center';
        ctx.fillText(`FX#${{String(idx+1).padStart(2,'0')}}`, cx, cy - 4);
        ctx.fillStyle = PAL.accent;
        const pw = (cw - 48) * (0.25 + 0.7 * (0.5 + 0.5 * Math.sin(t * 3 + idx)));
        ctx.fillRect(x + 24, cy + 16, pw, 8);
      }}
      ctx.restore();
    }}
  }}
  ctx.restore();
}}

function drawMathGlobePrism(t) {{
  const cx = W * 0.62, cy = H * 0.48, R = Math.min(W, H) * 0.28;
  ctx.strokeStyle = PAL.accent;
  ctx.lineWidth = 2.5;
  ctx.beginPath(); ctx.arc(cx, cy, R, 0, Math.PI * 2); ctx.stroke();
  for (let i = 0; i < (PARAMS.lon_lines || 12); i++) {{
    const ang = t * (PARAMS.spin_speed || 1.2) + (i * Math.PI) / (PARAMS.lon_lines || 12);
    const rx = Math.abs(Math.cos(ang)) * R;
    ctx.strokeStyle = i % 3 === 0 ? PAL.accent : 'rgba(255,255,255,0.25)';
    ctx.beginPath(); ctx.ellipse(cx, cy, Math.max(2, rx), R, 0.15, 0, Math.PI * 2); ctx.stroke();
  }}
  for (let j = -3; j <= 3; j++) {{
    const yy = cy + (j / 4) * R;
    const rr = Math.sqrt(Math.max(0, R * R - (yy - cy) ** 2));
    ctx.beginPath(); ctx.ellipse(cx, yy, rr, rr * 0.22, 0, 0, Math.PI * 2); ctx.stroke();
  }}
}}

function drawDataChart(t, p) {{
  const bars = PARAMS.bars || [28, 46, 63, 88, 124, 168];
  const maxV = Math.max(...bars, 1);
  const bx = W * 0.34, by = H * 0.72, bw = W * 0.56, bh = H * 0.42;
  const colW = (bw / bars.length) * 0.62;
  const step = bw / bars.length;
  bars.forEach((v, i) => {{
    const sp = springVal(Math.max(0, Math.min(1, p * 2.2 - i * 0.14)));
    const h = (v / maxV) * bh * sp;
    const x = bx + i * step;
    const y = by - h;
    ctx.fillStyle = i === bars.length - 1 ? PAL.accent : 'rgba(255,255,255,0.22)';
    ctx.beginPath(); ctx.roundRect(x, y, colW, h, 10); ctx.fill();
    ctx.fillStyle = PAL.fg;
    ctx.font = '800 24px monospace';
    ctx.fillText(String(Math.round(v * sp)), x + 4, y - 12);
  }});
}}

function drawShaderAurora(t, p) {{
  // Procedural aurora glow + film grain simulation
  const g1 = ctx.createRadialGradient(
    W * (0.4 + 0.15 * Math.sin(t)), H * (0.45 + 0.1 * Math.cos(t * 0.8)), 40,
    W * 0.5, H * 0.5, W * 0.55
  );
  g1.addColorStop(0, PAL.accent + '66');
  g1.addColorStop(0.45, PAL.danger + '33');
  g1.addColorStop(1, 'transparent');
  ctx.fillStyle = g1;
  ctx.fillRect(0, 0, W, H);

  // Subtle deterministic scanline/grain bars
  const grainAlpha = PARAMS.grain_opacity ?? 0.08;
  ctx.fillStyle = `rgba(255,255,255,${{grainAlpha * 0.4}})`;
  for (let i = 0; i < 90; i++) {{
    const gx = ((i * 7919 + Math.floor(t * 1000)) % W);
    const gy = ((i * 3571 + Math.floor(t * 600)) % H);
    ctx.fillRect(gx, gy, 3, 2);
  }}

  if (RECIPE === 'cyber_glitch_reveal') {{
    const pulse = Math.sin(t * 18) > 0.72 ? 1 : 0;
    if (pulse) {{
      ctx.fillStyle = PAL.danger + '55';
      ctx.fillRect(0, (t * 900) % H, W, 18);
      ctx.fillStyle = PAL.accent + '55';
      ctx.fillRect(0, ((t * 1300) + 240) % H, W, 10);
    }}
  }}
}}

function renderCamera3DCards(t, p) {{
  const cards = Array.isArray(PARAMS.cards) && PARAMS.cards.length ? PARAMS.cards : ['0.6s 首屏冲击', '60fps 帧渲染', '自动去坑对齐', '视觉 QA 自检'];
  const tiltY = (PARAMS.tilt_y ?? -14) + Math.sin(t * 1.3) * 4;
  const tiltX = (PARAMS.tilt_x ?? 7) + Math.cos(t * 1.1) * 2;
  const s = springVal(Math.min(1, p * 2.2));
  const isPortrait = H > W;
  const gridW = isPortrait ? Math.round(W * 0.86) : Math.min(820, Math.round(W * 0.56));
  const ml = isPortrait ? 0 : Math.round(W * 0.16);
  cardLayer.innerHTML = `
    <div style="
      display:grid; grid-template-columns: 1fr 1fr; gap: 20px;
      width: ${{gridW}}px; margin-left: ${{ml}}px;
      transform: perspective(1200px) rotateY(${{tiltY}}deg) rotateX(${{tiltX}}deg) scale(${{0.85 + 0.15 * s}});
      opacity: ${{s}};
    ">
      ${{cards.slice(0,4).map((c, idx) => `
        <div style="
          background: linear-gradient(145deg, rgba(30,41,59,0.92), rgba(15,23,42,0.96));
          border: 2px solid ${{idx === 0 ? PAL.accent : 'rgba(255,255,255,0.16)'}};
          border-radius: 18px; padding: 24px; box-shadow: 0 24px 60px rgba(0,0,0,0.6);
        ">
          <div style="font-family:monospace; color:${{PAL.accent}}; font-size:14px; margin-bottom:10px;">SHOT 0${{idx+1}}</div>
          <div style="font-size:${{isPortrait ? 26 : 32}}px; font-weight:900; color:${{PAL.fg}};">${{escHtml(c)}}</div>
        </div>
      `).join('')}}
    </div>
  `;
}}

function drawMagazineCollage(t, p) {{
  const tick = Math.floor(t * (PARAMS.jitter_fps || 6));
  const jitter = ((tick % 3) - 1) * 0.015;
  const s = springVal(Math.min(1, p * 2.8)) * Math.min(1, (W * 0.86) / 700);
  ctx.save();
  ctx.translate(W * (H > W ? 0.5 : 0.56), H * 0.48);
  ctx.rotate(-0.035 + jitter);
  ctx.scale(s, s);
  // Shadow & Mustard Paper Card
  ctx.fillStyle = '#090A0D';
  ctx.fillRect(-350 + 14, -200 + 16, 700, 400);
  ctx.fillStyle = PAL.accent;
  ctx.fillRect(-350, -200, 700, 400);
  ctx.lineWidth = 6; ctx.strokeStyle = '#0F172A'; ctx.strokeRect(-350, -200, 700, 400);
  // Halftone dot overlay inside card
  ctx.fillStyle = 'rgba(15,23,42,0.16)';
  for (let gx = -335; gx < 340; gx += 16) for (let gy = -185; gy < 190; gy += 16) {{
    ctx.beginPath(); ctx.arc(gx, gy, 2, 0, Math.PI * 2); ctx.fill();
  }}
  // Masking tape top
  ctx.fillStyle = 'rgba(253,230,138,0.9)';
  ctx.fillRect(-110, -222, 220, 38);
  ctx.fillStyle = '#0F172A';
  ctx.font = '900 44px sans-serif'; ctx.textAlign = 'left';
  ctx.fillText('ISSUE // SPECIAL CUT', -310, -110);
  ctx.fillStyle = '#FAF7F0'; ctx.fillRect(-310, -70, 620, 140);
  ctx.strokeRect(-310, -70, 620, 140);
  ctx.fillStyle = '#0F172A'; ctx.font = '800 32px sans-serif';
  ctx.fillText(PARAMS.stamp || '核心痛点 · 毫秒卡点', -280, 10);
  // Vermilion stamp slam at p >= 0.35
  if (p >= 0.32) {{
    const sp = springVal(Math.min(1, (p - 0.32) * 3.5));
    const sc = 2.2 - 1.2 * sp;
    ctx.save(); ctx.translate(180, 120); ctx.rotate(-0.14); ctx.scale(sc, sc);
    ctx.fillStyle = PAL.danger; ctx.fillRect(-125, -42, 250, 84);
    ctx.lineWidth = 5; ctx.strokeStyle = '#FFFFFF'; ctx.strokeRect(-125, -42, 250, 84);
    ctx.fillStyle = '#FFFFFF'; ctx.font = '900 34px sans-serif'; ctx.textAlign = 'center';
    ctx.fillText(PARAMS.stamp || '核心痛点', 0, 12);
    ctx.restore();
  }}
  ctx.restore();
}}

function drawVsSplit(t, p) {{
  const s = springVal(Math.min(1, p * 2.5));
  const off = (1 - s) * 260;
  const cardScale = Math.min(1, (W * 0.42) / 480);
  // Left dark tilted card
  ctx.save(); ctx.translate(W * 0.28 - off, H * 0.46); ctx.rotate(-0.04); ctx.scale(cardScale, cardScale);
  ctx.fillStyle = '#0F172A'; ctx.fillRect(-240, -180, 480, 360);
  ctx.lineWidth = 5; ctx.strokeStyle = PAL.danger; ctx.strokeRect(-240, -180, 480, 360);
  ctx.fillStyle = PAL.danger; ctx.font = '800 20px monospace'; ctx.fillText('● BEFORE', -200, -120);
  ctx.fillStyle = '#FFFFFF'; ctx.font = '900 42px sans-serif'; ctx.fillText(PARAMS.left_title || '传统手剪 3 小时', -200, -30);
  ctx.restore();
  // Right accent tilted card
  ctx.save(); ctx.translate(W * 0.72 + off, H * 0.46); ctx.rotate(0.04); ctx.scale(cardScale, cardScale);
  ctx.fillStyle = PAL.accent; ctx.fillRect(-240, -180, 480, 360);
  ctx.lineWidth = 5; ctx.strokeStyle = '#FFFFFF'; ctx.strokeRect(-240, -180, 480, 360);
  ctx.fillStyle = '#0F172A'; ctx.font = '900 20px monospace'; ctx.fillText('★ AFTER', -200, -120);
  ctx.font = '900 42px sans-serif'; ctx.fillText(PARAMS.right_title || 'AI 导演 19 秒', -200, -30);
  ctx.restore();
  // Center VS Emblem
  const vsS = springVal(Math.max(0, Math.min(1, (p - 0.15) * 3.2))) * cardScale;
  ctx.save(); ctx.translate(W * 0.5, H * 0.46); ctx.scale(vsS, vsS);
  ctx.beginPath(); ctx.arc(0, 0, 74, 0, Math.PI * 2); ctx.fillStyle = PAL.danger; ctx.fill();
  ctx.lineWidth = 6; ctx.strokeStyle = '#FFFFFF'; ctx.stroke();
  ctx.fillStyle = '#FFFFFF'; ctx.font = 'italic 900 54px sans-serif'; ctx.textAlign = 'center';
  ctx.fillText(PARAMS.vs_text || 'VS', 0, 18);
  ctx.restore();
}}

function drawChapterImpact(t, p) {{
  const s = springVal(Math.min(1, p * 3.2));
  ctx.fillStyle = PAL.danger; ctx.fillRect(0, 0, W, H);
  ctx.fillStyle = 'rgba(15,23,42,0.18)';
  for (let gx = 0; gx < W; gx += 18) for (let gy = 0; gy < H; gy += 18) {{
    ctx.beginPath(); ctx.arc(gx, gy, 2.2, 0, Math.PI * 2); ctx.fill();
  }}
  ctx.save(); ctx.translate(W * 0.5, H * 0.48); ctx.scale(1.35 - 0.35 * s, 1.35 - 0.35 * s);
  ctx.fillStyle = '#0F172A'; ctx.font = '900 260px sans-serif'; ctx.textAlign = 'center';
  ctx.fillText(PARAMS.chapter_num || '01', 12, 82);
  ctx.fillStyle = '#FFFFFF'; ctx.fillText(PARAMS.chapter_num || '01', 0, 70);
  ctx.restore();
  // Bottom wave bars
  for (let b = 0; b < 24; b++) {{
    const bh = 18 + 56 * Math.abs(Math.sin(t * 6 + b * 0.5));
    ctx.fillStyle = PAL.accent;
    ctx.fillRect(W * 0.25 + b * ((W * 0.5) / 24), H * 0.84 - bh, 12, bh);
  }}
}}

function drawPromptTerminal(t, p) {{
  const s = springVal(Math.min(1, p * 2.8));
  const bw = Math.min(820, W * 0.86), bh = Math.min(380, H * 0.42), bx = (W - bw) / 2, by = H * 0.24;
  ctx.save(); ctx.globalAlpha = s;
  ctx.fillStyle = '#0B0F19'; ctx.beginPath(); ctx.roundRect(bx, by, bw, bh, 16); ctx.fill();
  ctx.lineWidth = 2; ctx.strokeStyle = PAL.accent; ctx.stroke();
  ctx.fillStyle = '#1E293B'; ctx.fillRect(bx, by, bw, 44);
  ['#EF4444', '#F5C518', '#10B981'].forEach((col, i) => {{
    ctx.beginPath(); ctx.arc(bx + 26 + i * 22, by + 22, 6, 0, Math.PI * 2); ctx.fillStyle = col; ctx.fill();
  }});
  const fullCmd = '$ ' + (PARAMS.cmd || 'neon --auto-fix --qa --fps 60');
  const shown = fullCmd.slice(0, Math.floor(fullCmd.length * Math.min(1, p * 2.2)));
  ctx.fillStyle = PAL.accent; ctx.font = '700 24px monospace'; ctx.textAlign = 'left';
  ctx.fillText(shown + (Math.floor(t * 8) % 2 ? '█' : ''), bx + 28, by + 115, bw - 56);
  if (p > 0.45) {{
    ctx.fillStyle = '#94A3B8'; ctx.font = '600 19px monospace';
    ctx.fillText('✓ 1. Probed real duration & snapped integer frames', bx + 28, by + 178, bw - 56);
    ctx.fillText('✓ 2. Aligned keyword beats to millisecond timestamps', bx + 28, by + 216, bw - 56);
    ctx.fillStyle = '#2BD49A'; ctx.font = '800 22px monospace';
    ctx.fillText('★ STATUS: ' + (PARAMS.status || 'ALL CHECKS PASSED'), bx + 28, by + 286, bw - 56);
  }}
  ctx.restore();
}}

function drawHalftoneSticker(t, p) {{
  const s = springVal(Math.min(1, p * 3.0)) * Math.min(1, (Math.min(W, H) * 0.45) / 190);
  ctx.save(); ctx.translate(W * (H > W ? 0.5 : 0.68), H * 0.48); ctx.rotate(-0.08 + Math.sin(t * 4) * 0.03); ctx.scale(s, s);
  // Starburst
  ctx.fillStyle = PAL.accent;
  ctx.beginPath();
  for (let i = 0; i < 20; i++) {{
    const rad = i % 2 === 0 ? 190 : 140;
    const ang = (i * Math.PI) / 10 + t * 0.4;
    if (i === 0) ctx.moveTo(Math.cos(ang) * rad, Math.sin(ang) * rad);
    else ctx.lineTo(Math.cos(ang) * rad, Math.sin(ang) * rad);
  }}
  ctx.closePath(); ctx.fill(); ctx.lineWidth = 6; ctx.strokeStyle = '#FFFFFF'; ctx.stroke();
  ctx.fillStyle = '#0F172A'; ctx.font = '900 44px sans-serif'; ctx.textAlign = 'center';
  ctx.fillText(PARAMS.sticker_label || '真实踩坑', 0, 14);
  ctx.restore();
}}

function renderOrbit3DCards(t, p) {{
  const nodes = Array.isArray(PARAMS.nodes) && PARAMS.nodes.length ? PARAMS.nodes : ['素材探测', '毫秒卡点', '动效渲染', '视觉 QA'];
  const active = Math.floor(p * nodes.length) % nodes.length;
  const isPortrait = H > W;
  cardLayer.innerHTML = `
    <div style="display:flex;flex-wrap:${{isPortrait ? 'wrap' : 'nowrap'}};justify-content:center;gap:18px;max-width:${{Math.round(W * 0.9)}}px;align-items:center;transform:perspective(1100px) rotateX(10deg) rotateY(${{Math.sin(t)*8}}deg);">
      ${{nodes.map((n, i) => `
        <div style="
          width:${{isPortrait ? 190 : 210}}px;padding:24px 18px;border-radius:16px;text-align:center;
          background:${{i === active ? PAL.accent : 'rgba(20,24,36,0.92)'}};
          color:${{i === active ? '#0F172A' : PAL.fg}};
          border:2px solid ${{i === active ? '#FFFFFF' : 'rgba(255,255,255,0.16)'}};
          transform:translateY(${{i === active ? -18 : 0}}px) scale(${{i === active ? 1.08 : 0.96}});
          box-shadow:0 22px 44px rgba(0,0,0,0.55);
        ">
          <div style="font-family:monospace;font-size:14px;opacity:0.75;margin-bottom:8px;">STEP 0${{i+1}}</div>
          <div style="font-size:24px;font-weight:900;">${{escHtml(n)}}</div>
        </div>
      `).join('')}}
    </div>
  `;
}}

function drawAudioRadialSpectrum(t, p) {{
  const cx = W * (H > W ? 0.5 : 0.62), cy = H * 0.46, R = Math.min(148, Math.min(W, H) * 0.18), bars = 64;
  for (let i = 0; i < bars; i++) {{
    const ang = (i / bars) * Math.PI * 2 + t * 0.35;
    const amp = 24 + 92 * Math.abs(Math.sin(t * 5.2 + i * 0.45) * Math.cos(t * 2.1 - i * 0.2));
    const x1 = cx + Math.cos(ang) * R, y1 = cy + Math.sin(ang) * R;
    const x2 = cx + Math.cos(ang) * (R + amp), y2 = cy + Math.sin(ang) * (R + amp);
    ctx.strokeStyle = i % 4 === 0 ? PAL.danger : PAL.accent;
    ctx.lineWidth = 5; ctx.lineCap = 'round';
    ctx.beginPath(); ctx.moveTo(x1, y1); ctx.lineTo(x2, y2); ctx.stroke();
  }}
  ctx.beginPath(); ctx.arc(cx, cy, R - 18, 0, Math.PI * 2);
  ctx.fillStyle = 'rgba(15,23,42,0.85)'; ctx.fill();
  ctx.lineWidth = 3; ctx.strokeStyle = PAL.accent; ctx.stroke();
  ctx.fillStyle = PAL.fg; ctx.font = '900 24px monospace'; ctx.textAlign = 'center';
  ctx.fillText(PARAMS.label || 'AUDIO SPECTRUM', cx, cy + 10, (R - 24) * 2);
  ctx.textAlign = 'left';
}}

function drawNeuralParticleMesh(t, p) {{
  const count = 32, pts = [];
  for (let i = 0; i < count; i++) {{
    const px = ((i * 197 + 120) % Math.max(100, W - 220)) + 110 + Math.sin(t * 1.3 + i) * 42;
    const py = ((i * 131 + 90) % Math.max(100, H - 220)) + 90 + Math.cos(t * 1.1 + i * 1.7) * 36;
    pts.push([px, py]);
  }}
  for (let i = 0; i < count; i++) for (let j = i + 1; j < count; j++) {{
    const dx = pts[i][0] - pts[j][0], dy = pts[i][1] - pts[j][1];
    const d = Math.hypot(dx, dy);
    if (d < 210) {{
      ctx.strokeStyle = i % 5 === 0 ? PAL.accent + '66' : 'rgba(255,255,255,0.16)';
      ctx.lineWidth = Math.max(0.8, 2.5 * (1 - d / 210));
      ctx.beginPath(); ctx.moveTo(pts[i][0], pts[i][1]); ctx.lineTo(pts[j][0], pts[j][1]); ctx.stroke();
    }}
  }}
  pts.forEach((pt, i) => {{
    ctx.beginPath(); ctx.arc(pt[0], pt[1], i % 4 === 0 ? 7 : 4, 0, Math.PI * 2);
    ctx.fillStyle = i % 6 === 0 ? PAL.danger : PAL.accent; ctx.fill();
  }});
}}

function drawRadarHexMetrics(t, p) {{
  const cx = W * (H > W ? 0.5 : 0.62), cy = H * 0.46, R = Math.min(195, Math.min(W, H) * 0.24);
  const rawAxes = Array.isArray(PARAMS.axes) && PARAMS.axes.length ? PARAMS.axes : ['画质', '卡点', '避坑', '速度', '素材', '审美'];
  const rawScores = Array.isArray(PARAMS.scores) && PARAMS.scores.length ? PARAMS.scores : [94, 98, 100, 96, 92, 95];
  const n = Math.max(3, rawAxes.length);
  const axes = Array.from({{ length: n }}, (_, i) => String(rawAxes[i] ?? `维度${{i + 1}}`));
  const scores = Array.from({{ length: n }}, (_, i) => {{
    const v = Number(rawScores[i]);
    return Number.isFinite(v) ? Math.max(0, Math.min(100, v)) : 80;
  }});
  const sp = springVal(Math.min(1, p * 2.6));
  for (let ring = 1; ring <= 4; ring++) {{
    const rr = (R * ring) / 4;
    ctx.beginPath();
    for (let i = 0; i < n; i++) {{
      const a = -Math.PI / 2 + (i * Math.PI * 2) / n;
      const x = cx + Math.cos(a) * rr, y = cy + Math.sin(a) * rr;
      i ? ctx.lineTo(x, y) : ctx.moveTo(x, y);
    }}
    ctx.closePath(); ctx.strokeStyle = 'rgba(255,255,255,0.16)'; ctx.lineWidth = 1.5; ctx.stroke();
  }}
  ctx.beginPath();
  for (let i = 0; i < n; i++) {{
    const a = -Math.PI / 2 + (i * Math.PI * 2) / n;
    const val = (scores[i] / 100) * R * sp;
    const x = cx + Math.cos(a) * val, y = cy + Math.sin(a) * val;
    i ? ctx.lineTo(x, y) : ctx.moveTo(x, y);
  }}
  ctx.closePath(); ctx.fillStyle = PAL.accent + '44'; ctx.fill();
  ctx.lineWidth = 4; ctx.strokeStyle = PAL.accent; ctx.stroke();
  ctx.font = '800 22px sans-serif'; ctx.textAlign = 'center';
  for (let i = 0; i < n; i++) {{
    const a = -Math.PI / 2 + (i * Math.PI * 2) / n;
    const lx = cx + Math.cos(a) * (R + 38), ly = cy + Math.sin(a) * (R + 34) + 8;
    ctx.fillStyle = PAL.fg; ctx.fillText(axes[i] + ' ' + Math.round(scores[i] * sp), lx, ly);
  }}
  ctx.textAlign = 'left';
}}

function drawChatBubbleCascade(t, p) {{
  const msgs = Array.isArray(PARAMS.messages) && PARAMS.messages.length ? PARAMS.messages : ['转场总报帧错位怎么办？', '8G 内存开 3D 直接卡死！', 'VideoLab 9 条守卫一次搞定'];
  const bw = Math.min(620, W * 0.78);
  const padX = Math.min(140, W * 0.08);
  msgs.forEach((m, i) => {{
    const sp = springVal(Math.max(0, Math.min(1, p * 3.0 - i * 0.25)));
    if (sp <= 0.02) return;
    const isRight = i === msgs.length - 1;
    const bh = 96, bx = isRight ? W - bw - padX : padX, by = H * 0.22 + i * 136 + (1 - sp) * 32;
    ctx.save(); ctx.globalAlpha = sp;
    ctx.fillStyle = isRight ? PAL.accent : '#1E293B';
    ctx.beginPath(); ctx.roundRect(bx, by, bw, bh, 22); ctx.fill();
    ctx.lineWidth = 3; ctx.strokeStyle = isRight ? '#FFFFFF' : 'rgba(255,255,255,0.22)'; ctx.stroke();
    ctx.fillStyle = isRight ? '#0F172A' : '#FFFFFF';
    ctx.font = '800 26px sans-serif'; ctx.fillText(String(m), bx + 28, by + 58, bw - 56);
    ctx.restore();
  }});
}}

function drawHighlighterQuote(t, p) {{
  const s = springVal(Math.min(1, p * 2.8));
  const fit = Math.min(1, (W * 0.88) / 860);
  ctx.save(); ctx.translate(W / 2, H / 2); ctx.scale((0.92 + 0.08 * s) * fit, (0.92 + 0.08 * s) * fit);
  ctx.fillStyle = '#FAF7F0'; ctx.fillRect(-430, -185, 860, 370);
  ctx.lineWidth = 6; ctx.strokeStyle = '#0F172A'; ctx.strokeRect(-430, -185, 860, 370);
  ctx.fillStyle = PAL.danger; ctx.font = '900 120px Georgia,serif'; ctx.fillText('“', -390, -76);
  const sweep = Math.min(1, Math.max(0, (p - 0.15) * 2.4));
  ctx.fillStyle = PAL.accent; ctx.fillRect(-340, 2, 650 * sweep, 54);
  ctx.fillStyle = '#0F172A'; ctx.font = '900 40px sans-serif';
  ctx.fillText('剪辑不是拼手速，而是把', -340, -26);
  ctx.fillText(PARAMS.highlight || '好品味固化成自动规则', -340, 44);
  ctx.fillStyle = '#475569'; ctx.font = '700 20px monospace';
  ctx.fillText('— VIDEOLAB DIRECTOR RULEBOOK', -340, 128);
  ctx.restore();
}}

function drawCodeDiffSplit(t, p) {{
  const bw = Math.min(1000, W * 0.88), bh = Math.min(470, H * 0.56);
  const bx = (W - bw) / 2, by = (H - bh) / 2;
  ctx.fillStyle = '#0B0F19'; ctx.fillRect(bx, by, bw, bh);
  ctx.lineWidth = 3; ctx.strokeStyle = PAL.accent; ctx.strokeRect(bx, by, bw, bh);
  ctx.fillStyle = '#1E293B'; ctx.fillRect(bx, by, bw, 48);
  ctx.fillStyle = '#CBD5E1'; ctx.font = '700 18px monospace'; ctx.fillText('DIFF // ' + (PARAMS.file || 'director.py'), bx + 24, by + 30, bw - 48);
  const rW = Math.min(1, p * 2.8), aW = Math.max(0, Math.min(1, (p - 0.25) * 2.8));
  ctx.fillStyle = 'rgba(225,29,72,0.22)'; ctx.fillRect(bx + 24, by + 84, (bw - 48) * rW, 74);
  ctx.fillStyle = '#FDA4AF'; ctx.font = '700 24px monospace'; ctx.fillText(PARAMS.removed || '- manual_cut(hours=3, errors=12)', bx + 40, by + 130, bw - 80);
  if (aW > 0.01) {{
    ctx.fillStyle = 'rgba(16,185,129,0.22)'; ctx.fillRect(bx + 24, by + 186, (bw - 48) * aW, 74);
    ctx.fillStyle = '#6EE7B7'; ctx.fillText(PARAMS.added || '+ videolab.run(auto_fix=True, qa=True)', bx + 40, by + 232, bw - 80);
  }}
  if (p > 0.55) {{
    ctx.fillStyle = PAL.accent; ctx.fillRect(bx + 24, by + 310, Math.min(320, bw - 48), 56);
    ctx.fillStyle = '#0F172A'; ctx.font = '900 22px monospace'; ctx.fillText('✓ 16/16 TESTS PASS', bx + 44, by + 346, bw - 88);
  }}
}}

function drawTornPaper3DGallery(t, p) {{
  const cards = Array.isArray(PARAMS.cards) && PARAMS.cards.length ? PARAMS.cards : ['01 对标拆解', '02 毫秒卡点', '03 自动视觉QA'];
  const n = cards.length;
  const active = Math.floor(p * n) % n;
  const isPortrait = H > W;
  const scale = isPortrait ? Math.min(0.88, (W * 0.28) / 145) : Math.min(1.0, (W * 0.84) / (n * 340));
  const stepX = isPortrait ? (W * 0.82) / Math.max(1, n) : Math.min(350, (W * 0.82) / Math.max(1, n));
  const startX = W / 2 - ((n - 1) * stepX) / 2;
  cards.forEach((c, i) => {{
    const cx = startX + i * stepX, cy = H * 0.48 + (i === active ? -26 : 16);
    ctx.save(); ctx.translate(cx, cy); ctx.rotate((i - (n - 1) / 2) * 0.08 + Math.sin(t * 2 + i) * 0.02); ctx.scale(scale, scale);
    ctx.fillStyle = i === active ? PAL.accent : '#FAF7F0';
    ctx.fillRect(-145, -180, 290, 360);
    ctx.lineWidth = 5; ctx.strokeStyle = '#0F172A'; ctx.strokeRect(-145, -180, 290, 360);
    ctx.fillStyle = 'rgba(253,230,138,0.92)'; ctx.fillRect(-60, -198, 120, 32);
    ctx.fillStyle = '#0F172A'; ctx.font = '900 28px sans-serif'; ctx.textAlign = 'center';
    ctx.fillText(String(c), 0, -10, 250);
    ctx.fillStyle = PAL.danger; ctx.fillRect(-90, 44, 180, 48);
    ctx.fillStyle = '#FFFFFF'; ctx.font = '800 20px monospace'; ctx.fillText(i === active ? 'FOCUSED' : 'QUEUED', 0, 76);
    ctx.restore();
  }});
  ctx.textAlign = 'left';
}}

function drawDepthTunnel(t, p) {{
  const cx = W / 2, cy = H / 2;
  for (let i = 0; i < 12; i++) {{
    const z = ((i / 12 + t * 0.55) % 1);
    const s = 0.08 + z * z * 1.45;
    const rw = W * s, rh = H * s;
    ctx.strokeStyle = i % 3 === 0 ? PAL.accent : 'rgba(255,255,255,0.28)';
    ctx.lineWidth = 1.5 + z * 3;
    ctx.strokeRect(cx - rw / 2, cy - rh / 2, rw, rh);
  }}
  const zs = 0.7 + 0.45 * springVal(Math.min(1, p * 2.5));
  ctx.save(); ctx.translate(cx, cy); ctx.scale(zs, zs);
  ctx.fillStyle = '#FFFFFF'; ctx.font = '900 84px sans-serif'; ctx.textAlign = 'center';
  ctx.fillText(PARAMS.word || '60FPS ULTRA', 0, 28, W * 0.85);
  ctx.restore(); ctx.textAlign = 'left';
}}

function drawMultiDeviceShowcase(t, p) {{
  const drift = Math.sin(t * 1.8) * 14;
  const isPortrait = H > W;
  const lapScale = isPortrait ? Math.min(1, (W * 0.84) / 620) : Math.min(1, (W * 0.52) / 620);
  const phScale = isPortrait ? Math.min(1, (H * 0.28) / 450) : Math.min(1, (W * 0.22) / 250);
  const lapX = isPortrait ? W * 0.5 : W * 0.36;
  const lapY = isPortrait ? H * 0.34 : H * 0.48;
  const phX = isPortrait ? W * 0.5 : W * 0.74;
  const phY = isPortrait ? H * 0.67 : H * 0.52;
  // Laptop frame
  ctx.save(); ctx.translate(lapX, lapY + drift * 0.5); ctx.scale(lapScale, lapScale); ctx.transform(1, -0.04, 0, 1, 0, 0);
  ctx.fillStyle = '#111827'; ctx.fillRect(-310, -195, 620, 390);
  ctx.lineWidth = 4; ctx.strokeStyle = PAL.accent; ctx.strokeRect(-310, -195, 620, 390);
  ctx.fillStyle = PAL.accent; ctx.font = '800 20px monospace'; ctx.fillText('DESKTOP // 16:9 NLE', -276, -140);
  ctx.fillStyle = '#FFFFFF'; ctx.font = '900 40px sans-serif'; ctx.fillText(PARAMS.desktop || 'OpenReel NLE', -276, -54, 550);
  ctx.fillStyle = 'rgba(56,189,248,0.3)'; ctx.fillRect(-276, 10, 540, 130);
  ctx.restore();
  // Phone frame
  ctx.save(); ctx.translate(phX, phY - drift * 0.7); ctx.scale(phScale, phScale); ctx.rotate(0.05);
  ctx.fillStyle = '#0F172A'; ctx.fillRect(-125, -225, 250, 450);
  ctx.lineWidth = 5; ctx.strokeStyle = PAL.danger; ctx.strokeRect(-125, -225, 250, 450);
  ctx.fillStyle = PAL.accent; ctx.fillRect(-95, -150, 190, 140);
  ctx.fillStyle = '#0F172A'; ctx.font = '900 24px sans-serif'; ctx.textAlign = 'center'; ctx.fillText('9:16 竖屏', 0, -72);
  ctx.fillStyle = '#FFFFFF'; ctx.font = '800 22px sans-serif'; ctx.fillText(PARAMS.mobile || '一键适配', 0, 74, 210);
  ctx.restore(); ctx.textAlign = 'left';
}}

function drawSpotlightSweep(t, p) {{
  ctx.fillStyle = '#05070B'; ctx.fillRect(0, 0, W, H);
  const sx = W * (0.25 + 0.5 * (0.5 + 0.5 * Math.sin(t * 1.9)));
  const grad = ctx.createRadialGradient(sx, H * 0.48, 24, sx, H * 0.48, 360);
  grad.addColorStop(0, PAL.accent + 'BB');
  grad.addColorStop(0.5, PAL.accent + '28');
  grad.addColorStop(1, 'transparent');
  ctx.fillStyle = grad; ctx.fillRect(0, 0, W, H);
  ctx.fillStyle = '#FFFFFF'; ctx.font = '900 62px sans-serif'; ctx.textAlign = 'center';
  ctx.fillText(PARAMS.focus || '0.6 秒锁住观众注意力', W / 2, H * 0.5);
  ctx.textAlign = 'left';
}}

function drawCrtRetroMonitor(t, p) {{
  ctx.fillStyle = '#03120B'; ctx.fillRect(0, 0, W, H);
  ctx.fillStyle = 'rgba(43,212,154,0.08)';
  for (let y = 0; y < H; y += 6) ctx.fillRect(0, y, W, 2);
  const scanY = (t * 280) % H;
  ctx.fillStyle = 'rgba(43,212,154,0.22)'; ctx.fillRect(0, scanY, W, 26);
  ctx.strokeStyle = '#2BD49A'; ctx.lineWidth = 4; ctx.strokeRect(56, 56, W - 112, H - 112);
  ctx.fillStyle = '#EF4444'; ctx.beginPath(); ctx.arc(110, 110, 12, 0, Math.PI * 2); ctx.fill();
  ctx.fillStyle = '#2BD49A'; ctx.font = '800 24px monospace'; ctx.fillText(PARAMS.tag || 'REC ● CAM-01 // CRT SIGNAL', 136, 118);
  ctx.font = '900 66px monospace'; ctx.textAlign = 'center';
  ctx.fillText('SIGNAL LOCKED 60FPS', W / 2, H / 2 + 16);
  ctx.textAlign = 'left';
}}

function drawFilmBurnLeak(t, p) {{
  const bx = W * (0.15 + 0.7 * p);
  const g = ctx.createRadialGradient(bx, H * 0.42, 30, bx, H * 0.42, 520);
  g.addColorStop(0, '#FFF7EDEE');
  g.addColorStop(0.28, '#FB923CCC');
  g.addColorStop(0.62, '#E11D4888');
  g.addColorStop(1, 'transparent');
  ctx.fillStyle = g; ctx.fillRect(0, 0, W, H);
  ctx.fillStyle = '#09080C'; ctx.fillRect(0, 0, 58, H); ctx.fillRect(W - 58, 0, 58, H);
  ctx.fillStyle = '#FFFBEB';
  for (let y = 26; y < H; y += 64) {{ ctx.fillRect(14, y, 30, 36); ctx.fillRect(W - 44, y, 30, 36); }}
  ctx.font = '800 22px monospace'; ctx.fillText(PARAMS.reel || 'KODAK 5219 // 35MM FILM BURN', 96, 110);
}}

window.__VIDEOLAB_SEEK__ = function(frame, fps, totalFrames) {{
  const t = frame / Math.max(1, fps);
  const p = Math.min(1, Math.max(0, frame / Math.max(1, totalFrames - 1)));
  tcEl.textContent = `${{t.toFixed(2)}}s · F${{String(frame).padStart(4, '0')}}`;

  // Background fill
  ctx.fillStyle = PAL.bg;
  ctx.fillRect(0, 0, W, H);

  // Subtle grid
  ctx.strokeStyle = 'rgba(255,255,255,0.04)';
  ctx.lineWidth = 1;
  for (let gx = 0; gx < W; gx += 80) {{ ctx.beginPath(); ctx.moveTo(gx, 0); ctx.lineTo(gx, H); ctx.stroke(); }}
  for (let gy = 0; gy < H; gy += 80) {{ ctx.beginPath(); ctx.moveTo(0, gy); ctx.lineTo(W, gy); ctx.stroke(); }}

  cardLayer.innerHTML = '';
  titleBlock.style.opacity = '1';

  if (RECIPE === 'kinetic_20_wall') {{
    drawKinetic20Wall(t, p);
    titleBlock.style.opacity = String(Math.max(0.15, 1 - Math.max(0, p - 0.5) * 1.6));
  }} else if (RECIPE === 'math_3d_globe_prism') {{
    drawMathGlobePrism(t);
  }} else if (RECIPE === 'data_race_chart') {{
    drawDataChart(t, p);
  }} else if (RECIPE === 'audio_radial_spectrum') {{
    drawAudioRadialSpectrum(t, p);
  }} else if (RECIPE === 'neural_particle_mesh') {{
    drawNeuralParticleMesh(t, p);
  }} else if (RECIPE === 'radar_hex_metrics') {{
    drawRadarHexMetrics(t, p);
  }} else if (RECIPE === 'magazine_collage_slam') {{
    drawMagazineCollage(t, p);
    titleBlock.style.opacity = '0.25';
  }} else if (RECIPE === 'vs_diagonal_split') {{
    drawVsSplit(t, p);
    titleBlock.style.opacity = '0.2';
  }} else if (RECIPE === 'chapter_red_impact') {{
    drawChapterImpact(t, p);
  }} else if (RECIPE === 'prompt_terminal_live') {{
    drawPromptTerminal(t, p);
  }} else if (RECIPE === 'halftone_cutout_sticker') {{
    drawHalftoneSticker(t, p);
  }} else if (RECIPE === 'chat_bubble_cascade') {{
    drawChatBubbleCascade(t, p);
    titleBlock.style.opacity = '0.2';
  }} else if (RECIPE === 'highlighter_quote_card') {{
    drawHighlighterQuote(t, p);
    titleBlock.style.opacity = '0.2';
  }} else if (RECIPE === 'code_diff_split_live') {{
    drawCodeDiffSplit(t, p);
    titleBlock.style.opacity = '0.2';
  }} else if (RECIPE === 'camera_3d_orbit_cards') {{
    renderOrbit3DCards(t, p);
  }} else if (RECIPE === 'torn_paper_3d_gallery') {{
    drawTornPaper3DGallery(t, p);
    titleBlock.style.opacity = '0.2';
  }} else if (RECIPE === 'depth_tunnel_kinetic') {{
    drawDepthTunnel(t, p);
    titleBlock.style.opacity = '0.2';
  }} else if (RECIPE === 'multi_device_showcase') {{
    drawMultiDeviceShowcase(t, p);
    titleBlock.style.opacity = '0.2';
  }} else if (RECIPE === 'spotlight_sweep_focus') {{
    drawSpotlightSweep(t, p);
    titleBlock.style.opacity = '0.2';
  }} else if (RECIPE === 'crt_retro_monitor') {{
    drawCrtRetroMonitor(t, p);
    titleBlock.style.opacity = '0.2';
  }} else if (RECIPE === 'film_burn_leak_transition') {{
    drawFilmBurnLeak(t, p);
  }} else if (TEXTURE === 'shader_fx') {{
    drawShaderAurora(t, p);
  }} else if (TEXTURE === 'camera_3d') {{
    renderCamera3DCards(t, p);
  }} else {{
    drawMagazineCollage(t, p);
  }}

  const ts = springVal(Math.min(1, p * 3.5));
  titleBlock.style.transform = `translateY(${{(1 - ts) * 32}}px)`;
}};

window.__VIDEOLAB_SEEK__(0, {scene.fps}, {max(1, int(round(scene.duration_sec * scene.fps)))});
</script>
</body>
</html>"""


def render_vibe_motion(
    scene: MotionScene,
    out_mp4: str | Path,
    work_dir: str | Path,
    low_memory_2d: bool = True,
    with_sfx: bool = True,
) -> dict[str, Any]:
    """Render a MotionScene at exact fps (default 60fps) via Playwright Chromium + FFmpeg."""
    from playwright.sync_api import sync_playwright

    out_mp4 = Path(out_mp4).resolve()
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    work_dir = Path(work_dir).resolve()
    frames_dir = work_dir / "frames"
    if frames_dir.exists():
        shutil.rmtree(frames_dir, ignore_errors=True)
    frames_dir.mkdir(parents=True, exist_ok=True)

    html_content = build_motion_html(scene, low_memory_2d=low_memory_2d)
    html_path = work_dir / f"{scene.id}.html"
    html_path.write_text(html_content, encoding="utf-8")

    fps = max(1, int(scene.fps))
    total_frames = max(1, int(round(scene.duration_sec * fps)))

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": scene.width, "height": scene.height})
        page.goto(html_path.as_uri(), wait_until="load")
        for f_idx in range(total_frames):
            page.evaluate(f"window.__VIDEOLAB_SEEK__({f_idx}, {fps}, {total_frames})")
            page.screenshot(path=str(frames_dir / f"f_{f_idx:05d}.png"), type="png")
        browser.close()

    silent_mp4 = work_dir / f"{scene.id}_silent.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-v",
            "error",
            "-framerate",
            str(fps),
            "-i",
            str(frames_dir / "f_%05d.png"),
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "18",
            "-pix_fmt",
            "yuv420p",
            str(silent_mp4),
        ],
        check=True,
    )

    if with_sfx:
        sfx_wav = work_dir / f"{scene.id}_sfx.wav"
        events = [(0.0, "whoosh"), (round(scene.duration_sec * 0.55, 3), "slam")]
        mix_events_audio(scene.duration_sec, sfx_wav, work_dir, events)
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-v",
                "error",
                "-i",
                str(silent_mp4),
                "-i",
                str(sfx_wav),
                "-map",
                "0:v:0",
                "-map",
                "1:a:0",
                "-c:v",
                "copy",
                "-c:a",
                "aac",
                "-b:a",
                "192k",
                "-shortest",
                str(out_mp4),
            ],
            check=True,
        )
    else:
        shutil.move(str(silent_mp4), str(out_mp4))

    return {
        "out_mp4": str(out_mp4),
        "html_path": str(html_path),
        "total_frames": total_frames,
        "fps": fps,
        "duration_sec": round(total_frames / fps, 3),
        "texture_used": "2d_canvas" if (low_memory_2d and scene.recipe_id in ("kinetic_20_wall", "math_3d_globe_prism", "data_race_chart")) else scene.texture,
    }
