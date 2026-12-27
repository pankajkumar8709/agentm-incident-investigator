import { useEffect, useMemo, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { motion } from 'framer-motion';
import { api, getPackage } from '../api/client';
import { IncidentPicker } from '../components/IncidentPicker';
import { NetworkView } from '../components/NetworkView';
import { RawModal } from '../components/RawModal';
import { ConfidenceBar, ConfidenceGauge, EmptyState, ErrorState, Panel, SeverityBadge, Skeleton, VerdictBadge } from '../components/ui';
import { usePlatformScene } from '../hooks/data';
import { useRunScene } from '../hooks/useRunScene';
import { fmtTime, pct, titleCase } from '../lib/format';
import { initialRun, useRuns } from '../store/runs';
import { useUi } from '../store/ui';
import type { Diagnosis, Evidence } from '../types/contracts';

export default function Report() {
  const { incidentId } = useParams();
  if (!incidentId) return <IncidentPicker basePath="/report" title="Diagnosis report" />;
  return <ReportView incidentId={incidentId} />;
}

function ReportView({ incidentId }: { incidentId: string }) {
  const stored = useRuns((s) => s.runs[incidentId]?.diagnosis ?? null);
  const setCurrent = useUi((s) => s.setCurrentIncident);
  useEffect(() => setCurrent(incidentId), [incidentId, setCurrent]);
  const q = useQuery({ queryKey: ['incident', incidentId], queryFn: () => api.incident(incidentId), enabled: !stored, retry: 1 });
  const diagnosis = stored ?? q.data;

  if (!diagnosis) {
    if (q.error) return <ErrorState error={q.error} retry={() => void q.refetch()} />;
    return <Skeleton className="m-4 h-[70vh]" />;
  }
  return <DiagnosisReport d={diagnosis} />;
}

const NOTE_STYLE: Record<string, string> = {
  prompt_injection_detected: 'border-bad/50 bg-bad/10 text-bad',
  secret_masked: 'border-warn/50 bg-warn/10 text-warn',
  write_blocked: 'border-orange-500/50 bg-orange-500/10 text-orange-400',
};

function DiagnosisReport({ d }: { d: Diagnosis }) {
  const scene = usePlatformScene();
  const pkg = useQuery({ queryKey: ['package', d.incident_id], queryFn: () => getPackage(d.incident_id), retry: false });
  const [open, setOpen] = useState<Evidence | null>(null);
  const evById = useMemo(() => new Map(d.evidence.map((e) => [e.id, e])), [d.evidence]);
  const fakeRun = useMemo(() => ({ ...initialRun(d.incident_id), status: 'done' as const, diagnosis: d }), [d]);
  const rs = useRunScene(fakeRun, scene.topology);

  const openEv = (id: string) => {
    const e = evById.get(id);
    if (e) setOpen(e);
  };

  const download = () => {
    const url = URL.createObjectURL(new Blob([JSON.stringify(d, null, 2)], { type: 'application/json' }));
    const a = document.createElement('a');
    a.href = url;
    a.download = `${d.incident_id}-diagnosis.json`;
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="mx-auto max-w-[1400px] space-y-4 p-4">
      <header className="flex flex-wrap items-center gap-3">
        <h1 className="text-xl font-bold">
          Diagnosis <span className="font-mono text-purple-400">{d.incident_id}</span>
        </h1>
        <VerdictBadge verdict={d.verdict} />
        <SeverityBadge severity={d.classification.severity} />
        <span className="chip border-purple-500/40 text-purple-400">{titleCase(d.classification.domain)}</span>
        <span className="font-mono text-xs text-white/40">alert {d.alert_id}</span>
        <div className="flex-1" />
        <Link className="btn !py-1 text-xs" to={`/replay/${d.incident_id}`}>
          Timeline replay
        </Link>
        {pkg.data && (
          <Link className="btn-primary !py-1 text-xs" to={`/level2/${d.incident_id}`}>
            Open approval package
          </Link>
        )}
        <button className="btn !py-1 text-xs" onClick={download}>
          Download JSON
        </button>
      </header>

      <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_420px]">
        <Panel title="Root cause">
          <div className="grid gap-6 p-5 md:grid-cols-[minmax(0,1fr)_240px]">
            <div>
              <p className="text-lg font-medium leading-snug">{d.root_cause.summary}</p>
              <div className="mt-3 font-mono text-xs text-white/50">
                component · <span className="text-orange-400">{d.root_cause.component}</span>
              </div>
              <ul className="mt-4 space-y-1 text-xs text-white/60">
                {d.classification.reasons.map((r) => (
                  <li key={r}>▸ {r}</li>
                ))}
              </ul>
            </div>
            <div className="flex flex-col items-center">
              <ConfidenceGauge value={d.root_cause.confidence} />
              <div className="mt-3 w-full space-y-1.5">
                {Object.entries(d.root_cause.confidence_breakdown).filter(([k, v]) => typeof v === 'number' && !['gating_factor'].includes(k)).map(([k, v]) => (
                  <div key={k} className="text-[10px]">
                    <div className="flex justify-between text-white/50">
                      <span>{titleCase(k)}</span>
                      <span className="tabular-nums">{pct(v)}</span>
                    </div>
                    <ConfidenceBar value={v} />
                  </div>
                ))}
              </div>
            </div>
          </div>
        </Panel>

        <div className="glass relative h-[320px] overflow-hidden">
          {scene.topology ? (
            <NetworkView className="h-full w-full" topology={scene.topology} health={scene.health} chain={rs.chain} markers={rs.markers} compact showPanel={false} />
          ) : (
            <Skeleton className="h-full w-full" />
          )}
          <div className="pointer-events-none absolute left-3 top-3 rounded bg-black/50 px-2 py-1 text-[11px] text-orange-400">
            {rs.chain.length > 1 ? `causal path · ${rs.chain.length} hops` : 'no causal path for this verdict'}
          </div>
        </div>
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <Panel title="Causal chain">
          <ol className="relative space-y-4 p-5 pl-9">
            <span className="absolute bottom-6 left-[22px] top-6 w-px bg-gradient-to-b from-orange-500 via-purple-500 to-purple-900" aria-hidden />
            {d.causal_chain.map((c, i) => (
              <motion.li key={c.step} initial={{ opacity: 0, x: -10 }} animate={{ opacity: 1, x: 0 }} transition={{ delay: i * 0.12 }} className="relative">
                <span className="absolute -left-[26px] top-0.5 flex h-5 w-5 items-center justify-center rounded-full bg-orange-500 text-[10px] font-bold text-black shadow-glowOrange">
                  {c.step}
                </span>
                <p className="text-sm">{c.statement}</p>
                <div className="mt-1 flex flex-wrap gap-1">
                  {c.evidence_ids.map((id) => (
                    <button key={id} className="chip border-purple-500/40 text-purple-400 hover:bg-purple-500/20" onClick={() => openEv(id)}>
                      {id}
                    </button>
                  ))}
                </div>
              </motion.li>
            ))}
          </ol>
        </Panel>

        <Panel title="Timeline">
          <ol className="space-y-3 p-5">
            {d.timeline.map((t) => (
              <li key={t.ts + t.event} className="flex gap-3 text-sm">
                <span className="w-[74px] shrink-0 font-mono text-xs text-orange-400">{fmtTime(t.ts)}</span>
                <div>
                  <div>{t.event}</div>
                  <div className="mt-0.5 flex gap-1">
                    {t.evidence_ids.map((id) => (
                      <button key={id} className="font-mono text-[10px] text-purple-400 hover:underline" onClick={() => openEv(id)}>
                        {id}
                      </button>
                    ))}
                  </div>
                </div>
              </li>
            ))}
          </ol>
        </Panel>
      </div>

      <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_380px]">
        <Panel title={`Evidence (${d.evidence.length})`}>
          <ul className="divide-y divide-white/5">
            {d.evidence.map((e) => (
              <li key={e.id}>
                <button onClick={() => setOpen(e)} className="flex w-full items-start gap-3 px-4 py-3 text-left transition hover:bg-white/[0.03]">
                  <span className="font-mono text-xs text-purple-400">{e.id}</span>
                  <span className="min-w-0 flex-1">
                    <span className="block text-sm">{e.summary}</span>
                    <span className="mt-1 flex flex-wrap items-center gap-1.5 text-[10px] text-white/40">
                      <span className="font-mono text-orange-400">{e.tool}</span>
                      <span className="font-mono">{e.source}</span>
                      {e.supports.map((h) => (
                        <span key={'s' + h} className="chip border-ok/40 text-ok">+{h}</span>
                      ))}
                      {e.contradicts.map((h) => (
                        <span key={'c' + h} className="chip border-bad/40 text-bad">−{h}</span>
                      ))}
                      {e.flagged_untrusted && <span className="chip border-bad/60 bg-bad/10 text-bad">untrusted</span>}
                    </span>
                  </span>
                  <span className="text-[10px] text-orange-400">raw ›</span>
                </button>
              </li>
            ))}
          </ul>
        </Panel>

        <div className="space-y-4">
          <Panel title="Missing evidence">
            {d.missing_evidence.length === 0 ? (
              <EmptyState title="Nothing missing" hint="The agent found the evidence it needed for this verdict." />
            ) : (
              <ul className="space-y-2 p-4 text-sm">
                {d.missing_evidence.map((m) => (
                  <li key={m} className="rounded border border-warn/30 bg-warn/5 p-2 text-warn">
                    ? {m}
                  </li>
                ))}
              </ul>
            )}
          </Panel>
          <Panel title="Security notes">
            {d.security_notes.length === 0 ? (
              <EmptyState title="No security events" hint="No injections, masked secrets, or blocked writes in this run." />
            ) : (
              <ul className="space-y-2 p-4 text-xs">
                {d.security_notes.map((n, i) => (
                  <li key={i} className={`rounded border p-2.5 ${NOTE_STYLE[n.type] ?? 'border-white/20'}`}>
                    <div className="font-semibold uppercase tracking-wide">{titleCase(n.type)}</div>
                    <div className="mt-1 text-white/70">{n.detail}</div>
                    <div className="mt-1 font-mono text-[10px] text-white/40">{n.where}</div>
                  </li>
                ))}
              </ul>
            )}
          </Panel>
          <Panel title="Hypotheses">
            <ul className="space-y-2 p-4 text-xs">
              {d.hypotheses.map((h) => (
                <li key={h.id} className="flex items-center gap-2">
                  <span className={`chip uppercase ${h.status === 'confirmed' ? 'border-ok/50 text-ok' : h.status === 'refuted' ? 'border-bad/50 text-bad' : 'border-white/20 text-white/50'}`}>{h.status}</span>
                  <span className="min-w-0 flex-1 truncate" title={h.statement}>{h.statement}</span>
                  <span className="tabular-nums text-white/50">{pct(h.confidence)}</span>
                </li>
              ))}
            </ul>
          </Panel>
        </div>
      </div>
      {open && <RawModal incidentId={d.incident_id} evidence={open} onClose={() => setOpen(null)} />}
    </div>
  );
}


