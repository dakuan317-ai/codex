$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"

$RootDir = (Resolve-Path "$PSScriptRoot\..\..").Path
$DesktopDir = Join-Path $RootDir "videolab-desktop"
$UiDir = Join-Path $RootDir "videolab-ui"
$StudioDir = Join-Path $RootDir "studio"
$ResDir = Join-Path $DesktopDir "resources"

function Assert-LastExit([string]$what) {
  if ($LASTEXITCODE -ne 0) { throw "$what failed (exit code $LASTEXITCODE)" }
}

Write-Host "=== 1. Clean videolab-desktop resources ==="
if (Test-Path $ResDir) { Remove-Item -Recurse -Force $ResDir }
New-Item -ItemType Directory -Force -Path "$ResDir\backend", "$ResDir\ffmpeg", "$ResDir\studio", "$ResDir\node" | Out-Null

Write-Host "=== 1b. Install Remotion Studio dependencies (shared by live NLE @remotion/player & renderer) ==="
Push-Location $StudioDir
npm ci
Assert-LastExit "studio npm ci"
Pop-Location

Write-Host "=== 2. Build VideoLab Pro Singlefile React UI ==="
Push-Location $UiDir
npm ci
Assert-LastExit "videolab-ui npm ci"
npm run build
Assert-LastExit "videolab-ui build"
Pop-Location

Write-Host "=== 3. Build VideoLab Python backend (PyInstaller) ==="
Push-Location $RootDir
python -m pip install --upgrade pip
Assert-LastExit "pip upgrade"
python -m pip install -e ".[dev]" pyinstaller
Assert-LastExit "pip install"
if (Test-Path "dist\videolab-backend") { Remove-Item -Recurse -Force "dist\videolab-backend" }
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
  --hidden-import python_multipart `
  --collect-submodules python_multipart `
  src\videolab\backend_entry.py
Assert-LastExit "PyInstaller"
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
  $FfmpegUrls = @(
    "https://github.com/BtbN/FFmpeg-Builds/releases/download/latest/ffmpeg-master-latest-win64-gpl.zip",
    "https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip"
  )
  $Downloaded = $false
  foreach ($Url in $FfmpegUrls) {
    Write-Host "Downloading static FFmpeg from $Url ..."
    if (Test-Path $FfmpegZip) { Remove-Item -Force $FfmpegZip }
    curl.exe -fL --retry 2 --retry-delay 5 --retry-max-time 30 --max-time 180 -o $FfmpegZip $Url
    if ($LASTEXITCODE -eq 0 -and (Test-Path $FfmpegZip) -and ((Get-Item $FfmpegZip).Length -gt 10000000)) {
      $Downloaded = $true
      break
    }
    Write-Warning "Failed to download FFmpeg from $Url (exit=$LASTEXITCODE), trying next mirror..."
  }
  if (-not $Downloaded) { throw "All static FFmpeg mirrors failed!" }
  if (Test-Path $FfmpegExtract) { Remove-Item -Recurse -Force $FfmpegExtract }
  Expand-Archive -Path $FfmpegZip -DestinationPath $FfmpegExtract -Force
  $FfmpegExe = Get-ChildItem -Path $FfmpegExtract -Filter "ffmpeg.exe" -Recurse | Select-Object -First 1
  $FfprobeExe = Get-ChildItem -Path $FfmpegExtract -Filter "ffprobe.exe" -Recurse | Select-Object -First 1
  if (-not $FfmpegExe -or -not $FfprobeExe) { throw "ffmpeg.exe/ffprobe.exe not found inside archive!" }
  Copy-Item $FfmpegExe.FullName "$ResDir\ffmpeg\ffmpeg.exe"
  Copy-Item $FfprobeExe.FullName "$ResDir\ffmpeg\ffprobe.exe"
}
New-Item -ItemType Directory -Force -Path "$ResDir\models" | Out-Null
if (-not (Test-Path "$ResDir\models\rvm_mobilenetv3_fp32.onnx")) {
  curl.exe -fL --retry 3 --retry-delay 5 --max-time 120 -o "$ResDir\models\rvm_mobilenetv3_fp32.onnx" "https://github.com/PeterL1n/RobustVideoMatting/releases/download/v1.0.0/rvm_mobilenetv3_fp32.onnx"
  if ($LASTEXITCODE -ne 0) { throw "Failed to download rvm_mobilenetv3_fp32.onnx!" }
}

Write-Host "=== 5. Bundle Remotion Studio, Offline Headless Browser & Portable Node ==="
Copy-Item -Force (Get-Command node).Source "$ResDir\node\node.exe"
Push-Location $StudioDir
npx remotion browser ensure
Assert-LastExit "remotion browser ensure"
if (Test-Path "dist-bundle") { Remove-Item -Recurse -Force "dist-bundle" }
npx remotion bundle src/index.ts --out-dir dist-bundle
Assert-LastExit "remotion bundle"
Copy-Item -Recurse -Force "dist-bundle" "$ResDir\studio\dist-bundle"
Copy-Item -Recurse -Force "node_modules" "$ResDir\studio\node_modules"
Copy-Item -Force "package.json" "$ResDir\studio\package.json"
if (Test-Path "remotion.config.ts") {
  Copy-Item -Force "remotion.config.ts" "$ResDir\studio\remotion.config.ts"
}
if (Test-Path "tsconfig.json") {
  Copy-Item -Force "tsconfig.json" "$ResDir\studio\tsconfig.json"
}
New-Item -ItemType Directory -Force -Path "$ResDir\studio\public" | Out-Null
if (Test-Path "public\grain_256.png") {
  Copy-Item -Force "public\grain_256.png" "$ResDir\studio\public\grain_256.png"
}
Pop-Location

Write-Host "=== 5b. Smoke-testing packaged Remotion Studio still render on Windows ==="
$SmokeStill = Join-Path $env:TEMP "videolab-smoke-still.png"
if (Test-Path $SmokeStill) { Remove-Item -Force $SmokeStill }
Push-Location "$ResDir\studio"
& "$ResDir\node\node.exe" "$ResDir\studio\node_modules\@remotion\cli\remotion-cli.js" still "$ResDir\studio\dist-bundle" VideoLabPortrait "$SmokeStill" --frame 15
Assert-LastExit "packaged remotion still smoke test"
if (-not (Test-Path $SmokeStill) -or ((Get-Item $SmokeStill).Length -lt 5000)) {
  throw "Packaged Remotion still smoke test produced missing or empty PNG!"
}
Remove-Item -Force $SmokeStill -ErrorAction SilentlyContinue
Write-Host "SMOKE REMOTION STILL OK!"
Pop-Location

Write-Host "=== 6. Build Electron NSIS Windows Installer (.exe) ==="
Push-Location $DesktopDir
npm install --no-audit --no-fund
Assert-LastExit "desktop npm install"
npm run dist:win
Assert-LastExit "electron-builder"
Pop-Location

Write-Host "=== Done! VideoLab Pro Windows Installer ready in $DesktopDir\release ==="
Get-ChildItem "$DesktopDir\release\*.exe"
