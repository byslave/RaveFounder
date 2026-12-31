import { app, BrowserWindow, dialog, ipcMain, net, protocol, session } from "electron";
import { readFile } from "node:fs/promises";
import path from "node:path";
import { pathToFileURL } from "node:url";
import { startBackend, stopBackend, type BackendHandle } from "./backend-process";
import { asId, asText, assertTrustedSender } from "./ipc";
import { getOllamaStatus } from "./ollama-check";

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
let backend: BackendHandle | null = null;
let backendError: string | null = null;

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

async function backendFetch(pathname: string, init?: RequestInit): Promise<Response> {
  if (!backend) {
    throw new Error(backendError || "Yerel backend hazır değil.");
  }
  return fetch(`http://127.0.0.1:${backend.port}${pathname}`, init);
}

async function uploadPdfFromPath(filePath: string, displayName?: string) {
  const bytes = await readFile(filePath);
  const header = bytes.subarray(0, 1024).toString("latin1");
  const looksLikePdf = filePath.toLowerCase().endsWith(".pdf") || header.includes("%PDF-");
  if (!looksLikePdf || !header.includes("%PDF-")) {
    throw new Error("Yalnızca PDF dosyaları yüklenebilir.");
  }
  if (bytes.byteLength > 15 * 1024 * 1024) {
    throw new Error("PDF boyutu 15 MB sınırını aşıyor.");
  }
  const form = new FormData();
  const safeName = (displayName || path.basename(filePath)).toLowerCase().endsWith(".pdf")
    ? displayName || path.basename(filePath)
    : `${displayName || path.basename(filePath)}.pdf`;
  form.append("file", new Blob([bytes], { type: "application/pdf" }), safeName);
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
    const ollama = await getOllamaStatus();
    let backendStatus: Record<string, unknown> = {};
    if (backend) {
      try {
        const response = await backendFetch("/status");
        if (response.ok) backendStatus = (await response.json()) as Record<string, unknown>;
      } catch {
        backendStatus = {};
      }
    }
    return {
      backend: backend ? "ok" : "error",
      backend_error: backendError ?? undefined,
      ...ollama,
      ...backendStatus,
    };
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

  ipcMain.handle("localdesk:upload-pdf", async (event) => {
    assertTrustedSender(event);
    if (!mainWindow) throw new Error("Pencere hazır değil.");
    const picked = await dialog.showOpenDialog(mainWindow, {
      title: "PDF seç",
      properties: ["openFile"],
      filters: [{ name: "PDF", extensions: ["pdf"] }],
    });
    if (picked.canceled || picked.filePaths.length === 0) return null;
    return uploadPdfFromPath(picked.filePaths[0]);
  });

  ipcMain.handle("localdesk:upload-pdf-path", async (event, filePath: unknown, fileName: unknown) => {
    assertTrustedSender(event);
    if (typeof filePath !== "string" || !filePath) {
      throw new Error("PDF dosyası okunamadı.");
    }
    const displayName = typeof fileName === "string" && fileName.trim() ? fileName : path.basename(filePath);
    return uploadPdfFromPath(filePath, displayName);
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
}

app.whenReady().then(async () => {
  applyCsp();
  registerProtocol();
  registerIpc();
  try {
    backend = await startBackend();
  } catch (error) {
    backendError = error instanceof Error ? error.message : "Yerel backend başlatılamadı.";
  }
  createWindow();
});

app.on("window-all-closed", () => {
  stopBackend(backend);
  backend = null;
  if (process.platform !== "darwin") app.quit();
});

app.on("before-quit", () => {
  stopBackend(backend);
  backend = null;
});
