import { defineConfig, devices } from "@playwright/test";

const port = Number(process.env.DATAFINDER_WEB_PORT ?? 3100);
const baseURL = `http://127.0.0.1:${port}`;

export default defineConfig({
  testDir: "./tests",
  workers: 1,
  forbidOnly: !!process.env.CI,
  use: {
    ...devices["Desktop Chrome"],
    channel: process.env.DATAFINDER_CHROME_CHANNEL || undefined,
    baseURL,
    trace: "retain-on-failure",
  },
  webServer: process.env.DATAFINDER_EXTERNAL_WEB === "1" ? undefined : {
    command: `npm run start -- --hostname 127.0.0.1 --port ${port}`,
    url: baseURL,
    timeout: 30_000,
    reuseExistingServer: !process.env.CI,
  },
});
