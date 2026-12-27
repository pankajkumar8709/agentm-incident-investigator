import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import type { KeyboardEvent as ReactKeyboardEvent, ReactNode } from 'react';
import { Link, useParams } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api, getPackage, getPackageMd, postDecision } from '../api/client';
import { IncidentPicker } from '../components/IncidentPicker';
import { RawModal } from '../components/RawModal';
import { ConfidenceBar, EmptyState, ErrorState, Panel, ReadOnlyBadge, Skeleton } from '../components/ui';
import {
  LEVEL_TONE, STATE_CHIP, TONE_CLASS, canDecide, countdown, diffLineClass, effectiveState, validateDecisionInput,
} from '../lib/approval';
import { fmtDateTime, pct, titleCase } from '../lib/format';
import { useUi } from '../store/ui';
import type { ApprovalPackage, DecisionKind, Evidence, Level, RemediationStep, ValidationCheck } from '../types/contracts';

export default function Level2() {
  const { incidentId } = useParams();
  if (!incidentId) return <IncidentPicker basePath="/level2" title="Approval gate" />;
  return <ApprovalView incidentId={incidentId} />;
}

function useNow(ms = 1000): number {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const t = setInterval(() => setNow(Date.now()), ms);
    return () => clearInterval(t);
  }, [ms]);
  return now;
}

function download(name: string, mime: string, text: string) {
  const url = URL.createObjectURL(new Blob([text], { type: mime }));
  const a = document.createElement('a');
  a.href = url;
  a.download = name;
  a.click();
  URL.revokeObjectURL(url);
}

const str = (v: unknown): string => (v == null ? '' : typeof v === 'string' ? v : String(v));
// The backend sends diagnosis_summary.root_cause as an object {summary, component, confidence, ...}; older mocks sent a string.
const rcObj = (v: unknown): Record<string, unknown> | null => (v && typeof v === 'object' ? (v as Record<string, unknown>) : null);
const rootCauseText = (ds: Record<string, unknown>): string => str(rcObj(ds.root_cause)?.summary ?? ds.root_cause);
const rootCauseConfidence = (ds: Record<string, unknown>): number | null => {
  const c = rcObj(ds.root_cause)?.confidence ?? ds.confidence;
  return typeof c === 'number' ? c : null;
};

function ApprovalView({ incidentId }: { incidentId: string }) {
  const setCurrent = useUi((s) => s.setCurrentIncident);
  useEffect(() => setCurrent(incidentId), [incidentId, setCurrent]);
  const q = useQuery({ queryKey: ['package', incidentId], queryFn: () => getPackage(incidentId), retry: false });

  if (q.isLoading) return <Skeleton className="m-4 h-[70vh]" />;
  if (q.error) {
    const status = (q.error as { status?: number }).status;
    if (status === 404) {
      return (
        <div className="mx-auto max-w-2xl p-6">
          <EmptyState
            title="No approval package for this incident"
            hint="The agent produces a package after a completed investigation. Run the investigation first."
            action={<Link className="btn" to={`/investigate/${incidentId}`}>Open investigation</Link>}
          />
        </div>
      );
    }
    return <ErrorState error={q.error} retry={() => void q.refetch()} />;
  }
  return q.data ? <ApprovalScreen pkg={q.data} /> : null;
}

type TabId = 'steps' | 'impact' | 'risks' | 'validation' | 'rollback' | 'alternatives' | 'evidence' | 'missing';

