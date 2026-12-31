import { DragEvent, FormEvent, useEffect, useMemo, useState } from "react";

type Message = {
  id: string;
  role: "user" | "assistant";
  content: string;
  sources?: Array<{ filename?: string; page: number }>;
};

type DocumentInfo = {
  document_id: string;
  filename: string;
  page_count: number;
  status: string;
  empty_pages?: number[];
  truncated?: boolean;
  ocr_pages?: number[];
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
};

const EMPTY_STATUS: AppStatus = {
  backend: "unknown",
  ollama_available: false,
  model_available: false,
  model: "qwen3:4b",
};

function cleanError(err: unknown, fallback: string): string {
  const message = err instanceof Error ? err.message : fallback;
  return message.replace(/^Error invoking remote method '[^']+': (Error: )?/, "");
}

export default function App() {
  const [status, setStatus] = useState<AppStatus>(EMPTY_STATUS);
  const [documents, setDocuments] = useState<DocumentInfo[]>([]);
  const [messages, setMessages] = useState<Message[]>([]);
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(false);
  const [processing, setProcessing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [sidebarOpen, setSidebarOpen] = useState(true);
  const [dragging, setDragging] = useState(false);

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
        if (!cancelled) setStatus(next);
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

  async function refreshDocuments() {
    const listed = await window.localdesk.listDocuments();
    setDocuments(listed.documents);
  }

  async function applyUpload(uploaded: DocumentInfo | null) {
    if (!uploaded) return;
    await refreshDocuments();
  }

  async function onUpload() {
    setError(null);
    setProcessing(true);
    try {
      await applyUpload(await window.localdesk.pickAndUploadPdf());
    } catch (err) {
      setError(cleanError(err, "PDF yüklenemedi."));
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
      setError(cleanError(err, "PDF yüklenemedi."));
    } finally {
      setProcessing(false);
    }
  }

  async function onRemove(documentId: string) {
    setError(null);
    try {
      await window.localdesk.clearDocument(documentId);
      await refreshDocuments();
    } catch (err) {
      setError(cleanError(err, "Belge kaldırılamadı."));
    }
  }

  async function onNewConversation() {
    setError(null);
    setMessages([]);
    try {
      await window.localdesk.resetChat();
    } catch (err) {
      setError(cleanError(err, "Sohbet sıfırlanamadı."));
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
      const result = documents.length
        ? await window.localdesk.askDocuments(text)
        : await window.localdesk.sendChat(text);
      setMessages((current) => [
        ...current,
        {
          id: crypto.randomUUID(),
          role: "assistant",
          content: result.answer,
          sources: result.sources,
        },
      ]);
    } catch (err) {
      setError(cleanError(err, "Yanıt alınamadı."));
    } finally {
      setBusy(false);
    }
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
          <h2>Belgeler</h2>
          {processing ? <p className="meta">PDF işleniyor. Gerekirse yerel OCR uygulanıyor…</p> : null}
          {documents.length === 0 ? (
            <p className="meta">PDF'yi sohbete sürükleyin veya ataş ile seçin.</p>
          ) : (
            <ul className="doc-list">
              {documents.map((document) => (
                <li key={document.document_id}>
                  <div>
                    <strong>{document.filename}</strong>
                    <span>
                      {document.page_count} sayfa · hazır
                      {document.empty_pages?.length ? ` · boş sayfa: ${document.empty_pages.join(", ")}` : ""}
                      {document.truncated ? " · metin kısaltıldı" : ""}
                      {document.ocr_pages?.length ? ` · OCR sayfa: ${document.ocr_pages.join(", ")}` : ""}
                    </span>
                  </div>
                  <button type="button" className="text-button" onClick={() => onRemove(document.document_id)}>
                    Kaldır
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
            <h2>{documents.length ? "Belge soruları" : "Sohbet"}</h2>
            <p>
              {documents.length
                ? `${documents.length} belge yüklü. Yanıtlar yalnızca bu belgelerdeki kanıta dayanır.`
                : "Türkçe yerel sohbet. PDF'yi ataş ile seçin veya sohbete bırakın."}
            </p>
          </div>
        </header>

        <div className="messages">
          {dragging ? <div className="drop-hint">PDF dosyasını buraya bırakın</div> : null}
          {messages.length === 0 ? (
            <div className="empty">Bir soru yazın. PDF yüklüyse yanıtın altında kaynak dosya ve sayfa görünür.</div>
          ) : (
            messages.map((message) => (
              <article key={message.id} className={`bubble ${message.role}`}>
                <p>{message.content}</p>
                {message.role === "assistant" && message.sources && message.sources.length > 0 ? (
                  <footer>
                    {message.sources
                      .map((source) => `${source.filename || "belge.pdf"}, Sayfa ${source.page}`)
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
            aria-label="PDF ekle"
            title="PDF ekle"
          >
            <PaperclipIcon />
          </button>
          <textarea
            value={draft}
            onChange={(event) => setDraft(event.target.value)}
            placeholder="Sorunuzu yazın veya PDF bırakın"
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
