import { existsSync } from "node:fs";
import os from "node:os";
import path from "node:path";

const OLLAMA_URL = "http://127.0.0.1:11434";
const MODEL = process.env.LOCALDESK_MODEL || "qwen3:4b";

export type OllamaStatus = {
  ollama_available: boolean;
  model_available: boolean;
  model: string;
  executable: string | null;
};

export function findOllamaExecutable(): string | null {
  const candidates = [
    process.env.OLLAMA_BIN,
    process.platform === "win32"
      ? path.join(os.homedir(), "AppData", "Local", "Programs", "Ollama", "ollama.exe")
      : "/usr/local/bin/ollama",
    process.platform === "win32" ? "ollama.exe" : "ollama",
  ].filter((value): value is string => Boolean(value));

  for (const candidate of candidates) {
    if (candidate.includes(path.sep) || candidate.includes("/")) {
      if (existsSync(candidate)) return candidate;
    }
  }
  return candidates.at(-1) ?? null;
}

export async function getOllamaStatus(): Promise<OllamaStatus> {
  const executable = findOllamaExecutable();
  try {
    const response = await fetch(`${OLLAMA_URL}/api/tags`);
    if (!response.ok) {
      return { ollama_available: false, model_available: false, model: MODEL, executable };
    }
    const payload = (await response.json()) as { models?: Array<{ name?: string }> };
    const names = (payload.models ?? []).map((item) => item.name ?? "");
    const model_available = names.some((name) => name === MODEL || name.startsWith(`${MODEL}`));
    return { ollama_available: true, model_available, model: MODEL, executable };
  } catch {
    return { ollama_available: false, model_available: false, model: MODEL, executable };
  }
}
