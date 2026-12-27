// Level 02 approval gate in mock mode (no backend needed). Run: npm run e2e:mock
// (uses playwright.mock.config.mjs, which starts vite with VITE_USE_MOCK=true).
import { test, expect } from '@playwright/test';

const WEB = process.env.E2E_WEB ?? 'http://localhost:5199';

test('approve: confirm dialog says nothing is executed, then state is APPROVED and locked', async ({ page }) => {
  await page.goto(`${WEB}/level2/inc_001`);
  await expect(page.getByText(/Agent stopped at the human approval gate\. Changes applied: 0\./)).toBeVisible();
  await expect(page.getByTestId('state-chip')).toHaveText('PENDING_APPROVAL');
  await page.getByLabel('Reviewer name').fill('Priya');
  await page.getByRole('button', { name: 'Approve', exact: true }).click();
  await expect(page.getByRole('dialog')).toContainText(/Nothing is executed/);
  await page.getByRole('button', { name: 'Confirm approval' }).click();
  await expect(page.getByTestId('state-chip')).toHaveText('APPROVED');
  await expect(page.getByRole('button', { name: 'Approve', exact: true })).toBeDisabled();
  await expect(page.getByRole('list', { name: 'Decision log' })).toContainText('Priya');
});

test('send back needs a comment and is recorded in the log', async ({ page }) => {
  await page.goto(`${WEB}/level2/inc_001`);
  await page.getByLabel('Reviewer name').fill('Sam');
  await expect(page.getByRole('button', { name: 'Send back' })).toBeDisabled();
  await page.getByLabel(/^Comment/).fill('Need the warehouse job history first');
  await page.getByRole('button', { name: 'Send back' }).click();
  await expect(page.getByTestId('state-chip')).toHaveText('SENT_BACK');
  await expect(page.getByRole('list', { name: 'Decision log' })).toContainText('Need the warehouse job history first');
});
