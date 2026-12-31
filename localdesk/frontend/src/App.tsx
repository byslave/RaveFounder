import { DragEvent, FormEvent, useEffect, useMemo, useState } from "react";

type Message = {
  id: string;
  role: "user" | "assistant";
  content: string;
  sources?: Array<{ filename?: string; page: number }>;
  trust?: string;
};

const TRUST_LABELS: Record<string, string> = {
  belgeden_bulundu: "Belgeden bulundu",
  hesaplandi: "Hesaplandı",
  karsilastirildi: "Belgeler arasında karşılaştırıldı",
  dogrulanamadi: "Doğrulanamadı",
  eksik_bilgi: "Eksik bilgi",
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
  uploaded_at?: string;
  file_format?: string;
  duplicate?: boolean;
};

type ConversationInfo = {
  conversation_id: string;
  title: string;
  created_at: string;
  updated_at: string;
};

type AppStatus = {
  backend: string;
  ollama_available: boolean;
  model_available: boolean;
  model: string;
  backend_error?: string;
  embed_available?: boolean;
  ocr_available?: boolean;
  ocr_missing_languages?: string[];
  active_conversation_id?: string;
};

const EMPTY_STATUS: AppStatus = {
  backend: "unknown",
  ollama_available: false,
  model_available: false,
  model: "qwen3:4b",
};

const STATUS_LABELS: Record<string, string> = {
  uploaded: "Yüklendi",
  processing: "İşleniyor",
  ready: "Hazır",
  failed: "Başarısız",
};

function cleanError(err: unknown, fallback: string): string {
  const message = err instanceof Error ? err.message : fallback;
  return message.replace(/^Error invoking remote method '[^']+': (Error: )?/, "");
}

function formatTime(value?: string): string {
  if (!value) return "";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleString("tr-TR");
}

