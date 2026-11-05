import { defineConfig } from "vite";
import { configDefaults } from "vitest/config";
import react from "@vitejs/plugin-react";

// Requests to /api are forwarded to the FastAPI backend during development. CVERE_API_URL points
// them at another backend (the end-to-end suite runs its own on another port).
const apiUrl = process.env.CVERE_API_URL || "http://localhost:8000";

export default defineConfig({
  plugins: [react()],
  server: { proxy: { "/api": apiUrl } },
  test: {
    environment: "jsdom",
    setupFiles: ["./src/test/setup.js"],
    globals: true,
    css: false,
    // e2e/ holds the Playwright suite, which runs with `npm run e2e`.
    exclude: [...configDefaults.exclude, "e2e/**"],
  },
});
