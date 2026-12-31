import assert from "node:assert/strict";
import { mkdtemp, writeFile } from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import { createRequire } from "node:module";
import test from "node:test";
import { crc32 } from "node:zlib";

const require = createRequire(import.meta.url);
const upload = require("../../dist-electron/upload.js");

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

function samplePdf() {
  return Buffer.from("%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n");
}

function sampleDocx() {
  return zipStore([
    ["[Content_Types].xml", "<Types></Types>"],
    ["word/document.xml", "<w:document>sentetik</w:document>"],
  ]);
}

function sampleXlsx() {
  return zipStore([
    ["[Content_Types].xml", "<Types></Types>"],
    ["xl/workbook.xml", "<workbook></workbook>"],
  ]);
}

test("pdf docx and xlsx bytes are accepted", () => {
  assert.equal(upload.detectUploadKind("ornek.pdf", samplePdf())?.extension, ".pdf");
  assert.equal(upload.detectUploadKind("sozlesme.docx", sampleDocx())?.extension, ".docx");
  assert.equal(upload.detectUploadKind("oranlar.xlsx", sampleXlsx())?.extension, ".xlsx");
});

test("invalid extension is rejected even with pdf content", () => {
  assert.equal(upload.detectUploadKind("notlar.txt", samplePdf()), null);
  assert.throws(() => upload.validateUploadBytes("notlar.txt", samplePdf()), /PDF, Word/);
});

test("pdf extension with non-pdf content is rejected", () => {
  assert.equal(upload.detectUploadKind("sahte.pdf", Buffer.from("bu bir pdf degil")), null);
  assert.throws(() => upload.validateUploadBytes("sahte.pdf", Buffer.from("bu bir pdf degil")), /PDF, Word/);
});

test("oversized file is rejected", () => {
  const huge = Buffer.alloc(upload.MAX_UPLOAD_BYTES + 1, 1);
  Buffer.from("%PDF-").copy(huge);
  assert.throws(() => upload.validateUploadBytes("buyuk.pdf", huge), /15 MB/);
});

test("dropped payload never treats a path string as file content", () => {
  assert.throws(() => upload.validateDroppedUpload("/etc/passwd", "/etc/passwd"), /Dosya içeriği okunamadı/);
  assert.throws(() => upload.validateDroppedUpload("C:\\\\Windows\\\\win.ini", { path: "C:\\\\Windows\\\\win.ini" }), /Dosya içeriği okunamadı/);
});

test("selected file reader uses the chosen path and rejects oversized files", async () => {
  const dir = await mkdtemp(path.join(os.tmpdir(), "localdesk-d3-"));
  const pdfPath = path.join(dir, "secilen.pdf");
  await writeFile(pdfPath, samplePdf());
  const selected = await upload.readSelectedUpload(pdfPath);
  assert.equal(selected.filename, "secilen.pdf");
  assert.equal(selected.kind.extension, ".pdf");

  const hugePath = path.join(dir, "buyuk.pdf");
  const huge = Buffer.alloc(upload.MAX_UPLOAD_BYTES + 8, 1);
  Buffer.from("%PDF-").copy(huge);
  await writeFile(hugePath, huge);
  await assert.rejects(() => upload.readSelectedUpload(hugePath), /15 MB/);
});
