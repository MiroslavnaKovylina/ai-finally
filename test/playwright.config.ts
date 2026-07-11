import { defineConfig, devices } from "@playwright/test";

/**
 * FinAlly E2E configuration.
 *
 * The app keeps a single shared SQLite database for the whole run, so specs run
 * serially in a fixed (file-name) order with a single worker. `globalSetup`
 * blocks until the backend reports market data "ready" (cold start can take up
 * to ~40s), so specs never race the price warm-up.
 *
 * BASE_URL points at the app: http://localhost:8000 for host runs, or
 * http://app:8000 from the compose test runner.
 */
const baseURL = process.env.BASE_URL ?? "http://localhost:8000";

export default defineConfig({
  testDir: "./specs",
  globalSetup: "./helpers/global-setup.ts",
  fullyParallel: false,
  workers: 1,
  forbidOnly: !!process.env.CI,
  retries: 0,
  timeout: 30_000,
  expect: { timeout: 10_000 },
  reporter: [["list"], ["html", { open: "never" }]],
  use: {
    baseURL,
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
  },
  projects: [
    { name: "chromium", use: { ...devices["Desktop Chrome"] } },
  ],
});