export default function App() {
  const [status, setStatus] = useState<AppStatus>(EMPTY_STATUS);
  const [documents, setDocuments] = useState<DocumentInfo[]>([]);
  const [conversations, setConversations] = useState<ConversationInfo[]>([]);
  const [activeConversationId, setActiveConversationId] = useState<string | null>(null);
  const [messages, setMessages] = useState<Message[]>([]);
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(false);
  const [processing, setProcessing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [sidebarOpen, setSidebarOpen] = useState(true);
  const [dragging, setDragging] = useState(false);
  const [authenticated, setAuthenticated] = useState(false);
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [serverUrl, setServerUrl] = useState("http://127.0.0.1:8765");

  const readyDocuments = documents.filter((document) => document.status === "ready" && !document.missing_original);

  const statusLabel = useMemo(() => {
    if (status.backend_error) return status.backend_error;
    if (status.backend !== "ok") return "Yerel backend hazır değil.";
    if (!status.ollama_available) return "Ollama çalışmıyor. Ollama'yı başlatın.";
    if (!status.model_available) return `${status.model} yüklü değil. Komut: ollama pull ${status.model}`;
    const extras = [
      status.ocr_available
        ? "OCR hazır"
        : status.ocr_missing_languages?.length
          ? `OCR dil paketi eksik: ${status.ocr_missing_languages.join(", ")}`
          : "OCR yok",
      status.embed_available ? "anlamsal arama hazır" : "anlamsal arama kapalı",
    ];
    return `Yerel model hazır: ${status.model} · ${extras.join(" · ")}`;
  }, [status]);

  useEffect(() => {
    let cancelled = false;
    async function refresh() {
      try {
        const next = await window.localdesk.getStatus();
        if (!cancelled) {
          setStatus(next);
          setAuthenticated(Boolean(next.authenticated));
        }
      } catch (err) {
        if (!cancelled) {
          setStatus({
            ...EMPTY_STATUS,
            backend_error: cleanError(err, "Durum alınamadı."),
          });
        }
      }
    }
    refresh();
    const timer = window.setInterval(refresh, 8000);
    return () => {
      cancelled = true;
      window.clearInterval(timer);
    };
  }, []);

  useEffect(() => {
    if (authenticated) void refreshLibrary();
  }, [authenticated]);

  useEffect(() => {
    if (!documents.some((document) => document.status === "processing" || document.status === "uploaded")) {
      return;
    }
    const timer = window.setInterval(() => {
      void refreshDocuments();
    }, 1000);
    return () => window.clearInterval(timer);
  }, [documents]);

  async function refreshDocuments() {
    const listed = await window.localdesk.listDocuments();
    setDocuments(listed.documents);
  }

  async function refreshConversations() {
    const listed = await window.localdesk.listConversations();
    setConversations(listed.conversations);
    setActiveConversationId(listed.active_conversation_id);
    return listed.active_conversation_id;
  }

  async function refreshLibrary() {
    try {
      await refreshDocuments();
      const conversationId = await refreshConversations();
      if (conversationId) {
        await openConversation(conversationId, false);
      }
    } catch (err) {
      setError(cleanError(err, "Kütüphane yüklenemedi."));
    }
  }

  async function applyUpload(uploaded: DocumentInfo | null) {
    if (!uploaded) return;
    await refreshDocuments();
    if (uploaded.duplicate) {
      setError("Bu dosya daha önce yüklendi.");
    }
  }

  async function onUpload() {
    setError(null);
    setProcessing(true);
    try {
      await applyUpload(await window.localdesk.pickAndUploadPdf());
    } catch (err) {
      setError(cleanError(err, "Dosya yüklenemedi."));
      await refreshDocuments();
    } finally {
      setProcessing(false);
    }
  }

  async function onDrop(event: DragEvent<HTMLElement>) {
    event.preventDefault();
    setDragging(false);
    const file = event.dataTransfer.files[0];
    if (!file) return;
    setError(null);
    setProcessing(true);
    try {
      await applyUpload(await window.localdesk.uploadDroppedPdf(file));
    } catch (err) {
      setError(cleanError(err, "Dosya yüklenemedi."));
      await refreshDocuments();
    } finally {
      setProcessing(false);
    }
  }

  async function onRemove(documentId: string) {
    if (!window.confirm("Bu belge kalıcı olarak silinsin mi?")) return;
    setError(null);
    try {
      await window.localdesk.clearDocument(documentId);
      await refreshDocuments();
    } catch (err) {
      setError(cleanError(err, "Belge kaldırılamadı."));
    }
  }

  async function onRetry(documentId: string) {
    setError(null);
    setProcessing(true);
    try {
      await window.localdesk.retryDocument(documentId);
      await refreshDocuments();
    } catch (err) {
      setError(cleanError(err, "Belge yeniden işlenemedi."));
      await refreshDocuments();
    } finally {
      setProcessing(false);
    }
  }

  async function onNewConversation() {
    setError(null);
    setMessages([]);
    try {
      await window.localdesk.resetChat();
      await refreshConversations();
    } catch (err) {
      setError(cleanError(err, "Sohbet sıfırlanamadı."));
    }
  }

  async function openConversation(conversationId: string, refreshList = true) {
    const conversation = await window.localdesk.openConversation(conversationId);
    setActiveConversationId(conversation.conversation_id);
    setMessages(
      conversation.messages.map((message) => ({
        id: message.message_id,
        role: message.role,
        content: message.content,
        sources: message.sources,
      })),
    );
    if (refreshList) await refreshConversations();
  }

  async function onDeleteConversation(conversationId: string) {
    if (!window.confirm("Bu sohbet silinsin mi?")) return;
    setError(null);
    try {
      await window.localdesk.deleteConversation(conversationId);
      if (activeConversationId === conversationId) {
        setMessages([]);
      }
      const nextId = await refreshConversations();
      if (nextId) await openConversation(nextId, false);
    } catch (err) {
      setError(cleanError(err, "Sohbet silinemedi."));
    }
  }

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    const text = draft.trim();
    if (!text || busy) return;
    setDraft("");
    setError(null);
    setBusy(true);
    setMessages((current) => [...current, { id: crypto.randomUUID(), role: "user", content: text }]);
    try {
      const result = readyDocuments.length
        ? await window.localdesk.askDocuments(text)
        : await window.localdesk.sendChat(text);
      setMessages((current) => [
        ...current,
        {
          id: crypto.randomUUID(),
          role: "assistant",
          content: result.answer,
          sources: result.sources,
          trust: result.trust,
        },
      ]);
      await refreshConversations();
    } catch (err) {
      setError(cleanError(err, "Yanıt alınamadı."));
    } finally {
      setBusy(false);
    }
  }

  async function onLogin(event: FormEvent) {
    event.preventDefault();
    setError(null);
    try {
      await window.localdesk.testConnection(serverUrl);
      await window.localdesk.login(username, password, serverUrl);
      setPassword("");
      setAuthenticated(true);
    } catch (err) {
      setError(cleanError(err, "Giriş yapılamadı."));
    }
  }

  async function onLogout() {
    await window.localdesk.logout();
    setAuthenticated(false);
    setMessages([]);
    setDocuments([]);
    setConversations([]);
  }

  if (!authenticated) {
    return (
      <div className="login-shell">
        <form className="login-card" onSubmit={onLogin}>
          <p className="eyebrow">Yerel ofis asistanı</p>
          <h1>LocalDesk AI</h1>
          <p className="lede">İstemci yalnızca ofis sunucusuna bağlanır. Model ve belgeler sunucuda kalır.</p>
          <label>
            Sunucu adresi
            <input value={serverUrl} onChange={(event) => setServerUrl(event.target.value)} />
          </label>
          <label>
            Kullanıcı adı
            <input value={username} onChange={(event) => setUsername(event.target.value)} />
          </label>
          <label>
            Parola
            <input type="password" value={password} onChange={(event) => setPassword(event.target.value)} />
          </label>
          {error ? <div className="error">{error}</div> : null}
          <button type="submit">Giriş yap</button>
        </form>
      </div>
    );
  }

  return (
    <div className={`shell ${sidebarOpen ? "" : "sidebar-collapsed"}`}>
      <aside className="sidebar">
        <div className="sidebar-top">
          <div>
            <p className="eyebrow">Yerel ofis asistanı</p>
            <h1>LocalDesk AI</h1>
          </div>
          <button
            type="button"
            className="icon-button"
            onClick={() => setSidebarOpen(false)}
            aria-label="Kenar çubuğunu kapat"
          >
            ‹
          </button>
        </div>
        <p className="lede">Belgeler bu bilgisayarda kalır. Bulut modele bağlanılmaz.</p>

        <section className="panel">
          <h2>Belge kütüphanesi</h2>
          {processing ? <p className="meta">Dosya işleniyor. Durum sunucudan izleniyor…</p> : null}
          {documents.length === 0 ? (
            <p className="meta">PDF, Word veya Excel dosyasını sohbete sürükleyin ya da ataş ile seçin.</p>
          ) : (
            <ul className="doc-list">
              {documents.map((document) => (
                <li key={document.document_id}>
                  <div>
                    <strong>{document.filename}</strong>
                    <span>
                      {STATUS_LABELS[document.status] || document.status}
                      {document.page_count ? ` · ${document.page_count} sayfa` : ""}
                      {document.empty_pages?.length ? ` · boş sayfa: ${document.empty_pages.join(", ")}` : ""}
                      {document.truncated ? " · metin kısaltıldı" : ""}
                      {document.ocr_pages?.length ? ` · OCR sayfa: ${document.ocr_pages.join(", ")}` : ""}
                      {document.missing_original ? " · orijinal dosya yok" : ""}
                      {document.error_message ? ` · ${document.error_message}` : ""}
                    </span>
                  </div>
                  <div className="row-actions">
                    {document.status === "failed" ? (
                      <button type="button" className="text-button" onClick={() => onRetry(document.document_id)}>
                        Yeniden dene
                      </button>
                    ) : null}
                    <button type="button" className="text-button" onClick={() => onRemove(document.document_id)}>
                      Kaldır
                    </button>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </section>

        <section className="panel">
          <h2>Sohbetler</h2>
          {conversations.length === 0 ? (
            <p className="meta">Kayıtlı sohbet yok.</p>
          ) : (
            <ul className="doc-list">
              {conversations.map((conversation) => (
                <li key={conversation.conversation_id}>
                  <button
                    type="button"
                    className={`conversation-button ${conversation.conversation_id === activeConversationId ? "active" : ""}`}
                    onClick={() => openConversation(conversation.conversation_id)}
                  >
                    <strong>{conversation.title}</strong>
                    <span>{formatTime(conversation.updated_at)}</span>
                  </button>
                  <button
                    type="button"
                    className="text-button"
                    onClick={() => onDeleteConversation(conversation.conversation_id)}
                  >
                    Sil
                  </button>
                </li>
              ))}
            </ul>
          )}
        </section>

        <section className="panel">
          <h2>Durum</h2>
          <p className={status.model_available ? "ok" : "warn"}>{statusLabel}</p>
        </section>

        <button type="button" className="secondary-button" onClick={onNewConversation} disabled={busy}>
          Yeni sohbet
        </button>
        <button type="button" className="secondary-button" onClick={onLogout}>
          Çıkış yap
        </button>
      </aside>

      <main
        className={`chat ${dragging ? "dragging" : ""}`}
        onDragEnter={(event) => {
          event.preventDefault();
          setDragging(true);
        }}
        onDragOver={(event) => {
          event.preventDefault();
          setDragging(true);
        }}
        onDragLeave={(event) => {
          if (event.currentTarget.contains(event.relatedTarget as Node)) return;
          setDragging(false);
        }}
        onDrop={onDrop}
      >
        <header className="chat-header">
          {!sidebarOpen ? (
            <button
              type="button"
              className="icon-button"
              onClick={() => setSidebarOpen(true)}
              aria-label="Kenar çubuğunu aç"
            >
              ›
            </button>
          ) : null}
          <div>
            <h2>{readyDocuments.length ? "Belge soruları" : "Sohbet"}</h2>
            <p>
              {readyDocuments.length
                ? `${readyDocuments.length} belge hazır. Yanıtlar yalnızca bu belgelerdeki kanıta dayanır.`
                : "Türkçe yerel sohbet. PDF, Word veya Excel dosyasını ataş ile seçin ya da sohbete bırakın."}
            </p>
          </div>
        </header>

        <div className="messages">
          {dragging ? <div className="drop-hint">Dosyayı buraya bırakın</div> : null}
          {messages.length === 0 ? (
            <div className="empty">Bir soru yazın. Belge yüklüyse yanıtın altında kaynak dosya ve sayfa görünür.</div>
          ) : (
            messages.map((message) => (
              <article key={message.id} className={`bubble ${message.role}`}>
                <p>{message.content}</p>
                {message.role === "assistant" && message.trust ? (
                  <p className="trust">{TRUST_LABELS[message.trust] || message.trust}</p>
                ) : null}
                {message.role === "assistant" && message.sources && message.sources.length > 0 ? (
                  <footer>
                    {message.sources
                      .map((source) => `${source.filename || "belge"}, Sayfa ${source.page}`)
                      .join(" · ")}
                  </footer>
                ) : null}
              </article>
            ))
          )}
          {busy ? <div className="loading">Yanıt hazırlanıyor…</div> : null}
        </div>

        {error ? <div className="error">{error}</div> : null}

        <form className="composer" onSubmit={onSubmit}>
          <button
            type="button"
            className="attach-button"
            onClick={onUpload}
            disabled={busy || processing}
            aria-label="Dosya ekle"
            title="Dosya ekle"
          >
            <PaperclipIcon />
          </button>
          <textarea
            value={draft}
            onChange={(event) => setDraft(event.target.value)}
            placeholder="Sorunuzu yazın veya dosya bırakın"
            rows={2}
            disabled={busy}
          />
          <button type="submit" disabled={busy || !draft.trim()}>
            Gönder
          </button>
        </form>
      </main>
    </div>
  );
}

function PaperclipIcon() {
  return (
    <svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true">
      <path
        d="M8.5 12.5 15 6a3 3 0 1 1 4.2 4.3l-8.1 8.1a4.5 4.5 0 0 1-6.4-6.4l8-8"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.8"
        strokeLinecap="round"
      />
    </svg>
  );
}
