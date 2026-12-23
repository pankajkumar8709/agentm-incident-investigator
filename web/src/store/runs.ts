import { create } from 'zustand';
import type {
  AgentEvent,
  AgentNode,
  Diagnosis,
  Evidence,
  Hypothesis,
  SecurityNote,
  ToolCalledPayload,
  ToolResultPayload,
  VerifierPayload,
} from '../types/contracts';
import { openIncidentStream } from '../api/stream';
import type { StreamStatus } from '../api/client';

export interface ToolCallRecord {
  seq: number;
  ts: string;
  tool: string;
  args: Record<string, unknown>;
  hypothesis_ids: string[];
  result?: ToolResultPayload;
}

export interface HypPoint {
  seq: number;
  confidence: number;
  status: Hypothesis['status'];
}

export type RunStatus = 'idle' | 'running' | 'done' | 'failed';

export interface RunState {
  incidentId: string;
  status: RunStatus;
  conn: StreamStatus;
  lastSeq: number;
  events: AgentEvent[];
  currentNode: AgentNode | null;
  nodesDone: AgentNode[];
  toolCalls: ToolCallRecord[];
  evidence: Evidence[];
  hypotheses: Record<string, Hypothesis>;
  hypOrder: string[];
  hypHistory: Record<string, HypPoint[]>;
  securityNotes: SecurityNote[];
  verifier: VerifierPayload | null;
  diagnosis: Diagnosis | null;
  error: string | null;
  startedAt: string | null;
}

export const initialRun = (incidentId: string): RunState => ({
  incidentId,
  status: 'idle',
  conn: 'connecting',
  lastSeq: 0,
  events: [],
  currentNode: null,
  nodesDone: [],
  toolCalls: [],
  evidence: [],
  hypotheses: {},
  hypOrder: [],
  hypHistory: {},
  securityNotes: [],
  verifier: null,
  diagnosis: null,
  error: null,
  startedAt: null,
});

/**
 * Pure reducer for one AgentEvent. Idempotent on `seq`: replays after an SSE reconnect
 * (events with seq <= lastSeq) are ignored. Returns the same object when nothing changes.
 */
export function reduceEvent(state: RunState, e: AgentEvent): RunState {
  if (e.seq <= state.lastSeq) return state;
  const base: RunState = { ...state, lastSeq: e.seq, events: [...state.events, e] };
  switch (e.type) {
    case 'run_started':
      return { ...base, status: 'running', startedAt: e.ts };
    case 'node_started':
      return { ...base, status: 'running', currentNode: e.payload.node };
    case 'node_finished':
      return {
        ...base,
        currentNode: base.currentNode === e.payload.node ? null : base.currentNode,
        nodesDone: base.nodesDone.includes(e.payload.node) ? base.nodesDone : [...base.nodesDone, e.payload.node],
      };
    case 'tool_called': {
      const p: ToolCalledPayload = e.payload;
      return {
        ...base,
        toolCalls: [...base.toolCalls, { seq: e.seq, ts: e.ts, tool: p.tool, args: p.args, hypothesis_ids: p.hypothesis_ids }],
      };
    }
    case 'tool_result': {
      // Attach to the latest unresolved call (same tool when named, otherwise the latest unresolved).
      const calls = [...base.toolCalls];
      for (let i = calls.length - 1; i >= 0; i--) {
        const c = calls[i];
        if (!c.result && (!e.payload.tool || c.tool === e.payload.tool)) {
          calls[i] = { ...c, result: e.payload };
          break;
        }
      }
      return { ...base, toolCalls: calls };
    }
    case 'evidence_added':
      if (base.evidence.some((x) => x.id === e.payload.id)) return base;
      return { ...base, evidence: [...base.evidence, e.payload] };
    case 'hypothesis_updated': {
      const h = e.payload;
      const point: HypPoint = { seq: e.seq, confidence: h.confidence, status: h.status };
      return {
        ...base,
        hypotheses: { ...base.hypotheses, [h.id]: h },
        hypOrder: base.hypOrder.includes(h.id) ? base.hypOrder : [...base.hypOrder, h.id],
        hypHistory: { ...base.hypHistory, [h.id]: [...(base.hypHistory[h.id] ?? []), point] },
      };
    }
    case 'security_flag':
      return { ...base, securityNotes: [...base.securityNotes, e.payload] };
    case 'verifier_result':
      return { ...base, verifier: e.payload };
    case 'diagnosis_ready':
      return { ...base, status: 'done', currentNode: null, diagnosis: e.payload, conn: 'closed' };
    case 'run_failed':
      return { ...base, status: 'failed', currentNode: null, error: e.payload.error ?? e.payload.message ?? 'run failed' };
    default:
      return base;
  }
}

interface RunsStore {
  runs: Record<string, RunState>;
  ingest: (e: AgentEvent) => void;
  setConn: (id: string, s: StreamStatus) => void;
  start: (id: string, opts?: { speed?: number; force?: boolean }) => void;
  stop: (id: string) => void;
  reset: (id: string) => void;
}

const streams = new Map<string, () => void>();

export const useRuns = create<RunsStore>((set, get) => ({
  runs: {},
  ingest: (e) =>
    set((s) => {
      const cur = s.runs[e.incident_id] ?? initialRun(e.incident_id);
      const next = reduceEvent(cur, e);
      return next === cur ? s : { runs: { ...s.runs, [e.incident_id]: next } };
    }),
  setConn: (id, conn) =>
    set((s) => {
      const cur = s.runs[id] ?? initialRun(id);
      if (cur.conn === conn) return s;
      return { runs: { ...s.runs, [id]: { ...cur, conn } } };
    }),
  start: (id, opts) => {
    const existing = get().runs[id];
    const force = opts?.force || existing?.status === 'failed';
    if (!force && (streams.has(id) || existing?.status === 'done')) return;
    if (force) {
      streams.get(id)?.();
      set((s) => ({ runs: { ...s.runs, [id]: initialRun(id) } }));
    } else if (!existing) {
      set((s) => ({ runs: { ...s.runs, [id]: initialRun(id) } }));
    }
    const close = openIncidentStream(
      id,
      {
        onEvent: (e) => get().ingest(e),
        onStatus: (st) => {
          get().setConn(id, st);
          if (st === 'closed') streams.delete(id);
        },
      },
      { speed: opts?.speed },
    );
    streams.set(id, close);
  },
  stop: (id) => {
    streams.get(id)?.();
    streams.delete(id);
  },
  reset: (id) => {
    streams.get(id)?.();
    streams.delete(id);
    set((s) => {
      const { [id]: _drop, ...rest } = s.runs;
      return { runs: rest };
    });
  },
}));

/** Replays the first `count` events of a run into a fresh state (used by the timeline scrubber). */
export function replayState(events: AgentEvent[], count: number, incidentId: string): RunState {
  let st = initialRun(incidentId);
  for (let i = 0; i < Math.min(count, events.length); i++) st = reduceEvent(st, events[i]);
  return st;
}
