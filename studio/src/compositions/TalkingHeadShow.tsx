import React from "react";
import { AbsoluteFill, Audio, Sequence, staticFile, useCurrentFrame, useVideoConfig } from "remotion";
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

const SceneStage: React.FC<{
  scene: SceneBlock;
  startFrame: number;
  props: StoryboardProps;
}> = ({ scene, startFrame, props }) => {
  const { width, height } = useVideoConfig();
  const isPortrait = height > width;
  const d = scene.data || {};

  if (scene.type === "opener_wall") {
    return (
      <OpenerWall
        title={scene.title}
        subtitle={scene.subtitle}
        cards={d.cards || []}
        sticker={d.sticker}
        theme={props.theme}
        startFrame={startFrame}
      />
    );
  }

  if (scene.type === "behind_head") {
    return (
      <BehindHeadTitle
        bigText={d.big_text || scene.title}
        kicker={d.kicker || scene.badge}
        theme={props.theme}
        startFrame={startFrame}
        hasAlpha={props.speaker_has_alpha}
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
          caption={d.caption || scene.title}
          query={d.query}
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

  const activeScene =
    props.scenes.find((s) => t >= s.start && t < s.end) ||
    props.scenes[props.scenes.length - 1];

  const activeStartFrame = activeScene ? Math.round(activeScene.start * fps) : 0;
  const isFullBehindHead =
    activeScene?.type === "behind_head" && activeScene.speaker_layout === "fullscreen";

  return (
    <AbsoluteFill style={{ backgroundColor: props.theme.bg_primary }}>
      {/* Master mixed audio (voice + SFX + ducked BGM) */}
      {props.audio_src && <Audio src={staticFile(props.audio_src)} />}

      {/* Layer 1: Dynamic Hex Grid Backdrop */}
      <HexGridBackground theme={props.theme} />

      {/* Layer 2: When fullscreen speaker, render speaker behind foreground/behind-head layer (or alpha behind_head) */}
      {isFullBehindHead && props.speaker_has_alpha && activeScene && (
        <SceneStage scene={activeScene} startFrame={activeStartFrame} props={props} />
      )}

      {activeScene?.speaker_layout === "fullscreen" && (
        <SpeakerLayer
          src={props.speaker_src}
          layout="fullscreen"
          hasAlpha={props.speaker_has_alpha}
          theme={props.theme}
          sceneStartFrame={activeStartFrame}
        />
      )}

      {/* Layer 3: Scene cards / Opener wall / safe-zone behind-head text */}
      {activeScene && (!isFullBehindHead || !props.speaker_has_alpha) && (
        <SceneStage scene={activeScene} startFrame={activeStartFrame} props={props} />
      )}

      {/* Layer 4: PIP speaker sits ON TOP of SceneStage so scrims/cards never dim the speaker */}
      {activeScene?.speaker_layout !== "fullscreen" && (
        <SpeakerLayer
          src={props.speaker_src}
          layout={activeScene?.speaker_layout || "pip_bottom_left"}
          hasAlpha={props.speaker_has_alpha}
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