function ApprovalScreen({ pkg }: { pkg: ApprovalPackage }) {
  const rec = pkg.recommendation;
  const now = useNow();
  const state = effectiveState(pkg, now);
  const chip = STATE_CHIP[state];
  const cd = countdown(pkg.expires_at, now);
  const [tab, setTab] = useState<TabId>(rec.kind === 'remediation' ? 'steps' : rec.missing_evidence.length ? 'missing' : 'steps');
  const [openEv, setOpenEv] = useState<Evidence | null>(null);
  const [mdError, setMdError] = useState('');
  const diag = useQuery({ queryKey: ['incident', pkg.incident_id], queryFn: () => api.incident(pkg.incident_id), retry: false });

  const showEvidence = useCallback(
    (id: string) => {
      const found = diag.data?.evidence.find((e) => e.id === id);
      if (found) return setOpenEv(found);
      const idx = pkg.evidence_index.find((e) => str(e.id) === id);
      setOpenEv({
        id, tool: str(idx?.tool) || 'evidence', source: str(idx?.source), retrieved_at: str(idx?.retrieved_at),
        summary: str(idx?.summary) || id, raw_ref: str(idx?.raw_ref), supports: [], contradicts: [], flagged_untrusted: false,
      });
    },
    [diag.data, pkg.evidence_index],
  );

  const tabs: { id: TabId; label: string; count?: number }[] = [
    { id: 'steps', label: 'Steps', count: rec.steps.length },
    { id: 'impact', label: 'Impact & blast radius' },
    { id: 'risks', label: 'Risks', count: rec.risks.length },
    { id: 'validation', label: 'Validation' },
    { id: 'rollback', label: 'Rollback' },
    { id: 'alternatives', label: 'Alternatives', count: rec.alternatives.length },
    { id: 'evidence', label: 'Evidence', count: rec.evidence_ids.length },
    { id: 'missing', label: 'Missing evidence', count: rec.missing_evidence.length },
  ];
  const onTabKey = (e: ReactKeyboardEvent) => {
    const i = tabs.findIndex((t) => t.id === tab);
    const next = e.key === 'ArrowRight' ? i + 1 : e.key === 'ArrowLeft' ? i - 1 : e.key === 'Home' ? 0 : e.key === 'End' ? tabs.length - 1 : null;
    if (next === null) return;
    e.preventDefault();
    const t = tabs[(next + tabs.length) % tabs.length];
    setTab(t.id);
    document.getElementById(`tab-${t.id}`)?.focus();
  };

  const downloadMd = async () => {
    setMdError('');
    try {
      download(`${pkg.incident_id}-approval-package.md`, 'text/markdown', await getPackageMd(pkg.incident_id));
    } catch (e) {
      setMdError((e as Error).message);
    }
  };

  const confidence = rootCauseConfidence(pkg.diagnosis_summary) ?? rec.confidence;
  const abstain = rec.kind !== 'remediation';

  return (
    <div className="mx-auto max-w-[1400px] space-y-4 p-4">
      <div role="status" className="flex flex-wrap items-center gap-3 rounded-xl border border-orange-500/40 bg-orange-500/10 px-4 py-3">
        <span className="text-sm font-semibold text-orange-400">Agent stopped at the human approval gate. Changes applied: {pkg.applied_changes}.</span>
        <span data-testid="state-chip" className={`chip uppercase ${TONE_CLASS[chip.tone]}`} title={state}>
          {state}
        </span>
        <span className="text-xs text-white/60">
          {state === 'PENDING_APPROVAL' ? (
            <>Expires in <span data-testid="countdown" className="font-mono text-white/80">{cd.label}</span> ({fmtDateTime(pkg.expires_at)})</>
          ) : state === 'EXPIRED' ? (
            <>Expired {fmtDateTime(pkg.expires_at)}. Decisions are closed.</>
          ) : (
            <>Decided. Expiry no longer applies.</>
          )}
        </span>
        <div className="flex-1" />
        <ReadOnlyBadge />
      </div>

      <header className="flex flex-wrap items-center gap-3">
        <h1 className="text-xl font-bold">
          Approval package <span className="font-mono text-purple-400">{pkg.incident_id}</span>
        </h1>
        <span className="font-mono text-xs text-white/40">{pkg.package_id}</span>
        <div className="flex-1" />
        <Link className="btn !py-1 text-xs" to={`/report/${pkg.incident_id}`}>Diagnosis report</Link>
        <button className="btn !py-1 text-xs" onClick={() => download(`${pkg.incident_id}-approval-package.json`, 'application/json', JSON.stringify(pkg, null, 2))}>
          Download JSON
        </button>
        <button className="btn !py-1 text-xs" onClick={() => void downloadMd()}>Download report (.md)</button>
      </header>
      {mdError && <p role="alert" className="text-xs text-bad">Could not download the report: {mdError}</p>}

      <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_380px]">
        <div className="space-y-4">
          <Panel title="Decision summary">
            <div className="space-y-3 p-5">
              <p className="text-lg font-medium leading-snug">{rec.summary || 'No summary provided.'}</p>
              <dl className="grid gap-3 text-xs sm:grid-cols-2 xl:grid-cols-4">
                <Field k="Recommendation" v={titleCase(rec.kind)} />
                <Field k="Target" v={rec.steps.length ? rec.steps.map((s) => s.target.ref).filter(Boolean).join(', ') || 'n/a' : 'No change proposed'} mono />
                <Field k="Risk tier" v={<span className={`chip uppercase ${LEVEL_TONE[rec.risk_tier]}`}>{rec.risk_tier}</span>} />
                <Field k="Required approver" v={pkg.required_approver_role} />
              </dl>
              <p className="text-xs text-white/50">Reversibility: {titleCase(rec.reversibility)}</p>
              {abstain && (
                <div role="note" className="rounded-lg border border-warn/40 bg-warn/10 p-3 text-sm text-warn">
                  {rec.kind === 'investigate_further'
                    ? 'The agent abstained. No change is proposed because the evidence is not strong enough.'
                    : 'No platform change is proposed. The agent recommends closing this alert as a false alarm.'}
                  {rec.missing_evidence.length > 0 && (
                    <ul className="mt-2 list-disc pl-5 text-white/80">
                      {rec.missing_evidence.map((m) => (<li key={m}>{m}</li>))}
                    </ul>
                  )}
                </div>
              )}
            </div>
          </Panel>

          <Panel title="Diagnosis summary">
            <div className="grid gap-5 p-5 md:grid-cols-[minmax(0,1fr)_220px]">
              <div className="space-y-2 text-sm">
                <div className="flex flex-wrap gap-2 text-xs">
                  {['verdict', 'domain', 'severity'].map((k) => pkg.diagnosis_summary[k] != null && (
                    <span key={k} className="chip border-purple-500/40 text-purple-400">{k}: {titleCase(str(pkg.diagnosis_summary[k]))}</span>
                  ))}
                </div>
                <p>{rootCauseText(pkg.diagnosis_summary) || 'Root cause not established.'}</p>
              </div>
              <div>
                <div className="flex justify-between text-xs text-white/60"><span>Confidence</span><span className="tabular-nums">{pct(confidence)}</span></div>
                <ConfidenceBar value={confidence} />
              </div>
            </div>
          </Panel>

          <Panel title="Recommendation detail">
            <div className="flex flex-wrap gap-1 border-b border-white/5 p-2" role="tablist" aria-label="Recommendation sections" onKeyDown={onTabKey}>
              {tabs.map((t) => (
                <button
                  key={t.id}
                  id={`tab-${t.id}`}
                  role="tab"
                  aria-selected={tab === t.id}
                  aria-controls={`panel-${t.id}`}
                  tabIndex={tab === t.id ? 0 : -1}
                  onClick={() => setTab(t.id)}
                  className={`rounded-lg px-3 py-1.5 text-xs transition ${tab === t.id ? 'bg-purple-700/40 text-white shadow-[inset_0_-2px_0_#ff6200]' : 'text-white/60 hover:bg-white/5'}`}
                >
                  {t.label}{t.count !== undefined ? ` (${t.count})` : ''}
                </button>
              ))}
            </div>
            <div id={`panel-${tab}`} role="tabpanel" aria-labelledby={`tab-${tab}`} tabIndex={0} className="p-5">
              {tab === 'steps' && <Steps steps={rec.steps} abstain={abstain} onEvidence={showEvidence} />}
              {tab === 'impact' && <ImpactView pkg={pkg} />}
              {tab === 'risks' && <Risks pkg={pkg} onEvidence={showEvidence} />}
              {tab === 'validation' && <Validation pkg={pkg} />}
              {tab === 'rollback' && <Rollback pkg={pkg} onEvidence={showEvidence} />}
              {tab === 'alternatives' && (
                rec.alternatives.length === 0 ? <EmptyState title="No alternatives listed" /> : (
                  <ul className="space-y-3 text-sm">
                    {rec.alternatives.map((a) => (
                      <li key={a.description} className="rounded-lg border border-white/[0.06] bg-black/25 p-3">
                        <div>{a.description}</div>
                        <div className="mt-1 text-xs text-white/50">Why not: {a.why_not}</div>
                      </li>
                    ))}
                  </ul>
                )
              )}
              {tab === 'evidence' && (
                <div className="space-y-2">
                  {rec.evidence_ids.length === 0 ? <EmptyState title="No evidence cited" /> : (
                    <ul className="space-y-1.5">
                      {rec.evidence_ids.map((id) => {
                        const idx = pkg.evidence_index.find((e) => str(e.id) === id);
                        const e = diag.data?.evidence.find((x) => x.id === id);
                        return (
                          <li key={id} className="flex items-start gap-3 text-sm">
                            <EvButton id={id} onOpen={showEvidence} />
                            <span className="text-white/70">{e?.summary ?? (str(idx?.summary) || 'Open the raw snippet')}</span>
                          </li>
                        );
                      })}
                    </ul>
                  )}
                  {rec.verifier_notes.length > 0 && <Notes title="Verifier notes" items={rec.verifier_notes} />}
                  {rec.rejected_claims.length > 0 && (
                    <Notes title="Claims the verifier rejected" items={rec.rejected_claims.map((c) => `${c.claim}: ${c.reason}`)} />
                  )}
                </div>
              )}
              {tab === 'missing' && (
                rec.missing_evidence.length === 0 ? <EmptyState title="Nothing missing" hint="The agent did not list missing evidence for this recommendation." /> : (
                  <ul className="space-y-2 text-sm">
                    {rec.missing_evidence.map((m) => (
                      <li key={m} className="rounded border border-warn/30 bg-warn/5 p-2 text-warn">{m}</li>
                    ))}
                  </ul>
                )
              )}
            </div>
          </Panel>
        </div>

        <div className="space-y-4">
          <DecisionPanel pkg={pkg} state={state} />
          <Panel title={`Decision log (${pkg.decisions.length})`}>
            {pkg.decisions.length === 0 ? (
              <p className="p-4 text-xs text-white/50">No decision recorded yet.</p>
            ) : (
              <ol className="divide-y divide-white/5" aria-label="Decision log">
                {pkg.decisions.map((d) => (
                  <li key={d.ts + d.reviewer} className="space-y-1 p-4 text-xs">
                    <div className="flex items-center gap-2">
                      <span className={`chip uppercase ${TONE_CLASS[d.decision === 'approve' ? 'ok' : d.decision === 'reject' ? 'bad' : 'warn']}`}>{d.decision.replace('_', ' ')}</span>
                      <span className="font-semibold">{d.reviewer}</span>
                      <span className="ml-auto font-mono text-white/40">{fmtDateTime(d.ts)}</span>
                    </div>
                    {d.comment && <p className="text-white/70">{d.comment}</p>}
                  </li>
                ))}
              </ol>
            )}
          </Panel>
        </div>
      </div>
      {openEv && <RawModal incidentId={pkg.incident_id} evidence={openEv} onClose={() => setOpenEv(null)} />}
    </div>
  );
}

