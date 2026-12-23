// Shared helpers for the browser smoke test and the screenshot script (real backend, FakeLLM).
import { chromium } from '@playwright/test';

export const WEB = process.env.E2E_WEB ?? 'http://localhost:5173';
export const API = process.env.E2E_API ?? 'http://localhost:8000';

export async function launch() {
  // Installed Chrome (no browser download needed); software WebGL so the 3D scene renders headless.
  const args = ['--use-angle=swiftshader', '--use-gl=angle', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist', '--enable-webgl'];
  try {
    return await chromium.launch({ channel: 'chrome', headless: true, args });
  } catch {
    return await chromium.launch({ headless: true, args }); // falls back to a Playwright-managed chromium (npx playwright install chromium)
  }
}

export async function api(path, init) {
  const r = await fetch(`${API}${path}`, { ...init, headers: { 'Content-Type': 'application/json' } });
  if (!r.ok) throw new Error(`${path}: ${r.status} ${await r.text()}`);
  return r.json();
}

export const post = (path, body) => api(path, { method: 'POST', body: JSON.stringify(body ?? {}) });

export async function waitFor(fn, { timeout = 90_000, every = 1000, label = 'condition' } = {}) {
  const end = Date.now() + timeout;
  for (;;) {
    const v = await fn();
    if (v) return v;
    if (Date.now() > end) throw new Error(`timeout waiting for ${label}`);
    await new Promise((r) => setTimeout(r, every));
  }
}

/** Collects console errors/warnings so tests can assert on them. */
export function watchConsole(page) {
  const out = [];
  page.on('console', (m) => {
    if (['error', 'warning'].includes(m.type())) out.push(`${m.type()}: ${m.text()}`);
  });
  page.on('pageerror', (e) => out.push(`pageerror: ${e.message}`));
  return out;
}

/** Waits until the three.js canvas exists and has rendered a few frames. */
export async function waitForScene(page, ms = 3500) {
  await page.waitForSelector('canvas', { timeout: 30_000 }).catch(() => {}); // some screens are 2D only
  await page.waitForTimeout(ms);
}

