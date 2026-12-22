import { defineConfig, devices } from "@playwright/test";
import { API_URL, WEB_URL } from "./e2e/support/stack";

/**
 * End-to-end tests of the journeys that matter most: an owner finds and claims a website, signs in, and
 * staff run the pipeline. See e2e/README.md.
 *
 * The tests run one at a time against one SQLite database. Every test that changes data uses its own draft
 * website, so the order does not matter.
 */
// The servers are started with the same Node that runs the tests, so they do not depend on `node` being on PATH.
const node = JSON.stringify(process.execPath);

export default defineConfig({
  testDir: "./e2e",
  outputDir: "./e2e/.tmp/results",
  timeout: 60_000,
  expect: { timeout: 10_000 },
  fullyParallel: false,
  workers: 1,
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? [["list"], ["html", { outputFolder: "e2e/.tmp/report", open: "never" }]] : [["list"]],
  use: {
    baseURL: WEB_URL,
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
  },
  projects: [
    { name: "desktop", use: { ...devices["Desktop Chrome"] } },
    // Owners arrive on phones, from a text. The owner journeys run again at phone size.
    { name: "phone", use: { ...devices["Pixel 7"] }, testMatch: /owner\/.*\.spec\.ts/ },
  ],
  webServer: [
    {
      command: `${node} e2e/support/start-api.mjs`,
      url: `${API_URL}/healthz`,
      timeout: 180_000,
      reuseExistingServer: false,
      stdout: "ignore",
      stderr: "pipe",
    },
    {
      // A production build, as owners get it: a dev server compiles each page on first visit, which makes
      // the first test to reach a page slow and flaky. Built into its own folder (see start-web.mjs).
      command: `${node} e2e/support/start-web.mjs`,
      url: WEB_URL,
      timeout: 300_000,
      reuseExistingServer: false,
      env: { NEXT_PUBLIC_API_URL: API_URL, NEXT_DIST_DIR: ".next-e2e", NEXT_TELEMETRY_DISABLED: "1" },
      stdout: "ignore",
      stderr: "pipe",
    },
  ],
});
