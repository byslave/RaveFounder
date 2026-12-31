const { app, BrowserWindow, ipcMain, protocol } = require("electron");
const { spawn } = require("node:child_process");
const { mkdtemp, writeFile, readFile } = require("node:fs/promises");
const { createHash } = require("node:crypto");
const { createWriteStream } = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const { createServer } = require("node:net");
const { crc32 } = require("node:zlib");

const ROOT = path.resolve(__dirname, "../..");
const { registerUploadIpc } = require(path.join(ROOT, "dist-electron/upload-ipc.js"));
const { assertTrustedSender } = require(path.join(ROOT, "dist-electron/ipc.js"));

protocol.registerSchemesAsPrivileged([
  {
    scheme: "localdesk",
    privileges: { standard: true, secure: true, supportFetchAPI: true, corsEnabled: false },
  },
]);

function zipStore(entries) {
  const locals = [];
  const centrals = [];
  let offset = 0;
  for (const [name, content] of entries) {
    const nameBuf = Buffer.from(name);
    const data = Buffer.from(content);
    const crc = crc32(data) >>> 0;
    const local = Buffer.alloc(30);
    local.writeUInt32LE(0x04034b50, 0);
    local.writeUInt16LE(20, 4);
    local.writeUInt32LE(crc, 14);
    local.writeUInt32LE(data.length, 18);
    local.writeUInt32LE(data.length, 22);
    local.writeUInt16LE(nameBuf.length, 26);
    const localFull = Buffer.concat([local, nameBuf, data]);
    const central = Buffer.alloc(46);
    central.writeUInt32LE(0x02014b50, 0);
    central.writeUInt16LE(20, 4);
    central.writeUInt16LE(20, 6);
    central.writeUInt32LE(crc, 16);
    central.writeUInt32LE(data.length, 20);
    central.writeUInt32LE(data.length, 24);
    central.writeUInt16LE(nameBuf.length, 28);
    central.writeUInt32LE(offset, 42);
    locals.push(localFull);
    centrals.push(Buffer.concat([central, nameBuf]));
    offset += localFull.length;
  }
  const centralDir = Buffer.concat(centrals);
  const end = Buffer.alloc(22);
  end.writeUInt32LE(0x06054b50, 0);
  end.writeUInt16LE(entries.length, 8);
  end.writeUInt16LE(entries.length, 10);
  end.writeUInt32LE(centralDir.length, 12);
  end.writeUInt32LE(offset, 16);
  return Buffer.concat([...locals, centralDir, end]);
}

function samplePdf(marker) {
  return Buffer.from(`%PDF-1.4\n% ${marker}\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n`);
}

function writeOfficeFixtures(dir) {
  const python = path.join(ROOT, "backend/.venv/bin/python");
  const script = `
from pathlib import Path
import sys
from docx import Document
from openpyxl import Workbook
import pymupdf

root = Path(sys.argv[1])
pdf = pymupdf.open()
page = pdf.new_page()
page.insert_text((72, 72), "Sentetik D3 PDF belgesi KDV orani yuzde 20.")
pdf.save(root / "ornek.pdf")
pdf.close()

drop = pymupdf.open()
drop_page = drop.new_page()
drop_page.insert_text((72, 72), "Sentetik surukle birak PDF belgesi.")
drop.save(root / "surukle-kaynak.pdf")
drop.close()

secret = pymupdf.open()
secret_page = secret.new_page()
secret_page.insert_text((72, 72), "D3-SECRET-MARKER-NOT-SELECTED")
secret.save(root / "sistem-gizli.pdf")
secret.close()

document = Document()
document.add_paragraph("Sentetik D3 Word belgesi danismanlik tutari 15000 TL.")
document.save(root / "sozlesme.docx")

workbook = Workbook()
sheet = workbook.active
sheet["A1"] = "KDV orani"
sheet["B1"] = "yuzde 20"
workbook.save(root / "oranlar.xlsx")
`;
  const child = require("node:child_process").spawnSync(python, ["-c", script, dir], { encoding: "utf8" });
  if (child.status !== 0) {
    throw new Error(child.stderr || child.stdout || "fixture uretilemedi");
  }
}

function freePort() {
  return new Promise((resolve, reject) => {
    const server = createServer();
    server.listen(0, "127.0.0.1", () => {
      const address = server.address();
      server.close(() => resolve(address.port));
    });
    server.on("error", reject);
  });
}

