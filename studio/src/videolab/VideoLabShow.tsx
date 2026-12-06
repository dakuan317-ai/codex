import React from "react";
import { AbsoluteFill, Audio, staticFile, useCurrentFrame, useVideoConfig } from "remotion";
import { BehindHeadTitle } from "../components/BehindHeadTitle";
import { BilingualSubtitle } from "../components/BilingualSubtitle";
import { BrollStage } from "../components/BrollStage";
import { ChecklistCard } from "../components/ChecklistCard";
import { CutDeskHud } from "../components/CutDeskHud";
import { DiagramFlow } from "../components/DiagramFlow";
import { NotifyStack } from "../components/NotifyStack";
import { OpenerWall } from "../components/OpenerWall";
import { PromptCard } from "../components/PromptCard";
import { SpeakerLayer } from "../components/SpeakerLayer";
import { StatCounter } from "../components/StatCounter";
import { TimelineCard } from "../components/TimelineCard";
import { ChapterImpact } from "./components/ChapterImpact";
import { ChartReveal } from "./components/ChartReveal";
import { ChatBubbleFlow } from "./components/ChatBubbleFlow";
import { CodeDiffTerminal } from "./components/CodeDiffTerminal";
import { HalftoneStickerOverlay } from "./components/HalftoneStickerOverlay";
import { Kinetic20Wall } from "./components/Kinetic20Wall";
import { MagazineCollage } from "./components/MagazineCollage";
import { OutroCta } from "./components/OutroCta";
import { ShaderBackdrop } from "./components/ShaderBackdrop";
import { SpotlightFocus } from "./components/SpotlightFocus";
import { TornPaperGallery } from "./components/TornPaperGallery";
import { TransitionWrapper } from "./components/TransitionWrapper";
import { VsSplitCard } from "./components/VsSplitCard";
import { VideoLabScene, VideoLabStoryboardProps } from "./types";

