import type {
  AgentEvent,
  Alert,
  Diagnosis,
  EvalResults,
  FaultInfo,
  PlatformHealth,
  SafetyStats,
  Topology,
  TraceEntry,
  UsageInfo,
} from '../types/contracts';
import { MockPlatform } from './mock/platform';

export type ApiMode = 'mock' | 'live';

export const API_BASE: string = (import.meta.env.VITE_API_BASE as string | undefined) ?? 'http://localhost:8000';
const USE_MOCK = (import.meta.env.VITE_USE_MOCK as string | undefined)?.toLowerCase();

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
  }
}

let modePromise: Promise<ApiMode> | null = null;

/**
 * VITE_USE_MOCK=true  -> always mock. VITE_USE_MOCK=false -> always live.
 * Unset -> probe GET /platform/health; fall back to mock when unreachable.
 */
export function resolveMode(): Promise<ApiMode> {
  if (modePromise) return modePromise;
  modePromise = (async () => {
    if (USE_MOCK === 'true') return 'mock';
    if (USE_MOCK === 'false') return 'live';
    try {
      const ctl = new AbortController();
      const t = setTimeout(() => ctl.abort(), 1500);
      const r = await fetch(`${API_BASE}/platform/health`, { signal: ctl.signal });
      clearTimeout(t);
      return r.ok ? 'live' : 'mock';
    } catch {
      return 'mock';
    }
  })();
  return modePromise;
}

/** Test hook. */
export function _resetMode() {
  modePromise = null;
}

let mock: MockPlatform | null = null;
export function getMock(): MockPlatform {
  if (!mock) mock = new MockPlatform();
  return mock;
}

async function http<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${API_BASE}${path}`, {
      ...init,
      headers: { 'Content-Type': 'application/json', Accept: 'application/json', ...(init?.headers ?? {}) },
    });
  } catch (e) {
    throw new ApiError(`Network error calling ${path}: ${(e as Error).message}`, 0);
  }
  if (!res.ok) throw new ApiError(`${res.status} ${res.statusText} for ${path}`, res.status);
  return (await res.json()) as T;
}

/** Picks mock or live per call so every endpoint in CONTRACTS.md section 6 has one typed function. */
async function pick<T>(live: () => Promise<T>, fake: (m: MockPlatform) => Promise<T>): Promise<T> {
  return (await resolveMode()) === 'mock' ? fake(getMock()) : live();
}

const enc = encodeURIComponent;

export const api = {
  topology: () => pick<Topology>(() => http('/platform/topology'), (m) => m.topology()),
  health: () => pick<PlatformHealth>(() => http('/platform/health'), (m) => m.platformHealth()),
  alerts: () => pick<Alert[]>(() => http('/alerts'), (m) => m.listAlerts()),
  alert: (id: string) => pick<Alert>(() => http(`/alerts/${enc(id)}`), (m) => m.getAlert(id)),
  runIncident: (alertId: string) =>
    pick<{ incident_id: string }>(
      () => http('/incidents/run', { method: 'POST', body: JSON.stringify({ alert_id: alertId }) }),
      (m) => m.runIncident(alertId),
    ),
  incident: (id: string) => pick<Diagnosis>(() => http(`/incidents/${enc(id)}`), (m) => m.getDiagnosis(id)),
  trace: (id: string) => pick<TraceEntry[]>(() => http(`/incidents/${enc(id)}/trace`), (m) => m.getTrace(id)),
  usage: (id: string) => pick<UsageInfo>(() => http(`/incidents/${enc(id)}/usage`), (m) => m.getUsage(id)),
  faults: () => pick<FaultInfo[]>(() => http('/chaos/faults'), (m) => m.faults()),
  inject: (req: { fault_id?: string; random?: boolean }) =>
    pick<{ incident_id: string }>(
      () => http('/chaos/inject', { method: 'POST', body: JSON.stringify(req.random ? { random: true } : { fault_id: req.fault_id }) }),
      (m) => m.inject(req),
    ),
  clear: (incidentId?: string) =>
    pick<unknown>(
      () => http('/chaos/clear', { method: 'POST', body: JSON.stringify(incidentId ? { incident_id: incidentId } : {}) }),
      (m) => m.clear(incidentId),
    ),
  safety: () => pick<SafetyStats>(() => http('/safety/stats'), (m) => m.safety()),
  evalResults: () => pick<EvalResults>(() => http('/eval/results'), (m) => m.evalResults()),
};

export type StreamStatus = 'connecting' | 'open' | 'reconnecting' | 'closed';

export interface StreamHandlers {
  onEvent: (e: AgentEvent) => void;
  onStatus?: (s: StreamStatus) => void;
}

const TERMINAL = new Set(['diagnosis_ready', 'run_failed']);

/** SSE consumer (GET /incidents/{id}/stream) with capped exponential backoff reconnect. */
export function openLiveStream(incidentId: string, h: StreamHandlers): () => void {
  let es: EventSource | null = null;
  let closed = false;
  let attempt = 0;
  let timer: ReturnType<typeof setTimeout> | undefined;

  const connect = () => {
    if (closed) return;
    h.onStatus?.(attempt === 0 ? 'connecting' : 'reconnecting');
    es = new EventSource(`${API_BASE}/incidents/${enc(incidentId)}/stream`);
    es.onopen = () => {
      attempt = 0;
      h.onStatus?.('open');
    };
    es.onmessage = (m: MessageEvent<string>) => {
      try {
        const ev = JSON.parse(m.data) as AgentEvent;
        h.onEvent(ev);
        if (TERMINAL.has(ev.type)) close();
      } catch {
        /* ignore malformed frame */
      }
    };
    es.onerror = () => {
      es?.close();
      es = null;
      if (closed) return;
      attempt += 1;
      h.onStatus?.('reconnecting');
      const wait = Math.min(10_000, 500 * 2 ** Math.min(attempt, 5));
      timer = setTimeout(connect, wait);
    };
  };
  const close = () => {
    closed = true;
    if (timer) clearTimeout(timer);
    es?.close();
    h.onStatus?.('closed');
  };
  connect();
  return close;
}
