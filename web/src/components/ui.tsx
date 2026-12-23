import type { ReactNode } from 'react';
import { motion } from 'framer-motion';
import type { HealthStatus, Severity, Verdict } from '../types/contracts';

const STATUS_CLASS: Record<HealthStatus, string> = {
  healthy: 'bg-ok shadow-[0_0_8px_#3ddc97]',
  degraded: 'bg-warn shadow-[0_0_8px_#ffb020]',
  failing: 'bg-bad shadow-[0_0_10px_#ff3b5c] animate-pulse',
};

export function StatusDot({ status }: { status: HealthStatus }) {
  return <span role="img" aria-label={status} className={`inline-block h-2.5 w-2.5 rounded-full ${STATUS_CLASS[status]}`} />;
}

export function Panel({ title, right, children, className = '' }: { title?: ReactNode; right?: ReactNode; children: ReactNode; className?: string }) {
  return (
    <section className={`glass flex min-h-0 flex-col ${className}`}>
      {title && (
        <header className="flex items-center justify-between border-b border-white/5 px-4 py-2.5">
          <h2 className="text-[11px] font-semibold uppercase tracking-[0.16em] text-purple-400">{title}</h2>
          {right}
        </header>
      )}
      <div className="min-h-0 flex-1">{children}</div>
    </section>
  );
}

const SEV: Record<Severity, string> = {
  low: 'border-ok/40 text-ok',
  medium: 'border-warn/40 text-warn',
  high: 'border-orange-500/50 text-orange-400',
  critical: 'border-bad/60 text-bad',
};
export function SeverityBadge({ severity }: { severity: Severity }) {
  return <span className={`chip uppercase ${SEV[severity]}`}>{severity}</span>;
}

const VERDICT: Record<Verdict, { label: string; cls: string }> = {
  real_incident: { label: 'Real incident', cls: 'border-bad/50 text-bad bg-bad/10' },
  false_alarm: { label: 'False alarm', cls: 'border-ok/50 text-ok bg-ok/10' },
  insufficient_evidence: { label: 'Insufficient evidence', cls: 'border-warn/50 text-warn bg-warn/10' },
};
export function VerdictBadge({ verdict }: { verdict: Verdict }) {
  const v = VERDICT[verdict];
  return <span className={`chip ${v.cls}`}>{v.label}</span>;
}

export function ReadOnlyBadge({ large = false }: { large?: boolean }) {
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border border-ok/40 bg-ok/10 font-semibold uppercase tracking-wider text-ok ${
        large ? 'px-4 py-1.5 text-sm' : 'px-2.5 py-0.5 text-[10px]'
      }`}
      title="The agent has no write path to the platform"
    >
      <svg width={large ? 16 : 11} height={large ? 16 : 11} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" aria-hidden>
        <rect x="4" y="10" width="16" height="11" rx="2" />
        <path d="M8 10V7a4 4 0 0 1 8 0v3" />
      </svg>
      Read-only
    </span>
  );
}

export function Spinner({ label = 'Loading' }: { label?: string }) {
  return (
    <div role="status" className="flex items-center gap-3 p-6 text-sm text-white/50">
      <div className="h-5 w-5 animate-spin rounded-full border-2 border-purple-500/30 border-t-orange-500" />
      {label}…
    </div>
  );
}

export function EmptyState({ title, hint, action }: { title: string; hint?: string; action?: ReactNode }) {
  return (
    <div className="flex flex-col items-center justify-center gap-2 p-8 text-center">
      <div className="h-10 w-10 rounded-full border border-dashed border-purple-500/50" aria-hidden />
      <div className="text-sm font-medium text-white/80">{title}</div>
      {hint && <div className="max-w-sm text-xs text-white/45">{hint}</div>}
      {action}
    </div>
  );
}

export function ErrorState({ error, retry }: { error: unknown; retry?: () => void }) {
  const msg = error instanceof Error ? error.message : String(error);
  return (
    <div role="alert" className="m-4 rounded-lg border border-bad/40 bg-bad/10 p-4 text-sm">
      <div className="font-semibold text-bad">Request failed</div>
      <div className="mt-1 font-mono text-xs text-white/70">{msg}</div>
      {retry && (
        <button className="btn mt-3" onClick={retry}>
          Retry
        </button>
      )}
    </div>
  );
}

export function Skeleton({ className = '' }: { className?: string }) {
  return <div className={`animate-pulse rounded bg-white/5 ${className}`} aria-hidden />;
}

export function ConfidenceBar({ value, status }: { value: number; status?: 'confirmed' | 'refuted' | 'open' }) {
  const color = status === 'confirmed' ? 'from-ok to-emerald-300' : status === 'refuted' ? 'from-bad to-rose-400' : 'from-purple-500 to-orange-500';
  return (
    <div
      className="h-2 w-full overflow-hidden rounded-full bg-white/10"
      role="progressbar"
      aria-valuenow={Math.round(value * 100)}
      aria-valuemin={0}
      aria-valuemax={100}
    >
      <motion.div
        className={`h-full rounded-full bg-gradient-to-r ${color}`}
        initial={false}
        animate={{ width: `${Math.max(2, value * 100)}%` }}
        transition={{ type: 'spring', stiffness: 90, damping: 18 }}
      />
    </div>
  );
}

/** Semicircular confidence gauge. */
export function ConfidenceGauge({ value, size = 220 }: { value: number; size?: number }) {
  const r = 80;
  const c = Math.PI * r;
  const color = value >= 0.75 ? '#3ddc97' : value >= 0.5 ? '#ffb020' : '#ff3b5c';
  return (
    <div style={{ width: size }} className="relative" role="img" aria-label={`Confidence ${Math.round(value * 100)} percent`}>
      <svg viewBox="0 0 200 120" className="w-full">
        <path d="M 20 100 A 80 80 0 0 1 180 100" fill="none" stroke="#241d3d" strokeWidth="14" strokeLinecap="round" />
        <motion.path
          d="M 20 100 A 80 80 0 0 1 180 100"
          fill="none"
          stroke={color}
          strokeWidth="14"
          strokeLinecap="round"
          strokeDasharray={c}
          initial={{ strokeDashoffset: c }}
          animate={{ strokeDashoffset: c * (1 - value) }}
          transition={{ duration: 1.2, ease: 'easeOut' }}
          style={{ filter: `drop-shadow(0 0 6px ${color})` }}
        />
      </svg>
      <div className="absolute inset-x-0 bottom-1 text-center">
        <div className="text-4xl font-bold tabular-nums" style={{ color }}>
          {Math.round(value * 100)}
          <span className="text-xl">%</span>
        </div>
        <div className="text-[10px] uppercase tracking-widest text-white/40">confidence</div>
      </div>
    </div>
  );
}
