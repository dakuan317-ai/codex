import { app, BrowserWindow, dialog, ipcMain, shell } from "electron";
import { ChildProcess, spawn, spawnSync } from "child_process";
import * as fs from "fs";
import * as http from "http";
import * as net from "net";
import * as path from "path";

let backendProc: ChildProcess | null = null;
let mainWindow: BrowserWindow | null = null;
let backendExitCode: number | null = null;
let backendLogTail: string[] = [];
let backendLogPath = "";
let logStream: fs.WriteStream | null = null;
let backendLogBytes = 0;
const MAX_LOG_BYTES = 5 * 1024 * 1024;
let quitting = false;

function appendBackendLog(chunk: Buffer | string): void {
  const text = String(chunk);
  for (const line of text.split(/\r?\n/)) {
    if (line.trim()) {
      backendLogTail.push(line.trim());
      if (backendLogTail.length > 25) backendLogTail.shift();
    }
  }
  if (logStream && backendLogBytes < MAX_LOG_BYTES) {
    backendLogBytes += Buffer.byteLength(text);
    if (backendLogBytes >= MAX_LOG_BYTES) {
      logStream.write("\n[log truncated: size limit reached]\n");
    } else {
      logStream.write(text);
    }
  }
}

function findFreePort(preferred = 17861): Promise<number> {
  return new Promise((resolve) => {
    const srv = net.createServer();
    srv.unref();
    srv.on("error", () => {
      const srv2 = net.createServer();
      srv2.listen(0, "127.0.0.1", () => {
        const addr = srv2.address() as net.AddressInfo;
        srv2.close(() => resolve(addr.port));
      });
    });
    srv.listen(preferred, "127.0.0.1", () => {
      const addr = srv.address() as net.AddressInfo;
      srv.close(() => resolve(addr.port));
    });
  });
}

function waitForHealth(port: number, timeoutMs = 60000): Promise<void> {
  const start = Date.now();
  return new Promise((resolve, reject) => {
    const failWithLogs = (prefix: string) => {
      const tail = backendLogTail.slice(-10).join("\n");
      const detail = tail ? `\n\n后台日志：\n${tail}` : "";
      const logHint = backendLogPath ? `\n\n完整日志：${backendLogPath}` : "";
      reject(new Error(`${prefix}${detail}${logHint}`));
    };
    let settled = false;
    const done = (fn: () => void) => {
      if (settled) return;
      settled = true;
      fn();
    };
    const ping = () => {
      if (settled) return;
      if (backendExitCode !== null) {
        done(() => failWithLogs(`VideoLab Pro 后台进程意外退出 (code=${backendExitCode})`));
        return;
      }
      const req = http.get(`http://127.0.0.1:${port}/api/videolab/health`, (res) => {
        res.resume();
        if (res.statusCode === 200) {
          done(resolve);
        } else {
          retry();
        }
      });
      req.on("error", retry);
      req.setTimeout(1500, () => {
        req.destroy();
        retry();
      });
    };
    const retry = () => {
      if (settled) return;
      if (backendExitCode !== null) {
        done(() => failWithLogs(`VideoLab Pro 后台进程意外退出 (code=${backendExitCode})`));
      } else if (Date.now() - start > timeoutMs) {
        done(() => failWithLogs("VideoLab Pro 后台服务启动超时，请检查杀毒软件是否拦截 videolab-backend.exe"));
      } else {
        setTimeout(ping, 450);
      }
    };
    ping();
  });
}

