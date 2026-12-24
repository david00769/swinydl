// Loads the extension's background script in a bare context so its plain functions can be tested.
// The script's own `browser` calls are replaced by a stub that does nothing.
import { readFileSync } from "node:fs";
import vm from "node:vm";

const SCRIPT = new URL("../SWinyDLSafariExtension/Resources/WebExtension/background.js", import.meta.url);

export function loadBackground(overrides = {}) {
  const browser = {
    runtime: { onMessage: { addListener() {} }, sendNativeMessage: async () => ({ ok: true }) },
    cookies: { getAll: async () => [] },
    tabs: {},
    ...overrides,
  };
  const context = vm.createContext({
    browser, console, URL, URLSearchParams, fetch: undefined,
    navigator: { userAgent: "test-agent", platform: "test-platform" },
  });
  vm.runInContext(readFileSync(SCRIPT, "utf8"), context, { filename: "background.js" });
  return context;
}
