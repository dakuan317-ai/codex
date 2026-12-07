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
import { SpeakerCamera, SpeakerLayer } from "../components/SpeakerLayer";
import { StatCounter } from "../components/StatCounter";
import { TimelineCard } from "../components/TimelineCard";
import { ChapterImpact } from "./components/ChapterImpact";
import { ChartReveal } from "./components/ChartReveal";
import { ChatBubbleFlow } from "./components/ChatBubbleFlow";
import { CleanTalkOverlay } from "./components/CleanTalkOverlay";
import { CodeDiffTerminal } from "./components/CodeDiffTerminal";
import { HalftoneStickerOverlay } from "./components/HalftoneStickerOverlay";
import { Kinetic20Wall } from "./components/Kinetic20Wall";
import { MagazineCollage } from "./components/MagazineCollage";
import { OutroCta } from "./components/OutroCta";
import { ShaderBackdrop } from "./components/ShaderBackdrop";
import { SpotlightFocus } from "./components/SpotlightFocus";
import { TornPaperGallery } from "./components/TornPaperGallery";
import { TypewriterBoard } from "./components/TypewriterBoard";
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

  if (scene.type === "clean_talk") {
    return (
      <CleanTalkOverlay
        keyword={d.keyword || scene.trigger_word || ""}
        kicker={d.kicker || ""}
        anchor={d.anchor === "top_left" ? "top_left" : "top_right"}
        triggerTime={scene.trigger_time}
        startSec={scene.start}
        theme={props.theme}
      />
    );
  }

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
        bigText={d.big_text || scene.trigger_word || scene.title}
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
    "typewriter_board",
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
    case "typewriter_board":
      card = (
        <TypewriterBoard
          header={d.header}
          lines={Array.isArray(d.lines) ? d.lines : [scene.title, scene.subtitle].filter(Boolean)}
          highlight={d.highlight || scene.trigger_word}
          footer={d.footer}
          startFrame={startFrame}
          theme={props.theme}
        />
      );
      break;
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
          query={d.query || d.broll_query || scene.title}
          displayStyle={d.display_style || "tech_window"}
          badgeText={d.badge_text}
          focusX={typeof d.focus_x === "number" ? d.focus_x : 50}
          focusY={typeof d.focus_y === "number" ? d.focus_y : 45}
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

