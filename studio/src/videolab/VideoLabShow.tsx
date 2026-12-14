import React from "react";
import { AbsoluteFill, Audio, Sequence, useCurrentFrame, useVideoConfig } from "remotion";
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
import { findActiveSceneIndex, normalizeSpeakerShape, resolveMediaSrc } from "../utils/media";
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
  const stickerText = String(scene.sticker_text || d.sticker_text || "").trim();
  const sceneRealAlpha = scene.speaker_override_src
    ? Boolean(scene.speaker_override_has_alpha)
    : Boolean(props.speaker_has_alpha);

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
        sticker={stickerText || d.sticker}
        theme={props.theme}
        startFrame={startFrame}
      />
    );
  }

  if (scene.type === "behind_head") {
    const bigText =
      String(d.backdrop_word || d.big_text || scene.backdrop_word || scene.trigger_word || scene.title || "").trim() ||
      "KEY INSIGHT";
    return (
      <BehindHeadTitle
        bigText={bigText}
        kicker={d.kicker || scene.badge}
        theme={props.theme}
        startFrame={startFrame}
        hasAlpha={sceneRealAlpha}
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
        label={stickerText || d.sticker_label || scene.trigger_word || scene.title}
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

  // P0-6: In 16:9 non-split scenes with a visible floating/cutout speaker, dynamically offset card opposite speaker_x!
  const realAlpha = sceneRealAlpha;
  const sceneLayout = scene.speaker_layout || "fullscreen";
  const sceneShape = normalizeSpeakerShape(sceneLayout, scene.speaker_shape, realAlpha);
  const isSpeakerBehindCard =
    sceneLayout === "hidden" || (!realAlpha && sceneLayout === "fullscreen" && sceneShape === "full");
  const effSpeakerX =
    typeof scene.speaker_x === "number"
      ? scene.speaker_x <= 1
        ? scene.speaker_x * 100
        : scene.speaker_x
      : sceneLayout === "pip_bottom_left"
        ? 15
        : 50;
  const isOutroSideBySide = scene.type === "outro_cta" && !isPortrait && !isSpeakerBehindCard;
  const sideGap = isOutroSideBySide ? 480 : 440;
  const landscapeLeft = isSpeakerBehindCard ? 96 : effSpeakerX < 50 ? sideGap : 64;
  const landscapeRight = isSpeakerBehindCard ? 96 : effSpeakerX < 50 ? 64 : sideGap;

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
          top: 148,
          left: 26,
          right: 26,
          height: 930,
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
          left: landscapeLeft,
          right: landscapeRight,
          overflow: "hidden",
          display: "flex",
          alignItems: "center",
          justifyContent: "center",
        };

  let card: React.ReactNode = null;
  switch (scene.type) {
    case "typewriter_board": {
      const tbLines: string[] =
        Array.isArray(d.lines) && d.lines.length > 0
          ? d.lines
          : [d.headline, d.body, scene.title, scene.subtitle].filter(
              (v): v is string => typeof v === "string" && v.trim().length > 0
            );
      card = (
        <TypewriterBoard
          header={d.header || d.headline}
          lines={tbLines}
          highlight={d.highlight || scene.trigger_word}
          footer={d.footer}
          startFrame={startFrame}
          theme={props.theme}
        />
      );
      break;
    }
    case "magazine_collage":
      card = (
        <MagazineCollage
          headline={d.headline || scene.title}
          body={d.body || scene.subtitle}
          stamp={stickerText || d.stamp || scene.trigger_word}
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
    case "stat_counter": {
      let statVal = Number(d.value);
      let statSuf = d.suffix ?? "+";
      if ((Number.isNaN(statVal) || d.value === undefined) && d.metric_value !== undefined) {
        const m = String(d.metric_value).match(/(\d+(?:\.\d+)?)\s*([^\d\s]{0,4})/);
        if (m) {
          statVal = Number(m[1]);
          if (m[2]) statSuf = m[2];
        }
      }
      card = (
        <StatCounter
          value={Number.isNaN(statVal) ? 60 : statVal}
          suffix={statSuf}
          unit={d.unit || d.metric_label || ""}
          kicker={d.kicker || scene.badge}
          subtitle={scene.subtitle}
          theme={props.theme}
          startFrame={startFrame}
        />
      );
      break;
    }
    case "diagram_flow": {
      const rawSteps = Array.isArray(d.steps) && d.steps.length >= 2 ? d.steps : d.nodes || [];
      const diagNodes = rawSteps
        .map((st: unknown, i: number) =>
          typeof st === "string"
            ? { label: `STEP 0${i + 1}`, title: st }
            : st && typeof st === "object"
              ? {
                  label: String((st as { label?: string }).label || `STEP 0${i + 1}`),
                  title: String((st as { title?: string; text?: string }).title || (st as { text?: string }).text || ""),
                }
              : null
        )
        .filter((x: { label: string; title: string } | null): x is { label: string; title: string } => Boolean(x && x.title));
      card = (
        <DiagramFlow
          title={scene.title}
          nodes={diagNodes}
          center={d.center}
          theme={props.theme}
          startFrame={startFrame}
        />
      );
      break;
    }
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
          flexShrink: 0,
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
  const shape = normalizeSpeakerShape(layout, sc.speaker_shape, Boolean(hasAlpha));
  return {
    x: typeof sc.speaker_x === "number" ? sc.speaker_x : layout === "pip_bottom_left" ? 24 : 50,
    y:
      typeof sc.speaker_y === "number"
        ? sc.speaker_y
        : layout === "pip_bottom_left" || layout === "pip_bottom_center"
          ? 75
          : 50,
    scale: typeof sc.speaker_scale === "number" ? sc.speaker_scale : layout === "fullscreen" ? 1.0 : 0.38,
    shape,
    layout,
  };
};

export const VideoLabShow: React.FC<VideoLabStoryboardProps> = (props) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const t = frame / fps;

  // P0-9: Never jump to scenes[length - 1] (outro_cta) at frame 0 or in 1-frame gaps.
  const resolvedIdx = findActiveSceneIndex(props.scenes, t);
  const activeScene = resolvedIdx >= 0 ? props.scenes[resolvedIdx] : undefined;
  const prevScene = resolvedIdx > 0 ? props.scenes[resolvedIdx - 1] : null;

  const activeStartFrame = activeScene ? Math.round(activeScene.start * fps) : 0;
  const prevStartFrame = prevScene ? Math.round(prevScene.start * fps) : 0;
  const localSceneFrames = Math.max(0, frame - activeStartFrame);

  const hasSceneOverride = Boolean(activeScene?.speaker_override_src);
  const realAlpha = hasSceneOverride
    ? Boolean(activeScene?.speaker_override_has_alpha)
    : Boolean(props.speaker_has_alpha);
  const isFullChapter = activeScene?.type === "chapter_impact";
  const isCleanTalk = activeScene?.type === "clean_talk";
  // P1-23: Foreground overlays (CleanTalkOverlay / HalftoneStickerOverlay) MUST always sit ABOVE the speaker.
  const isForegroundOverlayScene =
    activeScene?.type === "clean_talk" || activeScene?.type === "halftone_sticker";

  const resolvedLayout = activeScene?.speaker_layout || "fullscreen";
  const resolvedShape = normalizeSpeakerShape(resolvedLayout, activeScene?.speaker_shape, realAlpha);
  // P0-4: Strictly require realAlpha === true AND cutout shape for Layer 4 foreground cutout!
  const isCutoutForeground = realAlpha && resolvedShape === "cutout" && resolvedLayout !== "hidden";
  const isFullscreenOpaqueSpeaker =
    !isCutoutForeground && resolvedLayout === "fullscreen" && resolvedShape === "full";
  const punchInBeat = Boolean(activeScene?.data?.punch_in || activeScene?.data?.seam_cover);

  const prevRealAlpha = prevScene?.speaker_override_src
    ? Boolean(prevScene.speaker_override_has_alpha)
    : Boolean(props.speaker_has_alpha);
  const prevCamera = sceneToCamera(prevScene, prevRealAlpha);

  // Clean 6-frame cross-overlap transition (skipped on clean_talk hard cuts for crisp editorial rhythm)
  const overlapFrames = 6;
  const transKind = activeScene?.transition_in || "cut";
  const showCrossOverlap =
    Boolean(prevScene) &&
    transKind !== "cut" &&
    !isFullChapter &&
    !isCleanTalk &&
    !isForegroundOverlayScene &&
    prevScene?.type !== "chapter_impact" &&
    prevScene?.type !== "clean_talk" &&
    prevScene?.type !== "halftone_sticker" &&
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

  // P1-25: Render PlanningRow.sticker_text cleanly when forwarded on scenes that don't consume it internally
  const extraStickerText =
    activeScene &&
    activeScene.type !== "halftone_sticker" &&
    activeScene.type !== "magazine_collage" &&
    activeScene.type !== "opener_wall" &&
    !isFullChapter
      ? String(activeScene.sticker_text || activeScene.data?.sticker_text || "").trim()
      : "";

  const audioUrl = resolveMediaSrc(props.audio_src);

  const overrideStartFrame = hasSceneOverride
    ? Math.max(0, Math.round((activeScene?.speaker_override_start_sec ?? activeScene?.start ?? 0) * fps))
    : 0;
  const speakerNode =
    !isFullChapter && resolvedLayout !== "hidden" ? (
      hasSceneOverride ? (
        <Sequence from={overrideStartFrame} layout="none">
          <SpeakerLayer
            src={activeScene!.speaker_override_src!}
            layout={resolvedLayout}
            hasAlpha={realAlpha}
            theme={props.theme}
            sceneStartFrame={Math.max(0, activeStartFrame - overrideStartFrame)}
            punchIn={punchInBeat}
            triggerTime={
              activeScene?.trigger_time
                ? Math.max(0, activeScene.trigger_time - overrideStartFrame / fps)
                : undefined
            }
            speakerX={activeScene?.speaker_x}
            speakerY={activeScene?.speaker_y}
            speakerScale={activeScene?.speaker_scale}
            speakerShape={resolvedShape}
            speakerOutline={Boolean(activeScene?.speaker_outline)}
            speakerWidth={props.speaker_width}
            speakerHeight={props.speaker_height}
            prevCamera={prevCamera}
          />
        </Sequence>
      ) : (
        <SpeakerLayer
          src={props.speaker_src}
          layout={resolvedLayout}
          hasAlpha={realAlpha}
          theme={props.theme}
          sceneStartFrame={activeStartFrame}
          punchIn={punchInBeat}
          triggerTime={activeScene?.trigger_time}
          speakerX={activeScene?.speaker_x}
          speakerY={activeScene?.speaker_y}
          speakerScale={activeScene?.speaker_scale}
          speakerShape={resolvedShape}
          speakerOutline={Boolean(activeScene?.speaker_outline)}
          speakerWidth={props.speaker_width}
          speakerHeight={props.speaker_height}
          prevCamera={prevCamera}
        />
      )
    ) : null;

  return (
    <AbsoluteFill style={{ backgroundColor: props.theme.bg_primary }}>
      {audioUrl && <Audio src={audioUrl} />}

      <AbsoluteFill
        style={{
          transform: inBeatShake ? `translate3d(${shakeX}px, ${shakeY}px, 0)` : undefined,
        }}
      >
        {/* Layer 1: Adaptive Style Backdrop */}
        <ShaderBackdrop theme={props.theme} />

        {/* Layer 2: Opaque Fullscreen Speaker sits BEHIND clean_talk / halftone / behind_head / motion cards */}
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

        {/* Layer 3b: Active Scene Stage (motion cards, typewriter board, B-roll, behind-head typography) */}
        {activeScene && !isForegroundOverlayScene && (
          <VideoLabStage scene={activeScene} startFrame={activeStartFrame} props={props} />
        )}

        {/* Layer 4: Floating Presenter (rounded / circle / split) OR True-Alpha Cutout Portrait IN FRONT OF Layer 3b */}
        {!isFullscreenOpaqueSpeaker && speakerNode}

        {/* Layer 4a: Foreground Overlays (CleanTalkOverlay, HalftoneStickerOverlay, forwarded sticker_text) ALWAYS ABOVE Speaker */}
        {activeScene && isForegroundOverlayScene && (
          <VideoLabStage scene={activeScene} startFrame={activeStartFrame} props={props} />
        )}
        {extraStickerText && (
          <HalftoneStickerOverlay
            label={extraStickerText}
            anchor="chest_right"
            startFrame={activeStartFrame}
            theme={props.theme}
          />
        )}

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

        {/* Layer 6: Short Phrase-Chunked Subtitles (Always active when speech cues exist, even during chapter_impact) */}
        <BilingualSubtitle subtitles={props.subtitles} theme={props.theme} />
      </AbsoluteFill>
    </AbsoluteFill>
  );
};
