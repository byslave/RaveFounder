import { ChildProcess, spawn } from "node:child_process";
import { existsSync } from "node:fs";
import { createServer } from "node:net";
import path from "node:path";
import { app } from "electron";

export type BackendHandle = {
  port: number;
  process: ChildProcess;
};

export async function findFreePort(): Promise<number> {
  return new Promise((resolve, reject) => {
    const server = createServer();
    server.listen(0, "127.0.0.1", () => {
      const address = server.address();
      if (!address || typeof address === "string") {
        server.close();
        reject(new Error("Yerel port alınamadı."));
        return;
      }
      const port = address.port;
      server.close(() => resolve(port));
    });
    server.on("error", reject);
  });
}

export function resolveBackendCommand(): { command: string; args: string[]; cwd: string } {
  if (app.isPackaged) {
    const executable = process.platform === "win32" ? "localdesk-backend.exe" : "localdesk-backend";
    const command = path.join(process.resourcesPath, "backend", executable);
    if (!existsSync(command)) {
      throw new Error("Paketlenmiş backend bulunamadı.");
    }
    return { command, args: [], cwd: path.dirname(command) };
  }

  const backendDir = path.join(app.getAppPath(), "backend");
  const venvPython =
    process.platform === "win32"
      ? path.join(backendDir, ".venv", "Scripts", "python.exe")
      : path.join(backendDir, ".venv", "bin", "python");
  const command = existsSync(venvPython) ? venvPython : process.platform === "win32" ? "python" : "python3";
  return { command, args: ["run.py"], cwd: backendDir };
}

export async function startBackend(): Promise<BackendHandle> {
  const port = await findFreePort();
  const resolved = resolveBackendCommand();
  const child = spawn(resolved.command, resolved.args, {
    cwd: resolved.cwd,
    env: {
      ...process.env,
      LOCALDESK_BACKEND_PORT: String(port),
      OLLAMA_NO_CLOUD: "1",
    },
    stdio: ["ignore", "pipe", "pipe"],
    windowsHide: true,
  });

  child.stdout?.on("data", () => undefined);
  child.stderr?.on("data", () => undefined);

  await waitForHealth(port, child);
  return { port, process: child };
}

export function stopBackend(handle: BackendHandle | null): void {
  if (!handle) return;
  if (!handle.process.killed) {
    handle.process.kill();
  }
}

async function waitForHealth(port: number, child: ChildProcess): Promise<void> {
  const started = Date.now();
  while (Date.now() - started < 20000) {
    if (child.exitCode !== null) {
      throw new Error("Yerel backend başlatılamadı.");
    }
    try {
      const response = await fetch(`http://127.0.0.1:${port}/health`);
      if (response.ok) return;
    } catch {
      // retry until timeout
    }
    await new Promise((resolve) => setTimeout(resolve, 250));
  }
  throw new Error("Yerel backend zaman aşımına uğradı.");
}
