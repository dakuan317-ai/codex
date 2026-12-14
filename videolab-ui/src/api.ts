import type {
  AssetAmmunition,
  AvatarProfile,
  AvatarSegmentInfo,
  BackgroundJobInfo,
  BridgedMedia,
  CostEstimate,
  CostLedgerSummary,
  FaceSafeZone,
  HealthInfo,
  MattingResult,
  MultiTrackProject,
  PackagingResult,
  PreflightReport,
  ScriptDraft,
  ScriptSegment,
  ShotcraftRecipe,
  StorageSummary,
  StylePreset,
  StylePresetId,
  StyleRulePack,
  TimelineProject,
  UserMediaAsset,
  VendorSkillInfo,
  VideoLabSettingsInfo,
  VisualPlanningTable,
  VisualQAReport,
} from "./types";

const isFilePreview = typeof window !== "undefined" && window.location.protocol === "file:";
const isLocalHttpBackend =
  typeof window !== "undefined" &&
  (window.location.protocol === "http:" || window.location.protocol === "https:") &&
  (window.location.hostname === "127.0.0.1" ||
    window.location.hostname === "localhost" ||
    Boolean((window as unknown as { videolabDesktop?: unknown }).videolabDesktop));
let standaloneMode = isFilePreview;

export function isStandaloneMode(): boolean {
  return isFilePreview || standaloneMode;
}

const FALLBACK_PRESETS: StylePreset[] = [
  {
    id: "magazine_collage",
    name: "商业杂志拼贴风 (Magazine Collage)",
    description: "芥末黄 + 深藏青 + 暖朱红三色板，报纸网点 Halftone、撕纸定格感、斜切 VS 与整屏红底章节冲击。",
    default_texture: "spring_ui",
    avg_shot_sec: 2.6,
    enable_halftone: true,
    enable_film_grain: false,
    enable_stop_motion_jitter: true,
    palette: {
      bg_primary: "#0F172A",
      bg_secondary: "#1E293B",
      primary_text: "#FAF7F0",
      muted_text: "#CBD5E1",
      accent: "#F5C518",
      secondary_accent: "#0F172A",
      danger: "#E11D48",
    },
  },
  {
    id: "cyber_desk",
    name: "深空科技控制台 (Cyber Cut Desk)",
    description: "深邃炭黑底 + 单一琥珀金强调色，六边形网格、HUD 进度条与结构化数据流卡片。",
    default_texture: "2d_canvas",
    avg_shot_sec: 3.0,
    enable_halftone: false,
    enable_film_grain: false,
    enable_stop_motion_jitter: false,
    palette: {
      bg_primary: "#090A0D",
      bg_secondary: "#14161D",
      primary_text: "#F5F7FA",
      muted_text: "#9CA3AF",
      accent: "#F5C518",
      secondary_accent: "#38BDF8",
      danger: "#EF4444",
    },
  },
  {
    id: "hyperframes_minimal",
    name: "极简发布会动效 (HyperFrames Launch)",
    description: "纯净高对比画布 + 弹簧 UI 卡片 + 干净大字距排版，适合产品发布片与 SaaS 演示。",
    default_texture: "camera_3d",
    avg_shot_sec: 2.8,
    enable_halftone: false,
    enable_film_grain: false,
    enable_stop_motion_jitter: false,
    palette: {
      bg_primary: "#0B0F19",
      bg_secondary: "#111827",
      primary_text: "#FFFFFF",
      muted_text: "#94A3B8",
      accent: "#38BDF8",
      secondary_accent: "#818CF8",
      danger: "#FB7185",
    },
  },
  {
    id: "cinema_shader",
    name: "胶片着色器叙事 (Cinema Shader FX)",
    description: "胶片颗粒 Film Grain + 极光玻璃折射 + 发光脉冲与纵深运镜。",
    default_texture: "shader_fx",
    avg_shot_sec: 3.2,
    enable_halftone: false,
    enable_film_grain: true,
    enable_stop_motion_jitter: false,
    palette: {
      bg_primary: "#09080C",
      bg_secondary: "#18151F",
      primary_text: "#FFFBEB",
      muted_text: "#A8A29E",
      accent: "#FB923C",
      secondary_accent: "#A855F7",
      danger: "#EF4444",
    },
  },
];

const FALLBACK_RECIPES: ShotcraftRecipe[] = [
  { id: "kinetic_20_wall", name: "20 格动效墙 (2D 数学低内存版)", category: "开场 / 炫技矩阵", texture: "2d_canvas", default_duration_sec: 4.0, recommended_fps: 60, low_memory_safe: true, description: "单块 2D Canvas 数学投影同时渲染 20 种动效，8GB 内存不爆。", default_params: {} },
  { id: "math_3d_globe_prism", name: "2D 数学 3D 棱镜与线框地球", category: "科技视觉 / 空间感", texture: "2d_canvas", default_duration_sec: 3.5, recommended_fps: 60, low_memory_safe: true, description: "无需 WebGL，2D Canvas 旋转矩阵绘制线框球体，丝滑 60fps。", default_params: {} },
  { id: "data_race_chart", name: "动态数据增长曲线 & K线柱图", category: "数据可视化", texture: "2d_canvas", default_duration_sec: 3.2, recommended_fps: 60, low_memory_safe: true, description: "弹簧阻尼柱状图 + 实时折线脉冲 + 大数字跳动。", default_params: {} },
  { id: "audio_radial_spectrum", name: "音频环形频谱律动环", category: "播客 / 声浪可视化", texture: "2d_canvas", default_duration_sec: 3.5, recommended_fps: 60, low_memory_safe: true, description: "64 频段环形均衡器随节拍律动 + 中心高频能量脉冲圆环。", default_params: {} },
  { id: "neural_particle_mesh", name: "粒子连线神经网络拓扑", category: "AI 原理 / 科技背景", texture: "2d_canvas", default_duration_sec: 4.0, recommended_fps: 60, low_memory_safe: true, description: "2D 数学粒子星座图 + 动态距离连线 + 脉冲节点信号传播。", default_params: {} },
  { id: "radar_hex_metrics", name: "六维能力雷达图 & 指标脉冲", category: "测评打分 / 数据对比", texture: "2d_canvas", default_duration_sec: 3.2, recommended_fps: 60, low_memory_safe: true, description: "六边形能力雷达网格 + 弹簧扩张得分面积，适合工具横评。", default_params: {} },
  { id: "magazine_collage_slam", name: "商业杂志网点拼贴 + 红章砸屏", category: "网感口播 / 吐槽讽刺", texture: "spring_ui", default_duration_sec: 3.0, recommended_fps: 30, low_memory_safe: true, description: "芥末黄报纸网点底 + 撕纸微抖 + 关键词毫秒朱红印章砸屏。", default_params: {} },
  { id: "vs_diagonal_split", name: "深藏青斜切双屏 VS 对决", category: "方案对比 / 冲突感", texture: "spring_ui", default_duration_sec: 3.2, recommended_fps: 30, low_memory_safe: true, description: "斜角分裂屏幕 + 巨型 VS 徽章弹射入场。", default_params: {} },
  { id: "chapter_red_impact", name: "整屏朱红章节巨字冲击", category: "章节切换 / 转折", texture: "spring_ui", default_duration_sec: 2.2, recommended_fps: 30, low_memory_safe: true, description: "全屏暖朱红底 + 超大章节编号 01 瞬间拉回注意力。", default_params: {} },
  { id: "prompt_terminal_live", name: "Agent 命令行实时执行框", category: "AI 教程 / 提示词演示", texture: "spring_ui", default_duration_sec: 3.5, recommended_fps: 60, low_memory_safe: true, description: "终端卡片 + 打字机逐字推进 + 工具状态弹出。", default_params: {} },
  { id: "halftone_cutout_sticker", name: "网点人物抠图贴纸弹窗", category: "口播增强 / 情绪反应", texture: "spring_ui", default_duration_sec: 2.5, recommended_fps: 30, low_memory_safe: true, description: "白边剪影网点贴纸在胸前安全区弹出，严禁遮挡人脸。", default_params: {} },
  { id: "chat_bubble_cascade", name: "微信/评论区气泡瀑布流", category: "痛点引入 / 真实吐槽", texture: "spring_ui", default_duration_sec: 3.4, recommended_fps: 30, low_memory_safe: true, description: "真实对话气泡依次弹性弹出 + 高亮回复卡片。", default_params: {} },
  { id: "highlighter_quote_card", name: "荧光笔逐字划重点金句卡", category: "知识干货 / 金句留存", texture: "spring_ui", default_duration_sec: 3.0, recommended_fps: 30, low_memory_safe: true, description: "杂志米白纸张卡片 + 芥末黄荧光笔逐行扫过关键词。", default_params: {} },
  { id: "code_diff_split_live", name: "代码 Diff 红绿对比滚动框", category: "程序员 / AI 实战", texture: "spring_ui", default_duration_sec: 3.5, recommended_fps: 60, low_memory_safe: true, description: "红删绿增 Diff 对比视图 + PASS 状态徽章。", default_params: {} },
  { id: "hyperframes_product_hero", name: "3D 透视产品发布卡片墙", category: "产品宣传 / 开场", texture: "camera_3d", default_duration_sec: 3.6, recommended_fps: 60, low_memory_safe: true, description: "CSS 3D 透视卡片矩阵配合推拉运镜与景深遮罩。", default_params: {} },
  { id: "camera_3d_orbit_cards", name: "3D 空间环绕分镜流", category: "流程架构 / 多步拆解", texture: "camera_3d", default_duration_sec: 3.5, recommended_fps: 60, low_memory_safe: true, description: "三维空间环绕轨道展示 4 个核心步骤卡片。", default_params: {} },
  { id: "torn_paper_3d_gallery", name: "3D 翻页撕纸画廊拼贴墙", category: "案例展示 / 多图轮播", texture: "camera_3d", default_duration_sec: 3.6, recommended_fps: 60, low_memory_safe: true, description: "多张错落撕纸风杂志卡片在 3D 空间依次翻转聚焦。", default_params: {} },
  { id: "depth_tunnel_kinetic", name: "纵深隧道大字穿梭运镜", category: "高燃开场 / 视觉冲击", texture: "camera_3d", default_duration_sec: 3.2, recommended_fps: 60, low_memory_safe: true, description: "多层透视线框隧道迎面推进 + 空间 Z 轴大字穿过镜头。", default_params: {} },
  { id: "multi_device_showcase", name: "Mac+iPhone 多端斜角展示台", category: "产品宣传 / App 演示", texture: "camera_3d", default_duration_sec: 3.6, recommended_fps: 60, low_memory_safe: true, description: "桌面端大屏 + 移动端竖屏斜角悬浮同框展示。", default_params: {} },
  { id: "glass_shader_aurora", name: "极光玻璃折射 & 胶片颗粒", category: "高级质感 / 金句", texture: "shader_fx", default_duration_sec: 3.5, recommended_fps: 60, low_memory_safe: true, description: "流体极光色斑 + 磨砂玻璃高光折射 + 动态胶片颗粒。", default_params: {} },
  { id: "cyber_glitch_reveal", name: "赛博色散故障切片转场", category: "强节奏 / 反转", texture: "shader_fx", default_duration_sec: 2.4, recommended_fps: 60, low_memory_safe: true, description: "RGB 色道偏移 + 水平切片脉冲 + 高反差大字爆闪。", default_params: {} },
  { id: "spotlight_sweep_focus", name: "电影聚光灯扫光聚焦", category: "悬念揭晓 / 核心观点", texture: "shader_fx", default_duration_sec: 3.2, recommended_fps: 60, low_memory_safe: true, description: "暗场舞台光锥横扫画面，精准照亮唯一核心金句。", default_params: {} },
  { id: "crt_retro_monitor", name: "CRT 复古监视器信号扫描", category: "赛博复古 / 科技评测", texture: "shader_fx", default_duration_sec: 3.0, recommended_fps: 60, low_memory_safe: true, description: "荧光绿 CRT 扫描线 + 信号跟踪条 + REC 红点时间码。", default_params: {} },
  { id: "film_burn_leak_transition", name: "暖色胶片烧灼漏光转场", category: "电影叙事 / 情绪转场", texture: "shader_fx", default_duration_sec: 2.6, recommended_fps: 60, low_memory_safe: true, description: "35mm 橙红胶片光学漏光漫延 + 胶片齿孔边框。", default_params: {} },
];

