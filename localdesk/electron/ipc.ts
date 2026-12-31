import { IpcMainInvokeEvent } from "electron";

const DEV_ORIGIN = "http://127.0.0.1:5173";

export function assertTrustedSender(event: IpcMainInvokeEvent): void {
  const frame = event.senderFrame;
  if (!frame) {
    throw new Error("IPC isteği doğrulanamadı.");
  }
  const origin = frame.origin;
  const url = frame.url || "";
  const trusted =
    origin === "localdesk://app" ||
    url.startsWith("localdesk://app") ||
    origin === DEV_ORIGIN ||
    url.startsWith(`${DEV_ORIGIN}/`);
  if (!trusted) {
    throw new Error("IPC isteği reddedildi.");
  }
}

export function asText(value: unknown, field: string, max = 4000): string {
  if (typeof value !== "string") {
    throw new Error(`${field} metin olmalıdır.`);
  }
  const trimmed = value.trim();
  if (!trimmed) {
    throw new Error(`${field} boş olamaz.`);
  }
  if (trimmed.length > max) {
    throw new Error(`${field} çok uzun.`);
  }
  return trimmed;
}

export function asId(value: unknown): string {
  if (typeof value !== "string" || !/^[a-f0-9]{32}$/.test(value)) {
    throw new Error("Belge kimliği geçersiz.");
  }
  return value;
}

export function assertNoIpcArgs(args: unknown[]): void {
  if (args.length > 0) {
    throw new Error("Beklenmeyen IPC argümanı.");
  }
}

export function assertIpcArgCount(args: unknown[], expected: number): void {
  if (args.length !== expected) {
    throw new Error("Beklenmeyen IPC argümanı.");
  }
}
