@echo off
chcp 65001 >nul
setlocal

set ROOT_DIR=%~dp0..
cd /d "%ROOT_DIR%"
if "%VIDEOLAB_HOST%"=="" set VIDEOLAB_HOST=127.0.0.1
if "%VIDEOLAB_PORT%"=="" set VIDEOLAB_PORT=7861

echo ============================================================
echo   VideoLab Pro — OpenReel NLE + Shadcn Admin 一键启动检查
echo ============================================================

where python >nul 2>nul
if errorlevel 1 (
  echo [ERROR] 未检测到 Python，请先安装 Python 3.10+ 并勾选 Add to PATH。
  pause
  exit /b 1
)

where ffmpeg >nul 2>nul
if errorlevel 1 (
  echo [ERROR] 未检测到 FFmpeg，请先运行: winget install Gyan.FFmpeg
  pause
  exit /b 1
)

python -c "import videolab" >nul 2>nul
if errorlevel 1 (
  echo [INFO] 正在安装 videolab 本地可编辑包...
  python -m pip install -e . --quiet
)

if not exist "%ROOT_DIR%\src\videolab\ui_dist\index.html" (
  where npm >nul 2>nul
  if not errorlevel 1 (
    echo [INFO] 首次构建前端工作台...
    npm --prefix "%ROOT_DIR%\videolab-ui" install --silent
    npm --prefix "%ROOT_DIR%\videolab-ui" run build
  )
)

echo.
echo [READY] 正在启动完整版 VideoLab Pro 工作台: http://%VIDEOLAB_HOST%:%VIDEOLAB_PORT%
echo         启动后浏览器打开上述地址即可使用（按 Ctrl+C 停止）
echo.

python -m videolab.cli serve --host %VIDEOLAB_HOST% --port %VIDEOLAB_PORT%
endlocal