function escapeHtml(raw: string): string {
  return String(raw)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function safeJsonForScript(val: unknown): string {
  return JSON.stringify(val)
    .replace(/</g, "\\u003c")
    .replace(/>/g, "\\u003e")
    .replace(/&/g, "\\u0026")
    .replace(/\u2028/g, "\\u2028")
    .replace(/\u2029/g, "\\u2029");
}

function buildStandaloneMotionHtml(body: Record<string, unknown>): string {
  const preset = FALLBACK_PRESETS.find((p) => p.id === body.style_preset) || FALLBACK_PRESETS[0];
  const pal = preset.palette;
  const recipe = String(body.recipe_id || "kinetic_20_wall");
  const title = String(body.title || "20 格动效墙 · 2D 数学引擎");
  const subtitle = String(body.subtitle || "交互式预览画布 · 60fps");
  const fps = Math.max(1, Math.min(120, Math.round(Number(body.fps || 60)) || 60));
  const total = Math.max(1, Math.round(Math.max(1, Math.min(60, Number(body.duration_sec || 3) || 3)) * fps));
  const hideHudTitle = [
    "magazine_collage_slam",
    "vs_diagonal_split",
    "chapter_red_impact",
    "prompt_terminal_live",
    "chat_bubble_cascade",
    "highlighter_quote_card",
    "code_diff_split_live",
    "torn_paper_3d_gallery",
    "depth_tunnel_kinetic",
    "multi_device_showcase",
    "cyber_glitch_reveal",
    "spotlight_sweep_focus",
    "crt_retro_monitor",
  ].includes(recipe);
  return `<!DOCTYPE html><html><head><meta charset="utf-8"/><style>*{box-sizing:border-box;margin:0;padding:0}html,body{width:1280px;height:720px;overflow:hidden;background:${pal.bg_primary};color:${pal.primary_text};font-family:system-ui,-apple-system,sans-serif}canvas{position:absolute;inset:0;width:1280px;height:720px}.hud{position:absolute;inset:0;padding:36px 52px;display:flex;flex-direction:column;justify-content:space-between;pointer-events:none}.top{display:flex;justify-content:space-between;font-family:monospace;font-size:15px;color:${pal.muted_text}}.pill{border:1px solid ${pal.accent}88;color:${pal.accent};padding:4px 12px;border-radius:999px;background:rgba(15,23,42,0.55)}h1{font-size:56px;font-weight:900;line-height:1.1;text-shadow:0 8px 28px rgba(0,0,0,.7)}p{margin-top:10px;font-size:24px;font-weight:700;color:${pal.accent}}</style></head><body><canvas id="c" width="1280" height="720"></canvas><div class="hud"><div class="top"><span class="pill">${escapeHtml(recipe)}</span><span id="tc">0.00s · F0000</span></div>${hideHudTitle ? "<div></div>" : `<div><h1>${escapeHtml(title)}</h1><p>${escapeHtml(subtitle)}</p></div>`}</div><script>
const ctx=document.getElementById('c').getContext('2d'),tc=document.getElementById('tc');
const PAL=${safeJsonForScript(pal)},REC=${safeJsonForScript(recipe)},TITLE=${safeJsonForScript(title)},SUB=${safeJsonForScript(subtitle)};
function spring(x){if(x<=0)return 0;if(x>=1)return 1;return 1-Math.exp(-7*x)*Math.cos(10*x);}
window.__VIDEOLAB_SEEK__=function(f,fps,tot){
  const t=f/Math.max(1,fps),p=Math.min(1,f/Math.max(1,tot-1)),W=1280,H=720;
  tc.textContent=t.toFixed(2)+'s · F'+String(f).padStart(4,'0');
  ctx.fillStyle=PAL.bg_primary;ctx.fillRect(0,0,W,H);
  ctx.strokeStyle='rgba(255,255,255,0.045)';ctx.lineWidth=1;
  for(let x=0;x<W;x+=64){ctx.beginPath();ctx.moveTo(x,0);ctx.lineTo(x,H);ctx.stroke()}
  for(let y=0;y<H;y+=64){ctx.beginPath();ctx.moveTo(0,y);ctx.lineTo(W,y);ctx.stroke()}
  if(REC==='kinetic_20_wall'){
    const cols=5,rows=4,padX=52,padY=96,gap=14,cw=(W-padX*2-gap*4)/5,ch=(H-padY*2-gap*3-56)/4;
    for(let r=0;r<rows;r++)for(let c=0;c<cols;c++){
      const idx=r*5+c,x=padX+c*(cw+gap),y=padY+r*(ch+gap),cx=x+cw/2,cy=y+ch/2;
      ctx.fillStyle='#111624';ctx.fillRect(x,y,cw,ch);ctx.strokeStyle=idx===6?PAL.accent:'rgba(255,255,255,0.14)';ctx.lineWidth=idx===6?3:1;ctx.strokeRect(x,y,cw,ch);
      if(idx%3===0){ctx.strokeStyle=PAL.accent;ctx.beginPath();ctx.arc(cx,cy,24,0,6.28);ctx.stroke();ctx.beginPath();ctx.ellipse(cx,cy,Math.max(3,Math.abs(Math.cos(t*2+idx))*24),24,0,0,6.28);ctx.stroke()}
      else if(idx%3===1){for(let b=0;b<6;b++){const bh=14+38*Math.abs(Math.sin(t*4+b+idx));ctx.fillStyle=b%2?PAL.primary_text:PAL.accent;ctx.fillRect(x+24+b*26,cy+24-bh,14,bh)}}
      else{ctx.strokeStyle=PAL.danger;ctx.beginPath();ctx.arc(cx,cy,((t*0.8+idx*0.2)%1)*30+6,0,6.28);ctx.stroke()}
    }
  } else if(REC==='math_3d_globe_prism'){
    const cx=820,cy=340,R=205;ctx.strokeStyle=PAL.accent;ctx.lineWidth=2.5;ctx.beginPath();ctx.arc(cx,cy,R,0,6.28);ctx.stroke();
    for(let i=0;i<10;i++){const rx=Math.max(3,Math.abs(Math.cos(t*1.5+i*0.32))*R);ctx.strokeStyle=i%3===0?PAL.accent:'rgba(255,255,255,0.28)';ctx.beginPath();ctx.ellipse(cx,cy,rx,R,0.15,0,6.28);ctx.stroke()}
    for(let j=-3;j<=3;j++){const yy=cy+(j/4)*R,rr=Math.sqrt(Math.max(0,R*R-(yy-cy)**2));ctx.beginPath();ctx.ellipse(cx,yy,rr,rr*0.24,0,0,6.28);ctx.stroke()}
    ctx.fillStyle=PAL.danger;ctx.beginPath();ctx.arc(cx+Math.cos(t*2.4)*(R+44),cy+Math.sin(t*2.4)*68,10,0,6.28);ctx.fill();
  } else if(REC==='data_race_chart'){
    const vals=[35,58,76,105,148,198],pts=[];
    vals.forEach((v,i)=>{const sp=spring(Math.max(0,Math.min(1,p*2.4-i*0.12))),h=v*1.75*sp,x=460+i*122,y=500-h;pts.push([x+34,y-20]);ctx.fillStyle=i===5?PAL.accent:'rgba(255,255,255,0.24)';ctx.fillRect(x,y,68,h);ctx.fillStyle=PAL.primary_text;ctx.font='800 22px monospace';ctx.textAlign='center';ctx.fillText(Math.round(v*sp)+'%',x+34,y-10)});
    ctx.strokeStyle=PAL.danger;ctx.lineWidth=4;ctx.beginPath();pts.forEach((pt,i)=>i?ctx.lineTo(pt[0],pt[1]):ctx.moveTo(pt[0],pt[1]));ctx.stroke();ctx.textAlign='left';
  } else if(REC==='audio_radial_spectrum'){
    const cx=820,cy=340,R=145;
    for(let i=0;i<64;i++){const a=(i/64)*6.283+t*0.35,amp=24+90*Math.abs(Math.sin(t*5.2+i*0.45)*Math.cos(t*2.1-i*0.2));ctx.strokeStyle=i%4===0?PAL.danger:PAL.accent;ctx.lineWidth=5;ctx.beginPath();ctx.moveTo(cx+Math.cos(a)*R,cy+Math.sin(a)*R);ctx.lineTo(cx+Math.cos(a)*(R+amp),cy+Math.sin(a)*(R+amp));ctx.stroke()}
    ctx.beginPath();ctx.arc(cx,cy,R-16,0,6.28);ctx.fillStyle='rgba(15,23,42,0.88)';ctx.fill();ctx.lineWidth=3;ctx.strokeStyle=PAL.accent;ctx.stroke();
    ctx.fillStyle=PAL.primary_text;ctx.font='900 26px monospace';ctx.textAlign='center';ctx.fillText('SPECTRUM',cx,cy+10);ctx.textAlign='left';
  } else if(REC==='neural_particle_mesh'){
    const pts=[];for(let i=0;i<32;i++)pts.push([((i*197+120)%(W-220))+110+Math.sin(t*1.3+i)*42,((i*131+90)%(H-220))+90+Math.cos(t*1.1+i*1.7)*36]);
    for(let i=0;i<32;i++)for(let j=i+1;j<32;j++){const d=Math.hypot(pts[i][0]-pts[j][0],pts[i][1]-pts[j][1]);if(d<210){ctx.strokeStyle=i%5===0?PAL.accent+'66':'rgba(255,255,255,0.16)';ctx.lineWidth=1.5;ctx.beginPath();ctx.moveTo(pts[i][0],pts[i][1]);ctx.lineTo(pts[j][0],pts[j][1]);ctx.stroke()}}
    pts.forEach((pt,i)=>{ctx.beginPath();ctx.arc(pt[0],pt[1],i%4===0?7:4,0,6.28);ctx.fillStyle=i%6===0?PAL.danger:PAL.accent;ctx.fill()});
  } else if(REC==='radar_hex_metrics'){
    const cx=820,cy=340,R=185,axes=['画质','卡点','避坑','速度','素材','审美'],sc=[94,98,100,96,92,95],sp=spring(Math.min(1,p*2.6));
    for(let ring=1;ring<=4;ring++){const rr=(R*ring)/4;ctx.beginPath();for(let i=0;i<6;i++){const a=-1.57+(i*6.283)/6;i?ctx.lineTo(cx+Math.cos(a)*rr,cy+Math.sin(a)*rr):ctx.moveTo(cx+Math.cos(a)*rr,cy+Math.sin(a)*rr)}ctx.closePath();ctx.strokeStyle='rgba(255,255,255,0.18)';ctx.stroke()}
    ctx.beginPath();for(let i=0;i<6;i++){const a=-1.57+(i*6.283)/6,v=(sc[i]/100)*R*sp;i?ctx.lineTo(cx+Math.cos(a)*v,cy+Math.sin(a)*v):ctx.moveTo(cx+Math.cos(a)*v,cy+Math.sin(a)*v)}ctx.closePath();ctx.fillStyle=PAL.accent+'44';ctx.fill();ctx.lineWidth=4;ctx.strokeStyle=PAL.accent;ctx.stroke();
    ctx.font='800 20px sans-serif';ctx.textAlign='center';for(let i=0;i<6;i++){const a=-1.57+(i*6.283)/6;ctx.fillStyle=PAL.primary_text;ctx.fillText(axes[i]+' '+Math.round(sc[i]*sp),cx+Math.cos(a)*(R+38),cy+Math.sin(a)*(R+34)+6)}ctx.textAlign='left';
  } else if(REC==='magazine_collage_slam'){
    const jitter=((Math.floor(t*6)%3)-1)*0.016,s=spring(Math.min(1,p*2.8));
    ctx.save();ctx.translate(W*0.5,H*0.5);ctx.rotate(-0.03+jitter);ctx.scale(s,s);
    ctx.fillStyle='#090A0D';ctx.fillRect(-405,-210,820,440);ctx.fillStyle=PAL.accent;ctx.fillRect(-415,-220,820,440);ctx.lineWidth=6;ctx.strokeStyle='#0F172A';ctx.strokeRect(-415,-220,820,440);
    ctx.fillStyle='rgba(15,23,42,0.16)';for(let gx=-395;gx<395;gx+=18)for(let gy=-200;gy<200;gy+=18){ctx.beginPath();ctx.arc(gx,gy,2.2,0,6.28);ctx.fill()}
    ctx.fillStyle='rgba(253,230,138,0.92)';ctx.fillRect(-120,-244,240,42);ctx.strokeRect(-120,-244,240,42);
    ctx.fillStyle='#0F172A';ctx.font='900 22px monospace';ctx.fillText('ISSUE // HALFTONE SPECIAL',-370,-156);
    ctx.font='900 54px sans-serif';ctx.fillText(TITLE.slice(0,14),-370,-70);
    ctx.fillStyle='#FAF7F0';ctx.fillRect(-370,-30,730,126);ctx.strokeRect(-370,-30,730,126);
    ctx.fillStyle='#0F172A';ctx.font='700 28px sans-serif';ctx.fillText(SUB.slice(0,24),-342,44);
    if(p>=0.22){const sp=spring(Math.min(1,(p-0.22)*3.8)),sc=2.1-1.1*sp;ctx.save();ctx.translate(220,140);ctx.rotate(-0.14);ctx.scale(sc,sc);ctx.fillStyle=PAL.danger;ctx.fillRect(-135,-44,270,88);ctx.lineWidth=5;ctx.strokeStyle='#FFFFFF';ctx.strokeRect(-135,-44,270,88);ctx.fillStyle='#FFFFFF';ctx.font='900 36px sans-serif';ctx.textAlign='center';ctx.fillText('核心痛点',0,12);ctx.restore()}
    ctx.restore();ctx.textAlign='left';
  } else if(REC==='vs_diagonal_split'){
    const s=spring(Math.min(1,p*2.5)),off=(1-s)*260;
    ctx.save();ctx.translate(W*0.265-off,H*0.5);ctx.rotate(-0.045);ctx.fillStyle='#0F172A';ctx.fillRect(-255,-195,510,390);ctx.lineWidth=5;ctx.strokeStyle=PAL.danger;ctx.strokeRect(-255,-195,510,390);ctx.fillStyle=PAL.danger;ctx.font='800 20px monospace';ctx.fillText('● BEFORE / OLD WAY',-220,-128);ctx.fillStyle='#FFFFFF';ctx.font='900 42px sans-serif';ctx.fillText('传统手剪 3 小时',-220,-28);ctx.fillStyle='#94A3B8';ctx.font='600 24px sans-serif';ctx.fillText('切静音 · 对字幕 · 易报错',-220,48);ctx.restore();
    ctx.save();ctx.translate(W*0.735+off,H*0.5);ctx.rotate(0.045);ctx.fillStyle=PAL.accent;ctx.fillRect(-255,-195,510,390);ctx.lineWidth=5;ctx.strokeStyle='#FFFFFF';ctx.strokeRect(-255,-195,510,390);ctx.fillStyle='#0F172A';ctx.font='900 20px monospace';ctx.fillText('★ AFTER / VIDEOLAB',-155,-128);ctx.font='900 42px sans-serif';ctx.fillText('AI 导演 19 秒',-155,-28);ctx.font='700 24px sans-serif';ctx.fillText('毫秒卡点 · 9条自动去坑',-155,48);ctx.restore();
    const vsS=spring(Math.max(0,Math.min(1,(p-0.12)*3.5)));ctx.save();ctx.translate(W*0.5,H*0.5);ctx.scale(vsS,vsS);ctx.beginPath();ctx.arc(0,0,72,0,6.28);ctx.fillStyle=PAL.danger;ctx.fill();ctx.lineWidth=6;ctx.strokeStyle='#FFFFFF';ctx.stroke();ctx.fillStyle='#FFFFFF';ctx.font='italic 900 50px sans-serif';ctx.textAlign='center';ctx.fillText('VS',0,17);ctx.restore();ctx.textAlign='left';
  } else if(REC==='chapter_red_impact'){
    const s=spring(Math.min(1,p*3.2));ctx.fillStyle=PAL.danger;ctx.fillRect(0,0,W,H);
    ctx.fillStyle='rgba(15,23,42,0.18)';for(let gx=0;gx<W;gx+=20)for(let gy=0;gy<H;gy+=20){ctx.beginPath();ctx.arc(gx,gy,2.5,0,6.28);ctx.fill()}
    ctx.save();ctx.translate(W*0.5,H*0.44);ctx.scale(1.35-0.35*s,1.35-0.35*s);ctx.fillStyle=PAL.accent;ctx.fillRect(-120,-220,240,44);ctx.fillStyle='#0F172A';ctx.font='900 24px monospace';ctx.textAlign='center';ctx.fillText('CHAPTER',0,-190);ctx.font='900 260px sans-serif';ctx.fillText('01',12,72);ctx.fillStyle='#FFFFFF';ctx.fillText('01',0,60);ctx.font='900 50px sans-serif';ctx.fillText(TITLE.slice(0,14),0,148);ctx.restore();ctx.textAlign='left';
    for(let b=0;b<28;b++){const bh=16+56*Math.abs(Math.sin(t*6.5+b*0.5));ctx.fillStyle=PAL.accent;ctx.fillRect(W*0.22+b*26,H-40-bh,14,bh)}
  } else if(REC==='prompt_terminal_live'){
    const s=spring(Math.min(1,p*3)),bx=150,by=110,bw=980,bh=490;ctx.save();ctx.globalAlpha=s;
    ctx.fillStyle='#0B0F19';ctx.fillRect(bx,by,bw,bh);ctx.lineWidth=3;ctx.strokeStyle=PAL.accent;ctx.strokeRect(bx,by,bw,bh);
    ctx.fillStyle='#1E293B';ctx.fillRect(bx,by,bw,52);['#EF4444','#F5C518','#10B981'].forEach((c,i)=>{ctx.beginPath();ctx.arc(bx+32+i*26,by+26,8,0,6.28);ctx.fillStyle=c;ctx.fill()});
    ctx.fillStyle='#94A3B8';ctx.font='600 18px monospace';ctx.fillText('antigravity-neon — zsh',bx+126,by+32);
    const cmd='$ neon --auto-fix --qa --fps 60',shown=cmd.slice(0,Math.floor(cmd.length*Math.min(1,p*2.2)));
    ctx.fillStyle=PAL.accent;ctx.font='700 32px monospace';ctx.fillText(shown+(Math.floor(t*8)%2?'█':''),bx+38,by+140);
    if(p>0.35){ctx.fillStyle='#CBD5E1';ctx.font='600 24px monospace';ctx.fillText('✓ [1/3] ffprobe real duration & integer-frame snap',bx+38,by+224)}
    if(p>0.55){ctx.fillStyle='#CBD5E1';ctx.fillText('✓ [2/3] faster-whisper millisecond keyword beat sync',bx+38,by+278)}
    if(p>0.72){ctx.fillStyle='#2BD49A';ctx.font='800 28px monospace';ctx.fillText('★ [3/3] 9/9 KEYFRAME VISUAL QA PASSED!',bx+38,by+366)}
    ctx.restore();
  } else if(REC==='halftone_cutout_sticker'){
    ctx.strokeStyle='rgba(43,212,154,0.6)';ctx.setLineDash([10,8]);ctx.lineWidth=3;ctx.strokeRect(430,110,410,330);ctx.setLineDash([]);
    ctx.fillStyle='rgba(43,212,154,0.85)';ctx.font='700 18px monospace';ctx.fillText('FACE SAFE ZONE (NO OVERLAP)',452,144);
    const s=spring(Math.min(1,p*3));ctx.save();ctx.translate(980,410);ctx.rotate(-0.09+Math.sin(t*5)*0.04);ctx.scale(s,s);
    ctx.fillStyle=PAL.accent;ctx.beginPath();for(let i=0;i<20;i++){const rad=i%2===0?165:124,ang=(i*Math.PI)/10+t*0.45;i?ctx.lineTo(Math.cos(ang)*rad,Math.sin(ang)*rad):ctx.moveTo(Math.cos(ang)*rad,Math.sin(ang)*rad)}
    ctx.closePath();ctx.fill();ctx.lineWidth=6;ctx.strokeStyle='#FFFFFF';ctx.stroke();ctx.fillStyle='#0F172A';ctx.font='900 42px sans-serif';ctx.textAlign='center';ctx.fillText('真实踩坑',0,14);ctx.restore();ctx.textAlign='left';
  } else if(REC==='chat_bubble_cascade'){
    ['转场总报帧错位怎么办？','8G 内存开 3D 直接卡死！','VideoLab 9 条守卫一次搞定'].forEach((m,i)=>{const sp=spring(Math.max(0,Math.min(1,p*3-i*0.25)));if(sp<=0.02)return;const R=i===2,bw=620,bh=94,bx=R?W-bw-120:120,by=140+i*136+(1-sp)*30;ctx.save();ctx.globalAlpha=sp;ctx.fillStyle=R?PAL.accent:'#1E293B';ctx.fillRect(bx,by,bw,bh);ctx.lineWidth=3;ctx.strokeStyle=R?'#FFFFFF':'rgba(255,255,255,0.22)';ctx.strokeRect(bx,by,bw,bh);ctx.fillStyle=R?'#0F172A':'#FFFFFF';ctx.font='800 28px sans-serif';ctx.fillText(m,bx+30,by+56);ctx.restore()});
  } else if(REC==='highlighter_quote_card'){
    const s=spring(Math.min(1,p*2.8));ctx.save();ctx.translate(W/2,H/2);ctx.scale(0.92+0.08*s,0.92+0.08*s);ctx.fillStyle='#FAF7F0';ctx.fillRect(-430,-185,860,370);ctx.lineWidth=6;ctx.strokeStyle='#0F172A';ctx.strokeRect(-430,-185,860,370);ctx.fillStyle=PAL.danger;ctx.font='900 120px Georgia,serif';ctx.fillText('“',-390,-76);ctx.fillStyle=PAL.accent;ctx.fillRect(-340,2,650*Math.min(1,Math.max(0,(p-0.12)*2.5)),54);ctx.fillStyle='#0F172A';ctx.font='900 40px sans-serif';ctx.fillText('剪辑不是拼手速，而是把',-340,-26);ctx.fillText('好品味固化成自动规则',-340,44);ctx.fillStyle='#475569';ctx.font='700 20px monospace';ctx.fillText('— VIDEOLAB DIRECTOR RULEBOOK',-340,128);ctx.restore();
  } else if(REC==='code_diff_split_live'){
    const bx=140,by=110,bw=1000,bh=470;ctx.fillStyle='#0B0F19';ctx.fillRect(bx,by,bw,bh);ctx.lineWidth=3;ctx.strokeStyle=PAL.accent;ctx.strokeRect(bx,by,bw,bh);ctx.fillStyle='#1E293B';ctx.fillRect(bx,by,bw,48);ctx.fillStyle='#CBD5E1';ctx.font='700 18px monospace';ctx.fillText('DIFF // director.py',bx+24,by+30);
    ctx.fillStyle='rgba(225,29,72,0.22)';ctx.fillRect(bx+24,by+84,(bw-48)*Math.min(1,p*2.8),74);ctx.fillStyle='#FDA4AF';ctx.font='700 26px monospace';ctx.fillText('- manual_cut(hours=3, errors=12)',bx+44,by+130);
    ctx.fillStyle='rgba(16,185,129,0.22)';ctx.fillRect(bx+24,by+186,(bw-48)*Math.max(0,Math.min(1,(p-0.2)*2.8)),74);ctx.fillStyle='#6EE7B7';ctx.fillText('+ videolab.run(auto_fix=True, qa=True)',bx+44,by+232);
    if(p>0.45){ctx.fillStyle=PAL.accent;ctx.fillRect(bx+24,by+310,320,56);ctx.fillStyle='#0F172A';ctx.font='900 24px monospace';ctx.fillText('✓ 16/16 TESTS PASS',bx+48,by+346)}
  } else if(REC==='hyperframes_product_hero'){
    const cards=['0.6s 首屏冲击','60fps 逐帧渲染','9条自动去坑','关键帧视觉 QA'],s=spring(Math.min(1,p*2.5)),drift=Math.sin(t*1.6)*18;
    cards.forEach((txt,i)=>{const col=i%2,row=Math.floor(i/2),x=550+col*325,y=110+row*220+drift*(col?-0.6:0.6);ctx.save();ctx.translate(x,y);ctx.transform(1,-0.08,0.06,1,0,0);ctx.scale(0.88+0.12*s,0.88+0.12*s);ctx.fillStyle='#161E31';ctx.fillRect(0,0,295,184);ctx.lineWidth=i===0?4:2;ctx.strokeStyle=i===0?PAL.accent:'rgba(255,255,255,0.22)';ctx.strokeRect(0,0,295,184);ctx.fillStyle=PAL.accent;ctx.font='700 18px monospace';ctx.fillText('SHOT 0'+(i+1),24,42);ctx.fillStyle='#FFFFFF';ctx.font='800 30px sans-serif';ctx.fillText(txt,24,108);ctx.fillStyle=PAL.accent;ctx.fillRect(24,142,175*s,8);ctx.restore()});
  } else if(REC==='camera_3d_orbit_cards'){
    const nodes=['素材探测','毫秒卡点','动效渲染','视觉 QA'],active=Math.floor(p*4)%4;
    nodes.forEach((n,i)=>{const x=120+i*272,isHot=i===active,y=210+Math.sin(t*2.2+i*0.9)*20-(isHot?30:0);if(i<3){ctx.strokeStyle=PAL.accent+'88';ctx.lineWidth=4;ctx.beginPath();ctx.moveTo(x+230,y+88);ctx.lineTo(x+272,y+88);ctx.stroke()}ctx.fillStyle=isHot?PAL.accent:'#182032';ctx.fillRect(x,y,230,176);ctx.lineWidth=isHot?4:2;ctx.strokeStyle=isHot?'#FFFFFF':'rgba(255,255,255,0.22)';ctx.strokeRect(x,y,230,176);ctx.fillStyle=isHot?'#0F172A':PAL.accent;ctx.font='800 18px monospace';ctx.fillText('STEP 0'+(i+1),x+24,y+46);ctx.fillStyle=isHot?'#0F172A':'#FFFFFF';ctx.font='900 32px sans-serif';ctx.fillText(n,x+24,y+112)});
  } else if(REC==='torn_paper_3d_gallery'){
    const active=Math.floor(p*3)%3;['01 对标拆解','02 毫秒卡点','03 自动视觉QA'].forEach((c,i)=>{ctx.save();ctx.translate(290+i*350,350+(i===active?-26:16));ctx.rotate((i-1)*0.08);ctx.fillStyle=i===active?PAL.accent:'#FAF7F0';ctx.fillRect(-145,-180,290,360);ctx.lineWidth=5;ctx.strokeStyle='#0F172A';ctx.strokeRect(-145,-180,290,360);ctx.fillStyle='rgba(253,230,138,0.92)';ctx.fillRect(-60,-198,120,32);ctx.fillStyle='#0F172A';ctx.font='900 28px sans-serif';ctx.textAlign='center';ctx.fillText(c,0,-10);ctx.fillStyle=PAL.danger;ctx.fillRect(-90,44,180,48);ctx.fillStyle='#FFFFFF';ctx.font='800 20px monospace';ctx.fillText(i===active?'FOCUSED':'QUEUED',0,76);ctx.restore()});ctx.textAlign='left';
  } else if(REC==='depth_tunnel_kinetic'){
    for(let i=0;i<12;i++){const z=(i/12+t*0.55)%1,s=0.08+z*z*1.45,rw=W*s,rh=H*s;ctx.strokeStyle=i%3===0?PAL.accent:'rgba(255,255,255,0.28)';ctx.lineWidth=1.5+z*3;ctx.strokeRect(W/2-rw/2,H/2-rh/2,rw,rh)}
    ctx.fillStyle='#FFFFFF';ctx.font='900 84px sans-serif';ctx.textAlign='center';ctx.fillText('60FPS ULTRA',W/2,H/2+28);ctx.textAlign='left';
  } else if(REC==='multi_device_showcase'){
    const drift=Math.sin(t*1.8)*14;
    ctx.save();ctx.translate(460,340+drift*0.5);ctx.transform(1,-0.04,0,1,0,0);ctx.fillStyle='#111827';ctx.fillRect(-310,-195,620,390);ctx.lineWidth=4;ctx.strokeStyle=PAL.accent;ctx.strokeRect(-310,-195,620,390);ctx.fillStyle=PAL.accent;ctx.font='800 20px monospace';ctx.fillText('DESKTOP // 16:9 NLE',-276,-140);ctx.fillStyle='#FFFFFF';ctx.font='900 40px sans-serif';ctx.fillText('OpenReel NLE',-276,-54);ctx.fillStyle='rgba(56,189,248,0.28)';ctx.fillRect(-276,10,540,130);ctx.restore();
    ctx.save();ctx.translate(930,370-drift*0.7);ctx.rotate(0.05);ctx.fillStyle='#0F172A';ctx.fillRect(-125,-225,250,450);ctx.lineWidth=5;ctx.strokeStyle=PAL.danger;ctx.strokeRect(-125,-225,250,450);ctx.fillStyle=PAL.accent;ctx.fillRect(-95,-150,190,140);ctx.fillStyle='#0F172A';ctx.font='900 24px sans-serif';ctx.textAlign='center';ctx.fillText('9:16 竖屏',0,-72);ctx.fillStyle='#FFFFFF';ctx.font='800 22px sans-serif';ctx.fillText('一键适配',0,74);ctx.restore();ctx.textAlign='left';
  } else if(REC==='glass_shader_aurora'){
    const g1=ctx.createRadialGradient(640+Math.sin(t*1.8)*240,300+Math.cos(t)*80,30,640,320,560);g1.addColorStop(0,PAL.accent+'AA');g1.addColorStop(0.5,PAL.danger+'55');g1.addColorStop(1,'transparent');ctx.fillStyle=g1;ctx.fillRect(0,0,W,H);
    ctx.fillStyle='rgba(255,255,255,0.10)';ctx.fillRect(250,130,780,340);ctx.lineWidth=2.5;ctx.strokeStyle='rgba(255,255,255,0.35)';ctx.strokeRect(250,130,780,340);
    ctx.fillStyle='#FFFFFF';ctx.font='800 22px monospace';ctx.fillText('SHADER FX // AURORA GLASS + 35MM GRAIN',296,198);ctx.font='900 54px sans-serif';ctx.fillText('电影感极光玻璃折射',296,298);
    ctx.fillStyle='rgba(255,255,255,0.18)';for(let i=0;i<110;i++)ctx.fillRect((i*7919+f*37)%W,(i*3571+f*23)%H,3,2);
  } else if(REC==='spotlight_sweep_focus'){
    ctx.fillStyle='#05070B';ctx.fillRect(0,0,W,H);const sx=W*(0.25+0.5*(0.5+0.5*Math.sin(t*1.9)));const g=ctx.createRadialGradient(sx,H*0.48,24,sx,H*0.48,360);g.addColorStop(0,PAL.accent+'BB');g.addColorStop(0.5,PAL.accent+'28');g.addColorStop(1,'transparent');ctx.fillStyle=g;ctx.fillRect(0,0,W,H);
    ctx.fillStyle='#FFFFFF';ctx.font='900 62px sans-serif';ctx.textAlign='center';ctx.fillText('0.6 秒锁住观众注意力',W/2,H*0.5);ctx.textAlign='left';
  } else if(REC==='crt_retro_monitor'){
    ctx.fillStyle='#03120B';ctx.fillRect(0,0,W,H);ctx.fillStyle='rgba(43,212,154,0.08)';for(let y=0;y<H;y+=6)ctx.fillRect(0,y,W,2);ctx.fillStyle='rgba(43,212,154,0.22)';ctx.fillRect(0,(t*280)%H,W,26);
    ctx.strokeStyle='#2BD49A';ctx.lineWidth=4;ctx.strokeRect(56,56,W-112,H-112);ctx.fillStyle='#EF4444';ctx.beginPath();ctx.arc(110,110,12,0,6.28);ctx.fill();ctx.fillStyle='#2BD49A';ctx.font='800 24px monospace';ctx.fillText('REC ● CAM-01 // CRT SIGNAL',136,118);ctx.font='900 66px monospace';ctx.textAlign='center';ctx.fillText('SIGNAL LOCKED 60FPS',W/2,H/2+16);ctx.textAlign='left';
  } else if(REC==='film_burn_leak_transition'){
    const bx=W*(0.15+0.7*p),g=ctx.createRadialGradient(bx,H*0.42,30,bx,H*0.42,520);g.addColorStop(0,'#FFF7EDEE');g.addColorStop(0.28,'#FB923CCC');g.addColorStop(0.62,'#E11D4888');g.addColorStop(1,'transparent');ctx.fillStyle=g;ctx.fillRect(0,0,W,H);
    ctx.fillStyle='#09080C';ctx.fillRect(0,0,58,H);ctx.fillRect(W-58,0,58,H);ctx.fillStyle='#FFFBEB';for(let y=26;y<H;y+=64){ctx.fillRect(14,y,30,36);ctx.fillRect(W-44,y,30,36)}
  } else {
    const pulse=Math.sin(t*20)>0.35?1:0,dx=pulse?14:4,head=TITLE.slice(0,12);
    ctx.font='900 96px sans-serif';ctx.textAlign='center';
    ctx.fillStyle='#00F5FFAA';ctx.fillText(head,W/2-dx,H/2);ctx.fillStyle='#FF0055AA';ctx.fillText(head,W/2+dx,H/2+3);ctx.fillStyle='#FFFFFF';ctx.fillText(head,W/2,H/2);
    if(pulse){ctx.fillStyle=PAL.danger+'88';ctx.fillRect(0,(f*23)%H,W,22);ctx.fillStyle=PAL.accent+'88';ctx.fillRect(0,((f*31)+220)%H,W,12)}
    ctx.fillStyle=PAL.accent;ctx.font='800 26px monospace';ctx.fillText('GLITCH IMPACT // RGB CHROMATIC SPLIT',W/2,H/2+86);ctx.textAlign='left';
  }
};
window.__VIDEOLAB_SEEK__(Math.min(45,${total}-1),${fps},${total});
</script></body></html>`;
}

let mockProject: TimelineProject | null = null;

function createDefaultMockTracks(): TimelineProject["tracks"] {
  return [
    { id: "V1", kind: "video", role: "主口播", muted: false, locked: false, clips: [] },
    { id: "V2", kind: "video", role: "B-roll/动效", muted: false, locked: false, clips: [] },
    { id: "V3", kind: "video", role: "贴纸/红章", muted: false, locked: false, clips: [] },
    { id: "V4", kind: "video", role: "双语字幕", muted: false, locked: false, clips: [] },
    { id: "A1", kind: "audio", role: "纯净分离人声", muted: false, locked: false, clips: [] },
    { id: "A2", kind: "audio", role: "卡点音效", muted: false, locked: false, clips: [] },
    { id: "A3", kind: "audio", role: "BGM 自动避让", muted: false, locked: false, clips: [] },
  ];
}

function ensureMockProject(seed?: Partial<TimelineProject>): TimelineProject {
  if (!mockProject) {
    mockProject = {
      project_id: seed?.project_id || "preview_proj",
      name: seed?.name || "VideoLab 多轨工程",
      workspace_dir: seed?.workspace_dir || "preview",
      width: seed?.width || 1920,
      height: seed?.height || 1080,
      fps: seed?.fps || 30,
      duration_sec: seed?.duration_sec || 0,
      style_preset: seed?.style_preset || "magazine_collage",
      low_memory_2d_mode: seed?.low_memory_2d_mode ?? true,
      tracks: seed?.tracks?.length ? seed.tracks : createDefaultMockTracks(),
    };
  }
  return mockProject;
}

async function readErrorDetail(res: Response): Promise<string> {
  let detail = `HTTP ${res.status}`;
  try {
    const text = await res.text();
    if (text) {
      try {
        const parsed = JSON.parse(text) as { detail?: unknown; error?: unknown; message?: unknown };
        const d = parsed.detail ?? parsed.error ?? parsed.message;
        detail = typeof d === "string" ? d : JSON.stringify(d || text);
      } catch {
        detail = text.slice(0, 240);
      }
    }
  } catch {
    // ignore body read error
  }
  return detail;
}

async function tryFetchJson<T>(url: string, init: RequestInit | undefined, fallback: () => T): Promise<T> {
  if (isFilePreview || standaloneMode) return fallback();
  let res: Response;
  try {
    res = await fetch(url, init);
  } catch (netErr) {
    if (!isLocalHttpBackend) {
      standaloneMode = true;
      return fallback();
    }
    throw new Error(`本地后端连接失败（请确认 VideoLab 后台服务运行中）：${String(netErr)}`);
  }
  if (!res.ok) {
    throw new Error(await readErrorDetail(res));
  }
  return (await res.json()) as T;
}

export const videolabApi = {
  health: () =>
    tryFetchJson<HealthInfo>("/api/videolab/health", undefined, () => ({
      status: "ok",
      module: "videolab (standalone interactive preview)",
      workspace: "browser-preview",
      ffmpeg: "local-cli-ready",
      ffprobe: "local-cli-ready",
      chrome: "local-cli-ready",
      ui_attached: true,
      neon_alias_cmd:
        'echo "alias neon=\'agy --model gemini-4-neon-high --dangerously-skip-permissions\'" >> ~/.zshrc && source ~/.zshrc',
    })),

  catalog: (texture?: string) =>
    tryFetchJson<{ style_presets: StylePreset[]; shotcraft_recipes: ShotcraftRecipe[] }>(
      `/api/videolab/catalog${texture ? `?texture=${encodeURIComponent(texture)}` : ""}`,
      undefined,
      () => ({
        style_presets: FALLBACK_PRESETS,
        shotcraft_recipes: texture ? FALLBACK_RECIPES.filter((r) => r.texture === texture) : FALLBACK_RECIPES,
      })
    ),

  seedDemo: () =>
    tryFetchJson<{ before_video: string; after_video: string; before_url: string; after_url: string }>(
      "/api/videolab/demo/seed",
      { method: "POST" },
      () => ({
        before_video: "demo_before.mp4",
        after_video: "demo_after.mp4",
        before_url: "",
        after_url: "",
      })
    ),

  uploadMedia: async (file: File) => {
    const fd = new FormData();
    fd.append("file", file);
    return tryFetchJson<{ path: string; filename: string; probed?: { duration: number; width: number; height: number; fps: number } }>(
      "/api/videolab/upload",
      { method: "POST", body: fd },
      () => ({ path: file.name, filename: file.name, probed: { duration: 3.0, width: 1920, height: 1080, fps: 30 } })
    );
  },

  listProjects: () =>
    tryFetchJson<{ projects: Array<Record<string, unknown>> }>("/api/videolab/projects", undefined, () => ({
      projects: mockProject ? [mockProject as unknown as Record<string, unknown>] : [],
    })),

  createProject: (body: Record<string, unknown>) =>
    tryFetchJson<TimelineProject>(
      "/api/videolab/projects",
      { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) },
      () => {
        mockProject = {
          project_id: "preview_proj",
          name: String(body.name || "VideoLab 多轨工程"),
          workspace_dir: "preview",
          width: Number(body.width || 1920),
          height: Number(body.height || 1080),
          fps: Number(body.fps || 30),
          duration_sec: 0,
          style_preset: (body.style_preset as StylePresetId) || "magazine_collage",
          low_memory_2d_mode: true,
          tracks: createDefaultMockTracks(),
        };
        return mockProject;
      }
    ),

  getProject: (projectId: string) =>
    tryFetchJson<TimelineProject>(
      `/api/videolab/projects/${encodeURIComponent(projectId)}`,
      undefined,
      () => ensureMockProject({ project_id: projectId })
    ),

  updateProjectSettings: (
    projectId: string,
    body: { width?: number; height?: number; fps?: number; name?: string }
  ): Promise<{ project: MultiTrackProject }> =>
    tryFetchJson<{ project: MultiTrackProject }>(
      `/api/videolab/projects/${encodeURIComponent(projectId)}`,
      { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) },
      () => {
        const proj = ensureMockProject({ project_id: projectId });
        if (typeof body.width === "number" && body.width > 0) proj.width = Math.round(body.width);
        if (typeof body.height === "number" && body.height > 0) proj.height = Math.round(body.height);
        if (typeof body.fps === "number" && body.fps > 0) proj.fps = Math.round(body.fps);
        if (typeof body.name === "string" && body.name.trim()) proj.name = body.name.trim();
        return { project: { ...proj, tracks: proj.tracks.map((t) => ({ ...t, clips: [...t.clips] })) } };
      }
    ),

  addClip: (projectId: string, body: Record<string, unknown>) =>
    tryFetchJson<{ clip: unknown; project: TimelineProject }>(
      `/api/videolab/projects/${encodeURIComponent(projectId)}/clips`,
      { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) },
      () => {
        const proj = ensureMockProject({ project_id: projectId });
        const tr = proj.tracks.find((t) => t.id === body.track_id) || proj.tracks[0];
        const s = Number(body.start_sec || 0);
        const d = Number(body.duration_sec || 3.0);
        const clip = {
          id: `clip_${Math.random().toString(16).slice(2, 8)}`,
          track_id: tr.id,
          name: String(body.name || "Clip"),
          media_type: (body.media_type as TimelineProject["tracks"][number]["clips"][number]["media_type"]) || "video",
          source_path: String(body.source_path || ""),
          source_duration_sec: d,
          trim_in_sec: Number(body.trim_in_sec || 0),
          start_sec: s,
          end_sec: s + d,
          start_frame: Math.round(s * proj.fps),
          end_frame: Math.round((s + d) * proj.fps),
          rect: {
            x: Number(body.x ?? 0),
            y: Number(body.y ?? 0),
            width: Number(body.width ?? 1),
            height: Number(body.height ?? 1),
            rotation_deg: 0,
            opacity: 1,
          },
          muted: Boolean(body.muted || body.separate_audio),
          volume: 1,
          label: String(body.label || ""),
          transition_in: { kind: "cut", duration_frames: 0 },
          metadata: {},
        };
        tr.clips.push(clip);
        if (body.separate_audio) {
          const a1 = proj.tracks.find((t) => t.id === "A1");
          a1?.clips.push({ ...clip, id: `aud_${clip.id}`, track_id: "A1", name: `${clip.name} (分离音轨)`, media_type: "audio", muted: false });
        }
        proj.duration_sec = Math.max(proj.duration_sec, s + d);
        return { clip, project: { ...proj, tracks: proj.tracks.map((t) => ({ ...t, clips: [...t.clips] })) } };
      }
    ),

  preflightProject: (projectId: string, autoFix = true) =>
    tryFetchJson<{ preflight: PreflightReport; project: TimelineProject }>(
      `/api/videolab/projects/${encodeURIComponent(projectId)}/preflight?auto_fix=${autoFix}`,
      { method: "POST" },
      () => ({
        preflight: { passed: true, score: 100, fixed_count: 2, error_count: 0, warning_count: 0, issues: [{ rule_id: "FRAME_ALIGN", severity: "info", message: "所有轨道片段已吸附整数帧", target_id: "V1", auto_fixable: true, fixed: true }] },
        project: ensureMockProject({ project_id: projectId }),
      })
    ),

  exportProject: (projectId: string) =>
    tryFetchJson<{ out_mp4: string; download_url: string }>(
      `/api/videolab/projects/${encodeURIComponent(projectId)}/export`,
      { method: "POST" },
      () => {
        throw new Error("当前为静态离线预览模式，实际 FFmpeg 导出请在本地运行 `videolab serve`");
      }
    ),

  compareSplit: (body: Record<string, unknown>) =>
    tryFetchJson<{ project: TimelineProject; out_mp4: string; download_url: string }>(
      "/api/videolab/compare",
      { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) },
      () => {
        throw new Error("当前为静态离线预览模式，实际分屏导出请在本地运行 `videolab serve`");
      }
    ),

  previewMotionHtml: async (body: Record<string, unknown>): Promise<string> => {
    if (isFilePreview || standaloneMode) return buildStandaloneMotionHtml(body);
    let res: Response;
    try {
      res = await fetch("/api/videolab/motion/preview", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
    } catch (netErr) {
      if (!isLocalHttpBackend) {
        standaloneMode = true;
        return buildStandaloneMotionHtml(body);
      }
      throw new Error(`预览请求失败（请确认后端运行中）：${String(netErr)}`);
    }
    if (!res.ok) {
      throw new Error(await readErrorDetail(res));
    }
    return await res.text();
  },

  renderMotion: (body: Record<string, unknown>) =>
    tryFetchJson<{ out_mp4: string; download_url: string; total_frames: number; fps: number; duration_sec: number }>(
      "/api/videolab/motion/render",
      { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) },
      () => {
        throw new Error("当前为静态离线预览模式，实际 60fps MP4 渲染请在本地运行 `videolab serve`");
      }
    ),

  analyzeStyle: (video_path: string, preset_hint: StylePresetId) =>
    tryFetchJson<StyleRulePack>(
      "/api/videolab/style/analyze",
      { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ video_path, preset_hint }) },
      () => {
        const preset = FALLBACK_PRESETS.find((p) => p.id === preset_hint) || FALLBACK_PRESETS[0];
        return {
          source_name: video_path || "reference_demo.mp4",
          preset_id: preset.id,
          palette: preset.palette,
          avg_shot_sec: 2.6,
          ab_alternation_max_streak: 2,
          sticker_safe_zone: "chest_or_bottom_corner_no_face",
          detected_cuts_per_min: 23.1,
          motion_energy: 0.78,
          rules: [
            `色板锁定：主背景 ${preset.palette.bg_primary} + 高亮强调 ${preset.palette.accent} + 警示撞色 ${preset.palette.danger}`,
            "节奏密度：平均每 2.6 秒切镜一次，禁止超过 4.5 秒无视觉变化",
            "A-roll / B-roll 交替：全屏出镜与拼贴卡片每 2–3.5 秒交替，同类型不连超 2 个",
          ],
        };
      }
    ),

  generatePlanning: (body: Record<string, unknown>) =>
    tryFetchJson<{ planning_table: VisualPlanningTable; preflight: PreflightReport }>(
      "/api/videolab/planning/generate",
      { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) },
      () => {
        const segs = (body.segments as Array<{ text: string; out_start: number; out_end: number }>) || [];
        const rows = segs.map((s, i) => ({
          row_id: i + 1,
          start: s.out_start,
          end: s.out_end,
          trigger_word: s.text.includes("VS") ? "VS" : s.text.includes("割") ? "割" : s.text.slice(0, 2),
          trigger_time: Number((s.out_start + (s.out_end - s.out_start) * 0.42).toFixed(2)),
          roll_type: (i % 3 === 1 ? "A-roll" : s.text.includes("VS") ? "Split" : "B-roll") as "A-roll" | "B-roll" | "Split",
          component_type: s.text.includes("VS") ? "vs_split" : i % 3 === 1 ? "behind_head" : "magazine_collage",
          texture: (s.text.includes("20") ? "2d_canvas" : "spring_ui") as "2d_canvas" | "spring_ui",
          speaker_layout: i % 3 === 1 ? "fullscreen" : "pip_bottom_left",
          title: s.text.slice(0, 12),
          subtitle: s.text,
          visual_action: "毫秒关键词卡点触发",
          sticker_text: s.text.slice(0, 3),
          sfx: s.text.includes("VS") || s.text.includes("割") ? "slam" : "pop",
          auto_snapped: true,
          data: {},
        }));
        return {
          planning_table: {
            title: String(body.title || "AI 导演全自动剪辑"),
            fps: Number(body.fps || 30),
            width: body.aspect === "9:16" ? 1080 : 1920,
            height: body.aspect === "9:16" ? 1920 : 1080,
            duration_sec: Number(body.duration_sec || 9),
            style_preset: (body.style_preset as StylePresetId) || "magazine_collage",
            rows,
          },
          preflight: { passed: true, score: 100, fixed_count: 1, error_count: 0, warning_count: 0, issues: [{ rule_id: "KEYWORD_BEAT_SYNC", severity: "info", message: "所有关键词卡点已毫秒对齐（非句首）", target_id: "row_1", auto_fixable: true, fixed: true }] },
        };
      }
    ),

  preflightPlanning: (table: VisualPlanningTable, autoFix = true) =>
    tryFetchJson<{ planning_table: VisualPlanningTable; preflight: PreflightReport }>(
      `/api/videolab/planning/preflight?auto_fix=${autoFix}`,
      { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(table) },
      () => ({
        planning_table: table,
        preflight: {
          passed: true,
          score: 100,
          fixed_count: 2,
          error_count: 0,
          warning_count: 0,
          issues: [
            { rule_id: "FRAME_ALIGN", severity: "info", message: "所有分镜首尾已吸附整数帧", target_id: "all", auto_fixable: true, fixed: true },
            { rule_id: "KEYWORD_BEAT_SYNC", severity: "info", message: "关键词触发时间已对齐吐字毫秒点", target_id: "row_2", auto_fixable: true, fixed: true },
          ],
        },
      })
    ),

  createSticker: (source_media: string, accent_hex: string, alpha_video_path = "") =>
    tryFetchJson<{ sticker_png: string; preview_url: string }>(
      "/api/videolab/sticker/halftone",
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ source_media, accent_hex, alpha_video_path }),
      },
      () => {
        throw new Error("当前为静态离线预览模式，实际视频抽帧抠图请在本地运行 `videolab serve`");
      }
    ),

  renderFromPlanning: (body: Record<string, unknown>) =>
    tryFetchJson<{ out_mp4: string; download_url: string; preflight: PreflightReport; visual_qa?: VisualQAReport }>(
      "/api/videolab/planning/render",
      { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) },
      () => {
        throw new Error("当前为静态离线预览模式，实际 Remotion 渲染请在本地运行 `videolab serve`");
      }
    ),

  runVisualQA: (video_path: string, fps = 30) =>
    tryFetchJson<VisualQAReport>(
      "/api/videolab/qa/keyframes",
      { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ video_path, fps }) },
      () => ({
        passed: true,
        total_frames: 4,
        failed_frames: 0,
        summary: "预览演示：4 帧关键画面全部通过视觉 QA（无空白帧 / 无黑边）",
        audits: [
          { scene_id: "opener_06", label: "0.6s 首屏大标题", timestamp: 0.6, frame_index: 18, image_path: "", mean_luma: 78.4, luma_std: 54.2, black_border_ratio: 0.02, is_blank: false, has_black_borders: false, issues: [] },
          { scene_id: "vl_01_beat", label: "卡点「VS」", timestamp: 1.4, frame_index: 42, image_path: "", mean_luma: 92.1, luma_std: 61.8, black_border_ratio: 0.01, is_blank: false, has_black_borders: false, issues: [] },
          { scene_id: "vl_02_beat", label: "卡点「割」红章", timestamp: 4.28, frame_index: 128, image_path: "", mean_luma: 112.5, luma_std: 58.3, black_border_ratio: 0.0, is_blank: false, has_black_borders: false, issues: [] },
          { scene_id: "vl_03", label: "20 格动效墙", timestamp: 7.2, frame_index: 216, image_path: "", mean_luma: 64.0, luma_std: 49.5, black_border_ratio: 0.03, is_blank: false, has_black_borders: false, issues: [] },
        ],
      })
    ),

  assetsCatalog: () =>
    tryFetchJson<AssetAmmunition>("/api/videolab/assets/catalog", undefined, () => ({
      sfx: [],
      bgm: [],
      stickers: [],
      textures: [],
      templates: [],
      fonts: [],
      counts: {},
    })),

  updateClip: (projectId: string, clipId: string, body: Record<string, unknown>) =>
    tryFetchJson<{ clip: unknown; project: TimelineProject }>(
      `/api/videolab/projects/${encodeURIComponent(projectId)}/clips/${encodeURIComponent(clipId)}`,
      { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) },
      () => {
        const proj = ensureMockProject({ project_id: projectId });
        let foundClip: (typeof proj.tracks)[number]["clips"][number] | null = null;
        let srcTrack: (typeof proj.tracks)[number] | null = null;
        for (const tr of proj.tracks) {
          const cl = tr.clips.find((c) => c.id === clipId);
          if (cl) {
            foundClip = cl;
            srcTrack = tr;
            break;
          }
        }
        if (foundClip && srcTrack) {
          const fps = proj.fps || 30;
          const dur =
            typeof body.duration_sec === "number"
              ? Math.max(0.2, body.duration_sec)
              : Math.max(0.2, foundClip.end_sec - foundClip.start_sec);
          const startSec =
            typeof body.start_sec === "number" ? Math.max(0, body.start_sec) : foundClip.start_sec;
          foundClip.start_frame = Math.round(startSec * fps);
          foundClip.end_frame = foundClip.start_frame + Math.max(1, Math.round(dur * fps));
          foundClip.start_sec = foundClip.start_frame / fps;
          foundClip.end_sec = foundClip.end_frame / fps;
          if (typeof body.trim_in_sec === "number") foundClip.trim_in_sec = Math.max(0, body.trim_in_sec);
          if (typeof body.x === "number") foundClip.rect.x = Math.max(-0.5, Math.min(0.5, body.x));
          if (typeof body.y === "number") foundClip.rect.y = Math.max(-0.5, Math.min(0.5, body.y));
          if (typeof body.width === "number") foundClip.rect.width = Math.max(0.05, Math.min(1, body.width));
          if (typeof body.height === "number") foundClip.rect.height = Math.max(0.05, Math.min(1, body.height));
          if (typeof body.muted === "boolean") foundClip.muted = body.muted;
          if (typeof body.volume === "number") foundClip.volume = Math.max(0, Math.min(2, body.volume));
          if (typeof body.name === "string") foundClip.name = body.name;
          if (typeof body.label === "string") foundClip.label = body.label;
          if (typeof body.text === "string") {
            foundClip.name = body.text;
            foundClip.label = body.text;
            foundClip.metadata = { ...(foundClip.metadata || {}), text: body.text };
          }
          if (typeof body.title === "string") {
            foundClip.name = body.title;
            foundClip.metadata = { ...(foundClip.metadata || {}), title: body.title };
          }
          if (body.metadata && typeof body.metadata === "object") {
            foundClip.metadata = { ...(foundClip.metadata || {}), ...(body.metadata as Record<string, unknown>) };
          }
          if (typeof body.track_id === "string" && body.track_id !== srcTrack.id) {
            const dst = proj.tracks.find((t) => t.id === body.track_id && t.kind === srcTrack!.kind);
            if (dst) {
              srcTrack.clips = srcTrack.clips.filter((c) => c.id !== foundClip!.id);
              foundClip.track_id = dst.id;
              dst.clips.push(foundClip);
            }
          }
          proj.duration_sec = Math.max(
            proj.duration_sec,
            ...proj.tracks.flatMap((t) => t.clips.map((c) => c.end_sec))
          );
        }
        return {
          clip: foundClip || {},
          project: { ...proj, tracks: proj.tracks.map((t) => ({ ...t, clips: [...t.clips] })) },
        };
      }
    ),

  updateTrack: (projectId: string, trackId: string, patch: { muted?: boolean; locked?: boolean }) =>
    tryFetchJson<{ track: unknown; project: TimelineProject }>(
      `/api/videolab/projects/${encodeURIComponent(projectId)}/tracks/${encodeURIComponent(trackId)}`,
      { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify(patch) },
      () => {
        const proj = ensureMockProject({ project_id: projectId });
        const tr = proj.tracks.find((t) => t.id === trackId);
        if (tr) {
          if (typeof patch.muted === "boolean") tr.muted = patch.muted;
          if (typeof patch.locked === "boolean") tr.locked = patch.locked;
        }
        return { track: tr || {}, project: { ...proj, tracks: [...proj.tracks] } };
      }
    ),

  splitClip: (projectId: string, clipId: string, split_sec: number) =>
    tryFetchJson<{ project: TimelineProject }>(
      `/api/videolab/projects/${encodeURIComponent(projectId)}/clips/${encodeURIComponent(clipId)}/split`,
      { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ split_sec }) },
      () => {
        const proj = ensureMockProject({ project_id: projectId });
        const fps = proj.fps || 30;
        for (const tr of proj.tracks) {
          const idx = tr.clips.findIndex((c) => c.id === clipId);
          if (idx >= 0) {
            const cl = tr.clips[idx];
            const sf = Math.round(split_sec * fps);
            if (sf > cl.start_frame && sf < cl.end_frame) {
              const splitT = sf / fps;
              const leftDur = splitT - cl.start_sec;
              const right = {
                ...cl,
                id: `clip_${Math.random().toString(16).slice(2, 8)}`,
                name: `${cl.name} (右段)`,
                trim_in_sec: Number(((cl.trim_in_sec || 0) + leftDur).toFixed(3)),
                start_frame: sf,
                start_sec: splitT,
                rect: { ...cl.rect },
              };
              cl.end_frame = sf;
              cl.end_sec = splitT;
              tr.clips.splice(idx + 1, 0, right);
            }
            break;
          }
        }
        return { project: { ...proj, tracks: proj.tracks.map((t) => ({ ...t, clips: [...t.clips] })) } };
      }
    ),

  deleteClip: (projectId: string, clipId: string, ripple = false) =>
    tryFetchJson<{ deleted: boolean; ripple?: boolean; project: TimelineProject }>(
      `/api/videolab/projects/${encodeURIComponent(projectId)}/clips/${encodeURIComponent(clipId)}?ripple=${ripple ? "true" : "false"}`,
      { method: "DELETE" },
      () => {
        const proj = ensureMockProject({ project_id: projectId });
        const fps = proj.fps || 30;
        for (const tr of proj.tracks) {
          const rem = tr.clips.find((c) => c.id === clipId);
          if (rem) {
            tr.clips = tr.clips.filter((c) => c.id !== clipId);
            if (ripple) {
              const gapF = Math.max(0, rem.end_frame - rem.start_frame);
              for (const cl of tr.clips) {
                if (cl.start_frame >= rem.end_frame) {
                  cl.start_frame = Math.max(0, cl.start_frame - gapF);
                  cl.end_frame = Math.max(cl.start_frame + 1, cl.end_frame - gapF);
                  cl.start_sec = cl.start_frame / fps;
                  cl.end_sec = cl.end_frame / fps;
                }
              }
            }
            break;
          }
        }
        return {
          deleted: true,
          ripple,
          project: { ...proj, tracks: proj.tracks.map((t) => ({ ...t, clips: [...t.clips] })) },
        };
      }
    ),

  undoProject: (projectId: string) =>
    tryFetchJson<{ project: TimelineProject }>(
      `/api/videolab/projects/${encodeURIComponent(projectId)}/undo`,
      { method: "POST" },
      () => ({ project: ensureMockProject({ project_id: projectId }) })
    ),

  redoProject: (projectId: string) =>
    tryFetchJson<{ project: TimelineProject }>(
      `/api/videolab/projects/${encodeURIComponent(projectId)}/redo`,
      { method: "POST" },
      () => ({ project: ensureMockProject({ project_id: projectId }) })
    ),

  videoToPlanning: (body: Record<string, unknown>) =>
    tryFetchJson<{
      clean_video: string;
      clean_audio: string;
      asr_mode: string;
      segments: Array<Record<string, unknown>>;
      planning_table: VisualPlanningTable;
      preflight: PreflightReport;
    }>("/api/videolab/planning/from-video", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    }, () => {
      throw new Error("视频语音识别与粗剪需连接本地 `videolab serve` 后端运行");
    }),

  videoToPlanningAsync: (body: Record<string, unknown>) =>
    tryFetchJson<{ job_id: string; status: string; step: string }>(
      "/api/videolab/planning/from-video-async",
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      },
      () => {
        throw new Error("视频语音识别与粗剪需连接本地 `videolab serve` 后端运行");
      }
    ),

  applyTemplate: (templateId: string) =>
    tryFetchJson<{ template: string; planning_table: VisualPlanningTable; preflight: PreflightReport }>(
      `/api/videolab/templates/${encodeURIComponent(templateId)}/apply`,
      { method: "POST" },
      () => {
        throw new Error("模板套用需连接后端");
      }
    ),

  searchBroll: (query: string) =>
    tryFetchJson<{ query: string; items: Array<Record<string, unknown>> }>(
      `/api/videolab/assets/broll/search?query=${encodeURIComponent(query)}`,
      undefined,
      () => ({ query, items: [] })
    ),

  generateBroll: (theme: string) =>
    tryFetchJson<{ path: string; download_url: string }>(
      "/api/videolab/assets/broll/generate",
      { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ theme }) },
      () => {
        throw new Error("程序化空镜生成需连接本地后端");
      }
    ),

  exportSticker: (stickerId: string) =>
    tryFetchJson<{ path: string; url: string }>(
      `/api/videolab/assets/stickers/${encodeURIComponent(stickerId)}/export`,
      { method: "POST" },
      () => ({ path: `${stickerId}.svg`, url: "" })
    ),

  getSettings: () =>
    tryFetchJson<VideoLabSettingsInfo>("/api/videolab/settings", undefined, () => {
      const raw = readLocalSettings();
      return formatLocalMaskedSettings(raw);
    }),

  saveSettings: (patch: Record<string, unknown>) =>
    tryFetchJson<VideoLabSettingsInfo>(
      "/api/videolab/settings",
      { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(patch) },
      () => {
        const cur = readLocalSettings();
        const next: Record<string, unknown> = { ...cur };
        if (Array.isArray(patch.clear_fields)) {
          for (const field of patch.clear_fields) {
            if (typeof field === "string") next[field] = "";
          }
        }
        for (const [k, v] of Object.entries(patch)) {
          if (k === "clear_fields") continue;
          if (k.startsWith("clear_") && v === true) {
            next[k.slice("clear_".length)] = "";
            continue;
          }
          next[k] = v;
        }
        try {
          window.localStorage.setItem("videolab_settings_v1", JSON.stringify(next));
        } catch {
          // ignore storage quota errors
        }
        return formatLocalMaskedSettings(next);
      }
    ),

  testSettings: (overrides?: Record<string, unknown>) =>
    tryFetchJson<{ results: Record<string, { ok: boolean; message: string }> }>(
      "/api/videolab/settings/test",
      overrides
        ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(overrides) }
        : { method: "POST" },
      () => {
        const cur = { ...readLocalSettings(), ...(overrides || {}) };
        return {
          results: {
            pexels: {
              ok: Boolean(cur.pexels_api_key),
              message: cur.pexels_api_key ? "已在浏览器本地配置（连接 videolab serve 后自动拉取高清实拍空镜）" : "未配置 Pexels Key",
            },
            pixabay: {
              ok: Boolean(cur.pixabay_api_key),
              message: cur.pixabay_api_key ? "已在浏览器本地配置（连接 videolab serve 后自动拉取空镜）" : "未配置 Pixabay Key",
            },
            llm: {
              ok: true,
              message: cur.openai_api_key
                ? `已配置 OpenAI 兼容模型 (${String(cur.llm_model || "gemini-2.5-flash")})`
                : `策略=${String(cur.llm_provider || "auto")}（无 Key 时自动回退本地规则引擎）`,
            },
          },
        };
      }
    ),

  aiAutoBroll: (planning_table: VisualPlanningTable, auto_fetch_broll = true) =>
    tryFetchJson<{
      planning_table: VisualPlanningTable;
      preflight: PreflightReport;
      trace: Record<string, unknown>;
    }>(
      "/api/videolab/ai/auto-broll",
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ planning_table, auto_fetch_broll }),
      },
      () => {
        const updatedRows = planning_table.rows.map((r, i) => ({
          ...r,
          data: {
            ...(r.data || {}),
            broll_query:
              String((r.data as Record<string, unknown>)?.broll_query || "") ||
              (r.component_type === "vs_split"
                ? "split screen fast workflow studio"
                : i % 2 === 0
                  ? "modern creative studio workspace neon"
                  : "futuristic data analytics motion graphics"),
          },
        }));
        return {
          planning_table: { ...planning_table, rows: updatedRows },
          preflight: {
            passed: true,
            score: 100,
            fixed_count: 1,
            error_count: 0,
            warning_count: 0,
            issues: [],
          },
          trace: { mode: "local_preview", enriched_rows: updatedRows.length },
        };
      }
    ),

  aiPolishPackaging: (segments: Array<Record<string, unknown>>, topic_hint = "") =>
    tryFetchJson<PackagingResult>(
      "/api/videolab/ai/polish-packaging",
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ segments, topic_hint }),
      },
      () => {
        const base = (topic_hint || String(segments[0]?.text || "AI 自动剪辑实战")).slice(0, 18);
        return {
          segments,
          cover_titles: [
            `手剪 3 小时 VS AI 19 秒：${base}`,
            `别再死磕时间轴！这套「${base}」工作流直接拉满`,
            `实测 9 条防坑守卫：口播成片效率翻 10 倍`,
          ],
          social_caption: `把好品味固化成自动规则：从 ASR 毫秒卡点、杂志拼贴动效、Pexels 实拍空镜到多模态视觉 QA 一次跑通。${base}`,
          hashtags: ["#AI视频剪辑", "#口播爆款", "#效率工具", "#自媒体干货", "#VideoLab"],
          trace: { mode: "local_preview" },
        };
      }
    ),

  mattePortrait: (body: {
    video_path: string;
    quality?: "fast" | "high";
    engine?: string;
    provider?: "auto" | "fal_bria" | "replicate_rvm" | "custom_http" | "local";
    start_sec?: number;
    end_sec?: number;
    bg_color_hex?: string;
  }) =>
    tryFetchJson<MattingResult>(
      "/api/videolab/matting/portrait",
      { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) },
      () => ({
        alpha_video: body.video_path,
        download_url: "",
        engine_used: body.provider && body.provider !== "auto" ? body.provider : "preview_soft_portrait",
        cloud_provider: body.provider || "local",
        quality: body.quality || "fast",
        width: 640,
        height: 360,
        fps: 15,
        has_alpha: true,
        frame_count: 45,
        sliced_segment:
          typeof body.end_sec === "number" && body.end_sec > (body.start_sec || 0)
            ? [body.start_sec || 0, body.end_sec]
            : null,
        cost_saved_pct: typeof body.end_sec === "number" && body.end_sec > 0 ? 75 : 0,
      })
    ),

  mattePortraitAsync: (body: {
    video_path: string;
    quality?: "fast" | "high";
    engine?: string;
    provider?: "auto" | "fal_bria" | "replicate_rvm" | "custom_http" | "local";
    start_sec?: number;
    end_sec?: number;
    bg_color_hex?: string;
  }) =>
    tryFetchJson<BackgroundJobInfo>(
      "/api/videolab/matting/portrait-async",
      { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) },
      () => {
        throw new Error("当前为离线预览模式，透明人像抠像需连接本地后端运行");
      }
    ),

  mediaWaveform: (media_path: string, bars = 120) =>
    tryFetchJson<{ peaks: number[]; bars: number }>(
      "/api/videolab/media/waveform",
      { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ media_path, bars }) },
      () => ({
        peaks: Array.from({ length: bars }, (_, i) =>
          Number((0.22 + 0.65 * Math.abs(Math.sin(i * 0.42) * Math.cos(i * 0.17))).toFixed(3))
        ),
        bars,
      })
    ),

  detectFace: (video_path: string) =>
    tryFetchJson<FaceSafeZone>(
      "/api/videolab/face/detect",
      { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ video_path }) },
      () => ({
        detected: true,
        engine_used: "preview_skin_saliency",
        x_min: 0.31,
        y_min: 0.14,
        width: 0.38,
        height: 0.5,
        x_max: 0.69,
        y_max: 0.64,
        cx: 0.5,
        cy: 0.39,
        norm_x: 0.0,
        norm_y: -0.11,
        recommended_anchor: "chest_right",
      })
    ),

  enhanceVoice: (media_path: string) =>
    tryFetchJson<{ enhanced_wav: string; download_url: string; target_lufs: number }>(
      "/api/videolab/audio/enhance-voice",
      { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ media_path }) },
      () => ({
        enhanced_wav: media_path,
        download_url: "",
        target_lufs: -16.0,
      })
    ),

  listVendorSkills: () =>
    tryFetchJson<{ skills: VendorSkillInfo[] }>("/api/videolab/skills/installed", undefined, () => ({
      skills: [
        { id: "huashu-douyin-script", upstream_repo: "alchaincyf/huashu-skills", stars: "2.4k★", role: "中文抖音/口播爆款脚本公式", installed: true },
        { id: "huashu-script-polish", upstream_repo: "alchaincyf/huashu-skills", stars: "2.4k★", role: "口播去书面腔与自然断句润色", installed: true },
        { id: "huashu-proofreading", upstream_repo: "alchaincyf/huashu-skills", stars: "2.4k★", role: "三遍去 AI 味审校与违禁词检查", installed: true },
        { id: "minimax-multimodal-toolkit", upstream_repo: "MiniMax-AI/skills", stars: "14.0k★", role: "MiniMax 官方高拟真配音与声音克隆", installed: true },
        { id: "fal-ugc", upstream_repo: "fal-ai-community/skills", stars: "292★", role: "fal.ai UGC 真人口播与唇形同步", installed: true },
        { id: "heygen-video", upstream_repo: "heygen-com/skills", stars: "588★", role: "HeyGen 官方数字人口播备选通道", installed: true },
      ],
    })),

  generateScriptDraft: (body: { idea: string; target_duration_sec: number; persona: string; aspect?: "9:16" | "16:9"; reference_copy?: string }) =>
    tryFetchJson<{ draft: ScriptDraft; cost_estimate: CostEstimate }>(
      "/api/videolab/script/generate",
      { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) },
      () => {
        const shortTopic = body.idea.slice(0, 18);
        const draft: ScriptDraft = {
          draft_id: `draft_${Math.random().toString(16).slice(2, 8)}`,
          idea: body.idea,
          title: `别再硬熬了！${shortTopic}，3 步直接跑通`,
          persona: body.persona,
          target_duration_sec: body.target_duration_sec,
          aspect: body.aspect || "9:16",
          status: "draft",
          version: 1,
          approved_at: "",
          updated_at: new Date().toISOString(),
          skills_used: ["huashu-douyin-script", "huashu-script-polish"],
          segments: [
            { seg_id: "seg_hook", role: "hook", label: "黄金前3秒钩子", text: `先别划走！关于「${shortTopic}」，90% 的人第一步就做反了。`, keyword: "别再做反", visual_cue: "杂志拼贴大字 + 红章弹出", est_duration_sec: 4.5 },
            { seg_id: "seg_pain", role: "pain", label: "痛点拆解", text: "以前写稿、重录、手剪对齐字幕，总而言之光折腾一条六十秒的视频，半天就没了。", keyword: "手剪痛点", visual_cue: "左右分屏对比", est_duration_sec: 6.2 },
            { seg_id: "seg_insight", role: "insight", label: "核心方法/反转", text: `按「${body.persona}」先人工把关锁稿，再克隆人声试听，最后用 fal.ai 一键出数字人进 7 轨剪辑台。`, keyword: "三步抄作业", visual_cue: "字在人后大标题", est_duration_sec: 8.8 },
            { seg_id: "seg_cta", role: "cta", label: "互动收尾 CTA", text: "点赞收藏，评论区扣个「流程」，我把这套工作台模板直接发你。", keyword: "点赞收藏", visual_cue: "CTA 行动卡片", est_duration_sec: 5.5 },
          ],
          proofread_issues: [],
          audio_path: "",
          audio_duration_sec: 0,
          audio_provider: "",
          audio_waveform: [],
          word_timestamps: [],
          avatar_video_path: "",
          avatar_provider: "",
          avatar_green_screen: true,
          avatar_job: {},
          avatar_segments: [],
          imported_project_id: "",
        };
        offlineDraftStore.set(draft.draft_id, draft);
        return { draft, cost_estimate: computeOfflineCost(draft) };
      }
    ),

  updateScriptSegments: (draftId: string, segments: ScriptSegment[], title?: string) =>
    tryFetchJson<{ draft: ScriptDraft; cost_estimate: CostEstimate }>(
      `/api/videolab/script/${draftId}/segments`,
      { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ segments, title }) },
      () => {
        const cur = offlineDraftStore.get(draftId);
        if (!cur) throw new Error(`离线草稿不存在: ${draftId}`);
        if (cur.status !== "draft") throw new Error("口播稿已终审锁定，请先解锁修订");
        const next: ScriptDraft = { ...cur, title: title ?? cur.title, segments, version: cur.version + 1, updated_at: new Date().toISOString() };
        offlineDraftStore.set(draftId, next);
        return { draft: next, cost_estimate: computeOfflineCost(next) };
      }
    ),

  polishScriptSegment: (draftId: string, seg_id: string, instruction?: string) =>
    tryFetchJson<{ draft: ScriptDraft }>(
      `/api/videolab/script/${draftId}/polish`,
      { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ seg_id, instruction }) },
      () => {
        const cur = offlineDraftStore.get(draftId);
        if (!cur) throw new Error(`离线草稿不存在: ${draftId}`);
        const next: ScriptDraft = {
          ...cur,
          version: cur.version + 1,
          segments: cur.segments.map((s) =>
            s.seg_id === seg_id
              ? {
                  ...s,
                  text: s.text.replace(/总而言之/g, "说白了").replace(/绝对/g, "实测").replace(/赋能/g, "帮到"),
                  polish_notes: "已按 huashu-script-polish 去 AI 味润色（离线）",
                }
              : s
          ),
        };
        offlineDraftStore.set(draftId, next);
        return { draft: next };
      }
    ),

  proofreadScriptDraft: (draftId: string) =>
    tryFetchJson<{ draft: ScriptDraft; issues: ScriptDraft["proofread_issues"] }>(
      `/api/videolab/script/${draftId}/proofread`,
      { method: "POST" },
      () => {
        const cur = offlineDraftStore.get(draftId);
        if (!cur) throw new Error(`离线草稿不存在: ${draftId}`);
        const issues: ScriptDraft["proofread_issues"] = [];
        for (const s of cur.segments) {
          if (s.text.includes("总而言之")) {
            issues.push({ seg_id: s.seg_id, severity: "warning", category: "ai_flavor", message: "检测到书面套话「总而言之」", suggestion: "建议口语化替换为「说白了」" });
          }
          if (s.text.includes("绝对")) {
            issues.push({ seg_id: s.seg_id, severity: "error", category: "compliance", message: "包含违禁极限词「绝对」", suggestion: "建议替换为「实测」" });
          }
        }
        const next: ScriptDraft = { ...cur, proofread_issues: issues };
        offlineDraftStore.set(draftId, next);
        return { draft: next, issues };
      }
    ),

  approveScriptDraft: (draftId: string, approved: boolean) =>
    tryFetchJson<{ draft: ScriptDraft; cost_estimate: CostEstimate }>(
      `/api/videolab/script/${draftId}/approve`,
      { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ approved }) },
      () => {
        const cur = offlineDraftStore.get(draftId);
        if (!cur) throw new Error(`离线草稿不存在: ${draftId}`);
        const next: ScriptDraft = {
          ...cur,
          status: approved ? "approved" : "draft",
          approved_at: approved ? new Date().toISOString() : "",
        };
        offlineDraftStore.set(draftId, next);
        return { draft: next, cost_estimate: computeOfflineCost(next) };
      }
    ),

  synthesizeDraftVoice: (draftId: string, body: { provider?: string; voice_id?: string; speed?: number; emotion?: string }) =>
    tryFetchJson<{
      draft: ScriptDraft;
      audio_path: string;
      audio_url: string;
      duration_sec: number;
      provider_used: string;
      fallback_reason?: string;
      waveform: number[];
    }>(
      `/api/videolab/script/${draftId}/synthesize-voice`,
      { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) },
      () => {
        const cur = offlineDraftStore.get(draftId);
        if (!cur) throw new Error(`离线草稿不存在: ${draftId}`);
        if (cur.status === "draft") throw new Error("必须先终审锁稿");
        const dur = Number(cur.segments.reduce((a, s) => a + (s.est_duration_sec || 4), 0).toFixed(1));
        const wf = Array.from({ length: 64 }, (_, i) => Number((0.25 + 0.7 * Math.abs(Math.sin(i * 0.5) * Math.cos(i * 0.21))).toFixed(3)));
        let t = 0;
        const ts = cur.segments.map((s) => {
          const st = t;
          t = Number((t + (s.est_duration_sec || 4)).toFixed(2));
          return { seg_id: s.seg_id, role: s.role, text: s.text, keyword: s.keyword, start: st, end: t };
        });
        const next: ScriptDraft = {
          ...cur,
          status: "tts_ready",
          audio_path: "offline_preview.wav",
          audio_duration_sec: dur,
          audio_provider: body.provider || "local_offline",
          audio_waveform: wf,
          word_timestamps: ts,
        };
        offlineDraftStore.set(draftId, next);
        return { draft: next, audio_path: "offline_preview.wav", audio_url: "", duration_sec: dur, provider_used: next.audio_provider, waveform: wf, fallback_reason: "离线预览模式（本地运行 videolab serve 后自动输出真实 MiniMax 干声）" };
      }
    ),

  generateDigitalHuman: (
    draftId: string,
    body: { provider?: string; portrait_image?: string; base_video?: string; heygen_avatar_id?: string; green_screen?: boolean; max_chunk_sec?: number }
  ) =>
    tryFetchJson<{
      draft: ScriptDraft;
      avatar_video_path: string;
      avatar_url: string;
      duration_sec: number;
      provider_used: string;
      green_screen: boolean;
      avatar_segments?: AvatarSegmentInfo[];
      fallback_reason?: string;
    }>(
      `/api/videolab/script/${draftId}/generate-avatar`,
      { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) },
      () => buildOfflineAvatarResult(draftId, body)
    ),

  generateDigitalHumanAsync: (
    draftId: string,
    body: { provider?: string; portrait_image?: string; base_video?: string; heygen_avatar_id?: string; green_screen?: boolean; max_chunk_sec?: number }
  ) =>
    tryFetchJson<{ job_id: string; status: string; draft: ScriptDraft }>(
      `/api/videolab/script/${draftId}/generate-avatar-async`,
      { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) },
      () => {
        const res = buildOfflineAvatarResult(draftId, body);
        return { job_id: `offline_${Date.now()}`, status: "completed", draft: res.draft };
      }
    ),

  getAvatarJobStatus: (draftId: string) =>
    tryFetchJson<{
      draft_id: string;
      draft_status: string;
      status: string;
      progress: number;
      seg_done: number;
      seg_total: number;
      current_step: string;
      error?: string;
      fallback_reason?: string;
      avatar_url: string;
      avatar_segments: AvatarSegmentInfo[];
      draft: ScriptDraft;
    }>(
      `/api/videolab/script/${draftId}/avatar-status`,
      undefined,
      () => {
        const cur = offlineDraftStore.get(draftId);
        if (!cur) throw new Error(`离线草稿不存在: ${draftId}`);
        return {
          draft_id: cur.draft_id,
          draft_status: cur.status,
          status: cur.avatar_video_path ? "completed" : "idle",
          progress: cur.avatar_video_path ? 100 : 0,
          seg_done: (cur.avatar_segments || []).length,
          seg_total: Math.max(1, (cur.avatar_segments || []).length),
          current_step: cur.avatar_video_path ? "离线演练数字人已就绪" : "待启动",
          avatar_url: "",
          avatar_segments: cur.avatar_segments || [],
          draft: cur,
        };
      }
    ),

  rerenderAvatarSegment: (
    draftId: string,
    segIndex: number,
    body: { provider?: string; portrait_image?: string; base_video?: string; heygen_avatar_id?: string; green_screen?: boolean }
  ) =>
    tryFetchJson<{ draft: ScriptDraft; seg_index: number; avatar_video_path: string; avatar_url: string; fallback_reason?: string }>(
      `/api/videolab/script/${draftId}/avatar-segments/${segIndex}/rerender`,
      { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) },
      () => {
        const cur = offlineDraftStore.get(draftId);
        if (!cur) throw new Error(`离线草稿不存在: ${draftId}`);
        return { draft: cur, seg_index: segIndex, avatar_video_path: cur.avatar_video_path, avatar_url: "", fallback_reason: "离线模式单段重跑演练完成" };
      }
    ),

  listAvatarProfiles: () =>
    tryFetchJson<{ profiles: AvatarProfile[] }>("/api/videolab/avatars/profiles", undefined, () => ({
      profiles: readLocalAvatarProfiles(),
    })),

  saveAvatarProfile: (profile: Partial<AvatarProfile>) =>
    tryFetchJson<{ profile: AvatarProfile; profiles: AvatarProfile[] }>(
      "/api/videolab/avatars/profiles",
      { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(profile) },
      () => {
        const list = readLocalAvatarProfiles();
        const item: AvatarProfile = {
          profile_id: profile.profile_id || `avp_${Math.random().toString(16).slice(2, 8)}`,
          name: profile.name || "我的数字人分身",
          provider: profile.provider || "fal_omnihuman",
          portrait_image: profile.portrait_image || "",
          base_video: profile.base_video || "",
          heygen_avatar_id: profile.heygen_avatar_id || "",
          voice_id: profile.voice_id || "male-qn-qingse",
          green_screen: profile.green_screen !== false,
          updated_at: Math.floor(Date.now() / 1000),
        };
        const next = [item, ...list.filter((x) => x.profile_id !== item.profile_id)];
        writeLocalAvatarProfiles(next);
        return { profile: item, profiles: next };
      }
    ),

  deleteAvatarProfile: (profileId: string) =>
    tryFetchJson<{ deleted: boolean; profiles: AvatarProfile[] }>(
      `/api/videolab/avatars/profiles/${profileId}`,
      { method: "DELETE" },
      () => {
        const next = readLocalAvatarProfiles().filter((x) => x.profile_id !== profileId);
        writeLocalAvatarProfiles(next);
        return { deleted: true, profiles: next };
      }
    ),

  listScriptDrafts: () =>
    tryFetchJson<{ drafts: ScriptDraft[] }>("/api/videolab/script/drafts", undefined, () => ({
      drafts: Array.from(offlineDraftStore.values()).reverse(),
    })),

  cloneVoice: (sample_audio_path: string, voice_id = "") =>
    tryFetchJson<{ voice_id: string; provider: string; cloned: boolean; fallback_reason?: string }>(
      "/api/videolab/voice/clone",
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ sample_audio_path, voice_id }),
      },
      () => {
        const vid = voice_id.trim() || `vlvoice_${Math.random().toString(16).slice(2, 10)}`;
        return {
          voice_id: vid,
          provider: "local_demo",
          cloned: false,
          fallback_reason: "离线演示模式已生成占位音色 ID（本地运行 videolab serve 并填 MiniMax Key 后可云端真克隆）",
        };
      }
    ),

  syncProjectToPlanning: (projectId: string, existing_table?: VisualPlanningTable) =>
    tryFetchJson<{
      planning_table: VisualPlanningTable;
      preflight: PreflightReport;
      segments: Array<Record<string, unknown>>;
      speaker_src: string;
      audio_src: string;
      speaker_has_alpha: boolean;
      synced_clips: { v1: number; v2: number; v3: number; v4: number };
    }>(
      `/api/videolab/projects/${encodeURIComponent(projectId)}/sync-planning`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ existing_table: existing_table || null }),
      },
      () => {
        const proj = ensureMockProject({ project_id: projectId });
        const v2 = proj.tracks.find((t) => t.id === "V2")?.clips || [];
        const v4 = proj.tracks.find((t) => t.id === "V4")?.clips || [];
        const rows = v2.map((mc, idx) => ({
          row_id: idx + 1,
          start: mc.start_sec,
          end: mc.end_sec,
          trigger_word: mc.name.slice(0, 12),
          trigger_time: Number((mc.start_sec + 0.4).toFixed(2)),
          roll_type: (idx % 2 === 0 ? "A-roll" : "B-roll") as "A-roll" | "B-roll",
          component_type: "magazine_collage",
          texture: "spring_ui" as const,
          speaker_layout: "fullscreen" as const,
          title: mc.name,
          subtitle: v4[idx]?.name || mc.name,
          visual_action: mc.name,
          sticker_text: mc.name.slice(0, 8),
          sfx: "pop",
          auto_snapped: true,
          data: { synced_from_nle: true },
        }));
        const nextTable: VisualPlanningTable = {
          ...(existing_table || {
            title: proj.name,
            fps: proj.fps,
            width: proj.width,
            height: proj.height,
            duration_sec: proj.duration_sec,
            style_preset: proj.style_preset,
            speaker_has_alpha: false,
            rows: [],
          }),
          duration_sec: proj.duration_sec,
          rows: rows.length > 0 ? rows : existing_table?.rows || [],
        };
        return {
          planning_table: nextTable,
          preflight: { passed: true, score: 100, fixed_count: 0, error_count: 0, warning_count: 0, issues: [] },
          segments: v4.map((c, i) => ({ id: i + 1, out_start: c.start_sec, out_end: c.end_sec, text: c.name })),
          speaker_src: "",
          audio_src: "",
          speaker_has_alpha: Boolean(nextTable.speaker_has_alpha),
          synced_clips: { v1: 1, v2: v2.length, v3: 0, v4: v4.length },
        };
      }
    ),

  cancelAvatarJob: (draftId: string) =>
    tryFetchJson<{ draft_id: string; job_id: string; cancel_requested: boolean; draft: ScriptDraft }>(
      `/api/videolab/script/${encodeURIComponent(draftId)}/avatar-cancel`,
      { method: "POST" },
      () => {
        const cur = offlineDraftStore.get(draftId);
        if (!cur) throw new Error(`离线草稿不存在: ${draftId}`);
        const next: ScriptDraft = { ...cur, status: "tts_ready", avatar_job: { ...cur.avatar_job, status: "canceled" } };
        offlineDraftStore.set(draftId, next);
        return { draft_id: draftId, job_id: "", cancel_requested: true, draft: next };
      }
    ),

  renderFromPlanningAsync: (body: {
    table: VisualPlanningTable;
    speaker_src?: string;
    speaker_has_alpha?: boolean;
    sticker_src?: string;
    audio_src?: string;
    bgm_path?: string;
    bgm_volume?: number;
    sfx_volume?: number;
    auto_enhance_voice?: boolean;
    quality_preset?: "preview" | "commercial";
    run_visual_qa?: boolean;
  }) =>
    tryFetchJson<BackgroundJobInfo>(
      "/api/videolab/planning/render-async",
      { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) },
      () => {
        throw new Error("当前为静态离线预览模式，实际 Remotion 后台渲染请在本地运行 `videolab serve`");
      }
    ),

  renderDualAspectAsync: (body: {
    table: VisualPlanningTable;
    speaker_src?: string;
    speaker_has_alpha?: boolean;
    sticker_src?: string;
    audio_src?: string;
    bgm_path?: string;
    bgm_volume?: number;
    sfx_volume?: number;
    auto_enhance_voice?: boolean;
    quality_preset?: "preview" | "commercial";
    run_visual_qa?: boolean;
  }) =>
    tryFetchJson<BackgroundJobInfo>(
      "/api/videolab/planning/render-dual-async",
      { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) },
      () => {
        throw new Error("当前为静态离线预览模式，双比例一键导出请在本地运行 `videolab serve`");
      }
    ),

  previewPlanningFrame: (body: {
    table: VisualPlanningTable;
    row_id: number;
    speaker_src?: string;
    speaker_has_alpha?: boolean;
    sticker_src?: string;
  }) =>
    tryFetchJson<{ out_png: string; preview_url: string; composition: string; frame_index: number; timestamp_sec: number; row_id: number }>(
      "/api/videolab/planning/preview-frame",
      { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) },
      () => {
        throw new Error("单帧 Remotion 实时预览需连接本地 `videolab serve` 后端运行");
      }
    ),

  generateViralCover: (body: {
    title: string;
    subtitle?: string;
    aspect: "9:16" | "3:4" | "16:9";
    portrait_media?: string;
    badge_text?: string;
    style_preset?: StylePresetId;
    author_tag?: string;
    mode?: "auto" | "ai_bg_composite" | "ai_direct" | "local_editorial";
    ai_prompt?: string;
  }) =>
    tryFetchJson<{
      cover_png: string;
      preview_url: string;
      download_url: string;
      aspect: string;
      width: number;
      height: number;
      has_portrait: boolean;
      engine?: string;
      ai_prompt_used?: string;
      ai_note?: string;
    }>(
      "/api/videolab/cover/generate",
      { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) },
      () => {
        throw new Error("高清封面 PNG 合成需连接本地 `videolab serve` 后端运行");
      }
    ),

  listBgmLibrary: () =>
    tryFetchJson<{
      custom_bgm: Array<{ id: string; name: string; path: string; url: string; size_kb: number; source: string }>;
      procedural_bgm: Array<Record<string, unknown>>;
    }>("/api/videolab/bgm/list", undefined, () => ({
      custom_bgm: [],
      procedural_bgm: [],
    })),

  mediaStreamUrl: (localPath?: string) => {
    if (!localPath || !localPath.trim()) return "";
    const trimmed = localPath.trim();
    if (trimmed.startsWith("http://") || trimmed.startsWith("https://") || trimmed.startsWith("/api/videolab/") || trimmed.startsWith("blob:")) {
      return trimmed;
    }
    return `/api/videolab/media/stream?path=${encodeURIComponent(trimmed)}`;
  },

  deleteBgmTrack: (bgmId: string) =>
    tryFetchJson<{ deleted: boolean; id: string; name: string }>(
      `/api/videolab/bgm/${encodeURIComponent(bgmId)}`,
      { method: "DELETE" },
      () => {
        throw new Error("当前为离线预览模式，删除永久 BGM 需连接本地后端运行");
      }
    ),

  uploadBgmTrack: (file: File) => {
    const fd = new FormData();
    fd.append("file", file);
    return tryFetchJson<{
      id: string;
      name: string;
      path: string;
      url: string;
      duration_sec: number;
      size_kb: number;
      source: string;
    }>("/api/videolab/bgm/upload", { method: "POST", body: fd }, () => {
      throw new Error("当前为离线预览模式，上传商用 BGM 需连接本地后端运行");
    });
  },

  getBackgroundJob: (jobId: string) =>
    tryFetchJson<BackgroundJobInfo>(`/api/videolab/jobs/${encodeURIComponent(jobId)}`, undefined, () => ({
      job_id: jobId,
      kind: "offline",
      target_id: "",
      status: "completed",
      progress: 100,
      step: "离线完成",
    })),

  listBackgroundJobs: (limit = 20) =>
    tryFetchJson<{ jobs: BackgroundJobInfo[] }>(`/api/videolab/jobs?limit=${limit}`, undefined, () => ({
      jobs: [],
    })),

  cancelBackgroundJob: (jobId: string) =>
    tryFetchJson<BackgroundJobInfo>(`/api/videolab/jobs/${encodeURIComponent(jobId)}/cancel`, { method: "POST" }, () => ({
      job_id: jobId,
      kind: "offline",
      target_id: "",
      status: "canceled",
      progress: 0,
      step: "已取消",
    })),

  getOpsLedger: () =>
    tryFetchJson<CostLedgerSummary>("/api/videolab/ops/ledger", undefined, () => ({
      day_utc: new Date().toISOString().slice(0, 10),
      today_spent_usd: 0,
      today_spent_cny: 0,
      today_count: 0,
      total_spent_usd: 0,
      total_spent_cny: 0,
      daily_budget_usd: 20,
      max_single_job_usd: 10,
      remaining_today_usd: 20,
      entries: [],
    })),

  getOpsStorage: () =>
    tryFetchJson<StorageSummary>("/api/videolab/ops/storage", undefined, () => ({
      workspace: "offline",
      total_bytes: 0,
      total_mb: 0,
      total_files: 0,
      breakdown: {},
    })),

  runOpsCleanup: (max_age_hours = 168, include_uploads = false) =>
    tryFetchJson<{ removed_files: number; freed_bytes: number; freed_mb: number; storage_after: StorageSummary }>(
      "/api/videolab/ops/cleanup",
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ max_age_hours, include_uploads }),
      },
      () => ({
        removed_files: 0,
        freed_bytes: 0,
        freed_mb: 0,
        storage_after: { workspace: "offline", total_bytes: 0, total_mb: 0, total_files: 0, breakdown: {} },
      })
    ),

  getCodexStatus: () =>
    tryFetchJson<{ logged_in: boolean; email?: string; plan?: string; has_local_codex?: boolean; last_error?: string }>(
      "/api/videolab/codex/status",
      undefined,
      () => ({ logged_in: false, email: "", plan: "", has_local_codex: false })
    ),

  startCodexLogin: () =>
    tryFetchJson<{ ok: boolean; auth_url?: string; redirect_uri?: string }>(
      "/api/videolab/codex/login/start",
      { method: "POST" },
      () => {
        throw new Error("后端未连接，无法启动 Codex OAuth 登录");
      }
    ),

  importLocalCodex: () =>
    tryFetchJson<{ ok: boolean; logged_in: boolean; email?: string; plan?: string }>(
      "/api/videolab/codex/import-cli",
      { method: "POST" },
      () => {
        throw new Error("后端未连接，无法导入本机 ~/.codex 凭证");
      }
    ),

  logoutCodex: () =>
    tryFetchJson<{ ok: boolean; logged_in: boolean }>(
      "/api/videolab/codex/logout",
      { method: "POST" },
      () => {
        throw new Error("后端未连接，无法退出 Codex 登录");
      }
    ),

  getLiveStoryboard: (projectId: string, existingTable?: VisualPlanningTable | null) =>
    tryFetchJson<{ storyboard: Record<string, unknown>; duration_sec: number } | null>(
      `/api/videolab/projects/${encodeURIComponent(projectId)}/live-storyboard`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ existing_table: existingTable || null }),
      },
      () => null
    ),

  bridgeDraftToNle: (draftId: string, style_preset: StylePresetId = "magazine_collage", aspect = "") =>
    tryFetchJson<{ project: TimelineProject; planning_table: VisualPlanningTable; draft: ScriptDraft; bridged_media?: BridgedMedia }>(
      `/api/videolab/script/${encodeURIComponent(draftId)}/bridge-nle`,
      { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ style_preset, aspect }) },
      () => {
        const cur = offlineDraftStore.get(draftId);
        if (!cur) throw new Error(`离线草稿不存在: ${draftId}`);
        const proj = ensureMockProject();
        const dur = Math.max(6, cur.audio_duration_sec || 12);
        const effAspect = aspect || cur.aspect || "9:16";
        const [pw, ph] = effAspect === "9:16" ? [1080, 1920] : [1920, 1080];
        let c = 0;
        const rows = cur.segments.map((s, idx) => {
          const d = Math.max(2, s.est_duration_sec || 3);
          const st = Number(c.toFixed(2));
          c = Number((c + d).toFixed(2));
          return {
            row_id: idx + 1,
            start: st,
            end: c,
            trigger_word: s.keyword || s.label,
            trigger_time: Number((st + 0.5).toFixed(2)),
            roll_type: (idx % 2 === 0 ? "A-roll" : "B-roll") as "A-roll" | "B-roll",
            component_type: idx === 0 ? "magazine_collage" : idx === 1 ? "vs_split" : "behind_head",
            texture: "spring_ui" as const,
            speaker_layout: "fullscreen" as const,
            title: `${s.label} · ${s.keyword}`,
            subtitle: s.text,
            visual_action: s.visual_cue,
            sticker_text: s.keyword,
            sfx: "pop",
            auto_snapped: true,
            data: {},
          };
        });
        const next: ScriptDraft = { ...cur, status: "nle_imported", imported_project_id: proj.project_id };
        offlineDraftStore.set(draftId, next);
        const hasRealAlpha = Boolean(cur.avatar_green_screen && (cur.avatar_provider === "heygen" || cur.avatar_provider === "local_demo"));
        return {
          project: { ...proj, width: pw, height: ph },
          planning_table: { title: cur.title, fps: 30, width: pw, height: ph, duration_sec: dur, style_preset, speaker_has_alpha: hasRealAlpha, rows },
          draft: next,
          bridged_media: {
            draft_id: cur.draft_id,
            avatar_url: "",
            audio_url: "",
            avatar_video_path: "",
            alpha_video_path: "",
            has_real_alpha: hasRealAlpha,
            needs_cloud_matting: !hasRealAlpha,
            audio_path: "",
            green_screen: cur.avatar_green_screen,
            waveform: cur.audio_waveform,
          },
        };
      }
    ),

  analyzeUserAsset: (file_path: string) =>
    tryFetchJson<UserMediaAsset>(
      "/api/videolab/assets/user/analyze",
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ file_path }),
      },
      () => ({
        asset_id: `ua_${Date.now().toString(16).slice(-6)}`,
        file_path,
        filename: file_path.split(/[\\/]/).pop() || "asset",
        kind: /\.(png|jpe?g|webp)$/i.test(file_path) ? "image" : "video",
        summary: "用户上传素材（离线预览模式）",
        recommended_style: "tech_window",
        badge_text: "演示画面",
        vision_used: false,
      })
    ),

  uploadAnalyzeUserAsset: async (file: File) => {
    const fd = new FormData();
    fd.append("file", file);
    return tryFetchJson<UserMediaAsset>(
      "/api/videolab/assets/user/upload-analyze",
      { method: "POST", body: fd },
      () => ({
        asset_id: `ua_${Date.now().toString(16).slice(-6)}`,
        file_path: file.name,
        filename: file.name,
        kind: file.type.startsWith("image/") ? "image" : "video",
        summary: `用户素材：${file.name}`,
        recommended_style: "tech_window",
        badge_text: "界面演示",
        vision_used: false,
      })
    );
  },

  getStudioManifest: () =>
    tryFetchJson<Record<string, unknown>>(
      "/api/videolab/studio/manifest",
      undefined,
      () => ({ components: [], stickers: { total: 64 }, cloud_capabilities: {} })
    ),

  draftDirectorRules: (body: {
    segments?: Array<Record<string, unknown>>;
    user_assets?: UserMediaAsset[];
    planning_table?: VisualPlanningTable | null;
    style_rules?: StyleRulePack | null;
    director_instruction?: string;
  }) =>
    tryFetchJson<{
      director_rules: Record<string, unknown>;
      trace: Record<string, unknown>;
    }>(
      "/api/videolab/ai/director-rules",
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      },
      () => ({
        director_rules: {
          content_genre: "商业口播干货",
          rules_summary: "当前为离线预览模式，连接本地后端后可由 AI 通读口播自主生成本片导演规则。",
        },
        trace: { provider: "offline" },
      })
    ),

  aiDirectorPlan: (body: {
    planning_table: VisualPlanningTable;
    segments?: Array<Record<string, unknown>>;
    user_assets?: UserMediaAsset[];
    director_instruction?: string;
    director_rules?: Record<string, unknown>;
    revise_mode?: boolean;
    auto_fetch_broll?: boolean;
  }) =>
    tryFetchJson<{
      planning_table: VisualPlanningTable;
      preflight: PreflightReport;
      trace: Record<string, unknown>;
    }>(
      "/api/videolab/ai/director-plan",
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      },
      () => ({
        planning_table: body.planning_table,
        preflight: { passed: true, score: 100, fixed_count: 0, error_count: 0, warning_count: 0, issues: [] },
        trace: { llm_used: false, changed_row_ids: [] },
      })
    ),

  planningToNle: (body: {
    planning_table: VisualPlanningTable;
    speaker_src?: string;
    audio_src?: string;
    bgm_path?: string;
  }) =>
    tryFetchJson<{
      project: TimelineProject;
      preflight: PreflightReport;
      speaker_src?: string;
      audio_src?: string;
      bgm_path?: string;
      speaker_url?: string;
      audio_url?: string;
      bgm_url?: string;
      speaker_has_alpha?: boolean;
    }>(
      "/api/videolab/planning/to-nle",
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      },
      () => ({
        project: mockProject || {
          project_id: "planning_nle",
          name: body.planning_table.title || "多轨精调",
          workspace_dir: "preview",
          width: body.planning_table.width,
          height: body.planning_table.height,
          fps: body.planning_table.fps,
          duration_sec: body.planning_table.duration_sec,
          style_preset: body.planning_table.style_preset,
          low_memory_2d_mode: true,
          tracks: [],
        },
        preflight: { passed: true, score: 100, fixed_count: 0, error_count: 0, warning_count: 0, issues: [] },
      })
    ),
};

