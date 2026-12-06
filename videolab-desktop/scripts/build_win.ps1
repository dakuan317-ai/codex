$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"

$RootDir = (Resolve-Path "$PSScriptRoot\..\..").Path
$DesktopDir = Join-Path $RootDir "videolab-desktop"
$UiDir = Join-Path $RootDir "videolab-ui"
$StudioDir = Join-Path $RootDir "studio"
$ResDir = Join-Path $DesktopDir "resources"

Write-Host "=== 1. Clean videolab-desktop resources ==="
if (Test-Path $ResDir) { Remove-Item -Recurse -Force $ResDir }
New-Item -ItemType Directory -Force -Path "$ResDir\backend", "$ResDir\ffmpeg", "$ResDir\studio", "$ResDir\node" | Out-Null

Write-Host "=== 2. Build VideoLab Pro Singlefile React UI ==="
Push-Location $UiDir
npm ci
npm run build
Pop-Location

Write-Host "=== 3. Build VideoLab Python backend (PyInstaller) ==="
Push-Location $RootDir
python -m pip install --upgrade pip
python -m pip install -e ".[dev]" pyinstaller
pyinstaller --noconfirm --onedir --name videolab-backend `
  --add-data "config;config" `
  --add-data "src\videolab\ui_dist;videolab\ui_dist" `
  --add-data "src\videolab\vendor_skills;videolab\vendor_skills" `
  --collect-all PIL `
  --collect-all faster_whisper `
  --collect-all ctranslate2 `
  --collect-all onnxruntime `
  --collect-all edge_tts `
  --collect-submodules videolab `
  --collect-submodules autocut `
  --hidden-import uvicorn.logging `
  --hidden-import uvicorn.loops.auto `
  --hidden-import uvicorn.protocols.http.auto `
  --hidden-import uvicorn.lifespan.on `
  --hidden-import multipart `
  src\videolab\backend_entry.py
Copy-Item -Recurse -Force "dist\videolab-backend\*" "$ResDir\backend\"
if (Test-Path "config") {
  Copy-Item -Recurse -Force "config" "$ResDir\backend\config"
}

Write-Host "=== 3b. Smoke-testing packaged videolab-backend.exe live on Windows ==="
$SmokeOut = Join-Path $env:TEMP "videolab-smoke-stdout.log"
$SmokeErr = Join-Path $env:TEMP "videolab-smoke-stderr.log"
$BackendProc = Start-Process -FilePath "$ResDir\backend\videolab-backend.exe" `
  -ArgumentList "--host", "127.0.0.1", "--port", "17899" `
  -PassThru -NoNewWindow -RedirectStandardOutput $SmokeOut -RedirectStandardError $SmokeErr
$Healthy = $false
for ($i = 0; $i -lt 40; $i++) {
  if ($BackendProc.HasExited) { break }
  try {
    $resp = Invoke-WebRequest -UseBasicParsing -Uri "http://127.0.0.1:17899/api/videolab/health" -TimeoutSec 2
    if ($resp.StatusCode -eq 200) {
      Write-Host "SMOKE HEALTH OK: $($resp.Content)"
      $uiResp = Invoke-WebRequest -UseBasicParsing -Uri "http://127.0.0.1:17899/" -TimeoutSec 2
      if ($uiResp.StatusCode -eq 200 -and $uiResp.Content.Length -gt 1000) {
        Write-Host "SMOKE UI HTML OK ($($uiResp.Content.Length) bytes)"
        $Healthy = $true
        break
      }
    }
  } catch {
    Start-Sleep -Milliseconds 500
  }
}
if (-not $BackendProc.HasExited) {
  Stop-Process -Id $BackendProc.Id -Force -ErrorAction SilentlyContinue
}
if (-not $Healthy) {
  Write-Host "=== SMOKE TEST FAILED! STDERR ==="
  if (Test-Path $SmokeErr) { Get-Content $SmokeErr }
  Write-Host "=== SMOKE TEST FAILED! STDOUT ==="
  if (Test-Path $SmokeOut) { Get-Content $SmokeOut }
  throw "videolab-backend.exe failed Windows live boot smoke test!"
}
Pop-Location

Write-Host "=== 4. Download static FFmpeg & Local RVM Portrait Matting ONNX Model ==="
$FfmpegZip = Join-Path $env:TEMP "ffmpeg-release-essentials.zip"
$FfmpegExtract = Join-Path $env:TEMP "ffmpeg-extract"
if (-not (Test-Path "$ResDir\ffmpeg\ffmpeg.exe")) {
  curl.exe -L --retry 3 -o $FfmpegZip "https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip"
  if (Test-Path $FfmpegExtract) { Remove-Item -Recurse -Force $FfmpegExtract }
  Expand-Archive -Path $FfmpegZip -DestinationPath $FfmpegExtract -Force
  $BinDir = (Get-ChildItem -Path $FfmpegExtract -Directory | Select-Object -First 1).FullName + "\bin"
  Copy-Item "$BinDir\ffmpeg.exe" "$ResDir\ffmpeg\ffmpeg.exe"
  Copy-Item "$BinDir\ffprobe.exe" "$ResDir\ffmpeg\ffprobe.exe"
}
New-Item -ItemType Directory -Force -Path "$ResDir\models" | Out-Null
if (-not (Test-Path "$ResDir\models\rvm_mobilenetv3_fp32.onnx")) {
  curl.exe -L --retry 3 -o "$ResDir\models\rvm_mobilenetv3_fp32.onnx" "https://github.com/PeterL1n/RobustVideoMatting/releases/download/v1.0.0/rvm_mobilenetv3_fp32.onnx"
}

Write-Host "=== 5. Bundle Remotion Studio, Offline Headless Browser & Portable Node ==="
Copy-Item -Force (Get-Command node).Source "$ResDir\node\node.exe"
Push-Location $StudioDir
npm ci
npx remotion browser ensure
npx remotion bundle src/index.ts --out-dir dist-bundle
Copy-Item -Recurse -Force "dist-bundle" "$ResDir\studio\dist-bundle"
Copy-Item -Recurse -Force "node_modules" "$ResDir\studio\node_modules"
Copy-Item -Force "package.json" "$ResDir\studio\package.json"
New-Item -ItemType Directory -Force -Path "$ResDir\studio\public" | Out-Null
if (Test-Path "public\grain_256.png") {
  Copy-Item -Force "public\grain_256.png" "$ResDir\studio\public\grain_256.png"
}
Pop-Location

Write-Host "=== 6. Build Electron NSIS Windows Installer (.exe) ==="
Push-Location $DesktopDir
npm install --no-audit --no-fund
npm run dist:win
Pop-Location

Write-Host "=== Done! VideoLab Pro Windows Installer ready in $DesktopDir\release ==="
Get-ChildItem "$DesktopDir\release\*.exe"
