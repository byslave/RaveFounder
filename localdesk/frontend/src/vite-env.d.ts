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
  trust?: string;
};

type DocumentInfo = {
  document_id: string;
  filename: string;
  page_count: number;
  status: string;
  empty_pages?: number[];
  truncated?: boolean;
  ocr_pages?: number[];
  error_message?: string | null;
  missing_original?: boolean;
  duplicate?: boolean;
  uploaded_at?: string;
  file_format?: string;
};

type ConversationMessage = {
  message_id: string;
  role: "user" | "assistant";
  content: string;
  created_at: string;
  sources?: SourceRef[];
};

type ConversationInfo = {
  conversation_id: string;
  title: string;
  created_at: string;
  updated_at: string;
  messages?: ConversationMessage[];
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
  active_conversation_id?: string;
  authenticated?: boolean;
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
  retryDocument: (documentId: string) => Promise<DocumentInfo>;
  resetChat: () => Promise<void>;
  listConversations: () => Promise<{ conversations: ConversationInfo[]; active_conversation_id: string }>;
  openConversation: (conversationId: string) => Promise<ConversationInfo & { messages: ConversationMessage[] }>;
  deleteConversation: (conversationId: string) => Promise<void>;
  login: (username: string, password: string, serverUrl: string) => Promise<{ username: string; role: string }>;
  logout: () => Promise<void>;
  testConnection: (serverUrl: string) => Promise<{ ok: boolean; server_url: string }>;
}

interface Window {
  localdesk: LocalDeskApi;
}
