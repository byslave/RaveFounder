import { app, BrowserWindow, ipcMain, net, protocol, safeStorage, session } from "electron";
import { readFile, writeFile } from "node:fs/promises";
import path from "node:path";
import { pathToFileURL } from "node:url";
import { asId, asText, assertTrustedSender } from "./ipc";
import { type UploadKind } from "./upload";
import { registerUploadIpc } from "./upload-ipc";

protocol.registerSchemesAsPrivileged([
  {
    scheme: "localdesk",
    privileges: {
      standard: true,
      secure: true,
      supportFetchAPI: true,
      corsEnabled: false,
    },
  },
]);

let mainWindow: BrowserWindow | null = null;
let sessionToken: string | null = null;
let serverUrl = "http://127.0.0.1:8765";

const isDev = !app.isPackaged && process.env.LOCALDESK_DEV === "1";

function frontendDist(): string {
  return path.join(app.getAppPath(), "frontend", "dist");
}

function createWindow(): void {
  mainWindow = new BrowserWindow({
    width: 1180,
    height: 760,
    minWidth: 880,
    minHeight: 620,
    backgroundColor: "#101214",
    autoHideMenuBar: true,
    title: "LocalDesk AI",
    webPreferences: {
      preload: path.join(__dirname, "preload.js"),
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: true,
      webSecurity: true,
      allowRunningInsecureContent: false,
    },
  });

  mainWindow.webContents.setWindowOpenHandler(() => ({ action: "deny" }));
  mainWindow.webContents.on("will-navigate", (event, url) => {
    const allowed = isDev ? url.startsWith("http://127.0.0.1:5173") : url.startsWith("localdesk://app");
    if (!allowed) event.preventDefault();
  });

  if (isDev) {
    void mainWindow.loadURL("http://127.0.0.1:5173");
  } else {
    void mainWindow.loadURL("localdesk://app/index.html");
  }
}

function registerProtocol(): void {
  protocol.handle("localdesk", (request) => {
    const url = new URL(request.url);
    if (url.host !== "app") {
      return new Response("bad", { status: 400 });
    }
    const relative = decodeURIComponent(url.pathname === "/" ? "/index.html" : url.pathname);
    const root = frontendDist();
    const target = path.resolve(root, `.${relative}`);
    const safe = path.relative(root, target);
    if (!safe || safe.startsWith("..") || path.isAbsolute(safe)) {
      return new Response("bad", { status: 400 });
    }
    return net.fetch(pathToFileURL(target).toString());
  });
}

function applyCsp(): void {
  session.defaultSession.webRequest.onHeadersReceived((details, callback) => {
    callback({
      responseHeaders: {
        ...details.responseHeaders,
        "Content-Security-Policy": [
          "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; font-src 'self'; connect-src 'self'; object-src 'none'; base-uri 'self'; form-action 'none'",
        ],
      },
    });
  });
  session.defaultSession.setPermissionRequestHandler((_webContents, _permission, callback) => {
    callback(false);
  });
}

function assertSafeServerUrl(raw: string): string {
  const url = new URL(raw);
  const loopback = url.hostname === "127.0.0.1" || url.hostname === "localhost";
  if (url.protocol === "https:") return url.origin;
  if (url.protocol === "http:" && loopback) return url.origin;
  throw new Error("Uzak sunucu için HTTPS gerekir.");
}

function backendBaseUrl(): string {
  return serverUrl;
}

async function backendFetch(pathname: string, init?: RequestInit): Promise<Response> {
  const headers = new Headers(init?.headers);
  if (sessionToken) headers.set("Authorization", `Bearer ${sessionToken}`);
  return fetch(`${backendBaseUrl()}${pathname}`, { ...init, headers });
}

function sessionFile(): string {
  return path.join(app.getPath("userData"), "session.bin");
}

async function persistSession(token: string | null): Promise<void> {
  sessionToken = token;
  if (!token) {
    await writeFile(sessionFile(), "");
    return;
  }
  if (!safeStorage.isEncryptionAvailable()) {
    throw new Error("Oturum güvenli depoya yazılamadı.");
  }
  await writeFile(sessionFile(), safeStorage.encryptString(token));
}

async function loadSession(): Promise<void> {
  try {
    const stored = await readFile(sessionFile());
    if (!stored.length || !safeStorage.isEncryptionAvailable()) return;
    sessionToken = safeStorage.decryptString(stored);
  } catch {
    sessionToken = null;
  }
}

async function uploadValidatedFile(filename: string, bytes: Buffer, kind: UploadKind) {
  const form = new FormData();
  form.append("file", new Blob([new Uint8Array(bytes)], { type: kind.mime }), filename);
  const response = await backendFetch("/documents", { method: "POST", body: form });
  if (!response.ok) throw new Error(await readError(response));
  return response.json();
}

async function readError(response: Response): Promise<string> {
  try {
    const payload = (await response.json()) as { detail?: string };
    if (payload.detail) return payload.detail;
  } catch {
    // fall through
  }
  return `İstek başarısız oldu (${response.status}).`;
}