function startBackend(port: number): void {
  backendExitCode = null;
  backendLogTail = [];
  const userData = app.getPath("userData");
  const workspaceDir = path.join(userData, "workspace");
  const writableBundleDir = path.join(userData, "studio-bundle");
  fs.mkdirSync(workspaceDir, { recursive: true });
  backendLogPath = path.join(userData, "backend.log");
  try {
    logStream?.end();
    backendLogBytes = 0;
    logStream = fs.createWriteStream(backendLogPath, { flags: "w", encoding: "utf-8" });
    logStream.on("error", () => {
      logStream = null;
    });
    logStream.write(`=== VideoLab Pro Backend Start (${new Date().toISOString()}) ===\n`);
  } catch {
    logStream = null;
  }

  const env: NodeJS.ProcessEnv = {
    ...process.env,
    PYTHONUTF8: "1",
    PYTHONIOENCODING: "utf-8",
    VIDEOLAB_WORKSPACE: workspaceDir,
    VIDEOLAB_WRITABLE_BUNDLE_DIR: writableBundleDir,
  };

  if (app.isPackaged) {
    const resRoot = process.resourcesPath;
    const ffmpegDir = path.join(resRoot, "ffmpeg");
    const nodeDir = path.join(resRoot, "node");
    const studioDir = path.join(resRoot, "studio");
    const bundleDir = path.join(studioDir, "dist-bundle");
    const rvmModel = path.join(resRoot, "models", "rvm_mobilenetv3_fp32.onnx");
    const backendExe = path.join(resRoot, "backend", "videolab-backend.exe");

    env.PATH = `${ffmpegDir}${path.delimiter}${nodeDir}${path.delimiter}${env.PATH || ""}`;
    env.VIDEOLAB_NODE_PATH = path.join(nodeDir, "node.exe");
    env.VIDEOLAB_STUDIO_DIR = studioDir;
    env.AUTOCUT_STUDIO_DIR = studioDir;
    if (fs.existsSync(bundleDir)) {
      env.VIDEOLAB_STUDIO_BUNDLE = bundleDir;
    }
    if (fs.existsSync(rvmModel)) {
      env.VIDEOLAB_MATTING_ONNX = rvmModel;
    }

    backendProc = spawn(backendExe, ["--host", "127.0.0.1", "--port", String(port)], {
      env,
      windowsHide: true,
    });
  } else {
    const repoRoot = path.resolve(__dirname, "..", "..");
    const pyBin = process.platform === "win32" ? "python" : "python3";
    backendProc = spawn(
      pyBin,
      ["-m", "videolab.cli", "serve", "--host", "127.0.0.1", "--port", String(port)],
      { cwd: repoRoot, env }
    );
  }

  backendProc.stdout?.on("data", (d) => {
    console.log(`[videolab-backend] ${d}`);
    appendBackendLog(d);
  });
  backendProc.stderr?.on("data", (d) => {
    console.error(`[videolab-backend] ${d}`);
    appendBackendLog(d);
  });
  backendProc.on("error", (err) => {
    appendBackendLog(`spawn error: ${err.message}\n`);
    backendExitCode = -1;
  });
  backendProc.on("exit", (code) => {
    backendExitCode = code ?? 1;
    appendBackendLog(`backend exited with code ${backendExitCode}\n`);
  });
}

function stopBackend(): void {
  const proc = backendProc;
  backendProc = null;
  if (!proc || proc.pid === undefined || backendExitCode !== null) return;
  if (process.platform === "win32") {
    const r = spawnSync("taskkill", ["/PID", String(proc.pid), "/T", "/F"], { timeout: 8000 });
    if (r.status !== 0) {
      try {
        proc.kill();
      } catch {
        // already gone
      }
    }
  } else {
    try {
      proc.kill("SIGTERM");
    } catch {
      // already gone
    }
  }
  try {
    logStream?.end();
  } catch {
    // ignore
  }
}

