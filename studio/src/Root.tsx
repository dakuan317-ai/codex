import React from "react";
import { Composition } from "remotion";
import { TalkingHeadShow } from "./compositions/TalkingHeadShow";
import { DEFAULT_THEME } from "./theme";
import { StoryboardProps } from "./types";
import { VideoLabShow } from "./videolab/VideoLabShow";
import { VideoLabStoryboardProps } from "./videolab/types";

const defaultProps: StoryboardProps = {
  title: "AI 自动剪辑模板预览",
  fps: 30,
  width: 1920,
  height: 1080,
  duration_sec: 12,
  speaker_src: "",
  speaker_has_alpha: false,
  audio_src: "",
  theme: DEFAULT_THEME,
  chapters: [
    { id: "01", title: "开场", start: 0, end: 4 },
    { id: "02", title: "拆解规律", start: 4, end: 8 },
    { id: "03", title: "自动生成", start: 8, end: 12 },
  ],
  scenes: [
    {
      id: "sc_01",
      type: "opener_wall",
      start: 0,
      end: 4,
      speaker_layout: "pip_bottom_left",
      title: "AI 一键剪辑自由",
      subtitle: "全自动粗剪 · 规则驱动包装",
      badge: "OPEN DISTILL",
      sfx: "whoosh",
      data: {
        cards: ["0.6s 首屏大标题", "卡片撑起节奏", "单强调色视觉", "结构化动效组件"],
        sticker: "同款包装效果",
      },
    },
    {
      id: "sc_02",
      type: "checklist",
      start: 4,
      end: 8,
      speaker_layout: "pip_bottom_left",
      title: "拆解报告 · 核心规律",
      subtitle: "每一条都可直接执行",
      badge: "RULES",
      sfx: "pop",
      data: {
        items: [
          { num: "01", text: "第一个大标题，0.6 秒内出现", highlight: true, tag: "反常识" },
          { num: "02", text: "讲解时内容放大，人物退居小窗", highlight: false },
          { num: "03", text: "一条视频只用一个主强调色", highlight: false },
        ],
      },
    },
    {
      id: "sc_03",
      type: "stat_counter",
      start: 8,
      end: 12,
      speaker_layout: "pip_bottom_left",
      title: "累计可复用组件",
      subtitle: "横屏 16:9 & 竖屏 9:16 自适应",
      badge: "COMPONENTS",
      sfx: "tick",
      data: { value: 140, suffix: "+", unit: "动效组件", kicker: "MODULAR ENGINE" },
    },
  ],
  subtitles: [
    { id: 1, start: 0, end: 4, zh: "用规则驱动 AI 自动剪辑出精致成片", en: "Rule-driven automated video packaging", highlights: ["AI"] },
    { id: 2, start: 4, end: 8, zh: "每两到四秒一个视觉推进，节奏拉满", en: "Visual beat every 2 to 4 seconds", highlights: ["视觉推进"] },
    { id: 3, start: 8, end: 12, zh: "同时适配 16:9 横屏与 9:16 竖屏发布", en: "Adapts to both 16:9 and 9:16", highlights: ["16:9", "9:16"] },
  ],
};

export const RemotionRoot: React.FC = () => {
  return (
    <>
      <Composition
        id="AutoCutLandscape"
        component={TalkingHeadShow}
        durationInFrames={360}
        fps={30}
        width={1920}
        height={1080}
        defaultProps={defaultProps}
        calculateMetadata={({ props }: { props: StoryboardProps }) => ({
          durationInFrames: Math.max(30, Math.round(props.duration_sec * props.fps)),
          fps: props.fps || 30,
          width: props.width || 1920,
          height: props.height || 1080,
        })}
      />
      <Composition
        id="AutoCutPortrait"
        component={TalkingHeadShow}
        durationInFrames={360}
        fps={30}
        width={1080}
        height={1920}
        defaultProps={{ ...defaultProps, width: 1080, height: 1920 }}
        calculateMetadata={({ props }: { props: StoryboardProps }) => ({
          durationInFrames: Math.max(30, Math.round(props.duration_sec * props.fps)),
          fps: props.fps || 30,
          width: props.width || 1080,
          height: props.height || 1920,
        })}
      />
      <Composition
        id="VideoLabLandscape"
        component={VideoLabShow}
        durationInFrames={360}
        fps={30}
        width={1920}
        height={1080}
        defaultProps={{
          ...(defaultProps as unknown as VideoLabStoryboardProps),
          theme: {
            ...DEFAULT_THEME,
            preset_id: "magazine_collage",
            enable_halftone: true,
            enable_stop_motion_jitter: true,
            bg_primary: "#0F172A",
            danger: "#E11D48",
          },
        }}
        calculateMetadata={({ props }: { props: VideoLabStoryboardProps }) => ({
          durationInFrames: Math.max(30, Math.round(props.duration_sec * props.fps)),
          fps: props.fps || 30,
          width: props.width || 1920,
          height: props.height || 1080,
        })}
      />
      <Composition
        id="VideoLabPortrait"
        component={VideoLabShow}
        durationInFrames={360}
        fps={30}
        width={1080}
        height={1920}
        defaultProps={{
          ...(defaultProps as unknown as VideoLabStoryboardProps),
          width: 1080,
          height: 1920,
          theme: {
            ...DEFAULT_THEME,
            preset_id: "magazine_collage",
            enable_halftone: true,
            enable_stop_motion_jitter: true,
            bg_primary: "#0F172A",
            danger: "#E11D48",
          },
        }}
        calculateMetadata={({ props }: { props: VideoLabStoryboardProps }) => ({
          durationInFrames: Math.max(30, Math.round(props.duration_sec * props.fps)),
          fps: props.fps || 30,
          width: props.width || 1080,
          height: props.height || 1920,
        })}
      />
    </>
  );
};
