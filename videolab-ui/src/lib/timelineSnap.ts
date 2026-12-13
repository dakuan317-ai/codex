export interface SnapClipSpan {
  id: string;
  trackId: string;
  startSec: number;
  endSec: number;
}

export interface MagneticSnapInput {
  mode: "move" | "resize-l" | "resize-r";
  clipId: string;
  targetTrackId: string;
  origStart: number;
  origEnd: number;
  rawStart: number;
  rawEnd: number;
  totalSec: number;
  laneWidthPx: number;
  playheadSec: number;
  beatMarkers: number[];
  otherClips: SnapClipSpan[];
  enabled: boolean;
  minDurSec?: number;
  snapPx?: number;
  detentBreakPx?: number;
}

export interface MagneticSnapResult {
  startSec: number;
  endSec: number;
  snapLineSec: number | null;
  snapReason: string;
  isSameTrackDock: boolean;
}

const r2 = (v: number) => Number(Math.max(0, v).toFixed(2));

/**
 * CapCut-style magnetic snapping with Plan A same-track overlap detent.
 *
 * - Pixel-based thresholds (`snapPx` ~11px, `detentBreakPx` ~24px) ensure consistent feel
 *   at any timeline duration or viewport width.
 * - Plan A anti-jitter detent: when approaching or slightly penetrating a same-track
 *   neighbor's edge (within `detentBreakPx`), the clip stays docked edge-to-edge until
 *   deliberately pulled past the breakaway threshold.
 */
