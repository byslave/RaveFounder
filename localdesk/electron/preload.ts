import { contextBridge, ipcRenderer } from "electron";

contextBridge.exposeInMainWorld("localdesk", {
  getStatus: () => ipcRenderer.invoke("localdesk:status"),
  sendChat: (message: string) => ipcRenderer.invoke("localdesk:chat", message),
  pickAndUploadPdf: () => ipcRenderer.invoke("localdesk:upload-pdf"),
  askDocument: (documentId: string, question: string) =>
    ipcRenderer.invoke("localdesk:ask", documentId, question),
  clearDocument: (documentId: string) => ipcRenderer.invoke("localdesk:clear-document", documentId),
});
