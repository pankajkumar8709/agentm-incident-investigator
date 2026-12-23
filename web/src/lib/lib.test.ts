import { describe, expect, it } from 'vitest';
import { MOCK_EDGES, mockTopology, downstreamOf } from '../api/mock/topology';
import { buildScenario } from '../api/mock/scenarios';
import { materialize } from '../api/mock/stream';
import { computeLayout, pathPoints } from '../scene/layout';
import { alertNodeId, causalPath, shortestPath } from './graph';
import { resolveTargetNode } from './targets';
import { buildFrames, healthAtIncidentEntry } from './replay';
import { normalizePerClass, normalizeSets } from './evalNormalize';
import { MOCK_EVAL } from '../api/mock/platform';

const topo = mockTopology();
const ids = topo.nodes.map((n) => n.id);

describe('graph helpers', () => {
  it('finds a shortest data path root -> alert node', () => {
    const p = shortestPath(MOCK_EDGES, 'raw.scan_events', 'marts.delivery_sla');
    expect(p[0]).toBe('raw.scan_events');
    expect(p.at(-1)).toBe('marts.delivery_sla');
    expect(p.length).toBe(3);
  });
  it('returns [] when unreachable and falls back to endpoints in causalPath', () => {
    expect(shortestPath(MOCK_EDGES, 'marts.delivery_sla', 'raw.scan_events')).toEqual([]);
    expect(causalPath(topo, 'marts.delivery_sla', 'raw.scan_events')).toEqual(['marts.delivery_sla', 'raw.scan_events']);
  });
  it('maps alert labels to nodes (table, task, stg_/mart_ prefixes)', () => {
    expect(alertNodeId({ labels: { table: 'marts.revenue_daily' } }, topo)).toBe('marts.revenue_daily');
    expect(alertNodeId({ labels: { task: 'stg_scan_events' } }, topo)).toBe('staging.scan_events');
    expect(alertNodeId({ labels: { task: 'ingest_rates' } }, topo)).toBe('ingest_rates');
    expect(alertNodeId({ labels: {} }, topo)).toBeUndefined();
  });
  it('computes downstream sets', () => {
    expect(downstreamOf('raw.scan_events')).toContain('marts.hub_throughput');
  });
});

describe('resolveTargetNode', () => {
  it('finds table ids and task names in args', () => {
    expect(resolveTargetNode('schema_diff', { table: 'raw.scan_events' }, ids)).toBe('raw.scan_events');
    expect(resolveTargetNode('query_logs', { query: 'stg_scan_events' }, ids)).toBe('staging.scan_events');
    expect(resolveTargetNode('get_service_status', { service: 'partner_api' }, ids)).toBe('api.partner_rates');
  });
  it('uses tool defaults and then the fallback', () => {
    expect(resolveTargetNode('get_iam_events', { principal: 'sa-x' }, ids)).toBe('cloud.iam');
    expect(resolveTargetNode('get_alert_context', { alert_id: 'alr_1' }, ids, 'marts.delivery_sla')).toBe('marts.delivery_sla');
    expect(resolveTargetNode('get_alert_context', { alert_id: 'alr_1' }, ids)).toBeUndefined();
  });
});

describe('layout', () => {
  it('places every node at a finite, unique position', () => {
    const l = computeLayout(topo);
    const seen = new Set<string>();
    for (const n of topo.nodes) {
      const p = l[n.id];
      expect(p.every(Number.isFinite)).toBe(true);
      seen.add(p.join(','));
    }
    expect(seen.size).toBe(topo.nodes.length);
  });
  it('builds sampled paths for the causal chain', () => {
    const l = computeLayout(topo);
    expect(pathPoints(['raw.scan_events', 'staging.scan_events', 'marts.delivery_sla'], l, 10).length).toBe(21);
  });
});

describe('replay', () => {
  const built = buildScenario('schema_change', 'inc_r', 'alr_r');
  const events = materialize(built.steps, 'inc_r');
  const base = Object.fromEntries(ids.map((i) => [i, 'healthy'] as const));

  it('orders incident frames before agent frames', () => {
    const frames = buildFrames(built.diagnosis, events);
    const firstAgent = frames.findIndex((f) => f.kind === 'agent');
    expect(frames.slice(0, firstAgent).every((f) => f.kind === 'incident')).toBe(true);
    expect(firstAgent).toBe(built.diagnosis.timeline.length);
  });
  it('spreads the fault progressively along the incident timeline', () => {
    const d = built.diagnosis;
    const h0 = healthAtIncidentEntry(d, 0, 'staging.scan_events', base);
    const hMid = healthAtIncidentEntry(d, 2, 'staging.scan_events', base);
    const hEnd = healthAtIncidentEntry(d, d.timeline.length - 1, 'staging.scan_events', base);
    const count = (h: Record<string, string>, s: string) => Object.values(h).filter((x) => x === s).length;
    expect(h0['raw.scan_events']).toBe('degraded');
    expect(hMid['raw.scan_events']).toBe('failing');
    expect(count(hEnd, 'degraded') + count(hEnd, 'failing')).toBeGreaterThan(count(hMid, 'degraded') + count(hMid, 'failing') - 1);
    expect(hEnd['staging.scan_events']).toBe('failing');
  });
  it('false alarms only wobble the root node', () => {
    const fa = buildScenario('false_alarm', 'inc_f', 'alr_f').diagnosis;
    const h = healthAtIncidentEntry(fa, 2, undefined, base);
    expect(Object.values(h).filter((s) => s !== 'healthy')).toHaveLength(1);
  });
});

describe('eval normalisation', () => {
  it('accepts {cls:{acc,n}} and {cls:number}', () => {
    expect(normalizePerClass({ a: 0.5, b: { acc: 0.9, n: 3 }, c: 'x' })).toEqual([
      { cls: 'a', acc: 0.5 },
      { cls: 'b', acc: 0.9, n: 3 },
    ]);
  });
  it('summarises sets', () => {
    const s = normalizeSets(MOCK_EVAL.sets);
    expect(s.map((x) => x.name)).toEqual(['dev', 'holdout']);
    expect(s[0].n).toBe(24);
    expect(s[0].metrics.find((m) => m.key === 'verdict_accuracy')).toBeTruthy();
  });
});
