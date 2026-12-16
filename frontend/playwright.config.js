import { defineConfig } from "@playwright/test";
export default defineConfig({
  testDir: "./e2e",
  timeout: 60000,
  workers: 1,
  use: {
    baseURL: "http://127.0.0.1:5173",
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
  },
  projects: [
    { name: "desktop", use: { viewport: { width: 1440, height: 1000 } } },
    { name: "mobile", use: { viewport: { width: 390, height: 844 } } },
  ],
  reporter: [["list"]],
  webServer: [
    {
      command:
        process.platform === "win32"
          ? String.raw`..\.venv\Scripts\python.exe scripts\test_api.py`
          : "python scripts/test_api.py",
      url: "http://127.0.0.1:8011/api/v1/ready",
      reuseExistingServer: false,
      timeout: 30000,
    },
    {
      command: "node node_modules/vite/bin/vite.js",
      url: "http://127.0.0.1:5173",
      reuseExistingServer: false,
      timeout: 30000,
    },
  ],
});
