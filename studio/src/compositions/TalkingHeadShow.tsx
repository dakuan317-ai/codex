import React from "react";
import { AbsoluteFill, Audio, useCurrentFrame, useVideoConfig } from "remotion";
import { BehindHeadTitle } from "../components/BehindHeadTitle";
import { BilingualSubtitle } from "../components/BilingualSubtitle";
import { BrollStage } from "../components/BrollStage";
import { ChecklistCard } from "../components/ChecklistCard";
import { CutDeskHud } from "../components/CutDeskHud";
import { DiagramFlow } from "../components/DiagramFlow";
import { HexGridBackground } from "../components/HexGridBackground";
import { NotifyStack } from "../components/NotifyStack";
import { OpenerWall } from "../components/OpenerWall";
import { PromptCard } from "../components/PromptCard";
import { SpeakerLayer } from "../components/SpeakerLayer";
import { StatCounter } from "../components/StatCounter";
import { TimelineCard } from "../components/TimelineCard";
import { SceneBlock, StoryboardProps } from "../types";
import { findActiveSceneIndex, resolveMediaSrc } from "../utils/media";

const SceneStage: React.FC<{
  scene: SceneBlock;
  startFrame: number;
  props: StoryboardProps;
}> = ({ scene, startFrame, props }) => {
  const { width, height } = useVideoConfig();
  const isPortrait = height > width;
  const d = scene.data || {};
  const stickerText = String(scene.sticker_text || d.sticker_text || "").trim();

  if (scene.type === "opener_wall") {
    return (
      <OpenerWall
        title={scene.title}
        subtitle={scene.subtitle}
        cards={d.cards || []}
        sticker={stickerText || d.sticker}
        theme={props.theme}
        startFrame={startFrame}
      />
    );
  }

  if (scene.type === "behind_head") {
    const bigText =
      String(d.backdrop_word || d.big_text || scene.backdrop_word || scene.title || "").trim() ||
      "KEY INSIGHT";
    return (
      <BehindHeadTitle
        bigText={bigText}
        kicker={d.kicker || scene.badge}
        theme={props.theme}
        startFrame={startFrame}
        hasAlpha={Boolean(props.speaker_has_alpha)}
      />
    );
  }

  // Center-right safe stage for 16:9, upper-middle safe stage for 9:16
  const stageStyle: React.CSSProperties = isPortrait
    ? {
        position: "absolute",
        top: 190,
        left: 48,
        right: 48,
        height: 980,
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
      }
    : {
        position: "absolute",
        top: 110,
        bottom: 165,
        left: 410,
        right: 76,
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
      };

  let card: React.ReactNode = null;
  switch (scene.type) {
    case "checklist":
      card = (
        <ChecklistCard
          title={scene.title}
          badge={scene.badge}
          items={d.items || []}
          theme={props.theme}
          startFrame={startFrame}
        />
      );
      break;
    case "timeline":
      card = (
        <TimelineCard
          title={scene.title}
          tracks={d.tracks || []}
          callout={d.callout}
          durationSec={Math.max(1, Number(d.duration_sec) || scene.end - scene.start)}
          theme={props.theme}
          startFrame={startFrame}
        />
      );
      break;
    case "prompt_box":
      card = (
        <PromptCard
          header={d.header || scene.title}
          prompt={d.prompt || scene.subtitle}
          theme={props.theme}
          startFrame={startFrame}
        />
      );
      break;
    case "stat_counter":
      card = (
        <StatCounter
          value={Number(d.value ?? 100)}
          suffix={d.suffix ?? "+"}
          unit={d.unit ?? ""}
          kicker={d.kicker || scene.badge}
          subtitle={scene.subtitle}
          theme={props.theme}
          startFrame={startFrame}
        />
      );
      break;
    case "diagram_flow":
      card = (
        <DiagramFlow
          title={scene.title}
          nodes={d.nodes || []}
          center={d.center}
          theme={props.theme}
          startFrame={startFrame}
        />
      );
      break;
    case "notify_stack":
      card = (
        <NotifyStack
          items={d.items || []}
          theme={props.theme}
          startFrame={startFrame}
        />
      );
      break;
    case "broll_stage":
      card = (
        <BrollStage
          mediaSrc={d.media_src}
          mediaDurationSec={
            typeof d.media_duration_sec === "number" ? d.media_duration_sec : undefined
          }
          caption={d.caption || scene.title}
          query={d.query || d.broll_query}
          displayStyle={d.display_style}
          badgeText={d.badge_text}
          focusX={typeof d.focus_x === "number" ? d.focus_x : 50}
          focusY={typeof d.focus_y === "number" ? d.focus_y : 45}
          theme={props.theme}
          startFrame={startFrame}
        />
      );
      break;
  }

  return <div style={stageStyle}>{card}</div>;
};

export const TalkingHeadShow: React.FC<StoryboardProps> = (props) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const t = frame / fps;

  const resolvedIdx = findActiveSceneIndex(props.scenes, t);
  const activeScene = resolvedIdx >= 0 ? props.scenes[resolvedIdx] : undefined;

  const activeStartFrame = activeScene ? Math.round(activeScene.start * fps) : 0;
  const realAlpha = Boolean(props.speaker_has_alpha);
  const isFullBehindHead =
    activeScene?.type === "behind_head" && activeScene.speaker_layout === "fullscreen";
  const audioUrl = resolveMediaSrc(props.audio_src);

  return (
    <AbsoluteFill style={{ backgroundColor: props.theme.bg_primary }}>
      {/* Master mixed audio (voice + SFX + ducked BGM) */}
      {audioUrl && <Audio src={audioUrl} />}

      {/* Layer 1: Dynamic Hex Grid Backdrop */}
      <HexGridBackground theme={props.theme} />

      {/* Layer 2: When fullscreen speaker, render speaker behind foreground/behind-head layer (or alpha behind_head) */}
      {isFullBehindHead && realAlpha && activeScene && (
        <SceneStage scene={activeScene} startFrame={activeStartFrame} props={props} />
      )}

      {activeScene?.speaker_layout === "fullscreen" && (
        <SpeakerLayer
          src={props.speaker_src}
          layout="fullscreen"
          hasAlpha={realAlpha}
          theme={props.theme}
          sceneStartFrame={activeStartFrame}
        />
      )}

      {/* Layer 3: Scene cards / Opener wall / safe-zone behind-head text */}
      {activeScene && (!isFullBehindHead || !realAlpha) && (
        <SceneStage scene={activeScene} startFrame={activeStartFrame} props={props} />
      )}

      {/* Layer 4: PIP speaker sits ON TOP of SceneStage so scrims/cards never dim the speaker */}
      {activeScene?.speaker_layout !== "fullscreen" && (
        <SpeakerLayer
          src={props.speaker_src}
          layout={activeScene?.speaker_layout || "pip_bottom_left"}
          hasAlpha={realAlpha}
          theme={props.theme}
          sceneStartFrame={activeStartFrame}
        />
      )}

      {/* Layer 5: Cut Desk HUD & Top Chapter Progress Bar */}
      <CutDeskHud theme={props.theme} chapters={props.chapters} />

      {/* Layer 6: Bottom Bilingual Highlighted Subtitles */}
      <BilingualSubtitle subtitles={props.subtitles} theme={props.theme} />
    </AbsoluteFill>
  );
};