function Field({ k, v, mono }: { k: string; v: ReactNode; mono?: boolean }) {
  return (
    <div className="rounded-lg border border-white/[0.06] bg-black/25 p-3">
      <dt className="text-[10px] uppercase tracking-wider text-white/40">{k}</dt>
      <dd className={`mt-1 break-words text-white/80 ${mono ? 'font-mono' : ''}`}>{v}</dd>
    </div>
  );
}

function EvButton({ id, onOpen }: { id: string; onOpen: (id: string) => void }) {
  return (
    <button className="chip border-purple-500/40 text-purple-400 hover:bg-purple-500/20" onClick={() => onOpen(id)} aria-label={`Open raw evidence ${id}`}>
      {id}
    </button>
  );
}

function EvList({ ids, onOpen }: { ids: string[]; onOpen: (id: string) => void }) {
  if (!ids.length) return null;
  return (
    <div className="mt-2 flex flex-wrap items-center gap-1">
      <span className="text-[10px] uppercase tracking-wider text-white/40">Evidence</span>
      {ids.map((id) => (<EvButton key={id} id={id} onOpen={onOpen} />))}
    </div>
  );
}

function Notes({ title, items }: { title: string; items: string[] }) {
  return (
    <div className="mt-4 text-xs">
      <div className="mb-1 text-[10px] uppercase tracking-wider text-white/40">{title}</div>
      <ul className="list-disc space-y-1 pl-5 text-white/60">{items.map((n) => (<li key={n}>{n}</li>))}</ul>
    </div>
  );
}

