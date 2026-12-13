// Zero-dependency Web Audio API real-time synthesizer for all 24 SFX + 10 BGM tracks.
// Enables instant audible preview in both offline/standalone mode and as instant fallback.

let sharedCtx: AudioContext | null = null;
let bgmTimer: number | null = null;
let currentBgmId: string | null = null;
let bgmMasterGain: GainNode | null = null;
const activeBgmNodes = new Set<AudioScheduledSourceNode>();

function registerBgmNode(node: AudioScheduledSourceNode): void {
  activeBgmNodes.add(node);
  node.onended = () => {
    activeBgmNodes.delete(node);
    try {
      node.disconnect();
    } catch {
      // already disconnected
    }
  };
}

function getCtx(): AudioContext | null {
  if (typeof window === "undefined") return null;
  const Ctor = window.AudioContext || (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
  if (!Ctor) return null;
  if (!sharedCtx) sharedCtx = new Ctor();
  if (sharedCtx.state === "suspended") void sharedCtx.resume();
  return sharedCtx;
}

function noiseBuffer(ctx: AudioContext, durationSec: number): AudioBuffer {
  const len = Math.max(1, Math.floor(ctx.sampleRate * durationSec));
  const buf = ctx.createBuffer(1, len, ctx.sampleRate);
  const data = buf.getChannelData(0);
  for (let i = 0; i < len; i++) data[i] = Math.random() * 2 - 1;
  return buf;
}

export function playSynthSfx(id: string): boolean {
  const ctx = getCtx();
  if (!ctx) return false;
  const now = ctx.currentTime;

  const tone = (fStart: number, fEnd: number, dur: number, type: OscillatorType = "sine", vol = 0.25, delay = 0) => {
    const osc = ctx.createOscillator();
    const gain = ctx.createGain();
    osc.type = type;
    osc.frequency.setValueAtTime(fStart, now + delay);
    if (fEnd !== fStart) osc.frequency.exponentialRampToValueAtTime(Math.max(20, fEnd), now + delay + dur);
    gain.gain.setValueAtTime(0.001, now + delay);
    gain.gain.linearRampToValueAtTime(vol, now + delay + 0.008);
    gain.gain.exponentialRampToValueAtTime(0.0008, now + delay + dur);
    osc.connect(gain).connect(ctx.destination);
    osc.start(now + delay);
    osc.stop(now + delay + dur + 0.02);
  };

  const noise = (dur: number, filterFreq: number, filterType: BiquadFilterType = "bandpass", vol = 0.22, delay = 0) => {
    const src = ctx.createBufferSource();
    src.buffer = noiseBuffer(ctx, dur);
    const flt = ctx.createBiquadFilter();
    flt.type = filterType;
    flt.frequency.setValueAtTime(filterFreq, now + delay);
    const gain = ctx.createGain();
    gain.gain.setValueAtTime(vol, now + delay);
    gain.gain.exponentialRampToValueAtTime(0.001, now + delay + dur);
    src.connect(flt).connect(gain).connect(ctx.destination);
    src.start(now + delay);
    src.stop(now + delay + dur + 0.02);
  };

  switch (id) {
    case "pop":
      tone(780, 220, 0.09, "sine", 0.3);
      break;
    case "whoosh":
      noise(0.24, 900, "bandpass", 0.28);
      break;
    case "swoosh_deep":
      noise(0.38, 360, "lowpass", 0.34);
      tone(140, 58, 0.36, "sine", 0.28);
      break;
    case "tick":
      tone(1520, 1100, 0.045, "triangle", 0.24);
      break;
    case "chime":
      tone(880, 880, 0.26, "sine", 0.2);
      tone(1318.5, 1318.5, 0.28, "sine", 0.18, 0.04);
      break;
    case "slam":
      tone(170, 44, 0.26, "sine", 0.45);
      noise(0.11, 1200, "lowpass", 0.28);
      break;
    case "stamp_thud":
      tone(135, 52, 0.18, "triangle", 0.42);
      noise(0.07, 800, "lowpass", 0.22);
      break;
    case "paper_rip":
      noise(0.22, 2600, "highpass", 0.25);
      break;
    case "glitch":
      tone(680, 120, 0.07, "sawtooth", 0.18, 0);
      tone(290, 920, 0.08, "square", 0.16, 0.07);
      break;
    case "riser":
      tone(180, 1180, 0.45, "sawtooth", 0.16);
      break;
    case "shutter":
      noise(0.035, 3200, "highpass", 0.3);
      noise(0.03, 2400, "highpass", 0.2, 0.03);
      break;
    case "keyboard":
      tone(2200, 1400, 0.03, "square", 0.14, 0);
      tone(2500, 1500, 0.03, "square", 0.14, 0.045);
      tone(2050, 1300, 0.03, "square", 0.14, 0.09);
      break;
    case "notification":
      tone(784, 784, 0.11, "sine", 0.22, 0);
      tone(1046.5, 1046.5, 0.16, "sine", 0.24, 0.07);
      break;
    case "sparkle":
      [1046.5, 1318.5, 1568, 2093].forEach((f, i) => tone(f, f * 1.02, 0.16, "sine", 0.14, i * 0.045));
      break;
    case "error_buzz":
      tone(165, 150, 0.08, "sawtooth", 0.2, 0);
      tone(155, 140, 0.09, "sawtooth", 0.2, 0.11);
      break;
    case "countdown_beep":
      tone(1000, 1000, 0.12, "sine", 0.24);
      break;
    case "boom_sub":
      tone(98, 38, 0.48, "sine", 0.5);
      break;
    case "laser_zap":
      tone(2200, 190, 0.15, "sawtooth", 0.2);
      break;
    case "camera_flash":
      noise(0.05, 3500, "highpass", 0.3);
      tone(1600, 3600, 0.19, "sine", 0.09, 0.02);
      break;
    case "coin_ping":
      tone(987.8, 987.8, 0.07, "triangle", 0.22, 0);
      tone(1318.5, 1318.5, 0.18, "triangle", 0.24, 0.065);
      break;
    case "scratch_dj":
      tone(920, 260, 0.09, "sawtooth", 0.2, 0);
      tone(300, 740, 0.09, "sawtooth", 0.2, 0.09);
      break;
    case "heartbeat":
      tone(68, 42, 0.11, "sine", 0.45, 0);
      tone(60, 38, 0.14, "sine", 0.36, 0.14);
      break;
    case "typing_burst":
      for (let k = 0; k < 6; k++) tone(1950 + k * 140, 1200, 0.025, "square", 0.12, k * 0.042);
      break;
    case "alarm_blip":
      for (let k = 0; k < 3; k++) tone(1480, 1480, 0.05, "square", 0.16, k * 0.08);
      break;
    default:
      tone(660, 440, 0.12, "sine", 0.22);
  }
  return true;
}

const BGM_PATTERNS: Record<string, { bpm: number; chords: number[][]; bass: number[]; arp: boolean; drums: boolean }> = {
  magazine_funk: { bpm: 112, chords: [[261.6, 329.6, 392, 493.9], [220, 261.6, 329.6, 392], [174.6, 220, 261.6, 329.6], [196, 246.9, 293.7, 392]], bass: [65.4, 55, 87.3, 98], arp: false, drums: true },
  cyber_pulse: { bpm: 124, chords: [[220, 261.6, 329.6], [196, 246.9, 293.7], [174.6, 220, 261.6], [164.8, 196, 246.9]], bass: [55, 49, 43.7, 41.2], arp: true, drums: true },
  lofi_focus: { bpm: 84, chords: [[293.7, 349.2, 440, 523.3], [246.9, 293.7, 392, 493.9], [261.6, 329.6, 392, 493.9], [220, 261.6, 329.6, 392]], bass: [73.4, 61.7, 65.4, 55], arp: false, drums: true },
  launch_epic: { bpm: 118, chords: [[261.6, 329.6, 392], [293.7, 369.9, 440], [220, 261.6, 329.6], [196, 246.9, 293.7]], bass: [65.4, 73.4, 55, 49], arp: true, drums: false },
  tension_cinematic: { bpm: 96, chords: [[220, 261.6, 329.6], [220, 261.6, 311.1], [174.6, 220, 261.6], [164.8, 207.7, 246.9]], bass: [55, 55, 43.7, 41.2], arp: false, drums: true },
  minimal_ambient: { bpm: 76, chords: [[261.6, 392, 493.9], [220, 329.6, 440], [174.6, 261.6, 349.2], [196, 293.7, 392]], bass: [65.4, 55, 43.7, 49], arp: false, drums: false },
  trap_hype: { bpm: 136, chords: [[196, 233.1, 293.7], [174.6, 207.7, 261.6], [155.6, 196, 233.1], [146.8, 174.6, 220]], bass: [49, 43.7, 38.9, 36.7], arp: true, drums: true },
  news_urgent: { bpm: 128, chords: [[293.7, 349.2, 440], [261.6, 329.6, 392], [233.1, 293.7, 349.2], [220, 277.2, 329.6]], bass: [73.4, 65.4, 58.3, 55], arp: true, drums: true },
  warm_acoustic: { bpm: 104, chords: [[261.6, 329.6, 392], [196, 246.9, 293.7], [220, 261.6, 329.6], [174.6, 220, 261.6]], bass: [65.4, 49, 55, 43.7], arp: false, drums: true },
  retro_synthwave: { bpm: 116, chords: [[220, 261.6, 329.6, 392], [174.6, 220, 261.6, 329.6], [261.6, 329.6, 392, 493.9], [196, 246.9, 293.7, 392]], bass: [55, 43.7, 65.4, 49], arp: true, drums: true },
};

export function stopSynthBgm(): void {
  if (bgmTimer !== null) {
    window.clearInterval(bgmTimer);
    bgmTimer = null;
  }
  currentBgmId = null;
  if (bgmMasterGain && sharedCtx) {
    try {
      const now = sharedCtx.currentTime;
      bgmMasterGain.gain.cancelScheduledValues(now);
      bgmMasterGain.gain.setValueAtTime(0, now);
      bgmMasterGain.disconnect();
    } catch {
      // ignore
    }
    bgmMasterGain = null;
  }
  for (const node of Array.from(activeBgmNodes)) {
    try {
      node.onended = null;
      node.stop();
      node.disconnect();
    } catch {
      // node already stopped
    }
  }
  activeBgmNodes.clear();
}

export function getPlayingBgmId(): string | null {
  return currentBgmId;
}

export function toggleSynthBgm(mood: string): boolean {
  if (currentBgmId === mood) {
    stopSynthBgm();
    return false;
  }
  stopSynthBgm();
  const ctx = getCtx();
  if (!ctx) return false;
  const pat = BGM_PATTERNS[mood] || BGM_PATTERNS.magazine_funk;
  const master = ctx.createGain();
  master.gain.setValueAtTime(1.0, ctx.currentTime);
  master.connect(ctx.destination);
  bgmMasterGain = master;
  currentBgmId = mood;
  const stepMs = Math.round((60 / pat.bpm / 2) * 1000);
  let step = 0;

  const tick = () => {
    if (!sharedCtx || currentBgmId !== mood || bgmMasterGain !== master) return;
    const now = sharedCtx.currentTime;
    const bar = Math.floor(step / 8) % pat.chords.length;
    const chord = pat.chords[bar];
    const bassFreq = pat.bass[bar];

    if (step % 8 === 0) {
      chord.forEach((f) => {
        const osc = sharedCtx!.createOscillator();
        const g = sharedCtx!.createGain();
        osc.type = "triangle";
        osc.frequency.setValueAtTime(f, now);
        g.gain.setValueAtTime(0.001, now);
        g.gain.linearRampToValueAtTime(0.045, now + 0.04);
        g.gain.exponentialRampToValueAtTime(0.0008, now + (stepMs * 7.5) / 1000);
        osc.connect(g).connect(master);
        registerBgmNode(osc);
        osc.start(now);
        osc.stop(now + (stepMs * 8) / 1000);
      });
    }
    if (step % 2 === 0) {
      const osc = sharedCtx.createOscillator();
      const g = sharedCtx.createGain();
      osc.type = "sine";
      osc.frequency.setValueAtTime(bassFreq * (step % 4 === 2 ? 1.5 : 1), now);
      g.gain.setValueAtTime(0.11, now);
      g.gain.exponentialRampToValueAtTime(0.001, now + (stepMs * 1.8) / 1000);
      osc.connect(g).connect(master);
      registerBgmNode(osc);
      osc.start(now);
      osc.stop(now + (stepMs * 2) / 1000);
    }
    if (pat.arp) {
      const f = chord[step % chord.length] * 2;
      const osc = sharedCtx.createOscillator();
      const g = sharedCtx.createGain();
      osc.type = "sine";
      osc.frequency.setValueAtTime(f, now);
      g.gain.setValueAtTime(0.055, now);
      g.gain.exponentialRampToValueAtTime(0.001, now + 0.14);
      osc.connect(g).connect(master);
      registerBgmNode(osc);
      osc.start(now);
      osc.stop(now + 0.16);
    }
    if (pat.drums && step % 2 === 0) {
      const k = sharedCtx.createOscillator();
      const kg = sharedCtx.createGain();
      k.frequency.setValueAtTime(125, now);
      k.frequency.exponentialRampToValueAtTime(42, now + 0.09);
      kg.gain.setValueAtTime(0.18, now);
      kg.gain.exponentialRampToValueAtTime(0.001, now + 0.11);
      k.connect(kg).connect(master);
      registerBgmNode(k);
      k.start(now);
      k.stop(now + 0.12);
    }
    step += 1;
  };

  tick();
  bgmTimer = window.setInterval(tick, stepMs);
  return true;
}
