import { contextBridge, ipcRenderer, webUtils } from "electron";

contextBridge.exposeInMainWorld("localdesk", {
  getStatus: () => ipcRenderer.invoke("localdesk:status"),
  sendChat: (message: string) => ipcRenderer.invoke("localdesk:chat", message),
  pickAndUploadPdf: () => ipcRenderer.invoke("localdesk:upload-pdf"),
  uploadDroppedPdf: (file: File) => {
    const filePath = webUtils.getPathForFile(file);
    return ipcRenderer.invoke("localdesk:upload-pdf-path", filePath, file.name);
  },
  listDocuments: () => ipcRenderer.invoke("localdesk:list-documents"),
  askDocuments: (question: string) => ipcRenderer.invoke("localdesk:ask-all", question),
  askDocument: (documentId: string, question: string) =>
    ipcRenderer.invoke("localdesk:ask", documentId, question),
  clearDocument: (documentId: string) => ipcRenderer.invoke("localdesk:clear-document", documentId),
  resetChat: () => ipcRenderer.invoke("localdesk:reset-chat"),
});
