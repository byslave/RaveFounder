const { contextBridge, ipcRenderer } = require("electron");

contextBridge.exposeInMainWorld("attack", {
  invoke: (channel, ...args) => ipcRenderer.invoke(channel, ...args),
});
