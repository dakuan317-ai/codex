import { contextBridge, ipcRenderer } from "electron";

contextBridge.exposeInMainWorld("videolabDesktop", {
  selectVideoFile: (): Promise<string> => ipcRenderer.invoke("dialog:selectVideo"),
  openPath: (targetPath: string): Promise<void> => ipcRenderer.invoke("shell:openPath", targetPath),
});