const offlineDraftStore = new Map<string, ScriptDraft>();

function computeOfflineCost(d: ScriptDraft): CostEstimate {
  const chars = d.segments.reduce((a, s) => a + s.text.replace(/\s+/g, "").length, 0);
  const sec = Number(d.segments.reduce((a, s) => a + (s.est_duration_sec || 4), 0).toFixed(1));
  const tts = Number((chars * 0.00003).toFixed(4));
  const av = Number((sec * 0.05).toFixed(2));
  return { char_count: chars, est_duration_sec: sec, tts_provider: "minimax", avatar_provider: "fal_omnihuman", est_tts_usd: tts, est_avatar_usd: av, est_total_usd: Number((tts + av).toFixed(2)), est_total_cny: Number(((tts + av) * 7.2).toFixed(2)), approval_required: d.status === "draft" };
}

function buildOfflineAvatarResult(
  draftId: string,
  body: { provider?: string; green_screen?: boolean }
) {
  const cur = offlineDraftStore.get(draftId);
  if (!cur) throw new Error(`离线草稿不存在: ${draftId}`);
  const dur = Math.max(4, cur.audio_duration_sec || 12);
  const segs: AvatarSegmentInfo[] = [{ seg_index: 0, start: 0, end: dur, duration_sec: dur, audio_path: "offline.wav", video_path: "offline_avatar.mp4", provider: body.provider || "fal_omnihuman", status: "completed" }];
  const next: ScriptDraft = {
    ...cur,
    status: "avatar_ready",
    avatar_video_path: "offline_avatar.mp4",
    avatar_provider: body.provider || "fal_omnihuman",
    avatar_green_screen: body.green_screen !== false,
    avatar_segments: segs,
  };
  offlineDraftStore.set(draftId, next);
  return { draft: next, avatar_video_path: "offline_avatar.mp4", avatar_url: "", duration_sec: dur, provider_used: next.avatar_provider, green_screen: next.avatar_green_screen, avatar_segments: segs, fallback_reason: "离线演示模式（本地运行 videolab serve 后自动走 fal.ai 云端真身）" };
}

