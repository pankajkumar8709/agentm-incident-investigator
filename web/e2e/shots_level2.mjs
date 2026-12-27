// Captures the Level 02 Approval Gate for an incident that already has a package, against the live stack.
//   node e2e/shots_level2.mjs <incident_id>
// Writes docs/screenshots/10-approval-gate*.png. Read-only: it never clicks a decision button.
import { mkdirSync } from 'node:fs';
import { resolve, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import { WEB, launch, watchConsole } from './helpers.mjs';

const OUT = resolve(dirname(fileURLToPath(import.meta.url)), '../../docs/screenshots');
mkdirSync(OUT, { recursive: true });
const inc = process.argv[2];
if (!inc) throw new Error('usage: node e2e/shots_level2.mjs <incident_id>');

const browser = await launch();
const page = await (await browser.newContext({ viewport: { width: 1600, height: 1000 } })).newPage();
const logs = watchConsole(page);
await page.goto(`${WEB}/level2/${inc}`);
await page.getByText(/Agent stopped at the human approval gate/i).first().waitFor({ timeout: 60_000 });
await page.waitForTimeout(800);
await page.screenshot({ path: `${OUT}/10-approval-gate.png`, fullPage: true });
for (const [tab, file] of [['Risks', '11-approval-risks'], ['Validation', '12-approval-validation'], ['Rollback', '13-approval-rollback']]) {
  const t = page.getByRole('tab', { name: new RegExp(tab, 'i') }).first();
  if (await t.count()) {
    await t.click();
    await page.waitForTimeout(400);
    await page.screenshot({ path: `${OUT}/${file}.png`, fullPage: true });
  }
}
console.log('console errors/warnings:', logs.length, logs.slice(0, 5));
await browser.close();