const VideoLabStage: React.FC<{
  scene: VideoLabScene;
  startFrame: number;
  props: VideoLabStoryboardProps;
}> = ({ scene, startFrame, props }) => {
  const { width, height, fps } = useVideoConfig();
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

  if (scene.type === "chapter_impact") {
    return (
      <ChapterImpact
        chapterNum={d.chapter_num || "01"}
        chapterTitle={d.chapter_title || scene.title}
        kicker={d.kicker || "CHAPTER"}
        startFrame={startFrame}
        theme={props.theme}
      />
    );
  }

  if (scene.type === "halftone_sticker") {
    return (
      <HalftoneStickerOverlay
        stickerSrc={props.sticker_src}
        label={d.sticker_label || scene.trigger_word || scene.title}
        callout={d.callout || scene.subtitle}
        anchor={d.anchor || "chest_right"}
        startFrame={startFrame}
        theme={props.theme}
      />
    );
  }

  const isSplitLayout = scene.speaker_layout === "split";
  const TALL_PORTRAIT_CARDS = new Set([
    "torn_paper_gallery",
    "spotlight_focus",
    "chat_bubble_flow",
    "checklist",
    "notify_stack",
    "timeline",
    "diagram_flow",
    "code_diff_terminal",
    "outro_cta",
    "chart_reveal",
  ]);
  const portraitSplitScale = isPortrait && isSplitLayout && TALL_PORTRAIT_CARDS.has(scene.type) ? 0.8 : 1;

  const stageStyle: React.CSSProperties = isPortrait
    ? isSplitLayout
      ? {
          // True 9:16 50/50 split: top half dedicated to high-impact visual card / B-roll (strictly clipped above gold divider)
          position: "absolute",
          top: 145,
          left: 32,
          right: 32,
          height: 765,
          overflow: "hidden",
          display: "flex",
          alignItems: "center",
          justifyContent: "center",
        }
      : {
          position: "absolute",
          top: 175,
          left: 38,
          right: 38,
          height: 860,
          overflow: "hidden",
          display: "flex",
          alignItems: "center",
          justifyContent: "center",
        }
    : isSplitLayout
      ? {
          position: "absolute",
          top: 96,
          bottom: 135,
          left: 800,
          right: 52,
          overflow: "hidden",
          display: "flex",
          alignItems: "center",
          justifyContent: "center",
        }
      : {
          position: "absolute",
          top: 105,
          bottom: 165,
          left: scene.speaker_layout === "hidden" ? 80 : 410,
          right: 72,
          overflow: "hidden",
          display: "flex",
          alignItems: "center",
          justifyContent: "center",
        };

  let card: React.ReactNode = null;
  switch (scene.type) {
    case "magazine_collage":
      card = (
        <MagazineCollage
          headline={d.headline || scene.title}
          body={d.body || scene.subtitle}
          stamp={d.stamp || scene.trigger_word}
          issueLabel={d.issue_label}
          badgeLabel={d.badge_label}
          paperTilt={d.paper_tilt ?? -2.2}
          triggerTime={scene.trigger_time}
          startSec={scene.start}
          theme={props.theme}
        />
      );
      break;
    case "vs_split":
      card = (
        <VsSplitCard
          title={scene.title}
          leftTitle={d.left_title || "常见痛点"}
          leftDesc={d.left_desc || scene.subtitle}
          rightTitle={d.right_title || scene.trigger_word || "核心解法"}
          rightDesc={d.right_desc || scene.title}
          vsText={d.vs_text || "VS"}
          startFrame={startFrame}
          theme={props.theme}
        />
      );
      break;
    case "kinetic_wall":
      card = (
        <Kinetic20Wall
          cols={d.cols || 4}
          rows={d.rows || 3}
          zoomIndex={d.zoom_index ?? 4}
          label={d.label || scene.title}
          startFrame={startFrame}
          theme={props.theme}
        />
      );
      break;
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
          value={Number(d.value ?? 60)}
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
          mediaDurationSec={typeof d.media_duration_sec === "number" ? d.media_duration_sec : undefined}
          caption={d.caption || scene.title}
          query={d.query}
          theme={props.theme}
          startFrame={startFrame}
        />
      );
      break;
    case "spotlight_focus":
      card = (
        <SpotlightFocus
          kicker={d.kicker || scene.badge}
          focusText={d.focus_text || scene.title}
          subPoints={d.sub_points || []}
          startFrame={startFrame}
          theme={props.theme}
        />
      );
      break;
    case "code_diff_terminal":
      card = (
        <CodeDiffTerminal
          title={scene.title}
          filename={d.filename}
          before={d.before}
          after={d.after}
          status={d.status}
          startFrame={startFrame}
          theme={props.theme}
        />
      );
      break;
    case "chart_reveal":
      card = (
        <ChartReveal
          title={scene.title}
          bars={d.bars}
          unit={d.unit}
          highlightLabel={d.highlight_label}
          startFrame={startFrame}
          theme={props.theme}
        />
      );
      break;
    case "chat_bubble_flow":
      card = (
        <ChatBubbleFlow
          title={scene.title}
          messages={d.messages}
          startFrame={startFrame}
          theme={props.theme}
        />
      );
      break;
    case "torn_paper_gallery":
      card = (
        <TornPaperGallery
          title={scene.title}
          cards={d.cards}
          startFrame={startFrame}
          theme={props.theme}
        />
      );
      break;
    case "outro_cta":
      card = (
        <OutroCta
          title={scene.title}
          subtitle={scene.subtitle}
          ctaMain={d.cta_main}
          tags={d.tags}
          handle={d.handle}
          startFrame={startFrame}
          theme={props.theme}
        />
      );
      break;
  }

  const durationFrames = Math.max(1, Math.round((scene.end - scene.start) * fps));
  const renderedCard =
    portraitSplitScale < 1 ? (
      <div
        style={{
          width: `${Math.round(100 / portraitSplitScale)}%`,
          display: "flex",
          alignItems: "center",
          justifyContent: "center",
          transform: `scale(${portraitSplitScale})`,
          transformOrigin: "center center",
        }}
      >
        {card}
      </div>
    ) : (
      card
    );

  return (
    <div style={stageStyle}>
      <TransitionWrapper
        kind={scene.transition_in || "zoom_punch"}
        startFrame={startFrame}
        durationFrames={durationFrames}
      >
        {renderedCard}
      </TransitionWrapper>
    </div>
  );
};

