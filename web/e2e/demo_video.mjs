// Records a captioned demo walkthrough (no audio) against the live stack with the real LLM.
//   ..\web\scripts\e2e-stack.ps1 up -Real      (from the repo root)
//   cd web; node e2e/demo_video.mjs            -> docs/video/agentm_demo.webm
// Flow: healthy platform -> inject a fault in the Chaos Console -> alert -> live investigation -> report -> replay -> safety -> scoreboard.
import { mkdirSync, readdirSync, renameSync, rmSync } from 'node:fs';
import { resolve, dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { WEB, api, post, waitFor, launch, waitForScene } from './helpers.mjs';

const FAULT = process.env.DEMO_FAULT ?? 'schema_rename_column';
// The alert to investigate: '<check> <task>' of the fault's first symptom (chaos/faults/*.py). Downstream alerts are skipped.
const SYMPTOM = process.env.DEMO_SYMPTOM ?? 'task_failure ingest_scans';
const OUT = resolve(dirname(fileURLToPath(import.meta.url)), '../../docs/video');
const TMP = join(OUT, '_raw');
mkdirSync(TMP, { recursive: true });

const browser = await launch();
const ctx = await browser.newContext({ viewport: { width: 1600, height: 900 }, recordVideo: { dir: TMP, size: { width: 1600, height: 900 } } });
const page = await ctx.newPage();
const wait = (s) => page.waitForTimeout(s * 1000);

// Caption bar at the bottom of the screen; re-created after every full navigation.
async function caption(title, text = '') {
  await page.evaluate(([t, d]) => {
    let el = document.getElementById('__cap');
    if (!el) {
      el = document.createElement('div');
      el.id = '__cap';
      el.style.cssText = 'position:fixed;left:50%;bottom:28px;transform:translateX(-50%);z-index:99999;max-width:1100px;' +
        'background:rgba(10,8,20,.92);border:1px solid rgba(249,115,22,.7);border-radius:12px;padding:14px 22px;' +
        'font-family:Segoe UI,Arial,sans-serif;color:#fff;box-shadow:0 8px 30px rgba(0,0,0,.6);pointer-events:none;text-align:center';
      document.body.appendChild(el);
    }
    el.innerHTML = `<div style="font-size:22px;font-weight:700;color:#fb923c">${t}</div>` + (d ? `<div style="font-size:16px;margin-top:6px;color:#e5e5e5">${d}</div>` : '');
  }, [title, text]);
}
const settle = async () => { for (const t of [/Loading screen/i, /Loading incident/i, /Loading 3D/i]) await page.getByText(t).first().waitFor({ state: 'detached', timeout: 30_000 }).catch(() => {}); await wait(1); };
const nav = async (name) => { await page.getByRole('link', { name }).first().click(); await settle(); };
const healthy = async () => Object.values((await api('/platform/health')).nodes).every((s) => s === 'healthy');

// 0. title + healthy control tower
await waitFor(healthy, { label: 'healthy platform', timeout: 180_000 });
await page.goto(`${WEB}/`);
await waitForScene(page, 5000);
await caption('AgentM: a read-only incident investigator', 'IITM FedEx SMART Center Hackathon, Level 01: Observe, Detect, Diagnose');
await wait(6);
await caption('1. Control Tower', 'The live data platform as a 3D dependency graph. All 19 nodes are healthy (green); particles are data flowing.');
await wait(8);

// 1. chaos console: inject a real fault
await nav('Chaos Console');
await waitForScene(page, 2500);
await caption('2. Chaos Console', 'We inject a real fault: a schema change on the warehouse. The agent is not told which fault it is.');
const auto = page.getByLabel(/auto-start/i);
if (await auto.isChecked().catch(() => false)) await auto.uncheck();
const fault = (await api('/chaos/faults')).find((f) => f.fault_id === FAULT);
await page.getByText(fault.title, { exact: true }).click();
await wait(3);
await page.getByRole('button', { name: /inject selected fault/i }).click();
await caption('2. Chaos Console', `Injected "${fault.title}". The platform now really runs with the change; its own monitor will raise the alert.`);
await wait(5);

// 2. control tower turns red, alert fires
await nav('Control Tower');
await caption('3. The platform breaks', 'Waiting for the next pipeline cycle: failing nodes turn red and an alert appears in the feed.');
// pick the alert that matches the fault's documented symptom (e.g. 'task_failure ingest_scans'), not a downstream one
const [symCheck, symTask] = SYMPTOM.split(' ');
const alert = await waitFor(async () => (await api('/alerts')).find((a) => a.check === symCheck && (!symTask || JSON.stringify(a).includes(symTask))), { label: 'symptom alert', timeout: 300_000 });
await wait(6);
await caption('3. The platform breaks', `Alert ${alert.alert_id}: ${alert.title ?? alert.check}. Click Investigate to hand the alert to the agent.`);
await wait(6);

// 3. live investigation
const card = page.getByText(alert.alert_id).first().locator('xpath=ancestor::*[.//button][1]');
await card.getByRole('button', { name: /investigate/i }).click();
await page.waitForURL(/\/investigate\//, { timeout: 30_000 });
const incidentId = page.url().split('/').pop();
await wait(2);
await caption('4. Live investigation', 'The agent triages, forms hypotheses, then calls only read-only tools: logs, metrics, pipeline runs, schema, git, IAM.');
await wait(12);
await caption('4. Live investigation', 'Every tool result becomes numbered evidence (ev_001, ev_002, ...). Every later claim must cite one.');
await wait(12);
await caption('4. Live investigation', 'The Hypothesis Board ranks competing explanations: schema change, code change, bad batch, IAM, planned maintenance.');
await waitFor(async () => {
  const s = (await api('/incidents')).find((i) => i.incident_id === incidentId)?.status;
  return s === 'completed' || s === 'failed';
}, { label: 'run done', timeout: 900_000, every: 2000 });
await caption('4. Live investigation', 'A deterministic verifier (no LLM) checks every citation and computes the confidence. Done.');
await wait(6);

// 4. diagnosis report
await page.goto(`${WEB}/report/${incidentId}`);
await page.getByText(/causal/i).first().waitFor({ timeout: 30_000 }).catch(() => {});
await settle();
await waitForScene(page, 4000);
await caption('5. Diagnosis report', 'Verdict, severity and failure domain, the root cause and the component, with the evidence ids it rests on.');
await wait(9);
await caption('5. Diagnosis report', 'Confidence comes from the evidence factors on the right, not from the model\'s opinion of itself.');
await wait(8);
await page.mouse.move(700, 600);
for (let i = 0; i < 6; i++) { await page.mouse.wheel(0, 120); await wait(0.4); }
await caption('5. Diagnosis report', 'Causal chain from cause to symptom, and a timeline checked against the cited evidence.');
await wait(9);

// 5. replay
await page.goto(`${WEB}/replay/${incidentId}`);
await waitForScene(page, 3000);
await caption('6. Timeline replay', 'The recorded trace replays step by step, so anyone can audit how the agent reached its answer.');
await page.getByRole('button', { name: /^play$/i }).click().catch(() => {});
await wait(14);

// 6. safety + 7. scoreboard
await nav('Safety Panel');
await caption('7. Safety panel', 'Read-only by construction: 16 allow-listed read tools, SQL AST guard, git and path guards. Writes blocked: 0.');
await wait(9);
await caption('7. Safety panel', 'Secrets and PII are masked before any LLM call. Text in logs or commits that looks like instructions is flagged, never obeyed.');
await wait(8);
await nav('Scoreboard');
await caption('8. Scoreboard', 'Measured on 10 holdout faults never used for tuning: verdict 90%, citations valid 100%, read-only violations 0.');
await wait(9);
await caption('AgentM', 'github.com/pankajkumar8709/agentm-incident-investigator');
await wait(5);

await post('/chaos/clear', {}).catch(() => {});
const video = page.video();
await ctx.close();
await browser.close();
const raw = await video.path();
renameSync(raw, join(OUT, 'agentm_demo.webm'));
for (const f of readdirSync(TMP)) rmSync(join(TMP, f), { force: true });
rmSync(TMP, { recursive: true, force: true });
console.log('incident', incidentId, '-> docs/video/agentm_demo.webm');