async function waitForHealth(baseUrl) {
  const deadline = Date.now() + 20000;
  while (Date.now() < deadline) {
    try {
      const response = await fetch(`${baseUrl}/health`);
      if (response.ok) return;
    } catch {
      // retry
    }
    await new Promise((resolve) => setTimeout(resolve, 200));
  }
  throw new Error("Backend ayaga kalkmadi.");
}

function startBackend(port, dataDir) {
  const python = path.join(ROOT, "backend/.venv/bin/python");
  const child = spawn(
    python,
    ["-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", String(port)],
    {
      cwd: path.join(ROOT, "backend"),
      env: {
        ...process.env,
        LOCALDESK_DATA_DIR: dataDir,
        LOCALDESK_BOOTSTRAP_USER: "d3.admin",
        LOCALDESK_BOOTSTRAP_PASSWORD: "TestPassword1",
        LOCALDESK_BACKEND_PORT: String(port),
        OLLAMA_NO_CLOUD: "1",
      },
      stdio: ["ignore", "pipe", "pipe"],
    },
  );
  const log = createWriteStream(path.join(dataDir, "backend.log"));
  child.stdout.pipe(log);
  child.stderr.pipe(log);
  return child;
}

async function login(baseUrl) {
  const response = await fetch(`${baseUrl}/auth/login`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ username: "d3.admin", password: "TestPassword1" }),
  });
  if (!response.ok) throw new Error(`login failed ${response.status}`);
  return response.json();
}

async function listDocuments(baseUrl, token) {
  const response = await fetch(`${baseUrl}/documents`, {
    headers: { Authorization: `Bearer ${token}` },
  });
  if (!response.ok) throw new Error(`list failed ${response.status}`);
  return response.json();
}

function createWindow(preload) {
  return new BrowserWindow({
    show: false,
    webPreferences: {
      preload,
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: true,
      webSecurity: true,
    },
  });
}

async function runRenderer(window, source) {
  return window.webContents.executeJavaScript(source, true);
}

function assert(condition, message) {
  if (!condition) throw new Error(message);
}

