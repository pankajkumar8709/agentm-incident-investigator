import { describe, expect, it } from 'vitest';
import { applyMockDecision, buildMockPackage, MockHttpError } from './package';
import { MockPlatform } from './platform';
import type { ApprovalPackage } from '../../types/contracts';

const EV = ['ev_001', 'ev_002', 'ev_003', 'ev_004', 'ev_005', 'ev_006'];
const NOW = Date.parse('2026-01-01T00:00:00Z');
const pending = (kind: 'schema_change' | 'insufficient' | 'false_alarm' = 'schema_change'): ApprovalPackage => buildMockPackage(kind, 'inc_t', EV, NOW);
const fail = (fn: () => unknown): MockHttpError => {
  try {
    fn();
  } catch (e) {
    return e as MockHttpError;
  }
  throw new Error('expected throw');
};

describe('mock approval packages', () => {
  it('covers remediation, investigate_further and close_false_alarm with applied_changes 0', () => {
    const r = pending('schema_change').recommendation;
    const i = pending('insufficient').recommendation;
    const f = pending('false_alarm').recommendation;
    expect(r.kind).toBe('remediation');
    expect(r.steps.length).toBeGreaterThan(0);
    expect(i.kind).toBe('investigate_further');
    expect(i.steps).toHaveLength(0);
    expect(i.abstained).toBe(true);
    expect(i.missing_evidence.length).toBeGreaterThan(0);
    expect(f.kind).toBe('close_false_alarm');
    for (const k of ['schema_change', 'insufficient', 'false_alarm'] as const) {
      const p = pending(k);
      expect(p.applied_changes).toBe(0);
      expect(p.state).toBe('PENDING_APPROVAL');
      expect(p.agent_stopped_at).toBe('human_approval_gate');
    }
  });
});

describe('mock decision rules', () => {
  it('approve works without a comment and appends to the log', () => {
    const p = applyMockDecision(pending(), { decision: 'approve', reviewer: ' Ana ', comment: '' }, NOW + 1000);
    expect(p.state).toBe('APPROVED');
    expect(p.decisions).toEqual([{ decision: 'approve', reviewer: 'Ana', comment: '', ts: '2026-01-01T00:00:01Z' }]);
  });
  it('reject and send_back need a comment', () => {
    for (const d of ['reject', 'send_back'] as const) {
      expect(fail(() => applyMockDecision(pending(), { decision: d, reviewer: 'Ana', comment: '  ' }, NOW)).status).toBe(422);
    }
    expect(applyMockDecision(pending(), { decision: 'reject', reviewer: 'Ana', comment: 'wrong table' }, NOW).state).toBe('REJECTED');
    expect(applyMockDecision(pending(), { decision: 'send_back', reviewer: 'Ana', comment: 'need logs' }, NOW).state).toBe('SENT_BACK');
  });
  it('requires a reviewer', () => {
    expect(fail(() => applyMockDecision(pending(), { decision: 'approve', reviewer: '  ', comment: '' }, NOW)).status).toBe(422);
  });
  it('rejects an unknown decision', () => {
    expect(fail(() => applyMockDecision(pending(), { decision: 'ship_it' as never, reviewer: 'A', comment: '' }, NOW)).status).toBe(422);
  });
  it('a decided package cannot be decided again (409)', () => {
    const p = applyMockDecision(pending(), { decision: 'approve', reviewer: 'A', comment: '' }, NOW);
    const e = fail(() => applyMockDecision(p, { decision: 'reject', reviewer: 'B', comment: 'no' }, NOW));
    expect(e.status).toBe(409);
    expect(e.message).toContain('APPROVED');
  });
  it('an expired package reports EXPIRED and cannot be decided', () => {
    const e = fail(() => applyMockDecision(pending(), { decision: 'approve', reviewer: 'A', comment: '' }, NOW + 25 * 3600 * 1000));
    expect(e.status).toBe(409);
    expect(e.message).toContain('EXPIRED');
  });
});

describe('MockPlatform package endpoints', () => {
  it('serves the package, records a decision, then 409s', async () => {
    const m = new MockPlatform();
    const p = await m.getPackage('inc_001');
    expect(p.recommendation.kind).toBe('close_false_alarm');
    expect((await m.postDecision('inc_001', { decision: 'approve', reviewer: 'A', comment: '' })).state).toBe('APPROVED');
    expect((await m.getPackage('inc_001')).decisions).toHaveLength(1);
    await expect(m.postDecision('inc_001', { decision: 'approve', reviewer: 'A', comment: '' })).rejects.toMatchObject({ status: 409 });
    expect(await m.getPackageMd('inc_001')).toContain('Changes applied: 0');
    await expect(m.getPackage('inc_missing')).rejects.toMatchObject({ status: 404 });
  });
});
