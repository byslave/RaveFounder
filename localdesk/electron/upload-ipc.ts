import { BrowserWindow, dialog, ipcMain } from "electron";
import { assertIpcArgCount, assertNoIpcArgs, assertTrustedSender } from "./ipc";
import { readSelectedUpload, validateDroppedUpload, type UploadKind } from "./upload";

export type OpenDialogResult = {
  canceled: boolean;
  filePaths: string[];
};

export type UploadIpcOptions = {
  getWindow: () => BrowserWindow | null;
  pickOpenDialog?: (window: BrowserWindow) => Promise<OpenDialogResult>;
  uploadValidatedFile: (filename: string, bytes: Buffer, kind: UploadKind) => Promise<unknown>;
};

async function defaultPickOpenDialog(window: BrowserWindow): Promise<OpenDialogResult> {
  return dialog.showOpenDialog(window, {
    title: "Belge seç",
    properties: ["openFile"],
    filters: [{ name: "Belgeler", extensions: ["pdf", "docx", "xlsx"] }],
  });
}

export function registerUploadIpc(options: UploadIpcOptions): void {
  const pickOpenDialog = options.pickOpenDialog ?? defaultPickOpenDialog;

  ipcMain.handle("localdesk:upload-pdf", async (event, ...args: unknown[]) => {
    assertTrustedSender(event);
    assertNoIpcArgs(args);
    const window = options.getWindow();
    if (!window) throw new Error("Pencere hazır değil.");
    const picked = await pickOpenDialog(window);
    if (picked.canceled || picked.filePaths.length === 0) return null;
    const selected = await readSelectedUpload(picked.filePaths[0]);
    return options.uploadValidatedFile(selected.filename, selected.bytes, selected.kind);
  });

  ipcMain.handle("localdesk:upload-dropped", async (event, ...args: unknown[]) => {
    assertTrustedSender(event);
    assertIpcArgCount(args, 2);
    const dropped = validateDroppedUpload(args[0], args[1]);
    return options.uploadValidatedFile(dropped.filename, dropped.bytes, dropped.kind);
  });
}
