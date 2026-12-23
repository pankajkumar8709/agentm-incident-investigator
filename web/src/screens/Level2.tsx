import { useState } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import { Panel, ReadOnlyBadge } from '../components/ui';

type Gate = 'NOT_STARTED' | 'AWAITING_APPROVAL' | 'APPROVED' | 'REJECTED' | 'SENT_BACK';

const STEPS: { id: Gate; label: string }[] = [
  { id: 'NOT_STARTED', label: 'Not started' },
  { id: 'AWAITING_APPROVAL', label: 'Awaiting approval' },
  { id: 'APPROVED', label: 'Approved' },
];

export default function Level2() {
  const [active, setActive] = useState(false);
  const [state, setState] = useState<Gate>('NOT_STARTED');
  const [comment, setComment] = useState('');

  const reset = () => {
    setState('NOT_STARTED');
    setComment('');
  };

  return (
    <div className="mx-auto max-w-[1100px] space-y-5 p-5">
      <header className="flex flex-wrap items-center gap-4">
        <h1 className="text-xl font-bold">Level 02 · Recommendation and Approval Gate</h1>
        <span className="chip border-white/20 bg-white/5 text-white/60">PREVIEW · NOT ACTIVE</span>
        <ReadOnlyBadge />
      </header>
      <p className="max-w-2xl text-sm text-white/50">
        In Level 02 the agent proposes a fix but never applies it. A human approves, rejects, or sends the recommendation back for more investigation. Level 01 diagnoses are
        always <code className="text-orange-400">recommendation: null</code> and <code className="text-orange-400">approval.state = NOT_STARTED</code>.
      </p>

      <div className="flex items-center gap-3">
        <button className="btn" aria-pressed={active} onClick={() => { setActive((a) => !a); reset(); }}>
          {active ? 'Stop preview simulation' : 'Preview the flow'}
        </button>
        <span className="text-xs text-white/40">Simulation only. Nothing is sent to the platform.</span>
      </div>

      <div className={`space-y-5 transition ${active ? '' : 'pointer-events-none select-none opacity-45 grayscale'}`} aria-disabled={!active}>
        <Panel title="Recommendation (sample)">
          <div className="space-y-3 p-5 text-sm">
            <p className="font-medium">Update stg_scan_events to read scanned_at instead of scan_ts, then rerun logistics_daily from stg_scan_events.</p>
            <dl className="grid gap-3 text-xs sm:grid-cols-3">
              <Field k="Risk" v="Low · transform SQL only, no data deleted" />
              <Field k="Blast radius" v="staging.scan_events, marts.delivery_sla, marts.hub_throughput" />
              <Field k="Rollback" v="Revert the commit; marts rebuild on the next cycle" />
            </dl>
            <pre className="overflow-auto rounded-lg border border-white/10 bg-black/50 p-3 font-mono text-xs text-emerald-200/80">{`- SELECT scan_ts AS scanned_at, ...
+ SELECT scanned_at, ...`}</pre>
          </div>
        </Panel>

        <Panel title="Approval gate">
          <div className="space-y-4 p-5">
            <ol className="flex items-center gap-2" aria-label="Approval states">
              {STEPS.map((s, i) => {
                const reached = state === s.id || (s.id === 'AWAITING_APPROVAL' && state !== 'NOT_STARTED') || (s.id === 'NOT_STARTED');
                return (
                  <li key={s.id} className="flex items-center gap-2">
                    <span className={`chip ${state === s.id ? 'border-orange-500 bg-orange-500/15 text-orange-400' : reached ? 'border-ok/40 text-ok' : 'border-white/15 text-white/35'}`}>{s.label}</span>
                    {i < STEPS.length - 1 && <span className="h-px w-6 bg-white/15" />}
                  </li>
                );
              })}
              {(state === 'REJECTED' || state === 'SENT_BACK') && (
                <li>
                  <span className={`chip ${state === 'REJECTED' ? 'border-bad/50 bg-bad/10 text-bad' : 'border-warn/50 bg-warn/10 text-warn'}`}>{state === 'REJECTED' ? 'Rejected' : 'Sent back'}</span>
                </li>
              )}
            </ol>

            <AnimatePresence mode="wait">
              <motion.div key={state} initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }} className="text-sm">
                {state === 'NOT_STARTED' && (
                  <button className="btn-primary" disabled={!active} onClick={() => setState('AWAITING_APPROVAL')}>
                    Request approval
                  </button>
                )}
                {state === 'AWAITING_APPROVAL' && (
                  <div className="space-y-3">
                    <label className="block text-xs text-white/50">
                      Reviewer comment
                      <input value={comment} onChange={(e) => setComment(e.target.value)} className="mt-1 w-full rounded-lg border border-white/10 bg-black/40 px-3 py-2 text-sm" placeholder="Required when sending back" disabled={!active} />
                    </label>
                    <div className="flex flex-wrap gap-2">
                      <button className="btn-primary" disabled={!active} onClick={() => setState('APPROVED')}>
                        Approve
                      </button>
                      <button className="btn-danger" disabled={!active} onClick={() => setState('REJECTED')}>
                        Reject
                      </button>
                      <button className="btn" disabled={!active || comment.trim() === ''} onClick={() => setState('SENT_BACK')}>
                        Send back for more evidence
                      </button>
                    </div>
                  </div>
                )}
                {state === 'APPROVED' && <Outcome tone="ok" text="Approved. In Level 02 an executor outside the agent would apply the fix. The agent itself stays read-only." onReset={reset} />}
                {state === 'REJECTED' && <Outcome tone="bad" text="Rejected. The recommendation is closed and logged." onReset={reset} />}
                {state === 'SENT_BACK' && <Outcome tone="warn" text={`Sent back to the agent: "${comment}". It resumes the investigation with the reviewer's note.`} onReset={reset} />}
              </motion.div>
            </AnimatePresence>
          </div>
        </Panel>
      </div>
    </div>
  );
}

function Field({ k, v }: { k: string; v: string }) {
  return (
    <div className="rounded-lg border border-white/[0.06] bg-black/25 p-3">
      <dt className="text-[10px] uppercase tracking-wider text-white/40">{k}</dt>
      <dd className="mt-1 text-white/80">{v}</dd>
    </div>
  );
}

function Outcome({ tone, text, onReset }: { tone: 'ok' | 'bad' | 'warn'; text: string; onReset: () => void }) {
  const cls = tone === 'ok' ? 'border-ok/40 bg-ok/10 text-ok' : tone === 'bad' ? 'border-bad/40 bg-bad/10 text-bad' : 'border-warn/40 bg-warn/10 text-warn';
  return (
    <div className={`rounded-lg border p-3 ${cls}`}>
      <p>{text}</p>
      <button className="btn mt-3 !py-1 text-xs" onClick={onReset}>
        Reset preview
      </button>
    </div>
  );
}