const sceneToCamera = (sc: VideoLabScene | null, hasAlpha: boolean): SpeakerCamera | null => {
  if (!sc) return null;
  const layout = sc.speaker_layout || "fullscreen";
  const shape =
    sc.speaker_shape ||
    (hasAlpha && layout !== "split"
      ? "cutout"
      : layout === "fullscreen"
        ? "full"
        : layout === "pip_bottom_left" || layout === "pip_bottom_center"
          ? "rounded"
          : "full");
  return {
    x: typeof sc.speaker_x === "number" ? sc.speaker_x : layout === "pip_bottom_left" ? 24 : 50,
    y: typeof sc.speaker_y === "number" ? sc.speaker_y : layout === "pip_bottom_left" || layout === "pip_bottom_center" ? 75 : 50,
    scale: typeof sc.speaker_scale === "number" ? sc.speaker_scale : layout === "fullscreen" ? 1.0 : 0.38,
    shape,
    layout,
  };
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

  const isFullChapter = activeScene?.type === "chapter_impact";
  const isCleanTalk = activeScene?.type === "clean_talk";
  const resolvedLayout = activeScene?.speaker_layout || "fullscreen";
  const resolvedShape = activeScene?.speaker_shape || (props.speaker_has_alpha && resolvedLayout !== "split" ? "cutout" : resolvedLayout === "fullscreen" ? "full" : "rounded");
  const isCutoutForeground = Boolean(props.speaker_has_alpha || resolvedShape === "cutout") && resolvedLayout !== "hidden";
  const isFullscreenOpaqueSpeaker = !isCutoutForeground && resolvedLayout === "fullscreen" && resolvedShape === "full";
  const punchInBeat = Boolean(activeScene?.data?.punch_in || activeScene?.data?.seam_cover);

  const prevCamera = sceneToCamera(prevScene, props.speaker_has_alpha);

  // Clean 6-frame cross-overlap transition (skipped on clean_talk hard cuts for crisp editorial rhythm)
  const overlapFrames = 6;
  const transKind = activeScene?.transition_in || "cut";
  const showCrossOverlap =
    Boolean(prevScene) &&
    transKind !== "cut" &&
    !isFullChapter &&
    !isCleanTalk &&
    prevScene?.type !== "chapter_impact" &&
    prevScene?.type !== "clean_talk" &&
    localSceneFrames >= 0 &&
    localSceneFrames < overlapFrames;
  const prevOutProgress = showCrossOverlap ? localSceneFrames / overlapFrames : 1;

  // Restrained Devin Jatho organic exposure ease (only on impactful non-cut transitions, never spammy 39x yellow sweep!)
  const showExposureEase =
    resolvedIdx > 0 &&
    (transKind === "zoom_punch" || transKind === "slam") &&
    !isCleanTalk &&
    localSceneFrames >= 0 &&
    localSceneFrames < 6;
  const exposureOpacity = showExposureEase ? (1 - localSceneFrames / 5) * 0.14 : 0;

  // Restrained micro-shake strictly on major high-impact reveals (chapter_impact / vs_split / slam / boom_sub)
  const IMPACT_SCENES = new Set(["chapter_impact", "vs_split", "magazine_collage"]);
  const HEAVY_SFX = new Set(["slam", "boom_sub", "stamp_thud"]);
  const hasHeavyBeat = Boolean(
    activeScene &&
      IMPACT_SCENES.has(activeScene.type) &&
      HEAVY_SFX.has(activeScene.sfx)
  );
  const beatFrame =
    activeScene && activeScene.trigger_time && activeScene.trigger_time > activeScene.start
      ? Math.round(activeScene.trigger_time * fps)
      : activeStartFrame;
  const beatDelta = frame - beatFrame;
  const inBeatShake = hasHeavyBeat && beatDelta >= 0 && beatDelta < 4;
  const shakeDecay = inBeatShake ? 1 - beatDelta / 4 : 0;
  const shakeX = inBeatShake ? (beatDelta % 2 === 0 ? 1 : -1) * 2.2 * shakeDecay : 0;
  const shakeY = inBeatShake ? (beatDelta % 2 === 0 ? -1.2 : 1.2) * shakeDecay : 0;

  const speakerNode = !isFullChapter && resolvedLayout !== "hidden" ? (
    <SpeakerLayer
      src={props.speaker_src}
      layout={resolvedLayout}
      hasAlpha={props.speaker_has_alpha}
      theme={props.theme}
      sceneStartFrame={activeStartFrame}
      punchIn={punchInBeat}
      triggerTime={activeScene?.trigger_time}
      speakerX={activeScene?.speaker_x}
      speakerY={activeScene?.speaker_y}
      speakerScale={activeScene?.speaker_scale}
      speakerShape={resolvedShape}
      speakerOutline={Boolean(activeScene?.speaker_outline)}
      prevCamera={prevCamera}
    />
  ) : null;

  return (
    <AbsoluteFill style={{ backgroundColor: props.theme.bg_primary }}>
      {props.audio_src && <Audio src={staticFile(props.audio_src)} />}

      <AbsoluteFill
        style={{
          transform: inBeatShake ? `translate3d(${shakeX}px, ${shakeY}px, 0)` : undefined,
        }}
      >
        {/* Layer 1: Adaptive Style Backdrop */}
        <ShaderBackdrop theme={props.theme} />

        {/* Layer 2: Opaque Fullscreen Speaker sits BEHIND clean_talk / halftone / behind_head overlays */}
        {isFullscreenOpaqueSpeaker && speakerNode}

        {/* Layer 3a: Outgoing previous scene during 6-frame cross-overlap window */}
        {showCrossOverlap && prevScene && (
          <AbsoluteFill
            style={{
              opacity: Math.max(0, 1 - prevOutProgress),
              transform: `scale(${1 - prevOutProgress * 0.03})`,
              pointerEvents: "none",
            }}
          >
            <VideoLabStage scene={prevScene} startFrame={prevStartFrame} props={props} />
          </AbsoluteFill>
        )}

        {/* Layer 3b: Active Scene Stage (motion cards, typewriter board, B-roll, behind-head typography, clean_talk keyword) */}
        {activeScene && (
          <VideoLabStage scene={activeScene} startFrame={activeStartFrame} props={props} />
        )}

        {/* Layer 4: Floating Presenter (rounded / circle / split) OR Global Transparent Cutout Portrait IN FRONT OF ANY STAGE */}
        {!isFullscreenOpaqueSpeaker && speakerNode}

        {/* Layer 4b: Subtle organic exposure ease on major visual beats */}
        {exposureOpacity > 0.004 && (
          <AbsoluteFill
            style={{
              pointerEvents: "none",
              backgroundColor: "#FFFFFF",
              opacity: exposureOpacity,
              mixBlendMode: "screen",
            }}
          />
        )}

        {/* Layer 5: HUD & Chapter Progress */}
        {!isFullChapter && <CutDeskHud theme={props.theme} chapters={props.chapters} />}

        {/* Layer 6: Short Phrase-Chunked Subtitles (Safe-Zone Aware) */}
        {!isFullChapter && <BilingualSubtitle subtitles={props.subtitles} theme={props.theme} />}
      </AbsoluteFill>
    </AbsoluteFill>
  );
};
