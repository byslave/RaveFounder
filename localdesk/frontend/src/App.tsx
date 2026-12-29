import { FormEvent, useEffect, useMemo, useState } from "react";

type Message = {
  id: string;
  role: "user" | "assistant";
  content: string;
  pages?: number[];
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
  const [documentInfo, setDocumentInfo] = useState<DocumentInfo | null>(null);
  const [messages, setMessages] = useState<Message[]>([]);
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const statusLabel = useMemo(() => {
    if (status.backend_error) return status.backend_error;
    if (status.backend !== "ok") return "Yerel backend hazır değil.";
    if (!status.ollama_available) return "Ollama çalışmıyor. Ollama'yı başlatın.";
    if (!status.model_available) return "qwen3:4b yüklü değil. Komut: ollama pull qwen3:4b";
    return "Yerel model hazır.";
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

  async function onUpload() {
    setError(null);
    setBusy(true);
    try {
      const uploaded = await window.localdesk.pickAndUploadPdf();
      if (uploaded) {
        if (documentInfo) {
          await window.localdesk.clearDocument(documentInfo.document_id);
        }
        setDocumentInfo(uploaded);
      }
    } catch (err) {
      setError(cleanError(err, "PDF yüklenemedi."));
    } finally {
      setBusy(false);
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
      const result = documentInfo
        ? await window.localdesk.askDocument(documentInfo.document_id, text)
        : await window.localdesk.sendChat(text);
      setMessages((current) => [
        ...current,
        {
          id: crypto.randomUUID(),
          role: "assistant",
          content: result.answer,
          pages: result.pages,
        },
      ]);
    } catch (err) {
      setError(cleanError(err, "Yanıt alınamadı."));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="shell">
      <aside className="sidebar">
        <div>
          <p className="eyebrow">Yerel ofis asistanı</p>
          <h1>LocalDesk AI</h1>
          <p className="lede">Belgeler bu bilgisayarda kalır. Bulut modele bağlanılmaz.</p>
        </div>

        <section className="panel">
          <h2>Belge</h2>
          <button type="button" onClick={onUpload} disabled={busy}>
            PDF yükle
          </button>
          {documentInfo ? (
            <p className="meta">
              {documentInfo.filename}
              <span>{documentInfo.page_count} sayfa · hazır</span>
            </p>
          ) : (
            <p className="meta">Yüklü belge yok. Sohbet genel yerel model ile yapılır.</p>
          )}
        </section>

        <section className="panel">
          <h2>Durum</h2>
          <p className={status.model_available ? "ok" : "warn"}>{statusLabel}</p>
        </section>
      </aside>

      <main className="chat">
        <header className="chat-header">
          <div>
            <h2>{documentInfo ? "Belge soruları" : "Sohbet"}</h2>
            <p>
              {documentInfo
                ? "Yanıtlar yalnızca yüklenen PDF parçalarına dayanır."
                : "Türkçe yerel sohbet. Belge yükleyerek kaynaklı yanıt alın."}
            </p>
          </div>
        </header>

        <div className="messages">
          {messages.length === 0 ? (
            <div className="empty">Bir soru yazın. PDF yüklüyse yanıtın altında sayfa referansı görünür.</div>
          ) : (
            messages.map((message) => (
              <article key={message.id} className={`bubble ${message.role}`}>
                <p>{message.content}</p>
                {message.role === "assistant" && message.pages && message.pages.length > 0 ? (
                  <footer>Kaynak sayfalar: {message.pages.join(", ")}</footer>
                ) : null}
              </article>
            ))
          )}
          {busy ? <div className="loading">Yanıt hazırlanıyor…</div> : null}
        </div>

        {error ? <div className="error">{error}</div> : null}

        <form className="composer" onSubmit={onSubmit}>
          <textarea
            value={draft}
            onChange={(event) => setDraft(event.target.value)}
            placeholder="Sorunuzu yazın"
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
