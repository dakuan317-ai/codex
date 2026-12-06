import { contextBridge, ipcRenderer } from "electron";

contextBridge.exposeInMainWorld("videolabDesktop", {
  selectVideoFile: (): Promise<string> => ipcRenderer.invoke("dialog:selectVideo"),
  selectMediaFile: (): Promise<string> => ipcRenderer.invoke("dialog:selectMedia"),
  openPath: (targetPath: string): Promise<void> => ipcRenderer.invoke("shell:openPath", targetPath),
});