function Steps({ steps, abstain, onEvidence }: { steps: RemediationStep[]; abstain: boolean; onEvidence: (id: string) => void }) {
  if (steps.length === 0) {
    return <EmptyState title="No change is proposed" hint={abstain ? 'The agent did not propose steps. See Missing evidence for what it needs.' : 'This recommendation has no steps.'} />;
  }
  return (
    <ol className="space-y-5">
      {steps.map((s) => (
        <li key={s.n} className="rounded-lg border border-white/[0.06] bg-black/20 p-4">
          <div className="flex flex-wrap items-center gap-2">
            <span className="flex h-6 w-6 items-center justify-center rounded-full bg-orange-500 text-xs font-bold text-black">{s.n}</span>
            <h3 className="font-medium">{s.title}</h3>
            <span className="chip border-purple-500/40 text-purple-400">{titleCase(s.action_class)}</span>
            {s.requires_role && <span className="chip border-white/20 text-white/60">role: {s.requires_role}</span>}
          </div>
          {s.description && <p className="mt-2 text-sm text-white/70">{s.description}</p>}
          <div className="mt-2 font-mono text-xs text-white/60">
            target <span className="text-orange-400">{s.target.kind}: {s.target.ref || 'unspecified'}</span>
            <span className={`ml-2 ${s.target.exists_verified ? 'text-ok' : 'text-warn'}`}>{s.target.exists_verified ? 'exists (verified read-only)' : 'not verified'}</span>
          </div>
          <div className="mt-3 flex items-center justify-between rounded-t-lg border border-b-0 border-bad/40 bg-bad/10 px-3 py-1">
            <span className="text-[10px] font-bold uppercase tracking-widest text-bad">NOT EXECUTED, for a human to run</span>
            {s.addresses_chain_step != null && <span className="text-[10px] text-white/50">fixes causal step {s.addresses_chain_step}</span>}
          </div>
          <pre aria-label={`Proposed change for step ${s.n} (not executed)`} className="overflow-auto rounded-b-lg border border-white/10 bg-black/60 p-3 font-mono text-xs leading-relaxed">
            {(s.proposed_change || '(no change text)').split('\n').map((line, i) => (
              <div key={i} className={diffLineClass(line)}>{line || ' '}</div>
            ))}
          </pre>
          {s.expected_effect && <p className="mt-2 text-xs text-white/60">Expected effect: {s.expected_effect}</p>}
          <EvList ids={s.evidence_ids} onOpen={onEvidence} />
        </li>
      ))}
    </ol>
  );
}

