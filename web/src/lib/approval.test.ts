import { describe, expect, it } from 'vitest';
import { canDecide, countdown, diffLineClass, effectiveState, STATE_CHIP, validateDecisionInput } from './approval';

const NOW = Date.parse('2026-01-01T00:00:00Z');

describe('state chip', () => {
  it('maps every state to a label and tone', () => {
    expect(STATE_CHIP.PENDING_APPROVAL.tone).toBe('warn');
    expect(STATE_CHIP.APPROVED.tone).toBe('ok');
    expect(STATE_CHIP.REJECTED.tone).toBe('bad');
    expect(STATE_CHIP.SENT_BACK.label).toBe('Sent back');
    expect(STATE_CHIP.EXPIRED.tone).toBe('muted');
  });
  it('effectiveState fails closed on expiry', () => {
    expect(effectiveState({ state: 'PENDING_APPROVAL', expires_at: '2026-01-01T01:00:00Z' }, NOW)).toBe('PENDING_APPROVAL');
    expect(effectiveState({ state: 'PENDING_APPROVAL', expires_at: '2025-12-31T23:59:59Z' }, NOW)).toBe('EXPIRED');
    expect(effectiveState({ state: 'PENDING_APPROVAL', expires_at: 'garbage' }, NOW)).toBe('EXPIRED');
    expect(effectiveState({ state: 'APPROVED', expires_at: '2020-01-01T00:00:00Z' }, NOW)).toBe('APPROVED');
  });
  it('canDecide only for pending', () => {
    expect(canDecide('PENDING_APPROVAL')).toBe(true);
    expect(canDecide('EXPIRED')).toBe(false);
    expect(canDecide('APPROVED')).toBe(false);
  });
});

describe('countdown', () => {
  it('formats hours, minutes and seconds', () => {
    expect(countdown('2026-01-01T23:59:00Z', NOW).label).toBe('23h 59m');
    expect(countdown('2026-01-01T00:04:05Z', NOW).label).toBe('4m 05s');
  });
  it('is expired at or after the deadline and for bad input', () => {
    expect(countdown('2026-01-01T00:00:00Z', NOW).expired).toBe(true);
    expect(countdown('', NOW).label).toBe('expired');
  });
});

describe('decision input and diff colouring', () => {
  it('requires reviewer and a comment for reject/send_back', () => {
    expect(validateDecisionInput({ decision: 'approve', reviewer: 'A', comment: '' })).toBeNull();
    expect(validateDecisionInput({ decision: 'approve', reviewer: ' ', comment: '' })).toMatch(/Reviewer/);
    expect(validateDecisionInput({ decision: 'reject', reviewer: 'A', comment: ' ' })).toMatch(/reject/);
    expect(validateDecisionInput({ decision: 'send_back', reviewer: 'A', comment: 'x' })).toBeNull();
  });
  it('colours diff lines', () => {
    expect(diffLineClass('+ a')).toBe('text-ok');
    expect(diffLineClass('- a')).toBe('text-bad');
    expect(diffLineClass('--- a/f')).not.toBe('text-bad');
  });
});