export function computeMagneticSnap(input: MagneticSnapInput): MagneticSnapResult {
  const {
    mode,
    clipId,
    targetTrackId,
    origStart,
    origEnd,
    totalSec,
    laneWidthPx,
    playheadSec,
    beatMarkers,
    otherClips,
    enabled,
  } = input;

  const minDur = input.minDurSec ?? 0.2;
  const origDur = Math.max(minDur, origEnd - origStart);
  const rawStart = Math.max(0, input.rawStart);
  const rawEnd = Math.max(minDur, input.rawEnd);

  if (!enabled) {
    if (mode === "move") {
      const ns = r2(rawStart);
      return { startSec: ns, endSec: r2(ns + origDur), snapLineSec: null, snapReason: "", isSameTrackDock: false };
    }
    if (mode === "resize-l") {
      const ns = r2(Math.min(origEnd - minDur, rawStart));
      return { startSec: ns, endSec: r2(origEnd), snapLineSec: null, snapReason: "", isSameTrackDock: false };
    }
    const ne = r2(Math.max(origStart + minDur, rawEnd));
    return { startSec: r2(origStart), endSec: ne, snapLineSec: null, snapReason: "", isSameTrackDock: false };
  }

  const secPerPx = Math.max(totalSec, 1) / Math.max(120, laneWidthPx);
  const snapThreshSec = (input.snapPx ?? 11) * secPerPx;
  const detentBreakSec = (input.detentBreakPx ?? 24) * secPerPx;

  const others = otherClips.filter((c) => c.id !== clipId);
  const sameTrackOthers = others.filter((c) => c.trackId === targetTrackId);

  // Plan A: Same-track edge docking & anti-jitter overlap resistance
  if (mode === "move") {
    let bestDock: {
      startSec: number;
      endSec: number;
      snapLineSec: number;
      score: number;
      reason: string;
    } | null = null;

    for (const o of sameTrackOthers) {
      const otherDur = Math.max(0.05, o.endSec - o.startSec);
      const effBreak = Math.min(detentBreakSec, Math.max(snapThreshSec, otherDur * 0.45));

      // Moving left/near onto neighbor's right edge (head-to-tail dock: clip.start === other.end)
      if (rawStart >= o.endSec - effBreak && rawStart <= o.endSec + snapThreshSec && rawEnd > o.endSec) {
        const dist = Math.abs(rawStart - o.endSec);
        if (!bestDock || dist < bestDock.score) {
          const ns = r2(o.endSec);
          bestDock = {
            startSec: ns,
            endSec: r2(ns + origDur),
            snapLineSec: ns,
            score: dist,
            reason: "首尾贴合",
          };
        }
      }

      // Moving right/near onto neighbor's left edge (tail-to-head dock: clip.end === other.start)
      if (rawEnd >= o.startSec - snapThreshSec && rawEnd <= o.startSec + effBreak && rawStart < o.startSec) {
        const dist = Math.abs(rawEnd - o.startSec);
        const ns = r2(Math.max(0, o.startSec - origDur));
        if (Math.abs(ns + origDur - o.startSec) < 0.02 && (!bestDock || dist < bestDock.score)) {
          bestDock = {
            startSec: ns,
            endSec: r2(o.startSec),
            snapLineSec: r2(o.startSec),
            score: dist,
            reason: "首尾贴合",
          };
        }
      }
    }

    if (bestDock) {
      return {
        startSec: bestDock.startSec,
        endSec: bestDock.endSec,
        snapLineSec: bestDock.snapLineSec,
        snapReason: bestDock.reason,
        isSameTrackDock: true,
      };
    }
  } else if (mode === "resize-l") {
    let bestDock: { startSec: number; dist: number } | null = null;
    for (const o of sameTrackOthers) {
      if (o.endSec <= origEnd - minDur + 0.001) {
        const otherDur = Math.max(0.05, o.endSec - o.startSec);
        const effBreak = Math.min(detentBreakSec, Math.max(snapThreshSec, otherDur * 0.45));
        if (rawStart >= o.endSec - effBreak && rawStart <= o.endSec + snapThreshSec) {
          const dist = Math.abs(rawStart - o.endSec);
          if (!bestDock || dist < bestDock.dist) {
            bestDock = { startSec: r2(Math.min(origEnd - minDur, o.endSec)), dist };
          }
        }
      }
    }
    if (bestDock) {
      return {
        startSec: bestDock.startSec,
        endSec: r2(origEnd),
        snapLineSec: bestDock.startSec,
        snapReason: "首尾贴合",
        isSameTrackDock: true,
      };
    }
  } else if (mode === "resize-r") {
    let bestDock: { endSec: number; dist: number } | null = null;
    for (const o of sameTrackOthers) {
      if (o.startSec >= origStart + minDur - 0.001) {
        const otherDur = Math.max(0.05, o.endSec - o.startSec);
        const effBreak = Math.min(detentBreakSec, Math.max(snapThreshSec, otherDur * 0.45));
        if (rawEnd >= o.startSec - snapThreshSec && rawEnd <= o.startSec + effBreak) {
          const dist = Math.abs(rawEnd - o.startSec);
          if (!bestDock || dist < bestDock.dist) {
            bestDock = { endSec: r2(Math.max(origStart + minDur, o.startSec)), dist };
          }
        }
      }
    }
    if (bestDock) {
      return {
        startSec: r2(origStart),
        endSec: bestDock.endSec,
        snapLineSec: bestDock.endSec,
        snapReason: "首尾贴合",
        isSameTrackDock: true,
      };
    }
  }

  // General multi-target magnetic snapping (all tracks' edges, playhead, beat markers, 0s)
  const targets: Array<{ sec: number; reason: string; weight: number }> = [
    { sec: 0, reason: "起点", weight: 0.9 },
    { sec: r2(playheadSec), reason: "播放头", weight: 0.85 },
  ];
  for (const bm of beatMarkers) {
    targets.push({ sec: r2(bm), reason: "卡点", weight: 0.95 });
  }
  for (const o of others) {
    const isSame = o.trackId === targetTrackId;
    const reason = isSame ? "同轨对齐" : "跨轨对齐";
    const weight = isSame ? 0.75 : 1.0;
    targets.push({ sec: r2(o.startSec), reason, weight });
    targets.push({ sec: r2(o.endSec), reason, weight });
  }

  if (mode === "move") {
    let best: { startSec: number; endSec: number; snapLineSec: number; reason: string; weightedDist: number } | null =
      null;
    for (const t of targets) {
      const dStart = Math.abs(rawStart - t.sec);
      if (dStart <= snapThreshSec) {
        const wd = dStart * t.weight;
        if (!best || wd < best.weightedDist) {
          best = {
            startSec: r2(t.sec),
            endSec: r2(t.sec + origDur),
            snapLineSec: r2(t.sec),
            reason: t.reason,
            weightedDist: wd,
          };
        }
      }
      const dEnd = Math.abs(rawEnd - t.sec);
      if (dEnd <= snapThreshSec && t.sec >= origDur - 0.001) {
        const wd = dEnd * t.weight;
        if (!best || wd < best.weightedDist) {
          const ns = r2(Math.max(0, t.sec - origDur));
          best = {
            startSec: ns,
            endSec: r2(t.sec),
            snapLineSec: r2(t.sec),
            reason: t.reason,
            weightedDist: wd,
          };
        }
      }
    }
    if (best) {
      return {
        startSec: best.startSec,
        endSec: best.endSec,
        snapLineSec: best.snapLineSec,
        snapReason: best.reason,
        isSameTrackDock: false,
      };
    }
    const ns = r2(rawStart);
    return { startSec: ns, endSec: r2(ns + origDur), snapLineSec: null, snapReason: "", isSameTrackDock: false };
  }

  if (mode === "resize-l") {
    let best: { sec: number; reason: string; weightedDist: number } | null = null;
    for (const t of targets) {
      if (t.sec > origEnd - minDur + 0.001) continue;
      const d = Math.abs(rawStart - t.sec);
      if (d <= snapThreshSec) {
        const wd = d * t.weight;
        if (!best || wd < best.weightedDist) {
          best = { sec: t.sec, reason: t.reason, weightedDist: wd };
        }
      }
    }
    if (best) {
      return {
        startSec: r2(best.sec),
        endSec: r2(origEnd),
        snapLineSec: r2(best.sec),
        snapReason: best.reason,
        isSameTrackDock: false,
      };
    }
    return {
      startSec: r2(Math.min(origEnd - minDur, rawStart)),
      endSec: r2(origEnd),
      snapLineSec: null,
      snapReason: "",
      isSameTrackDock: false,
    };
  }

  // resize-r
  let best: { sec: number; reason: string; weightedDist: number } | null = null;
  for (const t of targets) {
    if (t.sec < origStart + minDur - 0.001) continue;
    const d = Math.abs(rawEnd - t.sec);
    if (d <= snapThreshSec) {
      const wd = d * t.weight;
      if (!best || wd < best.weightedDist) {
        best = { sec: t.sec, reason: t.reason, weightedDist: wd };
      }
    }
  }
  if (best) {
    return {
      startSec: r2(origStart),
      endSec: r2(best.sec),
      snapLineSec: r2(best.sec),
      snapReason: best.reason,
      isSameTrackDock: false,
    };
  }
  return {
    startSec: r2(origStart),
    endSec: r2(Math.max(origStart + minDur, rawEnd)),
    snapLineSec: null,
    snapReason: "",
    isSameTrackDock: false,
  };
}
