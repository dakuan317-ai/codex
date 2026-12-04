import { app, BrowserWindow, dialog, ipcMain, shell } from "electron";
import { ChildProcess, spawn, spawnSync } from "child_process";
import * as fs from "fs";
import * as http from "http";
import * as net from "net";
import * as path from "path";

let backendProc: ChildProcess | null = null;
let mainWindow: BrowserWindow | null = null;

function findFreePort(preferred = 17860): Promise<number> {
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

function waitForHealth(port: number, timeoutMs = 45000): Promise<void> {
  const start = Date.now();
  return new Promise((resolve, reject) => {
    const ping = () => {
      const req = http.get(`http://127.0.0.1:${port}/api/health`, (res) => {
        if (res.statusCode === 200) {
          resolve();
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
      if (Date.now() - start > timeoutMs) {
        reject(new Error("Backend startup timed out"));
      } else {
        setTimeout(ping, 400);
      }
    };
    ping();
  });
}

function startBackend(port: number): void {
  const userData = app.getPath("userData");
  const workspaceDir = path.join(userData, "jobs");
  const envFile = path.join(userData, ".env");
  fs.mkdirSync(workspaceDir, { recursive: true });

  const env: NodeJS.ProcessEnv = {
    ...process.env,
    AUTOCUT_WORKSPACE: workspaceDir,
    AUTOCUT_ENV_FILE: envFile,
  };

  if (app.isPackaged) {
    const resRoot = process.resourcesPath;
    const ffmpegDir = path.join(resRoot, "ffmpeg");
    const nodeDir = path.join(resRoot, "node");
    const studioDir = path.join(resRoot, "studio");
    const bundleDir = path.join(studioDir, "dist-bundle");
    const backendExe = path.join(resRoot, "backend", "autocut-backend.exe");

    env.PATH = `${ffmpegDir}${path.delimiter}${nodeDir}${path.delimiter}${env.PATH || ""}`;
    env.AUTOCUT_ROOT = path.join(resRoot, "backend");
    env.AUTOCUT_NODE_PATH = path.join(nodeDir, "node.exe");
    env.AUTOCUT_STUDIO_DIR = studioDir;
    if (fs.existsSync(bundleDir)) {
      env.AUTOCUT_STUDIO_BUNDLE = bundleDir;
    }

    backendProc = spawn(backendExe, ["--host", "127.0.0.1", "--port", String(port)], {
      env,
      windowsHide: true,
    });
  } else {
    // Development mode: run directly from repo root
    const repoRoot = path.resolve(__dirname, "..", "..");
    env.AUTOCUT_ROOT = repoRoot;
    const pyBin = process.platform === "win32" ? "python" : "python3";
    backendProc = spawn(
      pyBin,
      ["-m", "autocut.cli", "ui", "--host", "127.0.0.1", "--port", String(port), "--no-browser"],
      { cwd: repoRoot, env }
    );
  }

  backendProc.stdout?.on("data", (d) => console.log(`[backend] ${d}`));
  backendProc.stderr?.on("data", (d) => console.error(`[backend] ${d}`));
}

function stopBackend(): void {
  if (!backendProc || backendProc.killed) return;
  if (process.platform === "win32" && backendProc.pid) {
    spawnSync("taskkill", ["/PID", String(backendProc.pid), "/T", "/F"]);
  } else {
    backendProc.kill("SIGTERM");
  }
  backendProc = null;
}

async function createWindow() {
  const port = await findFreePort(17860);
  startBackend(port);

  mainWindow = new BrowserWindow({
    width: 1340,
    height: 880,
    minWidth: 1024,
    minHeight: 700,
    backgroundColor: "#090A0D",
    title: "AutoCut Studio",
    autoHideMenuBar: true,
    webPreferences: {
      preload: path.join(__dirname, "preload.js"),
      contextIsolation: true,
      nodeIntegration: false,
    },
  });

  mainWindow.loadURL(
    "data:text/html;charset=utf-8," +
      encodeURIComponent(
        `<body style="background:#090A0D;color:#F5C518;font-family:sans-serif;display:flex;align-items:center;justify-content:center;height:100vh;margin:0"><h2>AutoCut Studio 启动中，请稍候...</h2></body>`
      )
  );

  try {
    await waitForHealth(port);
    await mainWindow.loadURL(`http://127.0.0.1:${port}`);
  } catch (err) {
    dialog.showErrorBox("启动失败", `本地后台服务启动超时：${err}`);
  }
}

ipcMain.handle("dialog:selectVideo", async () => {
  const res = await dialog.showOpenDialog({
    title: "选择口播或数字人视频",
    properties: ["openFile"],
    filters: [{ name: "视频文件", extensions: ["mp4", "mov", "mkv", "avi", "webm"] }],
  });
  if (res.canceled || res.filePaths.length === 0) return "";
  return res.filePaths[0];
});

ipcMain.handle("shell:openPath", async (_ev, targetPath: string) => {
  if (targetPath) {
    await shell.openPath(targetPath);
  }
});

app.whenReady().then(createWindow);
app.on("before-quit", stopBackend);
app.on("window-all-closed", () => {
  stopBackend();
  if (process.platform !== "darwin") app.quit();
});
