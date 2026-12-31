import { readFile, stat } from "node:fs/promises";
import path from "node:path";

export const MAX_UPLOAD_BYTES = 15 * 1024 * 1024;
export const INVALID_FILE_ERROR = "Yalnızca PDF, Word (.docx) veya Excel (.xlsx) dosyaları yüklenebilir.";
export const FILE_TOO_LARGE_ERROR = "Dosya boyutu 15 MB sınırını aşıyor.";
export const UNEXPECTED_IPC_ERROR = "Beklenmeyen IPC argümanı.";

export type UploadKind = {
  extension: ".pdf" | ".docx" | ".xlsx";
  mime: string;
};

export type ValidatedUpload = {
  filename: string;
  bytes: Buffer;
  kind: UploadKind;
};

const PDF_MIME = "application/pdf";
const DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document";
const XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet";

export function uploadExtension(filename: string): string {
  return path.extname(path.basename(filename)).toLowerCase();
}

export function detectUploadKind(filename: string, bytes: Buffer): UploadKind | null {
  const extension = uploadExtension(filename);
  if (extension === ".pdf") {
    if (!bytes.subarray(0, 1024).includes(Buffer.from("%PDF-"))) return null;
    return { extension: ".pdf", mime: PDF_MIME };
  }
  if (extension === ".docx") {
    if (!isOfficePackage(bytes, "word/")) return null;
    return { extension: ".docx", mime: DOCX_MIME };
  }
  if (extension === ".xlsx") {
    if (!isOfficePackage(bytes, "xl/")) return null;
    return { extension: ".xlsx", mime: XLSX_MIME };
  }
  return null;
}

export function validateUploadBytes(filename: string, bytes: Buffer): ValidatedUpload {
  if (bytes.byteLength > MAX_UPLOAD_BYTES) {
    throw new Error(FILE_TOO_LARGE_ERROR);
  }
  const safeName = path.basename(filename).trim();
  if (!safeName) {
    throw new Error(INVALID_FILE_ERROR);
  }
  const kind = detectUploadKind(safeName, bytes);
  if (!kind) {
    throw new Error(INVALID_FILE_ERROR);
  }
  return { filename: safeName, bytes, kind };
}

export async function readSelectedUpload(filePath: string): Promise<ValidatedUpload> {
  if (typeof filePath !== "string" || !filePath.trim()) {
    throw new Error("Dosya okunamadı.");
  }
  const resolved = path.resolve(filePath);
  const info = await stat(resolved);
  if (!info.isFile()) {
    throw new Error("Dosya okunamadı.");
  }
  if (info.size > MAX_UPLOAD_BYTES) {
    throw new Error(FILE_TOO_LARGE_ERROR);
  }
  const bytes = await readFile(resolved);
  return validateUploadBytes(path.basename(resolved), bytes);
}

export function asUploadBytes(value: unknown): Buffer {
  if (Buffer.isBuffer(value)) return value;
  if (value instanceof ArrayBuffer) return Buffer.from(value);
  if (ArrayBuffer.isView(value)) {
    return Buffer.from(value.buffer, value.byteOffset, value.byteLength);
  }
  throw new Error("Dosya içeriği okunamadı.");
}

export function validateDroppedUpload(fileName: unknown, rawBytes: unknown): ValidatedUpload {
  if (typeof fileName !== "string" || !fileName.trim()) {
    throw new Error(INVALID_FILE_ERROR);
  }
  return validateUploadBytes(fileName, asUploadBytes(rawBytes));
}

function isOfficePackage(bytes: Buffer, marker: string): boolean {
  if (bytes.subarray(0, 2).toString("latin1") !== "PK") return false;
  return bytes.includes(Buffer.from(marker));
}
