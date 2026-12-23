import { AnimatePresence, motion } from 'framer-motion';
import type { Alert } from '../types/contracts';
import { fmtTime } from '../lib/format';
import { EmptyState, ErrorState, Skeleton, SeverityBadge } from './ui';

interface Props {
  alerts: Alert[] | undefined;
  loading?: boolean;
  error?: unknown;
  onRetry?: () => void;
  onInvestigate: (alertId: string) => void;
  busyId?: string | null;
  max?: number;
}

export function AlertFeed({ alerts, loading, error, onRetry, onInvestigate, busyId, max = 8 }: Props) {
  if (loading) {
    return (
      <div className="space-y-2 p-3">
        <Skeleton className="h-16" />
        <Skeleton className="h-16" />
      </div>
    );
  }
  if (error) return <ErrorState error={error} retry={onRetry} />;
  if (!alerts || alerts.length === 0) {
    return <EmptyState title="No active alerts" hint="The platform is quiet. Inject a fault from the Chaos Console to see the agent work." />;
  }
  return (
    <ul className="space-y-2 p-3" aria-live="polite" aria-label="Alert feed">
      <AnimatePresence initial={false}>
        {[...alerts].sort((x, y) => (y.ts === x.ts ? y.alert_id.localeCompare(x.alert_id) : y.ts.localeCompare(x.ts))).slice(0, max).map((a) => (
          <motion.li
            key={a.alert_id}
            layout
            initial={{ opacity: 0, x: 24 }}
            animate={{ opacity: 1, x: 0 }}
            exit={{ opacity: 0 }}
            className="rounded-lg border border-white/[0.07] bg-black/30 p-3"
          >
            <div className="flex items-center justify-between gap-2">
              <span className="font-mono text-[10px] text-white/40">
                {a.alert_id} · {fmtTime(a.ts)} · {a.check}
              </span>
              <SeverityBadge severity={a.severity_hint} />
            </div>
            <div className="mt-1 text-sm font-medium leading-snug">{a.title}</div>
            <div className="mt-1 line-clamp-2 text-xs text-white/45">{a.description}</div>
            <button className="btn-primary mt-2 !py-1 text-xs" disabled={busyId === a.alert_id} onClick={() => onInvestigate(a.alert_id)}>
              {busyId === a.alert_id ? 'Starting…' : 'Investigate'}
            </button>
          </motion.li>
        ))}
      </AnimatePresence>
    </ul>
  );
}

