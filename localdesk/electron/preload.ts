import { contextBridge, ipcRenderer } from "electron";

const MAX_UPLOAD_BYTES = 15 * 1024 * 1024;

contextBridge.exposeInMainWorld("localdesk", {
  getStatus: () => ipcRenderer.invoke("localdesk:status"),
  sendChat: (message: string) => ipcRenderer.invoke("localdesk:chat", message),
  pickAndUploadPdf: () => ipcRenderer.invoke("localdesk:upload-pdf"),
  uploadDroppedPdf: async (file: File) => {
    if (!file || typeof file.name !== "string" || typeof file.arrayBuffer !== "function") {
      throw new Error("Dosya okunamadı.");
    }
    if (file.size > MAX_UPLOAD_BYTES) {
      throw new Error("Dosya boyutu 15 MB sınırını aşıyor.");
    }
    const bytes = await file.arrayBuffer();
    return ipcRenderer.invoke("localdesk:upload-dropped", file.name, bytes);
  },
  listDocuments: () => ipcRenderer.invoke("localdesk:list-documents"),
  askDocuments: (question: string) => ipcRenderer.invoke("localdesk:ask-all", question),
  askDocument: (documentId: string, question: string) =>
    ipcRenderer.invoke("localdesk:ask", documentId, question),
  clearDocument: (documentId: string) => ipcRenderer.invoke("localdesk:clear-document", documentId),
  retryDocument: (documentId: string) => ipcRenderer.invoke("localdesk:retry-document", documentId),
  resetChat: () => ipcRenderer.invoke("localdesk:reset-chat"),
  listConversations: () => ipcRenderer.invoke("localdesk:list-conversations"),
  openConversation: (conversationId: string) => ipcRenderer.invoke("localdesk:open-conversation", conversationId),
  deleteConversation: (conversationId: string) => ipcRenderer.invoke("localdesk:delete-conversation", conversationId),
  login: (username: string, password: string, serverUrl: string) =>
    ipcRenderer.invoke("localdesk:login", username, password, serverUrl),
  logout: () => ipcRenderer.invoke("localdesk:logout"),
  testConnection: (serverUrl: string) => ipcRenderer.invoke("localdesk:test-connection", serverUrl),
});