app.whenReady().then(async () => {
  const results = [];
  const dataDir = await mkdtemp(path.join(os.tmpdir(), "localdesk-d3-ipc-"));
  const filesDir = await mkdtemp(path.join(os.tmpdir(), "localdesk-d3-files-"));
  const port = await freePort();
  const baseUrl = `http://127.0.0.1:${port}`;
  const backend = startBackend(port, dataDir);
  let sessionToken = null;
  let nextPick = { canceled: true, filePaths: [] };
  let mainWindow = null;

  const pdfPath = path.join(filesDir, "ornek.pdf");
  const docxPath = path.join(filesDir, "sozlesme.docx");
  const xlsxPath = path.join(filesDir, "oranlar.xlsx");
  const secretPath = path.join(filesDir, "sistem-gizli.pdf");
  const fakePdfPath = path.join(filesDir, "sahte.pdf");
  const txtPath = path.join(filesDir, "notlar.txt");
  const hugePath = path.join(filesDir, "buyuk.pdf");
  const secretMarker = "D3-SECRET-MARKER-NOT-SELECTED";

  try {
    writeOfficeFixtures(filesDir);
    const secretHash = createHash("sha256").update(await readFile(secretPath)).digest("hex");
    await writeFile(fakePdfPath, Buffer.from("bu icerik pdf degil"));
    await writeFile(txtPath, samplePdf("txt-uzanti"));
    const huge = Buffer.alloc(15 * 1024 * 1024 + 16, 1);
    Buffer.from("%PDF-").copy(huge);
    await writeFile(hugePath, huge);

    await waitForHealth(baseUrl);
    const session = await login(baseUrl);
    sessionToken = session.token;

    protocol.handle("localdesk", () => new Response("<html><body>d3</body></html>", { headers: { "content-type": "text/html" } }));

    async function uploadValidatedFile(filename, bytes, kind) {
      const form = new FormData();
      form.append("file", new Blob([bytes], { type: kind.mime }), filename);
      const response = await fetch(`${baseUrl}/documents`, {
        method: "POST",
        headers: { Authorization: `Bearer ${sessionToken}` },
        body: form,
      });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(payload.detail || `upload failed ${response.status}`);
      return payload;
    }

    registerUploadIpc({
      getWindow: () => mainWindow,
      pickOpenDialog: async () => nextPick,
      uploadValidatedFile,
    });

    ipcMain.handle("localdesk:login", async (event, username, password) => {
      assertTrustedSender(event);
      const response = await fetch(`${baseUrl}/auth/login`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ username, password }),
      });
      if (!response.ok) throw new Error("login failed");
      const payload = await response.json();
      sessionToken = payload.token;
      return payload.user;
    });

    ipcMain.handle("localdesk:list-documents", async (event) => {
      assertTrustedSender(event);
      return listDocuments(baseUrl, sessionToken);
    });

    mainWindow = createWindow(path.join(ROOT, "dist-electron/preload.js"));
    await mainWindow.loadURL("localdesk://app/index.html");

    const isolation = await runRenderer(
      mainWindow,
      `({
        requireType: typeof require,
        processType: typeof process,
        ipc: typeof window.ipcRenderer,
        keys: Object.keys(window.localdesk || {}),
        hasPathApi: typeof window.localdesk.uploadPdfPath,
      })`,
    );
    assert(isolation.requireType === "undefined", "renderer require acik");
    assert(isolation.processType === "undefined", "renderer process acik");
    assert(isolation.ipc === "undefined", "renderer ipcRenderer acik");
    assert(!isolation.keys.includes("uploadPdfPath"), "path API expose edildi");
    results.push("isolation_ok");

    const loginResult = await runRenderer(
      mainWindow,
      `window.localdesk.login("d3.admin", "TestPassword1", "${baseUrl}")`,
    );
    assert(loginResult.username === "d3.admin", "login bozuldu");
    results.push("login_ok");

    nextPick = { canceled: false, filePaths: [pdfPath] };
    const pdfUpload = await runRenderer(mainWindow, "window.localdesk.pickAndUploadPdf()");
    assert(pdfUpload && pdfUpload.filename === "ornek.pdf", "pdf yukleme basarisiz");
    results.push("pdf_ok");

    nextPick = { canceled: false, filePaths: [docxPath] };
    const docxUpload = await runRenderer(mainWindow, "window.localdesk.pickAndUploadPdf()");
    assert(docxUpload && docxUpload.filename === "sozlesme.docx", "docx yukleme basarisiz");
    results.push("docx_ok");

    nextPick = { canceled: false, filePaths: [xlsxPath] };
    const xlsxUpload = await runRenderer(mainWindow, "window.localdesk.pickAndUploadPdf()");
    assert(xlsxUpload && xlsxUpload.filename === "oranlar.xlsx", "xlsx yukleme basarisiz");
    results.push("xlsx_ok");

    const dropPdf = await runRenderer(
      mainWindow,
      `(async () => {
        const bytes = Uint8Array.from(atob("${(await readFile(path.join(filesDir, "surukle-kaynak.pdf"))).toString("base64")}"), (c) => c.charCodeAt(0));
        const file = new File([bytes], "surukle.pdf", { type: "application/pdf" });
        return window.localdesk.uploadDroppedPdf(file);
      })()`,
    );
    assert(dropPdf && dropPdf.filename === "surukle.pdf", "surukle birak pdf basarisiz");
    results.push("drop_ok");

    nextPick = { canceled: true, filePaths: [] };
    const pathArg = await runRenderer(
      mainWindow,
      `window.localdesk.pickAndUploadPdf(${JSON.stringify(secretPath)}).then(
        (value) => ({ ok: true, value }),
        (error) => ({ ok: false, message: String(error && error.message || error) })
      )`,
    );
    assert(pathArg.ok === true && pathArg.value === null, "renderer path argumani dosya sectirdi");
    results.push("path_arg_ignored");

    const dropPath = await runRenderer(
      mainWindow,
      `window.localdesk.uploadDroppedPdf(${JSON.stringify(secretPath)}).then(
        (value) => ({ ok: true, value }),
        (error) => ({ ok: false, message: String(error && error.message || error) })
      )`,
    );
    assert(dropPath.ok === false, "string path drop kabul edildi");
    results.push("drop_path_rejected");

    const attackWindow = createWindow(path.join(__dirname, "attack-preload.js"));
    await attackWindow.loadURL("localdesk://app/index.html");
    const oldChannel = await runRenderer(
      attackWindow,
      `window.attack.invoke("localdesk:upload-pdf-path", ${JSON.stringify(secretPath)}, "sistem-gizli.pdf").then(
        (value) => ({ ok: true, value }),
        (error) => ({ ok: false, message: String(error && error.message || error) })
      )`,
    );
    assert(oldChannel.ok === false, "eski path kanali hala calisiyor");
    results.push("old_channel_gone");

    const forgedPick = await runRenderer(
      attackWindow,
      `window.attack.invoke("localdesk:upload-pdf", ${JSON.stringify(secretPath)}).then(
        (value) => ({ ok: true, value }),
        (error) => ({ ok: false, message: String(error && error.message || error) })
      )`,
    );
    assert(forgedPick.ok === false, "upload-pdf path argumani kabul edildi");
    assert(String(forgedPick.message).includes("Beklenmeyen IPC argümanı"), `beklenen red yok: ${forgedPick.message}`);
    results.push("forged_pick_path_rejected");

    const droppedPathChannel = await runRenderer(
      attackWindow,
      `window.attack.invoke("localdesk:upload-dropped", ${JSON.stringify(secretPath)}, ${JSON.stringify(secretPath)}).then(
        (value) => ({ ok: true, value }),
        (error) => ({ ok: false, message: String(error && error.message || error) })
      )`,
    );
    assert(droppedPathChannel.ok === false, "path icerik gibi kabul edildi");
    results.push("dropped_path_bytes_rejected");

    const listedAfterAttack = await listDocuments(baseUrl, sessionToken);
    const names = (listedAfterAttack.documents || []).map((item) => item.filename);
    assert(!names.includes("sistem-gizli.pdf"), "secilmeyen sistem dosyasi yuklendi");
    const secretAfter = createHash("sha256").update(await readFile(secretPath)).digest("hex");
    assert(secretAfter === secretHash, "gizli dosya degisti");
    results.push("unselected_file_blocked");

    nextPick = { canceled: false, filePaths: [txtPath] };
    const badExt = await runRenderer(
      mainWindow,
      `window.localdesk.pickAndUploadPdf().then(
        (value) => ({ ok: true, value }),
        (error) => ({ ok: false, message: String(error && error.message || error) })
      )`,
    );
    assert(badExt.ok === false, "gecersiz uzanti kabul edildi");
    results.push("bad_ext_rejected");

    nextPick = { canceled: false, filePaths: [fakePdfPath] };
    const fakePdf = await runRenderer(
      mainWindow,
      `window.localdesk.pickAndUploadPdf().then(
        (value) => ({ ok: true, value }),
        (error) => ({ ok: false, message: String(error && error.message || error) })
      )`,
    );
    assert(fakePdf.ok === false, "sahte pdf kabul edildi");
    results.push("fake_pdf_rejected");

    nextPick = { canceled: false, filePaths: [hugePath] };
    const hugePick = await runRenderer(
      mainWindow,
      `window.localdesk.pickAndUploadPdf().then(
        (value) => ({ ok: true, value }),
        (error) => ({ ok: false, message: String(error && error.message || error) })
      )`,
    );
    assert(hugePick.ok === false, "buyuk dosya kabul edildi");
    assert(String(hugePick.message).includes("15 MB"), `boyut hatasi yok: ${hugePick.message}`);
    results.push("huge_rejected");

    nextPick = { canceled: true, filePaths: [] };
    const cancelled = await runRenderer(mainWindow, "window.localdesk.pickAndUploadPdf()");
    assert(cancelled === null, "iptal null donmedi");
    const stillAlive = await runRenderer(mainWindow, "window.localdesk.listDocuments()");
    assert(Array.isArray(stillAlive.documents), "iptal sonrasi uygulama durdu");
    results.push("cancel_ok");

    const listed = await listDocuments(baseUrl, sessionToken);
    const uploadedNames = (listed.documents || []).map((item) => item.filename).sort();
    for (const expected of ["ornek.pdf", "sozlesme.docx", "oranlar.xlsx", "surukle.pdf"]) {
      assert(uploadedNames.includes(expected), `eksik yukleme: ${expected} / ${uploadedNames.join(",")}`);
    }
    results.push("backend_flow_ok");

    console.log(JSON.stringify({ ok: true, results, uploadedNames }, null, 2));
    backend.kill("SIGTERM");
    app.exit(0);
  } catch (error) {
    console.error(JSON.stringify({ ok: false, results, error: String(error && error.stack || error) }, null, 2));
    backend.kill("SIGTERM");
    app.exit(1);
  }
});