function readLocalAvatarProfiles(): AvatarProfile[] {
  try {
    const raw = window.localStorage.getItem("videolab_avatar_profiles_v1");
    if (raw) return JSON.parse(raw) as AvatarProfile[];
  } catch {
    // ignore
  }
  return [];
}

function writeLocalAvatarProfiles(list: AvatarProfile[]) {
  try {
    window.localStorage.setItem("videolab_avatar_profiles_v1", JSON.stringify(list));
  } catch {
    // ignore
  }
}

function maskLocalSecret(val: unknown): string {
  const s = String(val || "").trim();
  if (!s) return "";
  if (s.length <= 6) return "••••••";
  return `${s.slice(0, 3)}••••${s.slice(-4)}`;
}

function readLocalSettings(): Record<string, unknown> {
  try {
    const raw = window.localStorage.getItem("videolab_settings_v1");
    if (raw) return JSON.parse(raw) as Record<string, unknown>;
  } catch {
    // ignore
  }
  return {};
}

function formatLocalMaskedSettings(raw: Record<string, unknown>): VideoLabSettingsInfo {
  const pexels = String(raw.pexels_api_key || "");
  const pixabay = String(raw.pixabay_api_key || "");
  const openai = String(raw.openai_api_key || "");
  const falKey = String(raw.fal_api_key || "");
  const repTok = String(raw.replicate_api_token || "");
  const custUrl = String(raw.matting_custom_url || "");
  const custKey = String(raw.matting_custom_key || "");
  const mmxKey = String(raw.minimax_api_key || "");
  const elKey = String(raw.elevenlabs_api_key || "");
  const hgKey = String(raw.heygen_api_key || "");
  return {
    pexels_api_key_masked: maskLocalSecret(pexels),
    pexels_configured: Boolean(pexels),
    pixabay_api_key_masked: maskLocalSecret(pixabay),
    pixabay_configured: Boolean(pixabay),
    openai_api_key_masked: maskLocalSecret(openai),
    openai_configured: Boolean(openai),
    openai_base_url: String(raw.openai_base_url || ""),
    llm_provider: (raw.llm_provider as VideoLabSettingsInfo["llm_provider"]) || "auto",
    llm_model: String(raw.llm_model || "gemini-2.5-flash"),
    vision_model: String(raw.vision_model || "gemini-2.5-flash"),
    agy_model: String(raw.agy_model || "gemini-4-neon-high"),
    matting_provider: (raw.matting_provider as VideoLabSettingsInfo["matting_provider"]) || "auto",
    fal_api_key_masked: maskLocalSecret(falKey),
    fal_configured: Boolean(falKey),
    replicate_api_token_masked: maskLocalSecret(repTok),
    replicate_configured: Boolean(repTok),
    matting_custom_url: custUrl,
    matting_custom_key_masked: maskLocalSecret(custKey),
    matting_custom_configured: Boolean(custUrl),
    matting_segments_only: raw.matting_segments_only !== false,
    tts_provider: (raw.tts_provider as VideoLabSettingsInfo["tts_provider"]) || "auto",
    minimax_api_key_masked: maskLocalSecret(mmxKey),
    minimax_configured: Boolean(mmxKey),
    minimax_group_id: String(raw.minimax_group_id || ""),
    minimax_region: (raw.minimax_region as "cn" | "global") || "cn",
    minimax_voice_id: String(raw.minimax_voice_id || "male-qn-qingse"),
    elevenlabs_api_key_masked: maskLocalSecret(elKey),
    elevenlabs_configured: Boolean(elKey),
    elevenlabs_voice_id: String(raw.elevenlabs_voice_id || ""),
    avatar_provider: (raw.avatar_provider as VideoLabSettingsInfo["avatar_provider"]) || "fal_omnihuman",
    fal_avatar_model: String(raw.fal_avatar_model || "fal-ai/bytedance/omnihuman"),
    heygen_api_key_masked: maskLocalSecret(hgKey),
    heygen_configured: Boolean(hgKey),
    heygen_avatar_id: String(raw.heygen_avatar_id || ""),
    avatar_custom_url: String(raw.avatar_custom_url || ""),
    avatar_green_screen: raw.avatar_green_screen !== false,
    enable_semantic_rough_cut: raw.enable_semantic_rough_cut !== false,
    enable_ai_director_broll: raw.enable_ai_director_broll !== false,
    enable_multimodal_style: raw.enable_multimodal_style !== false,
    enable_multimodal_qa: raw.enable_multimodal_qa !== false,
    enable_subtitle_polish_copy: raw.enable_subtitle_polish_copy !== false,
    providers_status: {
      antigravity_cli: { available: false },
      fal_bria: { available: Boolean(falKey) },
      replicate_rvm: { available: Boolean(repTok) },
      custom_matting: { available: Boolean(custUrl), url: custUrl },
      minimax_tts: { available: Boolean(mmxKey) },
      fal_avatar: { available: Boolean(falKey) },
      heygen_avatar: { available: Boolean(hgKey) },
    },
  };
}

