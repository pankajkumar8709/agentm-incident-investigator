import type {
  AgentEvent,
  Alert,
  ApprovalPackage,
  DecisionRequest,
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
import { MockHttpError } from './mock/package';

/** GET /incidents/{id}/evidence/{eid}: masked raw tool output (see docs/ASSUMPTIONS_api.md). */
export interface EvidenceRaw {
  evidence_id: string;
  snippet: string;
  truncated?: boolean;
  tool?: string | null;
  source?: string | null;
}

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
  if (!res.ok) {
    // API errors are {"error":{"code","message"}}: surface the message, not only the status line.
    let detail = '';
    try {
      const body = (await res.json()) as { error?: { message?: string } };
      if (body?.error?.message) detail = `: ${body.error.message}`;
    } catch {
      /* non-JSON error body */
    }
    throw new ApiError(`${res.status} ${res.statusText} for ${path}${detail}`, res.status);
  }
  return (await res.json()) as T;
}

/** Picks mock or live per call so every endpoint in CONTRACTS.md section 6 has one typed function. */
async function pick<T>(live: () => Promise<T>, fake: (m: MockPlatform) => Promise<T>): Promise<T> {
  return (await resolveMode()) === 'mock' ? fake(getMock()) : live();
}

const enc = encodeURIComponent;

export type BackendState = 'ok' | 'down' | 'platform_down';

/** Cheap liveness probe used by the connection banner (live mode only). */
export async function pingBackend(): Promise<BackendState> {
  try {
    const ctl = new AbortController();
    const t = setTimeout(() => ctl.abort(), 5000);
    const r = await fetch(`${API_BASE}/platform/health`, { signal: ctl.signal });
    clearTimeout(t);
    return r.ok ? 'ok' : r.status === 503 ? 'platform_down' : 'down';
  } catch {
    return 'down';
  }
}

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
  evidence: (id: string, evidenceId: string, rawRef: string) =>
    pick<EvidenceRaw>(
      () => http(`/incidents/${enc(id)}/evidence/${enc(evidenceId)}`),
      async (m) => {
        const row = (await m.getTrace(id)).find((r) => r.raw_ref === rawRef);
        const v = row && ['snippet', 'raw', 'output', 'data', 'result'].map((k) => row[k]).find((x) => x != null);
        return { evidence_id: evidenceId, snippet: v == null ? '' : typeof v === 'string' ? v : JSON.stringify(v, null, 2), truncated: false };
      },
    ),
  usage: (id: string) => pick<UsageInfo>(() => http(`/incidents/${enc(id)}/usage`), (m) => m.getUsage(id)),
  faults: () => pick<FaultInfo[]>(() => http('/chaos/faults'), (m) => m.faults()),
  inject: (req: { fault_id?: string; random?: boolean }) =>
    pick<{ incident_id: string; alert_ids?: string[] }>(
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

/** Level 02: approval package endpoints. Mock errors are converted so callers see one ApiError type. */
const mockErr = (e: unknown): never => {
  if (e instanceof MockHttpError) throw new ApiError(`${e.status} ${e.message}`, e.status);
  throw e;
};

export async function httpText(path: string): Promise<string> {
  let res: Response;
  try {
    res = await fetch(`${API_BASE}${path}`, { headers: { Accept: 'text/markdown, text/plain' } });
  } catch (e) {
    throw new ApiError(`Network error calling ${path}: ${(e as Error).message}`, 0);
  }
  if (!res.ok) throw new ApiError(`${res.status} ${res.statusText} for ${path}`, res.status);
  return res.text();
}

export const getPackage = (id: string) =>
  pick<ApprovalPackage>(() => http(`/incidents/${enc(id)}/package`), (m) => m.getPackage(id)).catch(mockErr);
export const getPackageMd = (id: string) =>
  pick<string>(() => httpText(`/incidents/${enc(id)}/package.md`), (m) => m.getPackageMd(id)).catch(mockErr);
export const postDecision = (id: string, req: DecisionRequest) =>
  pick<ApprovalPackage>(
    () => http(`/incidents/${enc(id)}/decision`, { method: 'POST', body: JSON.stringify(req) }),
    (m) => m.postDecision(id, req),
  ).catch(mockErr);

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







