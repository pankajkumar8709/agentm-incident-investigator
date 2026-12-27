import type { ApprovalPackage, ApprovalState, DecisionKind, DecisionRequest } from '../types/contracts';

export type ChipTone = 'warn' | 'ok' | 'bad' | 'muted';

/** Pure view helpers for the Level 02 approval screen. Nothing here talks to a backend. */
export const STATE_CHIP: Record<ApprovalState, { label: string; tone: ChipTone }> = {
  PENDING_APPROVAL: { label: 'Pending approval', tone: 'warn' },
  APPROVED: { label: 'Approved', tone: 'ok' },
  REJECTED: { label: 'Rejected', tone: 'bad' },
  SENT_BACK: { label: 'Sent back', tone: 'warn' },
  EXPIRED: { label: 'Expired', tone: 'muted' },
  SUPERSEDED: { label: 'Superseded', tone: 'muted' },
};

export const TONE_CLASS: Record<ChipTone, string> = {
  warn: 'border-warn/50 bg-warn/10 text-warn',
  ok: 'border-ok/50 bg-ok/10 text-ok',
  bad: 'border-bad/50 bg-bad/10 text-bad',
  muted: 'border-white/20 bg-white/5 text-white/60',
};

export const DECISION_TO_STATE: Record<DecisionKind, ApprovalState> = {
  approve: 'APPROVED',
  reject: 'REJECTED',
  send_back: 'SENT_BACK',
};

export function parseExpiry(expiresAt: string): number | null {
  if (!expiresAt) return null;
  const t = Date.parse(expiresAt);
  return Number.isNaN(t) ? null : t;
}

/** Same rule as the backend: a PENDING package past its expiry (or with an unparseable one) is EXPIRED. */
export function effectiveState(pkg: Pick<ApprovalPackage, 'state' | 'expires_at'>, now: number = Date.now()): ApprovalState {
  if (pkg.state !== 'PENDING_APPROVAL') return pkg.state;
  if (!pkg.expires_at) return pkg.state;
  const exp = parseExpiry(pkg.expires_at);
  if (exp === null || now >= exp) return 'EXPIRED';
  return pkg.state;
}

export interface Countdown {
  expired: boolean;
  totalSeconds: number;
  label: string;
}

/** "23h 59m" / "4m 05s" / "expired". */
export function countdown(expiresAt: string, now: number = Date.now()): Countdown {
  const exp = parseExpiry(expiresAt);
  if (exp === null) return { expired: true, totalSeconds: 0, label: 'expired' };
  const s = Math.floor((exp - now) / 1000);
  if (s <= 0) return { expired: true, totalSeconds: 0, label: 'expired' };
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  const sec = s % 60;
  const label = h > 0 ? `${h}h ${String(m).padStart(2, '0')}m` : `${m}m ${String(sec).padStart(2, '0')}s`;
  return { expired: false, totalSeconds: s, label };
}

/** Client-side mirror of the backend rules. Returns an error message, or null when the request is acceptable. */
export function validateDecisionInput(req: DecisionRequest): string | null {
  if (!req.reviewer.trim()) return 'Reviewer name is required.';
  if ((req.decision === 'reject' || req.decision === 'send_back') && !req.comment.trim()) {
    return `A comment is required to ${req.decision === 'reject' ? 'reject' : 'send back'}.`;
  }
  return null;
}

export function canDecide(state: ApprovalState): boolean {
  return state === 'PENDING_APPROVAL';
}

export const LEVEL_TONE: Record<string, string> = {
  low: 'border-ok/40 text-ok',
  medium: 'border-warn/40 text-warn',
  high: 'border-orange-500/50 text-orange-400',
  critical: 'border-bad/60 text-bad',
};

/** Colours a unified diff line: '+' green, '-' red. */
export function diffLineClass(line: string): string {
  if (line.startsWith('+') && !line.startsWith('+++')) return 'text-ok';
  if (line.startsWith('-') && !line.startsWith('---')) return 'text-bad';
  if (line.startsWith('@@')) return 'text-purple-400';
  return 'text-white/70';
}
