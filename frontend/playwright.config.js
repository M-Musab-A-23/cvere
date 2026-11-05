import { defineConfig, devices } from "@playwright/test";

// End-to-end suite: the whole hiring pipeline in a real browser, against the real backend and a
// fake model server. tests/e2e_stack.py starts everything (see e2e/README.md).
const WEB_PORT = process.env.E2E_WEB_PORT || "5174";
const baseURL = `http://localhost:${WEB_PORT}`;
const python = process.env.E2E_PYTHON || (process.platform === "win32" ? "python" : "python3");

export default defineConfig({
  testDir: "./e2e",
  // The scenarios follow one job and its candidates through the pipeline, in file order, so they
  // share one database and run one at a time.
  fullyParallel: false,
  workers: 1,
  retries: 0,
  timeout: 120_000,
  expect: { timeout: 20_000 },
  forbidOnly: !!process.env.CI,
  outputDir: "test-results",
  reporter: [["list"], ["html", { open: "never", outputFolder: "playwright-report" }]],
  use: {
    baseURL,
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
    video: "off",
    timezoneId: "Asia/Karachi",
    locale: "en-GB",
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
  webServer: {
    command: `${python} ../tests/e2e_stack.py`,
    url: `${baseURL}/api/health`,
    timeout: 180_000,
    reuseExistingServer: false,
    stdout: "pipe",
    stderr: "pipe",
    // SIGTERM lets the stack script stop the servers it started.
    gracefulShutdown: { signal: "SIGTERM", timeout: 15_000 },
  },
});
