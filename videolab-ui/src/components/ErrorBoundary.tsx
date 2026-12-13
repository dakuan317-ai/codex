import React from "react";

interface State {
  hasError: boolean;
  errorMessage: string;
  resetKey: number;
}

export class ErrorBoundary extends React.Component<{ children: React.ReactNode }, State> {
  constructor(props: { children: React.ReactNode }) {
    super(props);
    this.state = { hasError: false, errorMessage: "", resetKey: 0 };
  }

  static getDerivedStateFromError(error: Error): Partial<State> {
    return { hasError: true, errorMessage: error?.message || String(error) };
  }

  componentDidCatch(error: Error, info: React.ErrorInfo): void {
    // Keep console trace for studio debugging without crashing the entire tab permanently
    console.error("[VideoLab ErrorBoundary]", error, info);
  }

  render() {
    if (this.state.hasError) {
      return (
        <div className="h-screen w-screen bg-[#0a0b0e] text-slate-100 flex items-center justify-center p-6">
          <div className="max-w-lg w-full rounded-xl border border-rose-500/40 bg-[#12141b] p-6 space-y-4 shadow-2xl">
            <div className="text-sm font-bold text-rose-300">VideoLab 工作台捕获到前端运行异常（已隔离保护）</div>
            <div className="rounded bg-black/50 border border-slate-800 p-3 font-mono text-xs text-slate-300 break-all">
              {this.state.errorMessage || "未知渲染异常"}
            </div>
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() =>
                  this.setState((prev) => ({
                    hasError: false,
                    errorMessage: "",
                    resetKey: prev.resetKey + 1,
                  }))
                }
                className="rounded-md bg-emerald-600 hover:bg-emerald-500 px-3 py-1.5 text-xs font-semibold text-white"
              >
                重建工作台并恢复
              </button>
              <button
                type="button"
                onClick={() => window.location.reload()}
                className="rounded-md border border-slate-700 bg-slate-800 hover:bg-slate-700 px-3 py-1.5 text-xs text-slate-200"
              >
                刷新页面（草稿与任务已落盘）
              </button>
            </div>
          </div>
        </div>
      );
    }
    return <React.Fragment key={this.state.resetKey}>{this.props.children}</React.Fragment>;
  }
}