function Chips({ title, items }: { title: string; items: string[] }) {
  return (
    <div>
      <div className="mb-1 text-[10px] uppercase tracking-wider text-white/40">{title}</div>
      {items.length === 0 ? <span className="text-xs text-white/40">none</span> : (
        <div className="flex flex-wrap gap-1">{items.map((i) => (<span key={i} className="chip border-white/20 font-mono text-white/70">{i}</span>))}</div>
      )}
    </div>
  );
}

function ImpactView({ pkg }: { pkg: ApprovalPackage }) {
  const i = pkg.recommendation.impact;
  return (
    <div className="space-y-4 text-sm">
      <div className="grid gap-4 md:grid-cols-3">
        <Chips title="Affected components" items={i.affected_components} />
        <Chips title="Upstream" items={i.upstream} />
        <Chips title="Downstream" items={i.downstream} />
      </div>
      <dl className="grid gap-3 sm:grid-cols-2">
        <Field k="Blast radius of the change" v={i.change_blast_radius || 'n/a'} />
        <Field k="User-visible effect" v={i.user_visible_effect || 'n/a'} />
        <Field k="Urgency" v={<span className={`chip uppercase ${LEVEL_TONE[i.urgency]}`}>{i.urgency}</span>} />
        <Field k="Cost of inaction" v={i.cost_of_inaction || 'n/a'} />
      </dl>
      <p className="text-[10px] text-white/40">Computed from: {i.computed_from.join(', ') || 'n/a'}</p>
    </div>
  );
}

const LEVELS: Level[] = ['low', 'medium', 'high', 'critical'];
function LevelChip({ v }: { v: Level }) {
  return <span className={`chip uppercase ${LEVEL_TONE[v]}`} title={`${v} (${LEVELS.indexOf(v) + 1} of 4)`}>{v}</span>;
}