async function createWindow() {
  const port = await findFreePort(17861);
  startBackend(port);

  mainWindow = new BrowserWindow({
    width: 1460,
    height: 920,
    minWidth: 1120,
    minHeight: 720,
    backgroundColor: "#090A0D",
    title: "VideoLab Pro — AI 视频精剪与数字人工作台",
    autoHideMenuBar: true,
    webPreferences: {
      preload: path.join(__dirname, "preload.js"),
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: true,
    },
  });

  const appOrigin = `http://127.0.0.1:${port}`;
  const wc = mainWindow.webContents;
  wc.on("will-navigate", (ev, url) => {
    if (url.startsWith("data:text/html")) return;
    if (!url.startsWith(appOrigin + "/") && url !== appOrigin) {
      ev.preventDefault();
      if (/^https?:\/\//i.test(url)) void shell.openExternal(url);
    }
  });
  wc.setWindowOpenHandler(({ url }) => {
    if (/^https?:\/\//i.test(url)) void shell.openExternal(url);
    return { action: "deny" };
  });
  // Block drag-and-drop file navigation (dropping a file would replace the app page)
  wc.on("will-prevent-unload", (ev) => ev.preventDefault());
  wc.session.on("will-download", (_ev, item) => {
    const dir = app.getPath("downloads");
    const safeName = path.basename(item.getFilename()) || "download";
    item.setSaveDialogOptions({
      title: "保存 VideoLab Pro 导出文件",
      defaultPath: path.join(dir, safeName),
    });
  });
  wc.on("dom-ready", () => {
    void wc.executeJavaScript(
      `window.addEventListener("dragover",e=>{if(!e.target||!e.target.closest||!e.target.closest("[data-dropzone]"))e.preventDefault()});` +
        `window.addEventListener("drop",e=>{if(!e.target||!e.target.closest||!e.target.closest("[data-dropzone]"))e.preventDefault()});`,
      true
    ).catch(() => undefined);
  });

  mainWindow.loadURL(
    "data:text/html;charset=utf-8," +
      encodeURIComponent(
        `<body style="background:#090A0D;color:#F5C518;font-family:'Microsoft YaHei',sans-serif;display:flex;flex-direction:column;align-items:center;justify-content:center;height:100vh;margin:0;gap:12px">
          <h2 style="margin:0;letter-spacing:1px">VideoLab Pro 启动中，正在检测本机显卡与渲染引擎...</h2>
          <p style="margin:0;color:#94A3B8;font-size:14px">首次启动需初始化本地渲染缓存，请稍候约 5-15 秒</p>
        </body>`
      )
  );

  try {
    await waitForHealth(port);
    if (!quitting && mainWindow && !mainWindow.isDestroyed()) {
      await mainWindow.loadURL(`http://127.0.0.1:${port}`);
    }
  } catch (err) {
    if (!quitting) dialog.showErrorBox("启动失败", `${err}`);
  }
}

ipcMain.handle("dialog:selectVideo", async () => {
  const opts: Electron.OpenDialogOptions = {
    title: "选择口播或数字人视频",
    properties: ["openFile"],
    filters: [
      { name: "视频文件", extensions: ["mp4", "mov", "mkv", "avi", "webm", "m4v"] },
      { name: "所有文件", extensions: ["*"] },
    ],
  };
  const res = mainWindow ? await dialog.showOpenDialog(mainWindow, opts) : await dialog.showOpenDialog(opts);
  if (res.canceled || res.filePaths.length === 0) return "";
  return res.filePaths[0];
});

ipcMain.handle("dialog:selectMedia", async () => {
  const opts: Electron.OpenDialogOptions = {
    title: "选择实拍空镜视频或图片素材",
    properties: ["openFile"],
    filters: [
      { name: "视频与图片", extensions: ["mp4", "mov", "mkv", "avi", "webm", "m4v", "jpg", "jpeg", "png", "webp"] },
      { name: "所有文件", extensions: ["*"] },
    ],
  };
  const res = mainWindow ? await dialog.showOpenDialog(mainWindow, opts) : await dialog.showOpenDialog(opts);
  if (res.canceled || res.filePaths.length === 0) return "";
  return res.filePaths[0];
});

ipcMain.handle("dialog:selectMediaFiles", async () => {
  const opts: Electron.OpenDialogOptions = {
    title: "批量选择录屏视频或界面截图（可按住 Ctrl/Shift 多选）",
    properties: ["openFile", "multiSelections"],
    filters: [
      { name: "视频与图片", extensions: ["mp4", "mov", "mkv", "avi", "webm", "m4v", "jpg", "jpeg", "png", "webp"] },
      { name: "所有文件", extensions: ["*"] },
    ],
  };
  const res = mainWindow ? await dialog.showOpenDialog(mainWindow, opts) : await dialog.showOpenDialog(opts);
  if (res.canceled) return [];
  return res.filePaths || [];
});

const BLOCKED_EXT = new Set([".exe", ".bat", ".cmd", ".com", ".msi", ".ps1", ".vbs", ".js", ".jse", ".wsf", ".scr", ".lnk", ".reg", ".sh", ".app", ".jar", ".hta", ".cpl"]);

function validateUserPath(targetPath: unknown, allowExecutable: boolean): string | null {
  if (typeof targetPath !== "string" || !targetPath || targetPath.length > 1024) return null;
  if (targetPath.includes("\0") || /^[a-z][a-z0-9+.-]+:\/\//i.test(targetPath)) return null;
  if (!path.isAbsolute(targetPath)) return null;
  const resolved = path.resolve(targetPath);
  if (!fs.existsSync(resolved)) return null;
  if (!allowExecutable && BLOCKED_EXT.has(path.extname(resolved).toLowerCase())) return null;
  return resolved;
}

ipcMain.handle("shell:openPath", async (_ev, targetPath: string) => {
  const p = validateUserPath(targetPath, false);
  if (p) await shell.openPath(p);
});

ipcMain.handle("shell:showItemInFolder", async (_ev, targetPath: string) => {
  const p = validateUserPath(targetPath, true);
  if (p) shell.showItemInFolder(p);
});

if (!app.requestSingleInstanceLock()) {
  app.quit();
} else {
  app.on("second-instance", () => {
    if (mainWindow) {
      if (mainWindow.isMinimized()) mainWindow.restore();
      mainWindow.focus();
    }
  });
  app.whenReady().then(createWindow);
}
app.on("before-quit", () => {
  quitting = true;
  stopBackend();
});
app.on("window-all-closed", () => {
  stopBackend();
  if (process.platform !== "darwin") app.quit();
});