function registerIpc(): void {
  ipcMain.handle("localdesk:status", async (event) => {
    assertTrustedSender(event);
    try {
      const health = await fetch(`${backendBaseUrl()}/health`);
      if (!health.ok) {
        return { backend: "error", backend_error: "Sunucuya bağlanılamadı.", ollama_available: false, model_available: false, model: "qwen3:4b" };
      }
      if (!sessionToken) {
        return { backend: "ok", ollama_available: false, model_available: false, model: "qwen3:4b", authenticated: false };
      }
      const response = await backendFetch("/status");
      if (response.status === 401) {
        await persistSession(null);
        return { backend: "ok", ollama_available: false, model_available: false, model: "qwen3:4b", authenticated: false };
      }
      if (!response.ok) throw new Error(await readError(response));
      return { backend: "ok", authenticated: true, ...(await response.json()) };
    } catch (error) {
      return {
        backend: "error",
        backend_error: error instanceof Error ? error.message : "Sunucuya bağlanılamadı.",
        ollama_available: false,
        model_available: false,
        model: "qwen3:4b",
      };
    }
  });

  ipcMain.handle("localdesk:login", async (event, username: unknown, password: unknown, url: unknown) => {
    assertTrustedSender(event);
    if (typeof url === "string" && url.trim()) serverUrl = assertSafeServerUrl(url.trim());
    const response = await fetch(`${backendBaseUrl()}/auth/login`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ username: asText(username, "Kullanıcı adı", 80), password: asText(password, "Parola", 200) }),
    });
    if (!response.ok) throw new Error(await readError(response));
    const payload = (await response.json()) as { token: string; user: unknown };
    await persistSession(payload.token);
    return payload.user;
  });

  ipcMain.handle("localdesk:logout", async (event) => {
    assertTrustedSender(event);
    if (sessionToken) {
      try {
        await backendFetch("/auth/logout", { method: "POST" });
      } catch {
        // Server-side revoke is attempted; local session is cleared either way.
      }
    }
    await persistSession(null);
    return { status: "logged_out" };
  });

  ipcMain.handle("localdesk:test-connection", async (event, url: unknown) => {
    assertTrustedSender(event);
    const target = assertSafeServerUrl(asText(url, "Sunucu adresi", 200));
    const response = await fetch(`${target}/health`);
    if (!response.ok) throw new Error("Sunucu sağlık kontrolü başarısız.");
    return { ok: true, server_url: target };
  });

  ipcMain.handle("localdesk:chat", async (event, message: unknown) => {
    assertTrustedSender(event);
    const text = asText(message, "Mesaj");
    const response = await backendFetch("/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ message: text }),
    });
    if (!response.ok) throw new Error(await readError(response));
    return response.json();
  });

  registerUploadIpc({
    getWindow: () => mainWindow,
    uploadValidatedFile,
  });

  ipcMain.handle("localdesk:list-documents", async (event) => {
    assertTrustedSender(event);
    const response = await backendFetch("/documents");
    if (!response.ok) throw new Error(await readError(response));
    return response.json();
  });

  ipcMain.handle("localdesk:ask-all", async (event, question: unknown) => {
    assertTrustedSender(event);
    const text = asText(question, "Soru");
    const response = await backendFetch("/ask", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question: text }),
    });
    if (!response.ok) throw new Error(await readError(response));
    return response.json();
  });

  ipcMain.handle("localdesk:reset-chat", async (event) => {
    assertTrustedSender(event);
    const response = await backendFetch("/chat/reset", { method: "POST" });
    if (!response.ok) throw new Error(await readError(response));
    return response.json();
  });

  ipcMain.handle("localdesk:ask", async (event, documentId: unknown, question: unknown) => {
    assertTrustedSender(event);
    const id = asId(documentId);
    const text = asText(question, "Soru");
    const response = await backendFetch(`/documents/${id}/ask`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question: text }),
    });
    if (!response.ok) throw new Error(await readError(response));
    return response.json();
  });

  ipcMain.handle("localdesk:clear-document", async (event, documentId: unknown) => {
    assertTrustedSender(event);
    const id = asId(documentId);
    const response = await backendFetch(`/documents/${id}`, { method: "DELETE" });
    if (!response.ok) throw new Error(await readError(response));
  });

  ipcMain.handle("localdesk:retry-document", async (event, documentId: unknown) => {
    assertTrustedSender(event);
    const id = asId(documentId);
    const response = await backendFetch(`/documents/${id}/retry`, { method: "POST" });
    if (!response.ok) throw new Error(await readError(response));
    return response.json();
  });

  ipcMain.handle("localdesk:list-conversations", async (event) => {
    assertTrustedSender(event);
    const response = await backendFetch("/conversations");
    if (!response.ok) throw new Error(await readError(response));
    return response.json();
  });

  ipcMain.handle("localdesk:open-conversation", async (event, conversationId: unknown) => {
    assertTrustedSender(event);
    const id = asId(conversationId);
    const response = await backendFetch(`/conversations/${id}`);
    if (!response.ok) throw new Error(await readError(response));
    return response.json();
  });

  ipcMain.handle("localdesk:delete-conversation", async (event, conversationId: unknown) => {
    assertTrustedSender(event);
    const id = asId(conversationId);
    const response = await backendFetch(`/conversations/${id}`, { method: "DELETE" });
    if (!response.ok) throw new Error(await readError(response));
  });
}

app.whenReady().then(async () => {
  applyCsp();
  registerProtocol();
  registerIpc();
  if (process.env.LOCALDESK_BACKEND_URL) {
    serverUrl = assertSafeServerUrl(process.env.LOCALDESK_BACKEND_URL);
  }
  await loadSession();
  createWindow();
});

app.on("window-all-closed", () => {
  if (process.platform !== "darwin") app.quit();
});
