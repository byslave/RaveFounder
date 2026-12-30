/// <reference types="vite/client" />

type SourceRef = {
  page: number;
  excerpt: string;
};

type ChatResult = {
  answer: string;
  pages?: number[];
  sources?: SourceRef[];
};

type DocumentInfo = {
  document_id: string;
  filename: string;
  page_count: number;
  status: string;
};

type AppStatus = {
  backend: string;
  ollama_available: boolean;
  model_available: boolean;
  model: string;
  backend_error?: string;
};

interface LocalDeskApi {
  getStatus: () => Promise<AppStatus>;
  sendChat: (message: string) => Promise<ChatResult>;
  pickAndUploadPdf: () => Promise<DocumentInfo | null>;
  uploadDroppedPdf: (file: File) => Promise<DocumentInfo>;
  askDocument: (documentId: string, question: string) => Promise<ChatResult>;
  clearDocument: (documentId: string) => Promise<void>;
}

interface Window {
  localdesk: LocalDeskApi;
}
