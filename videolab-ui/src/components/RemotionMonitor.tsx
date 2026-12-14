import React, { useEffect, useRef } from "react";
import { Player, type PlayerRef } from "@remotion/player";
import { VideoLabShow } from "@studio/videolab/VideoLabShow";
import type { VideoLabStoryboardProps } from "@studio/videolab/types";

interface ErrorBoundaryState {
  hasError: boolean;
  message: string;
}

class MonitorErrorBoundary extends React.Component<
  { children: React.ReactNode; fallback: React.ReactNode },
  ErrorBoundaryState
> {
  constructor(props: { children: React.ReactNode; fallback: React.ReactNode }) {
    super(props);
    this.state = { hasError: false, message: "" };
  }

  static getDerivedStateFromError(err: Error): ErrorBoundaryState {
    return { hasError: true, message: String(err?.message || err) };
  }

  componentDidUpdate(prevProps: { children: React.ReactNode }) {
    if (this.state.hasError && prevProps.children !== this.props.children) {
      this.setState({ hasError: false, message: "" });
    }
  }

  render() {
    if (this.state.hasError) {
      return this.props.fallback;
    }
    return this.props.children;
  }
}

export interface RemotionMonitorProps {
  storyboard: VideoLabStoryboardProps;
  playheadSec: number;
  isPlaying: boolean;
  isActive: boolean;
  onFrameSecChange: (sec: number) => void;
  onPlayingChange?: (playing: boolean) => void;
}

export const RemotionMonitor: React.FC<RemotionMonitorProps> = ({
  storyboard,
  playheadSec,
  isPlaying,
  isActive,
  onFrameSecChange,
  onPlayingChange,
}) => {
  const playerRef = useRef<PlayerRef | null>(null);
  const fps = Math.max(1, Math.round(storyboard.fps || 30));
  const durationInFrames = Math.max(
    fps,
    Math.round(Math.max(1, storyboard.duration_sec || 4) * fps)
  );
  const compW = Math.max(360, Math.round(storyboard.width || 1920));
  const compH = Math.max(360, Math.round(storyboard.height || 1080));

  const lastReportedFrameRef = useRef<number>(-1);
  const isPlayingRef = useRef<boolean>(isPlaying);
  isPlayingRef.current = isPlaying;

  // Listen to Remotion Player's native clock during playback so timeline playhead + A1/A2/A3 stay locked in sync
  useEffect(() => {
    const player = playerRef.current;
    if (!player) return;
    const onFrameUpdate = (e: { detail: { frame: number } }) => {
      if (!isPlayingRef.current) return;
      const f = e.detail.frame;
      if (f !== lastReportedFrameRef.current) {
        lastReportedFrameRef.current = f;
        onFrameSecChange(Number((f / fps).toFixed(3)));
      }
    };
    const onPause = () => {
      if (isPlayingRef.current && onPlayingChange) {
        onPlayingChange(false);
      }
    };
    player.addEventListener("frameupdate", onFrameUpdate);
    player.addEventListener("pause", onPause);
    return () => {
      player.removeEventListener("frameupdate", onFrameUpdate);
      player.removeEventListener("pause", onPause);
    };
  }, [fps, onFrameSecChange, onPlayingChange, compW, compH, durationInFrames]);

  // Sync play / pause state cleanly
  useEffect(() => {
    const player = playerRef.current;
    if (!player) return;
    if (isPlaying && isActive) {
      const target = Math.max(0, Math.min(durationInFrames - 1, Math.round(playheadSec * fps)));
      const cur = player.getCurrentFrame();
      if (Math.abs(cur - target) > 3) {
        player.seekTo(target);
      }
      player.play();
    } else {
      player.pause();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isPlaying, isActive]);

  // Seek exact frame immediately when paused / scrubbing / clicking clips or beat markers
  useEffect(() => {
    const player = playerRef.current;
    if (!player) return;
    const target = Math.max(0, Math.min(durationInFrames - 1, Math.round(playheadSec * fps)));
    if (!isPlaying || !isActive) {
      if (player.getCurrentFrame() !== target) {
        lastReportedFrameRef.current = target;
        player.seekTo(target);
      }
    } else if (Math.abs(target - lastReportedFrameRef.current) > 4) {
      // User clicked/scrubbed while playing -> jump player immediately
      lastReportedFrameRef.current = target;
      player.seekTo(target);
    }
  }, [playheadSec, fps, durationInFrames, isPlaying, isActive]);

  return (
    <MonitorErrorBoundary
      fallback={
        <div className="w-full h-full flex items-center justify-center bg-slate-950 text-xs text-slate-400 p-4 text-center">
          Remotion 实时合成监视器初始化中…
        </div>
      }
    >
      <div className="w-full h-full relative overflow-hidden">
        <Player
          ref={playerRef}
          component={VideoLabShow}
          inputProps={storyboard}
          durationInFrames={durationInFrames}
          fps={fps}
          compositionWidth={compW}
          compositionHeight={compH}
          style={{ width: "100%", height: "100%" }}
          controls={false}
          loop
          clickToPlay={false}
          acknowledgeRemotionLicense
        />
      </div>
    </MonitorErrorBoundary>
  );
};
