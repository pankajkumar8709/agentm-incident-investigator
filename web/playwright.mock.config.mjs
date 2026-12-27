// Offline e2e: serves the app in mock mode (no backend) and runs only the approval-gate spec.
import { defineConfig } from '@playwright/test';

export default defineConfig({
  testDir: 'e2e',
  testMatch: /approval\.spec\.mjs/,
  timeout: 60_000,
  workers: 1,
  reporter: [['list']],
  use: { viewport: { width: 1600, height: 900 }, channel: 'chrome' },
  webServer: {
    command: 'npx vite --port 5199 --strictPort',
    url: 'http://localhost:5199',
    env: { VITE_USE_MOCK: 'true' },
    reuseExistingServer: false,
    timeout: 60_000,
  },
});
