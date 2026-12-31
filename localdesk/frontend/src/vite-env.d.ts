/// <reference types="vite/client" />

type SourceRef = {
  page: number;
  excerpt: string;
  filename?: string;
  document_id?: string;
};

type ChatResult = {
  answer: string;
  pages?: number[];
  sources?: SourceRef[];
  conflict?: boolean;
};

type DocumentInfo = {
  document_id: string;
  filename: string;
  page_count: number;
  status: string;
  empty_pages?: number[];
  truncated?: boolean;
};

type AppStatus = {
  backend: string;
  ollama_available: boolean;
  model_available: boolean;
  model: string;
  backend_error?: string;
  document_count?: number;
  embed_model?: string | null;
  embed_available?: boolean;
  ocr_available?: boolean;
  tesseract_available?: boolean;
  ocr_languages?: string[];
  ocr_missing_languages?: string[];
};

interface LocalDeskApi {
  getStatus: () => Promise<AppStatus>;
  sendChat: (message: string) => Promise<ChatResult>;
  pickAndUploadPdf: () => Promise<DocumentInfo | null>;
  uploadDroppedPdf: (file: File) => Promise<DocumentInfo>;
  listDocuments: () => Promise<{ documents: DocumentInfo[] }>;
  askDocuments: (question: string) => Promise<ChatResult>;
  askDocument: (documentId: string, question: string) => Promise<ChatResult>;
  clearDocument: (documentId: string) => Promise<void>;
  resetChat: () => Promise<void>;
}

interface Window {
  localdesk: LocalDeskApi;
}
