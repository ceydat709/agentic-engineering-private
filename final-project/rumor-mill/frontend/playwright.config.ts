import { defineConfig } from "@playwright/test";

// AC-6: runs the real backend (keyless demo mode, fresh throwaway DB) and the
// Vite dev server, then drives the app in the installed Chrome.
const db = `sqlite:///${process.env.TMPDIR ?? "/tmp"}/rumor-mill-e2e-${Date.now()}.sqlite`;

export default defineConfig({
  testDir: "e2e",
  timeout: 90_000,
  use: { baseURL: "http://127.0.0.1:5174", channel: "chrome", headless: true },
  webServer: [
    {
      command: `RUMOR_MILL_DB=${db} RUMOR_MILL_FAKE_DELAY=0.25 ../backend/.venv/bin/uvicorn --factory rumor_mill.api.app:create_app --host 127.0.0.1 --port 8001 --app-dir ../backend`,
      url: "http://127.0.0.1:8001/api/investigations",
      reuseExistingServer: false,
    },
    {
      command: "VITE_API_PORT=8001 npx vite --host 127.0.0.1 --port 5174 --strictPort",
      url: "http://127.0.0.1:5174",
      reuseExistingServer: false,
    },
  ],
});
