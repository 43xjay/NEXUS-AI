import { mkdirSync } from "node:fs";
mkdirSync(".runtime", { recursive: true });
import { defineConfig } from "@playwright/test";
export default defineConfig({
  testDir: "tests",
  workers: 1,
  timeout: 45000,
  use: {
    reducedMotion: "reduce",
    baseURL: "http://127.0.0.1:3015",
    launchOptions: { executablePath: process.env.CHROMIUM || undefined },
  },
  webServer: {
    command:
      "NEXUS_PASSWORD= NEXUS_OFFLINE=1 DATABASE_URL=sqlite:///.runtime/e2e-" +
      Date.now() +
      ".db .venv/bin/python -m uvicorn server.main:app --port 3015 --no-access-log",
    url: "http://127.0.0.1:3015/health",
    reuseExistingServer: false,
  },
});
