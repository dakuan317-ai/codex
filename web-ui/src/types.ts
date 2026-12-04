export interface StepInfo {
  id: string;
  label: string;
  state: "pending" | "running" | "done" | "error";
  detail: string;
  elapsed_ms: number;
}

export interface LogEntry {
  ts: string;
  tag: string;
  msg: string;
  level?: "info" | "ok" | "warn" | "error" | string;
}

export interface ModelCallTrace {
  stage: string;
  provider: string;
  model: string;
  status: "success" | "fallback" | "error" | string;
  duration_ms: number;
  prompt_chars: number;
  response_preview: string;
  error?: string;
}

export interface EditSegment {
  id: number;
  src_start: number;
  src_end: number;
  out_start: number;
  out_end: number;
  text: string;
  keep: boolean;
  reason: string;
}

export interface EDL {
  duration_src: number;
  duration_out: number;
  segments: EditSegment[];
}

export interface SceneItem {
  id?: string | number;
  start: number;
  end: number;
  type: string;
  title?: string;
  speaker_layout?: string;
  data?: Record<string, unknown>;
}

export interface ChapterItem {
  id: string;
  title: string;
  start: number;
  end: number;
}

export interface Storyboard {
  chapters: ChapterItem[];
  scenes: SceneItem[];
}

export interface JobData {
  job_id: string;
  status: string;
  progress: number;
  message: string;
  error?: string;
  steps: StepInfo[];
  logs: LogEntry[];
  model_calls: ModelCallTrace[];
  edl: EDL | null;
  storyboards: Record<string, Storyboard>;
  outputs: Record<string, string>;
  job_dir: string;
}

export interface BrainAvailability {
  antigravity_cli?: { available: boolean; path?: string };
  chatgpt_oauth?: {
    logged_in: boolean;
    email?: string;
    plan?: string;
    source?: string;
  };
  openai_api?: { available: boolean };
}

export interface HealthResponse {
  status: string;
  version?: string;
  ffmpeg: string;
  chrome: string;
  workspace: string;
  brains: BrainAvailability;
  director_provider: string;
}

export interface AuthStatusResponse {
  brains: BrainAvailability;
  selected_provider: string;
  antigravity_model: string;
  codex_model: string;
  codex_models?: string[];
}

export interface McpClientInfo {
  id: string;
  label: string;
  path: string;
  exists: boolean;
}

export interface SettingsResponse {
  values: Record<string, string>;
  mcp_clients: McpClientInfo[];
  mcp_config: Record<string, unknown>;
}

declare global {
  interface Window {
    autocutDesktop?: {
      selectVideoFile?: () => Promise<string | null>;
      openPath?: (p: string) => Promise<void>;
    };
  }
}