export const VideoLabShow: React.FC<VideoLabStoryboardProps> = (props) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const t = frame / fps;

  const activeIdx = props.scenes.findIndex((s) => t >= s.start && t < s.end);
  const resolvedIdx = activeIdx >= 0 ? activeIdx : Math.max(0, props.scenes.length - 1);
  const activeScene = props.scenes[resolvedIdx];
  const prevScene = resolvedIdx > 0 ? props.scenes[resolvedIdx - 1] : null;

  const activeStartFrame = activeScene ? Math.round(activeScene.start * fps) : 0;
  const prevStartFrame = prevScene ? Math.round(prevScene.start * fps) : 0;
  const localSceneFrames = Math.max(0, frame - activeStartFrame);

  const isFullBehindHead =
    activeScene?.type === "behind_head" && activeScene.speaker_layout === "fullscreen";
  const isFullChapter = activeScene?.type === "chapter_impact";
  const resolvedLayout = activeScene?.speaker_layout || "pip_bottom_left";
  const punchInBeat = Boolean(activeScene?.data?.punch_in || activeScene?.data?.seam_cover);

  // True 6-frame physical cross-overlap transition (prevScene fades/glides out behind incoming activeScene)
  const overlapFrames = 6;
  const transKind = activeScene?.transition_in || "zoom_punch";
  const showCrossOverlap =
    Boolean(prevScene) &&
    transKind !== "cut" &&
    !isFullChapter &&
    prevScene?.type !== "chapter_impact" &&
    localSceneFrames >= 0 &&
    localSceneFrames < overlapFrames;
  const prevOutProgress = showCrossOverlap ? localSceneFrames / overlapFrames : 1;

  // 4-frame diagonal cinematic light sweep on scene change
  const showLightSweep =
    resolvedIdx > 0 && transKind !== "cut" && localSceneFrames >= 0 && localSceneFrames < 5;
  const sweepPct = showLightSweep ? -35 + (localSceneFrames / 4) * 170 : 140;

  // Beat-synced 4-frame damped camera micro-shake + 6% accent impact flash on heavy SFX beats
  const HEAVY_SFX = new Set(["slam", "boom_sub", "stamp_thud", "glitch"]);
  const hasHeavyBeat = Boolean(activeScene && HEAVY_SFX.has(activeScene.sfx));
  const beatFrame =
    activeScene && activeScene.trigger_time && activeScene.trigger_time > activeScene.start
      ? Math.round(activeScene.trigger_time * fps)
      : activeStartFrame;
  const beatDelta = frame - beatFrame;
  const inBeatShake = hasHeavyBeat && beatDelta >= 0 && beatDelta < 4;
  const shakeDecay = inBeatShake ? 1 - beatDelta / 4 : 0;
  const shakeX = inBeatShake ? (beatDelta % 2 === 0 ? 1 : -1) * 2.6 * shakeDecay : 0;
  const shakeY = inBeatShake ? (beatDelta % 2 === 0 ? -1.4 : 1.4) * shakeDecay : 0;
  const flashOpacity = inBeatShake ? 0.065 * shakeDecay : 0;

  return (
    <AbsoluteFill style={{ backgroundColor: props.theme.bg_primary }}>
      {props.audio_src && <Audio src={staticFile(props.audio_src)} />}

      <AbsoluteFill
        style={{
          transform: inBeatShake ? `translate3d(${shakeX}px, ${shakeY}px, 0)` : undefined,
        }}
      >
        {/* Layer 1: Adaptive Style Backdrop (Halftone / Aurora / SVG Film Grain / Vignette) */}
        <ShaderBackdrop theme={props.theme} />

        {/* Layer 2: Alpha behind-head text behind fullscreen speaker */}
        {isFullBehindHead && props.speaker_has_alpha && activeScene && (
          <VideoLabStage scene={activeScene} startFrame={activeStartFrame} props={props} />
        )}

        {/* Layer 2b: Fullscreen Speaker */}
        {!isFullChapter && resolvedLayout === "fullscreen" && (
          <SpeakerLayer
            src={props.speaker_src}
            layout="fullscreen"
            hasAlpha={props.speaker_has_alpha}
            theme={props.theme}
            sceneStartFrame={activeStartFrame}
            punchIn={punchInBeat}
            triggerTime={activeScene?.trigger_time}
          />
        )}

        {/* Layer 3a: Outgoing previous scene during 6-frame cross-overlap window */}
        {showCrossOverlap && prevScene && (
          <AbsoluteFill
            style={{
              opacity: Math.max(0, 1 - prevOutProgress),
              transform: `scale(${1 - prevOutProgress * 0.04}) translateX(${-prevOutProgress * 28}px)`,
              pointerEvents: "none",
            }}
          >
            <VideoLabStage scene={prevScene} startFrame={prevStartFrame} props={props} />
          </AbsoluteFill>
        )}

        {/* Layer 3b: Active Scene Stage */}
        {activeScene && (!isFullBehindHead || !props.speaker_has_alpha) && (
          <VideoLabStage scene={activeScene} startFrame={activeStartFrame} props={props} />
        )}

        {/* Layer 4: Split or PIP Speaker on top of non-fullscreen stages */}
        {!isFullChapter && resolvedLayout !== "fullscreen" && resolvedLayout !== "hidden" && (
          <SpeakerLayer
            src={props.speaker_src}
            layout={resolvedLayout}
            hasAlpha={props.speaker_has_alpha}
            theme={props.theme}
            sceneStartFrame={activeStartFrame}
            punchIn={punchInBeat}
            triggerTime={activeScene?.trigger_time}
          />
        )}

        {/* Layer 4b: Subtle 4-frame diagonal light sweep on scene transition */}
        {showLightSweep && (
          <AbsoluteFill
            style={{
              pointerEvents: "none",
              background: `linear-gradient(115deg, transparent ${sweepPct - 18}%, ${props.theme.accent}28 ${sweepPct}%, transparent ${sweepPct + 18}%)`,
              mixBlendMode: "screen",
            }}
          />
        )}

        {/* Layer 4c: Beat-synced 4-frame accent impact flash */}
        {flashOpacity > 0.002 && (
          <AbsoluteFill
            style={{
              pointerEvents: "none",
              backgroundColor: props.theme.accent,
              opacity: flashOpacity,
              mixBlendMode: "screen",
            }}
          />
        )}

        {/* Layer 5: HUD & Chapter Progress */}
        {!isFullChapter && <CutDeskHud theme={props.theme} chapters={props.chapters} />}

        {/* Layer 6: Kinetic Word-Pop Highlighted Subtitles (Safe-Zone Aware) */}
        {!isFullChapter && <BilingualSubtitle subtitles={props.subtitles} theme={props.theme} />}
      </AbsoluteFill>
    </AbsoluteFill>
  );
};
