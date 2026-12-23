// Smoke test: Chaos Console inject -> alert -> investigation (FakeLLM, SSE) -> diagnosis report -> raw evidence snippet -> clear.
// Needs the live stack: `npm run e2e` starts and stops it; `npm run e2e:test` assumes it is already up (scripts/e2e-stack.ps1 up).
import { test, expect } from '@playwright/test';
import { api, WEB } from './helpers.mjs';

test('inject -> investigate -> report -> raw evidence -> clear', async ({ page }) => {
  const logs = [];
  page.on('pageerror', (e) => logs.push(e.message));

  await page.goto(`${WEB}/chaos`);
  await expect(page.getByText('LIVE BACKEND')).toBeVisible();
  await page.getByLabel(/Scan pipeline error after warehouse change/).check();
  await page.getByRole('button', { name: /Inject selected fault/ }).click();

  // Auto-start runs the agent on the alert the API returned and navigates to the live investigation.
  await page.waitForURL(/\/investigate\/inc_/, { timeout: 60_000 });
  await expect(page.getByText(/Verifier passed|Diagnosis ready/).first()).toBeVisible({ timeout: 120_000 });
  await expect(page.getByText(/Hypothesis board/i)).toBeVisible();

  await page.getByRole('link', { name: /View diagnosis/i }).or(page.getByRole('button', { name: /View diagnosis/i })).first().click();
  await expect(page.getByRole('heading', { name: /Diagnosis/ })).toBeVisible();
  await expect(page.getByText(/Root cause/i).first()).toBeVisible();

  // masked raw snippet comes from GET /incidents/{id}/evidence/{eid}
  await page.getByRole('button', { name: /^ev_001 / }).first().click();
  await expect(page.getByRole('dialog')).toContainText(/\S{10,}/);
  await expect(page.getByRole('dialog')).not.toContainText('not available');
  await page.keyboard.press('Escape');

  // the run is persisted by the API
  const incs = await api('/incidents');
  expect(incs.some((i) => i.status === 'completed')).toBeTruthy();
  const safety = await api('/safety/stats');
  expect(safety.tool_calls).toBeGreaterThan(0);

  await page.goto(`${WEB}/chaos`);
  await page.getByRole('button', { name: /Clear faults/ }).click();
  await expect.poll(async () => Object.values((await api('/platform/health')).nodes).includes('failing'), { timeout: 240_000, intervals: [3000] }).toBe(false);
  expect(logs).toEqual([]);
});

test('connection banner appears when the API is unreachable and clears on recovery', async ({ page }) => {
  await page.route('**/platform/health', (r) => r.abort());
  await page.goto(`${WEB}/safety`);
  await expect(page.getByTestId('connection-banner')).toBeVisible({ timeout: 20_000 });
  await page.unroute('**/platform/health');
  await expect(page.getByTestId('connection-banner')).toBeHidden({ timeout: 20_000 });
});



