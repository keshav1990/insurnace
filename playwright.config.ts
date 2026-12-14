import { defineConfig } from "@playwright/test";

// The end-to-end tests run on their own ports and database, reseeded at the
// start, so they never touch the database that npm run dev uses.
export default defineConfig({
  testDir: "e2e",
  outputDir: "e2e/test-results",
  reporter: "list",
  use: { baseURL: "http://localhost:5174" },
  // The portal's journey files a new claim, so it runs after the pilot's
  // tests, which count the claims in the queue.
  projects: [
    { name: "pilot", testMatch: ["health.spec.ts", "pilot.spec.ts"] },
    { name: "portal", testMatch: "portal.spec.ts", dependencies: ["pilot"] },
  ],
  webServer: [
    {
      command:
        "uv run -m backend.seed && uv run -m uvicorn backend.main:app --port 8001",
      url: "http://127.0.0.1:8001/api/health",
      env: {
        UNDERCOVER_DB: "e2e/undercover-e2e.db",
        UNDERCOVER_UPLOADS: "e2e/uploads",
      },
      reuseExistingServer: false,
    },
    {
      command: "npx vite dashboard --port 5174 --strictPort --bypass-lock",
      url: "http://localhost:5174",
      env: { BACKEND_URL: "http://127.0.0.1:8001" },
      reuseExistingServer: false,
    },
  ],
});
