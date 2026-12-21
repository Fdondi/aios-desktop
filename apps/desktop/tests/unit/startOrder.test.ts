import { existsSync, mkdtempSync, readdirSync, readFileSync, statSync } from "node:fs";
import { tmpdir } from "node:os";
import path from "node:path";
import { beforeEach, describe, expect, it, vi } from "vitest";

const app = {
  isPackaged: true,
  commandLine: { appendSwitch: vi.fn() },
  requestSingleInstanceLock: () => true,
  whenReady: () => Promise.resolve(),
  on: vi.fn(),
  quit: vi.fn(),
};
const dialog = { showErrorBox: vi.fn(), showMessageBox: vi.fn(async () => ({ response: 1 })) }; // Quit
const platform = { shipped: false, updates: false, keyStoreUnavailable: "locked", logsDir: () => logs };
const startBackend = vi.fn(() => Promise.reject(new Error("backend_exit_5")));
let home = "";
let logs = "";

vi.mock("electron", () => ({ app, dialog, BrowserWindow: { getAllWindows: () => [] } }));
vi.mock("../../src/main/platform/index.js", () => ({ currentPlatform: () => platform, UNSUPPORTED_MESSAGE: "no" }));
vi.mock("../../src/main/backend/spawn.js", () => ({ startBackend, stopBackend: async () => undefined }));
vi.mock("../../src/main/ipc/index.js", () => ({ registerIpc: vi.fn() }));
vi.mock("../../src/main/updater.js", () => ({ initUpdater: vi.fn() }));
vi.mock("../../src/main/window.js", () => ({ createStartupWindow: () => ({ isDestroyed: () => false }), createMainWindow: vi.fn() }));

/** What the installed app has written by the time it gives up. */
describe("r3 b14 a start that is refused", () => {
  beforeEach(() => {
    vi.resetModules();
    app.quit.mockClear();
    home = mkdtempSync(path.join(tmpdir(), "aios-home-"));
    logs = path.join(home, "aios", "logs");
  });

  it("writes nothing on an OS AIOS does not ship for", async () => {
    platform.shipped = false;
    await import("../../src/main/index.js");
    await vi.waitFor(() => expect(app.quit).toHaveBeenCalled());
    expect(dialog.showErrorBox).toHaveBeenCalled();
    expect(startBackend).not.toHaveBeenCalled();
    expect(readdirSync(home)).toEqual([]);
  });

  it("with the key store locked, leaves only its own log, in a private folder", async () => {
    platform.shipped = true;
    await import("../../src/main/index.js");
    await vi.waitFor(() => expect(app.quit).toHaveBeenCalled());
    expect(existsSync(logs)).toBe(true);
    expect(readdirSync(home, { recursive: true }).sort()).toEqual(["aios", path.join("aios", "logs"), path.join("aios", "logs", "main.log")]);
    expect(readFileSync(path.join(logs, "main.log"), "utf8")).toContain('"errorCode":"backend_exit_5"');
    if (process.platform !== "win32")
      for (const dir of [logs, path.dirname(logs)]) expect(statSync(dir).mode & 0o777, dir).toBe(0o700);
  });
});
