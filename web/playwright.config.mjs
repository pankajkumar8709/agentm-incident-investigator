import { defineConfig } from '@playwright/test';
export default defineConfig({
  testDir: 'e2e',
  testMatch: /.*\.spec\.mjs/,
  testIgnore: /approval\.spec\.mjs/,
  timeout: 360_000,
  workers: 1,
  reporter: [['list']],
  use: {
    viewport: { width: 1600, height: 900 },
    channel: 'chrome',
    launchOptions: { args: ['--use-angle=swiftshader', '--use-gl=angle', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] },
  },
});
