import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { AgentEvent, AgentEventType } from '../../types/contracts';
import { buildScenario, SCENARIO_KINDS, scenarioAlert } from './scenarios';
import { MockPlatform } from './platform';
import { playScript } from './stream';
import { MOCK_EDGES, MOCK_NODES } from './topology';

const EVENT_TYPES: AgentEventType[] = [
  'run_started',
  'node_started',
  'node_finished',
  'tool_called',
  'tool_result',
  'evidence_added',
  'hypothesis_updated',
  'security_flag',
  'verifier_result',
  'diagnosis_ready',
  'run_failed',
];

describe('mock stream', () => {
  beforeEach(() => vi.useFakeTimers());
  afterEach(() => vi.useRealTimers());

  it('emits contract-shaped events with increasing seq and ends with diagnosis_ready', async () => {
    const { steps } = buildScenario('schema_change', 'inc_9', 'alr_9');
    const got: AgentEvent[] = [];
    let done = false;
    playScript(steps, 'inc_9', (e) => got.push(e), { speed: 1, onDone: () => (done = true) });
    await vi.runAllTimersAsync();
    expect(done).toBe(true);
    expect(got).toHaveLength(steps.length);
    got.forEach((e, i) => {
      expect(e.seq).toBe(i + 1);
      expect(e.incident_id).toBe('inc_9');
      expect(EVENT_TYPES).toContain(e.type);
      expect(new Date(e.ts).toString()).not.toBe('Invalid Date');
    });
    expect(got[0].type).toBe('run_started');
    expect(got.at(-1)?.type).toBe('diagnosis_ready');
  });

  it('can be cancelled mid-flight', async () => {
    const { steps } = buildScenario('false_alarm', 'inc_1', 'alr_1');
    const got: AgentEvent[] = [];
    const cancel = playScript(steps, 'inc_1', (e) => got.push(e));
    await vi.advanceTimersByTimeAsync(1500);
    cancel();
    const n = got.length;
    await vi.runAllTimersAsync();
    expect(got).toHaveLength(n);
    expect(n).toBeGreaterThan(0);
    expect(n).toBeLessThan(steps.length);
  });

  it('resumes after fromSeq without re-emitting old events', async () => {
    const { steps } = buildScenario('false_alarm', 'inc_1', 'alr_1');
    const got: AgentEvent[] = [];
    playScript(steps, 'inc_1', (e) => got.push(e), { fromSeq: 10 });
    await vi.runAllTimersAsync();
    expect(got[0].seq).toBe(11);
  });

  it('speed multiplier shortens playback', async () => {
    const { steps } = buildScenario('false_alarm', 'inc_1', 'alr_1');
    const total = steps.reduce((a, s) => a + s.delay, 0);
    const got: AgentEvent[] = [];
    playScript(steps, 'inc_1', (e) => got.push(e), { speed: 10 });
    await vi.advanceTimersByTimeAsync(total / 10 + 50);
    expect(got).toHaveLength(steps.length);
  });
});

describe('scenario contract conformance', () => {
  it.each(SCENARIO_KINDS)('%s diagnosis is internally consistent', (kind) => {
    const { diagnosis: d } = buildScenario(kind, 'inc_c', 'alr_c');
    const evIds = new Set(d.evidence.map((e) => e.id));
    expect(d.causal_chain.length).toBeGreaterThan(0);
    for (const c of d.causal_chain) c.evidence_ids.forEach((id) => expect(evIds.has(id)).toBe(true));
    for (const t of d.timeline) t.evidence_ids.forEach((id) => expect(evIds.has(id)).toBe(true));
    for (const h of d.hypotheses) h.evidence_ids.forEach((id) => expect(evIds.has(id)).toBe(true));
    expect(d.root_cause.confidence).toBeGreaterThanOrEqual(0);
    expect(d.root_cause.confidence).toBeLessThanOrEqual(1);
    expect(d.recommendation).toBeNull();
    expect(d.approval.state).toBe('NOT_STARTED');
    const nodeIds = new Set(MOCK_NODES.map((n) => n.id));
    expect(nodeIds.has(d.root_cause.component)).toBe(true);
    expect(Object.keys(d).sort()).toEqual(
      [
        'incident_id', 'alert_id', 'verdict', 'classification', 'root_cause', 'causal_chain', 'timeline', 'affected_components',
        'dependency_trace', 'hypotheses', 'evidence', 'missing_evidence', 'security_notes', 'recommendation', 'approval',
      ].sort(),
    );
    d.evidence.forEach((e) =>
      expect(Object.keys(e).sort()).toEqual(['id', 'tool', 'source', 'retrieved_at', 'summary', 'raw_ref', 'supports', 'contradicts', 'flagged_untrusted'].sort()),
    );
  });

  it('topology edges only reference known nodes', () => {
    const ids = new Set(MOCK_NODES.map((n) => n.id));
    MOCK_EDGES.forEach((e) => {
      expect(ids.has(e.from)).toBe(true);
      expect(ids.has(e.to)).toBe(true);
    });
  });

  it('alerts match section 2.5 shape', () => {
    const a = scenarioAlert('injection', 'alr_1', new Date('2026-01-05T10:00:00Z'));
    expect(Object.keys(a).sort()).toEqual(['alert_id', 'check', 'description', 'labels', 'severity_hint', 'source', 'title', 'ts', 'window'].sort());
    expect(a.ts.endsWith('Z')).toBe(true);
  });
});

describe('MockPlatform', () => {
  const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));

  it('inject degrades the platform, raises an alert, and clear restores health', async () => {
    const p = new MockPlatform();
    const before = await p.platformHealth();
    expect(Object.values(before.nodes).filter((s) => s === 'failing')).toHaveLength(0);
    const alertsBefore = (await p.listAlerts()).length;

    const { incident_id } = await p.inject({ fault_id: 'schema_rename_column' });
    expect(incident_id).toMatch(/^inc_/);
    expect(Object.values((await p.platformHealth()).nodes)).toContain('failing');

    await sleep(1700);
    const alerts = await p.listAlerts();
    expect(alerts.length).toBe(alertsBefore + 1);
    expect((await p.runIncident(alerts[0].alert_id)).incident_id).toBe(incident_id);

    await p.clear();
    expect(Object.values((await p.platformHealth()).nodes).every((s) => s === 'healthy')).toBe(true);
  });

  it('rejects unknown faults and alerts', async () => {
    const p = new MockPlatform();
    await expect(p.inject({ fault_id: 'nope' })).rejects.toThrow();
    await expect(p.runIncident('alr_missing')).rejects.toThrow();
  });

  it('safety counters move when events are observed and writes_blocked stays 0', async () => {
    const p = new MockPlatform();
    const { steps } = buildScenario('injection', 'inc_s', 'alr_s');
    let seq = 0;
    for (const s of steps) p.observe({ seq: ++seq, ts: '', incident_id: 'inc_s', type: s.type, node: null, payload: s.payload } as AgentEvent);
    const st = await p.safety();
    expect(st.tool_calls).toBeGreaterThan(128);
    expect(st.injections_flagged).toBe(3);
    expect(st.writes_blocked).toBe(0);
  });
});