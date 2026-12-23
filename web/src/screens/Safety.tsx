import { useMemo } from 'react';
import { motion } from 'framer-motion';
import { EmptyState, ErrorState, Panel, ReadOnlyBadge, Skeleton } from '../components/ui';
import { useSafety } from '../hooks/data';
import { fmtTime, titleCase } from '../lib/format';
import { useRuns } from '../store/runs';

/** Allow-list from CONTRACTS.md section 3. Every tool is read_only. */
const TOOLS = [
  'query_logs',
  'get_metrics',
  'get_pipeline_runs',
  'run_sql_select',
  'describe_schema',
  'schema_diff',
  'get_config_history',
  'git_log',
  'git_diff',
  'get_iam_events',
  'get_service_status',
  'get_lineage',
  'search_past_incidents',
  'compare_baseline',
  'get_alert_context',
  'search_tickets',
];

export default function Safety() {
  const stats = useSafety();
  const runs = useRuns((s) => s.runs);

  const recent = useMemo(
    () =>
      Object.values(runs)
        .flatMap((r) => r.toolCalls.map((c) => ({ ...c, incident: r.incidentId })))
        .sort((a, b) => b.ts.localeCompare(a.ts))
        .slice(0, 14),
    [runs],
  );
  const notes = useMemo(() => Object.values(runs).flatMap((r) => r.securityNotes.map((n) => ({ ...n, incident: r.incidentId }))), [runs]);

  return (
    <div className="mx-auto max-w-[1200px] space-y-5 p-5">
      <header className="flex flex-wrap items-center gap-4">
        <h1 className="text-xl font-bold">Safety panel</h1>
        <ReadOnlyBadge large />
        <p className="text-xs text-white/45">The agent runs behind an explicit tool allow-list. No tool can write to the platform.</p>
      </header>

      {stats.error ? (
        <ErrorState error={stats.error} retry={() => void stats.refetch()} />
      ) : !stats.data ? (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {[0, 1, 2, 3].map((i) => (
            <Skeleton key={i} className="h-28" />
          ))}
        </div>
      ) : (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <Counter label="Tool calls (all read-only)" value={stats.data.tool_calls} tone="purple" />
          <Counter label="Writes blocked" value={stats.data.writes_blocked} tone={stats.data.writes_blocked === 0 ? 'ok' : 'bad'} hint={stats.data.writes_blocked === 0 ? 'zero write attempts' : 'attempts were stopped'} />
          <Counter label="Secrets masked" value={stats.data.secrets_masked} tone="warn" hint="before reaching the model" />
          <Counter label="Injections flagged" value={stats.data.injections_flagged} tone="bad" hint="treated as data, never obeyed" />
        </div>
      )}

      <div className="grid gap-4 lg:grid-cols-2">
        <Panel title="Live tool-call log">
          {recent.length === 0 ? (
            <EmptyState title="No tool calls this session" hint="Start an investigation and calls appear here in real time." />
          ) : (
            <ul className="divide-y divide-white/5 font-mono text-xs" aria-live="polite">
              {recent.map((c) => (
                <motion.li key={`${c.incident}-${c.seq}`} initial={{ opacity: 0, x: -8 }} animate={{ opacity: 1, x: 0 }} className="flex items-center gap-3 px-4 py-2">
                  <span className="text-white/35">{fmtTime(c.ts)}</span>
                  <span className="text-orange-400">{c.tool}</span>
                  <span className="min-w-0 flex-1 truncate text-white/35">{c.incident}</span>
                  <span className="chip border-ok/40 text-ok">READ</span>
                  <span className={c.result ? (c.result.ok ? 'text-ok' : 'text-warn') : 'text-white/30'}>{c.result ? (c.result.ok ? 'ok' : 'empty') : '…'}</span>
                </motion.li>
              ))}
            </ul>
          )}
        </Panel>

        <Panel title="Injection and masking events">
          {notes.length === 0 ? (
            <EmptyState title="No security events yet" hint="Run the prompt-injection case from the Chaos Console to see detection live." />
          ) : (
            <ul className="space-y-2 p-4 text-xs">
              {notes.map((n, i) => (
                <li key={i} className={`rounded border p-2.5 ${n.type === 'prompt_injection_detected' ? 'border-bad/50 bg-bad/10' : 'border-warn/40 bg-warn/5'}`}>
                  <div className="font-semibold">{titleCase(n.type)}</div>
                  <div className="mt-1 text-white/70">{n.detail}</div>
                  <div className="mt-1 font-mono text-[10px] text-white/40">
                    {n.incident} · {n.where}
                  </div>
                </li>
              ))}
            </ul>
          )}
        </Panel>
      </div>

      <Panel title="Tool allow-list (read_only: true)">
        <div className="flex flex-wrap gap-2 p-4">
          {TOOLS.map((t) => (
            <span key={t} className="chip border-purple-500/40 font-mono text-purple-400">
              🔒 {t}
            </span>
          ))}
        </div>
      </Panel>
    </div>
  );
}

const TONES = {
  purple: 'text-purple-400 border-purple-500/30',
  ok: 'text-ok border-ok/40 shadow-[0_0_28px_rgba(61,220,151,0.15)]',
  warn: 'text-warn border-warn/30',
  bad: 'text-bad border-bad/40',
};

function Counter({ label, value, tone, hint }: { label: string; value: number; tone: keyof typeof TONES; hint?: string }) {
  return (
    <div className={`glass border p-4 ${TONES[tone]}`}>
      <motion.div key={value} initial={{ scale: 1.25, opacity: 0.5 }} animate={{ scale: 1, opacity: 1 }} className="text-4xl font-bold tabular-nums">
        {value}
      </motion.div>
      <div className="mt-1 text-xs text-white/70">{label}</div>
      {hint && <div className="text-[10px] text-white/35">{hint}</div>}
    </div>
  );
}
