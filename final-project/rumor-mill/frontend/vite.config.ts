/// <reference types="vitest/config" />
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Dev server proxies /api to the backend on localhost, so no CORS setup is needed.
export default defineConfig({
  plugins: [react()],
  server: {
    host: "127.0.0.1",
    port: 5173,
    proxy: { "/api": { target: `http://127.0.0.1:${process.env.VITE_API_PORT ?? 8000}`, changeOrigin: false } },
    fs: { allow: [".."] }, // the fixture lives in backend/tests/fixtures
  },
  test: { environment: "node" },
});
