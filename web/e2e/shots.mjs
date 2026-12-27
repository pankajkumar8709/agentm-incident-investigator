// Captures every screen at 1600x900 into ../docs/screenshots against the live stack (see scripts/e2e-stack.ps1).
//   npm run shots
import { mkdirSync } from 'node:fs';
import { resolve, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import { WEB, api, post, waitFor, launch, watchConsole, waitForScene } from './helpers.mjs';

const OUT = resolve(dirname(fileURLToPath(import.meta.url)), '../../docs/screenshots');
mkdirSync(OUT, { recursive: true });

const healthy = async () => Object.values((await api('/platform/health')).nodes).every((s) => s === 'healthy');
const browser = await launch();
const ctx = await browser.newContext({ viewport: { width: 1600, height: 900 } });
const page = await ctx.newPage();
const logs = watchConsole(page);
const shot = (name) => page.screenshot({ path: `${OUT}/${name}.png` });

// 1. healthy control tower (after the scene has loaded)
await waitFor(healthy, { label: 'healthy platform', timeout: 120_000 });
await page.goto(`${WEB}/`);
await waitForScene(page, 5000);
await shot('01-control-tower-healthy');

// 2. inject a fault, wait for the 3D scene to show it
const inj = await post('/chaos/inject', { fault_id: 'schema_rename_column' });
console.log('injected', inj);
await waitFor(async () => Object.values((await api('/platform/health')).nodes).includes('failing'), { label: 'failing node' });
await page.waitForTimeout(4000);
await shot('02-control-tower-failing');

// 3. investigate from the alert feed, capture mid-run
const alertId = (await waitFor(async () => (await api('/alerts')).find((a) => a.check === 'task_failure'), { label: 'task_failure alert' })).alert_id;
await page.reload();
await page.getByText(alertId).first().locator('xpath=ancestor::*[.//button][1]').getByRole('button', { name: /investigate/i }).click();
await page.waitForURL(/\/investigate\//, { timeout: 15_000 });
await page.waitForSelector('canvas', { timeout: 30_000 });
// the software-rendered scene starves the page a little: wait until the stream has produced steps, then capture mid-run
await page.getByText(/evidence \([3-9]\)/i).first().waitFor({ timeout: 60_000 }).catch(() => {});
await page.waitForTimeout(500);
await shot('03-investigation-mid-run');
await page.waitForTimeout(4000);
await shot('03b-investigation-later');

// 4. report
const incidentId = page.url().split('/').pop();
await waitFor(async () => (await api('/incidents')).find((i) => i.incident_id === incidentId)?.status === 'completed', { label: 'run done', timeout: 600_000 });
await page.goto(`${WEB}/report/${incidentId}`);
await page.getByText(/causal path/i).first().waitFor({ timeout: 30_000 }).catch(() => {});
await waitForScene(page, 8000); // the compact report scene compiles its shaders late under SwiftShader
await shot('04-diagnosis-report');

// 5. safety, 6. chaos, 7. scoreboard, 8. replay, 9. level 2
await page.goto(`${WEB}/safety`);
await page.waitForTimeout(2500);
await shot('05-safety-panel');
await page.goto(`${WEB}/chaos`);
await waitForScene(page, 3000);
await shot('06-chaos-console');
await page.goto(`${WEB}/scoreboard`);
await page.waitForTimeout(2500);
await shot('07-scoreboard');
await page.goto(`${WEB}/replay/${incidentId}`);
await waitForScene(page, 3000);
await shot('08-replay');
await page.goto(`${WEB}/level2/${incidentId}`);
await page.getByText(/Agent stopped at the human approval gate/i).first().waitFor({ timeout: 60_000 }).catch(() => {});
await shot('09-approval-gate-overview');

await post('/chaos/clear', { incident_id: inj.incident_id });
console.log('alert', alertId, 'incident', incidentId);
console.log('console errors/warnings:', logs.length ? '\n' + logs.join('\n') : 'none');
await browser.close();



