import { app, BrowserWindow, dialog, ipcMain, shell } from "electron";
import { ChildProcess, spawn, spawnSync } from "child_process";
import * as fs from "fs";
import * as http from "http";
import * as net from "net";
import * as path from "path";

let backendProc: ChildProcess | null = null;
let mainWindow: BrowserWindow | null = null;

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
    const ping = () => {
      const req = http.get(`http://127.0.0.1:${port}/api/videolab/health`, (res) => {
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
        reject(new Error("VideoLab Pro 后台服务启动超时，请检查杀毒软件是否拦截 videolab-backend.exe"));
      } else {
        setTimeout(ping, 450);
      }
    };
    ping();
  });
}

function startBackend(port: number): void {
  const userData = app.getPath("userData");
  const workspaceDir = path.join(userData, "workspace");
  const writableBundleDir = path.join(userData, "studio-bundle");
  fs.mkdirSync(workspaceDir, { recursive: true });

  const env: NodeJS.ProcessEnv = {
    ...process.env,
    VIDEOLAB_WORKSPACE: workspaceDir,
    VIDEOLAB_WRITABLE_BUNDLE_DIR: writableBundleDir,
  };

  if (app.isPackaged) {
    const resRoot = process.resourcesPath;
    const ffmpegDir = path.join(resRoot, "ffmpeg");
    const nodeDir = path.join(resRoot, "node");
    const studioDir = path.join(resRoot, "studio");
    const bundleDir = path.join(studioDir, "dist-bundle");
    const backendExe = path.join(resRoot, "backend", "videolab-backend.exe");

    env.PATH = `${ffmpegDir}${path.delimiter}${nodeDir}${path.delimiter}${env.PATH || ""}`;
    env.VIDEOLAB_NODE_PATH = path.join(nodeDir, "node.exe");
    env.VIDEOLAB_STUDIO_DIR = studioDir;
    env.AUTOCUT_STUDIO_DIR = studioDir;
    if (fs.existsSync(bundleDir)) {
      env.VIDEOLAB_STUDIO_BUNDLE = bundleDir;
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

  backendProc.stdout?.on("data", (d) => console.log(`[videolab-backend] ${d}`));
  backendProc.stderr?.on("data", (d) => console.error(`[videolab-backend] ${d}`));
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
    },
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
    await mainWindow.loadURL(`http://127.0.0.1:${port}`);
  } catch (err) {
    dialog.showErrorBox("启动失败", `${err}`);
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
