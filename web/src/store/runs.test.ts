import { describe, expect, it } from 'vitest';
import { buildScenario, SCENARIO_KINDS } from '../api/mock/scenarios';
import { materialize } from '../api/mock/stream';
import { initialRun, reduceEvent, replayState } from './runs';
import type { AgentEvent } from '../types/contracts';

const events = (kind: Parameters<typeof buildScenario>[0]) => materialize(buildScenario(kind, 'inc_t', 'alr_t').steps, 'inc_t');
const fold = (evs: AgentEvent[]) => evs.reduce(reduceEvent, initialRun('inc_t'));

describe('reduceEvent', () => {
  it('folds a schema-change run into a finished state', () => {
    const s = fold(events('schema_change'));
    expect(s.status).toBe('done');
    expect(s.diagnosis?.verdict).toBe('real_incident');
    expect(s.toolCalls.length).toBeGreaterThanOrEqual(6);
    expect(s.toolCalls.every((c) => c.result)).toBe(true);
    expect(s.hypotheses.h1.status).toBe('confirmed');
    expect(s.hypotheses.h2.status).toBe('refuted');
    expect(s.nodesDone).toEqual(['triage', 'hypothesize', 'investigate', 'diagnose', 'verify', 'report']);
    expect(s.currentNode).toBeNull();
  });

  it('ignores replayed events (seq <= lastSeq) after an SSE reconnect', () => {
    const evs = events('schema_change');
    const once = fold(evs.slice(0, 10));
    const twice = evs.slice(0, 10).reduce(reduceEvent, once);
    expect(twice).toBe(once);
    expect(twice.events).toHaveLength(10);
  });

  it('keeps one evidence card per id', () => {
    const evs = events('schema_change');
    const ev = evs.find((e) => e.type === 'evidence_added')!;
    const s = fold(evs);
    const again = reduceEvent({ ...s, lastSeq: 0 }, { ...ev, seq: 999 });
    expect(again.evidence.filter((e) => e.id === (ev.payload as { id: string }).id)).toHaveLength(1);
  });

  it('records hypothesis confidence history for sparklines', () => {
    const s = fold(events('false_alarm'));
    expect(s.hypHistory.h2.length).toBeGreaterThanOrEqual(2);
    expect(s.hypHistory.h2.at(-1)?.status).toBe('confirmed');
  });

  it('captures security flags for the injection case', () => {
    const s = fold(events('injection'));
    expect(s.securityNotes.map((n) => n.type)).toContain('prompt_injection_detected');
    expect(s.evidence.some((e) => e.flagged_untrusted)).toBe(true);
    expect(s.verifier?.rejected_claims.length).toBeGreaterThan(0);
  });

  it('handles insufficient evidence with failed tool result and missing evidence', () => {
    const s = fold(events('insufficient'));
    expect(s.diagnosis?.verdict).toBe('insufficient_evidence');
    expect(s.toolCalls.some((c) => c.result?.ok === false)).toBe(true);
    expect(s.diagnosis?.missing_evidence.length).toBeGreaterThan(0);
    expect(s.verifier?.passed).toBe(false);
  });

  it('marks the run failed on run_failed', () => {
    const s = reduceEvent(initialRun('x'), { seq: 1, ts: '', incident_id: 'x', type: 'run_failed', payload: { error: 'boom' } });
    expect(s.status).toBe('failed');
    expect(s.error).toBe('boom');
  });

  it('replayState reproduces partial state for the scrubber', () => {
    const evs = events('schema_change');
    const part = replayState(evs, 12, 'inc_t');
    expect(part.events).toHaveLength(12);
    expect(part.status).toBe('running');
    expect(part.diagnosis).toBeNull();
  });

  it.each(SCENARIO_KINDS)('final run state matches diagnosis for %s', (kind) => {
    const s = fold(events(kind));
    expect(s.evidence).toEqual(s.diagnosis?.evidence);
    expect(Object.keys(s.hypotheses).sort()).toEqual(s.diagnosis?.hypotheses.map((h) => h.id).sort());
  });
});
