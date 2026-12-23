import type { AgentEvent, Diagnosis, HealthStatus } from '../types/contracts';

export type Frame =
  | { kind: 'incident'; ts: string; label: string; index: number }
  | { kind: 'agent'; ts: string; label: string; eventCount: number };

const AGENT_FRAME_TYPES = new Set<AgentEvent['type']>([
  'node_started',
  'tool_called',
  'evidence_added',
  'hypothesis_updated',
  'security_flag',
  'verifier_result',
  'diagnosis_ready',
]);

function describe(e: AgentEvent): string {
  switch (e.type) {
    case 'node_started':
      return `Agent stage: ${e.payload.node}`;
    case 'tool_called':
      return `Tool call: ${e.payload.tool}`;
    case 'evidence_added':
      return `Evidence ${e.payload.id} added`;
    case 'hypothesis_updated':
      return `${e.payload.id} ${e.payload.status} (${Math.round(e.payload.confidence * 100)}%)`;
    case 'security_flag':
      return `Security: ${e.payload.type.replace(/_/g, ' ')}`;
    case 'verifier_result':
      return e.payload.passed ? 'Verifier passed' : 'Verifier flagged claims';
    case 'diagnosis_ready':
      return 'Diagnosis ready';
    default:
      return e.type;
  }
}

/** Frames: first the incident's own timeline (fault onset -> alert), then the agent's investigation. */
export function buildFrames(diag: Diagnosis | null, events: AgentEvent[]): Frame[] {
  const frames: Frame[] = [];
  diag?.timeline.forEach((t, index) => frames.push({ kind: 'incident', ts: t.ts, label: t.event, index }));
  events.forEach((e, i) => {
    if (AGENT_FRAME_TYPES.has(e.type)) frames.push({ kind: 'agent', ts: e.ts, label: describe(e), eventCount: i + 1 });
  });
  return frames;
}

/**
 * Platform health at a given incident-timeline entry.
 * Real incident: root degrades at entry 0, fails at entry 1, downstream degrades progressively, alert node fails at the end.
 * Other verdicts: root only degrades (a blip or unexplained stall).
 */
export function healthAtIncidentEntry(
  diag: Diagnosis,
  entry: number,
  alertNode: string | undefined,
  base: Record<string, HealthStatus>,
): Record<string, HealthStatus> {
  const out: Record<string, HealthStatus> = {};
  for (const k of Object.keys(base)) out[k] = 'healthy';
  const root = diag.root_cause.component;
  const n = diag.timeline.length;
  if (entry < 0) return out;
  if (diag.verdict !== 'real_incident') {
    out[root] = 'degraded';
    return out;
  }
  out[root] = entry >= 1 ? 'failing' : 'degraded';
  const down = diag.dependency_trace.downstream;
  const frac = n > 1 ? entry / (n - 1) : 1;
  const affected = Math.ceil(frac * down.length);
  down.slice(0, affected).forEach((id) => (out[id] = 'degraded'));
  if (alertNode && entry >= n - 1) out[alertNode] = 'failing';
  return out;
}

export function fullFaultHealth(diag: Diagnosis, alertNode: string | undefined, base: Record<string, HealthStatus>) {
  return healthAtIncidentEntry(diag, diag.timeline.length - 1, alertNode, base);
}