function Risks({ pkg, onEvidence }: { pkg: ApprovalPackage; onEvidence: (id: string) => void }) {
  const risks = pkg.recommendation.risks;
  if (risks.length === 0) return <EmptyState title="No risks listed" />;
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-left text-sm">
        <caption className="sr-only">Risks with likelihood and severity</caption>
        <thead className="text-[10px] uppercase tracking-wider text-white/40">
          <tr><th scope="col" className="p-2">Risk</th><th scope="col" className="p-2">Likelihood</th><th scope="col" className="p-2">Severity</th><th scope="col" className="p-2">Mitigation</th></tr>
        </thead>
        <tbody className="divide-y divide-white/5 align-top">
          {risks.map((r) => (
            <tr key={r.id || r.description}>
              <td className="p-2">{r.description}<EvList ids={r.evidence_ids} onOpen={onEvidence} /></td>
              <td className="p-2"><LevelChip v={r.likelihood} /></td>
              <td className="p-2"><LevelChip v={r.severity} /></td>
              <td className="p-2 text-white/70">{r.mitigation}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function Checks({ title, checks }: { title: string; checks: ValidationCheck[] }) {
  return (
    <div>
      <h3 className="mb-2 text-[11px] font-semibold uppercase tracking-wider text-purple-400">{title}</h3>
      {checks.length === 0 ? <p className="text-xs text-white/40">none</p> : (
        <ul className="space-y-2">
          {checks.map((c) => (
            <li key={c.id || c.description} className="rounded-lg border border-white/[0.06] bg-black/25 p-3 text-sm">
              <div className="flex flex-wrap items-center gap-2">
                <span>{c.description}</span>
                <span className="chip border-white/20 text-white/60">{c.kind}</span>
                {c.query && c.query_guard_ok != null && (
                  <span className={`chip ${c.query_guard_ok ? 'border-ok/40 text-ok' : 'border-bad/50 text-bad'}`}>{c.query_guard_ok ? 'read-only guard passed' : 'read-only guard FAILED'}</span>
                )}
              </div>
              {c.query && <pre className="mt-2 overflow-auto rounded border border-white/10 bg-black/60 p-2 font-mono text-xs text-emerald-200/80">{c.query}</pre>}
              <p className="mt-1 text-xs text-white/60">Success: {c.success_criterion || 'n/a'}</p>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

function Validation({ pkg }: { pkg: ApprovalPackage }) {
  const v = pkg.recommendation.validation;
  return (
    <div className="space-y-5">
      <Checks title="Pre-checks (read-only)" checks={v.pre_checks} />
      <Checks title="Post-checks (read-only)" checks={v.post_checks} />
      <div className="grid gap-3 sm:grid-cols-2">
        <Field k="Observation window" v={`${v.observation_window_minutes} minutes`} />
        <Field k="Success criteria" v={v.success_criteria.length ? (<ul className="list-disc pl-4">{v.success_criteria.map((s) => (<li key={s}>{s}</li>))}</ul>) : 'n/a'} />
      </div>
    </div>
  );
}

function Rollback({ pkg, onEvidence }: { pkg: ApprovalPackage; onEvidence: (id: string) => void }) {
  const r = pkg.recommendation.rollback;
  if (!r.steps.length && !r.trigger_conditions.length) return <EmptyState title="No rollback needed" hint="No change is proposed, so there is nothing to roll back." />;
  return (
    <div className="space-y-4 text-sm">
      <div className="grid gap-3 sm:grid-cols-3">
        <Field k="Reversibility" v={titleCase(r.reversibility)} />
        <Field k="Estimated time" v={r.estimated_minutes != null ? `${r.estimated_minutes} minutes` : 'n/a'} />
        <Field k="Data side effects" v={r.data_side_effects || 'none stated'} />
      </div>
      <div>
        <div className="mb-1 text-[10px] uppercase tracking-wider text-white/40">Trigger conditions</div>
        <ul className="list-disc pl-5 text-white/80">{r.trigger_conditions.map((t) => (<li key={t}>{t}</li>))}</ul>
      </div>
      <div>
        <div className="mb-1 text-[10px] uppercase tracking-wider text-white/40">Rollback steps</div>
        <ol className="list-decimal pl-5 text-white/80">{r.steps.map((t) => (<li key={t}>{t}</li>))}</ol>
      </div>
      <EvList ids={r.evidence_ids} onOpen={onEvidence} />
    </div>
  );
}

function DecisionPanel({ pkg, state }: { pkg: ApprovalPackage; state: ApprovalPackage['state'] }) {
  const qc = useQueryClient();
  const [reviewer, setReviewer] = useState('');
  const [comment, setComment] = useState('');
  const [confirm, setConfirm] = useState(false);
  const [error, setError] = useState('');
  const open = canDecide(state);
  const m = useMutation({
    mutationFn: (kind: DecisionKind) => postDecision(pkg.incident_id, { decision: kind, reviewer: reviewer.trim(), comment: comment.trim() }),
    onSuccess: (next) => {
      qc.setQueryData(['package', pkg.incident_id], next);
      setError('');
      setConfirm(false);
    },
    onError: (e: Error) => {
      setError(e.message);
      setConfirm(false);
    },
  });

  const submit = (kind: DecisionKind) => {
    const bad = validateDecisionInput({ decision: kind, reviewer, comment });
    if (bad) return setError(bad);
    setError('');
    if (kind === 'approve') return setConfirm(true);
    m.mutate(kind);
  };
  const needComment = comment.trim() === '';

  return (
    <Panel title="Human decision">
      <form className="space-y-3 p-4" onSubmit={(e) => e.preventDefault()} aria-describedby="decision-note">
        <p id="decision-note" className="text-xs text-white/50">
          Recording a decision only updates this approval record. AgentM never applies the change.
        </p>
        {!open && <p role="status" className="rounded border border-white/15 bg-white/5 p-2 text-xs text-white/70">This package is {state.replace('_', ' ').toLowerCase()}. No further decisions can be recorded.</p>}
        <label className="block text-xs text-white/60">
          Reviewer name
          <input value={reviewer} onChange={(e) => setReviewer(e.target.value)} disabled={!open} autoComplete="name" required
            className="mt-1 w-full rounded-lg border border-white/10 bg-black/40 px-3 py-2 text-sm text-white disabled:opacity-50" placeholder="e.g. Priya (on-call)" />
        </label>
        <label className="block text-xs text-white/60">
          Comment <span className="text-white/40">(required to reject or send back)</span>
          <textarea value={comment} onChange={(e) => setComment(e.target.value)} disabled={!open} rows={3}
            className="mt-1 w-full rounded-lg border border-white/10 bg-black/40 px-3 py-2 text-sm text-white disabled:opacity-50" placeholder="Why?" />
        </label>
        <div className="flex flex-wrap gap-2">
          <button type="button" className="btn-primary" disabled={!open || m.isPending} onClick={() => submit('approve')}>Approve</button>
          <button type="button" className="btn-danger" disabled={!open || m.isPending || needComment} onClick={() => submit('reject')}
            title={needComment ? 'Add a comment to reject' : undefined}>Reject</button>
          <button type="button" className="btn" disabled={!open || m.isPending || needComment} onClick={() => submit('send_back')}
            title={needComment ? 'Add a comment to send back' : undefined}>Send back</button>
        </div>
        {error && <p role="alert" className="text-xs text-bad">{error}</p>}
      </form>
      {confirm && (
        <ConfirmApprove busy={m.isPending} onCancel={() => setConfirm(false)} onConfirm={() => m.mutate('approve')} reviewer={reviewer.trim()} />
      )}
    </Panel>
  );
}

function ConfirmApprove({ onCancel, onConfirm, busy, reviewer }: { onCancel: () => void; onConfirm: () => void; busy: boolean; reviewer: string }) {
  const ref = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    ref.current?.focus();
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && onCancel();
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [onCancel]);
  const body = useMemo(() => 'Approving only records your decision in the approval log. Nothing is executed: AgentM will not apply this change, and a human must run any step themselves.', []);
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4 backdrop-blur-sm" onClick={onCancel}>
      <div role="dialog" aria-modal="true" aria-labelledby="confirm-title" aria-describedby="confirm-body" className="glass w-full max-w-md space-y-3 p-5" onClick={(e) => e.stopPropagation()}>
        <h2 id="confirm-title" className="text-base font-semibold">Approve as {reviewer}?</h2>
        <p id="confirm-body" className="text-sm text-white/70">{body}</p>
        <div className="flex justify-end gap-2">
          <button className="btn" onClick={onCancel}>Cancel</button>
          <button ref={ref} className="btn-primary" disabled={busy} onClick={onConfirm}>Confirm approval</button>
        </div>
      </div>
    </div>
  );
}
