import { describe, expect, it, vi } from "vitest";

vi.mock("electron", () => ({ app: { isPackaged: false, getVersion: () => "0.2.0" } }));
vi.mock("electron-updater", () => ({ default: { autoUpdater: { on: vi.fn(), checkForUpdates: vi.fn() } } }));

/** M-18 / AC-21 / C-04: automatic update checks at start and at most once a day, never downgrading. */
describe("ac-21 update check schedule", () => {
  const now = Date.parse("2026-11-12T10:00:00Z");

  it("checks when it has never checked, or a day has passed", async () => {
    const { checkIsDue } = await import("../../src/main/updater.js");
    expect(checkIsDue({ update_check: true, last_update_check: null }, now)).toBe(true);
    expect(checkIsDue({ update_check: true, last_update_check: "2026-11-11T09:59:00Z" }, now)).toBe(true);
  });

  it("twenty restarts in a day give one check: within 24 hours of the last one it waits", async () => {
    const { checkIsDue } = await import("../../src/main/updater.js");
    expect(checkIsDue({ update_check: true, last_update_check: "2026-11-12T08:00:00Z" }, now)).toBe(false);
  });

  it("never checks while the switch is off (air-gapped machines)", async () => {
    const { checkIsDue } = await import("../../src/main/updater.js");
    expect(checkIsDue({ update_check: false, last_update_check: null }, now)).toBe(false);
  });

  it("refuses a version that is not newer than the running one", async () => {
    const { isNewer } = await import("../../src/main/updater.js");
    expect(isNewer("0.2.1", "0.2.0")).toBe(true);
    expect(isNewer("1.0.0", "0.9.9")).toBe(true);
    expect(isNewer("0.2.0", "0.2.0")).toBe(false);
    expect(isNewer("0.1.9", "0.2.0")).toBe(false);
    expect(isNewer("not-a-version", "0.2.0")).toBe(false);
  });

  it("never allows a downgrade or a pre-release from the feed", async () => {
    const { configureUpdater } = await import("../../src/main/updater.js");
    const target = { autoDownload: true, allowDowngrade: true, allowPrerelease: true, autoInstallOnAppQuit: true };
    configureUpdater(target, true);
    expect(target).toEqual({ autoDownload: true, allowDowngrade: false, allowPrerelease: false, autoInstallOnAppQuit: false });
  });
});

/** Design 0.9.4 checklist 13-14: "Install when I close AIOS", then how it went at the next start. */
describe("update chosen by the person", () => {
  it("nothing chosen: nothing to say", async () => {
    const { outcomeFor } = await import("../../src/main/updater.js");
    expect(outcomeFor(null, "0.2.0")).toBeNull();
  });

  it("this start is the new version: the update was installed", async () => {
    const { outcomeFor } = await import("../../src/main/updater.js");
    expect(outcomeFor({ version: "0.2.1", from: "0.2.0" }, "0.2.1")).toEqual({ kind: "installed", version: "0.2.1" });
  });

  it("still the old version after closing: the update did not complete", async () => {
    const { outcomeFor } = await import("../../src/main/updater.js");
    expect(outcomeFor({ version: "0.2.1", from: "0.2.0" }, "0.2.0")).toEqual({ kind: "failed", version: "0.2.1" });
  });

  it("a development build has no feed, so nothing is set to install", async () => {
    const { installOnClose } = await import("../../src/main/updater.js");
    expect(installOnClose("0.2.1")).toBe(false);
  });
});
