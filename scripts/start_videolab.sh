#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

HOST="${VIDEOLAB_HOST:-127.0.0.1}"
PORT="${VIDEOLAB_PORT:-7861}"

echo "============================================================"
echo "  VideoLab Pro — OpenReel NLE + Shadcn Admin 一键启动检查"
echo "============================================================"

# 1. Check Python 3
if ! command -v python3 >/dev/null 2>&1; then
  echo "[ERROR] 未检测到 python3，请先安装 Python 3.10+。"
  exit 1
fi
echo "[OK] Python: $(python3 --version)"

# 2. Check FFmpeg / FFprobe
if ! command -v ffmpeg >/dev/null 2>&1 || ! command -v ffprobe >/dev/null 2>&1; then
  echo "[WARN] 未检测到 ffmpeg / ffprobe！请先安装："
  echo "       macOS: brew install ffmpeg"
  echo "       Ubuntu/Debian: sudo apt-get install -y ffmpeg"
  exit 1
fi
echo "[OK] FFmpeg: $(ffmpeg -version | head -n 1)"

# 3. Check Node.js (optional for Remotion / UI rebuild)
if command -v node >/dev/null 2>&1; then
  echo "[OK] Node.js: $(node --version)"
else
  echo "[WARN] 未检测到 Node.js（Remotion 渲染与前端编译需要 Node 18+）"
fi

# 4. Ensure videolab package is importable
if ! python3 -c "import videolab" >/dev/null 2>&1; then
  echo "[INFO] 正在安装 videolab 本地可编辑包 (pip install -e .)..."
  python3 -m pip install -e . --quiet
fi
echo "[OK] videolab Python 模块就绪"

# 5. Build UI bundle if missing
if [ ! -f "$ROOT_DIR/src/videolab/ui_dist/index.html" ] && command -v npm >/dev/null 2>&1; then
  echo "[INFO] 首次构建前端工作台..."
  npm --prefix "$ROOT_DIR/videolab-ui" install --silent
  npm --prefix "$ROOT_DIR/videolab-ui" run build
fi

echo ""
echo "[READY] 正在启动完整版 VideoLab Pro 工作台：http://${HOST}:${PORT}"
echo "        按 Ctrl+C 停止服务"
echo ""

exec python3 -m videolab.cli serve --host "$HOST" --port "$PORT"
