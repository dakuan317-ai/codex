import { contextBridge, ipcRenderer } from "electron";

contextBridge.exposeInMainWorld("videolabDesktop", {
  selectVideoFile: (): Promise<string> => ipcRenderer.invoke("dialog:selectVideo"),
  selectMediaFile: (): Promise<string> => ipcRenderer.invoke("dialog:selectMedia"),
  selectMediaFiles: (): Promise<string[]> => ipcRenderer.invoke("dialog:selectMediaFiles"),
  openPath: (targetPath: string): Promise<void> => ipcRenderer.invoke("shell:openPath", targetPath),
  showItemInFolder: (targetPath: string): Promise<void> => ipcRenderer.invoke("shell:showItemInFolder", targetPath),
});
