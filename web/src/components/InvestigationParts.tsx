import { useEffect, useRef } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import type { AgentNode, Evidence, Hypothesis, SecurityNote } from '../types/contracts';
import type { HypPoint, RunState, ToolCallRecord } from '../store/runs';
import { fmtTime, pct } from '../lib/format';
import { ConfidenceBar } from './ui';

export const PIPELINE: AgentNode[] = ['triage', 'hypothesize', 'investigate', 'diagnose', 'verify', 'report'];

export function NodeStepper({ run }: { run: RunState }) {
  return (
    <ol className="flex items-center gap-1" aria-label="Agent pipeline">
      {PIPELINE.map((n, i) => {
        const done = run.nodesDone.includes(n);
        const active = run.currentNode === n;
        return (
          <li key={n} className="flex items-center gap-1">
            <span
              aria-current={active ? 'step' : undefined}
              className={`rounded-full border px-2.5 py-0.5 text-[10px] font-semibold uppercase tracking-wider transition ${
                active
                  ? 'border-orange-500 bg-orange-500/20 text-orange-400 shadow-glowOrange'
                  : done
                    ? 'border-ok/40 bg-ok/10 text-ok'
                    : 'border-white/10 text-white/35'
              }`}
            >
              {done ? '✓ ' : ''}
              {n}
            </span>
            {i < PIPELINE.length - 1 && <span className="h-px w-3 bg-white/15" />}
          </li>
        );
      })}
    </ol>
  );
}

function argSummary(args: Record<string, unknown>): string {
  return Object.entries(args)
    .map(([k, v]) => `${k}=${typeof v === 'string' ? v : JSON.stringify(v)}`)
    .join('  ');
}

export function StepTimeline({ run }: { run: RunState }) {
  const end = useRef<HTMLDivElement>(null);
  useEffect(() => {
    end.current?.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
  }, [run.toolCalls.length, run.currentNode, run.status]);

  const nodeEvents = run.events.filter((e) => e.type === 'node_started');
  return (
    <div className="space-y-2 p-3" role="log" aria-live="polite" aria-label="Agent steps">
      {run.events.length === 0 && <p className="p-3 text-xs text-white/40">Waiting for the agent to start…</p>}
      {nodeEvents.length > 0 &&
        run.events
          .filter((e) => e.type === 'node_started' || e.type === 'tool_called' || e.type === 'security_flag' || e.type === 'verifier_result' || e.type === 'diagnosis_ready' || e.type === 'run_failed')
          .map((e) => {
            if (e.type === 'node_started') {
              return (
                <motion.div key={e.seq} initial={{ opacity: 0 }} animate={{ opacity: 1 }} className="flex items-center gap-2 pt-2 text-[10px] font-semibold uppercase tracking-[0.16em] text-purple-400">
                  <span className="h-px flex-1 bg-purple-500/30" />
                  {e.payload.node}
                  <span className="h-px flex-1 bg-purple-500/30" />
                </motion.div>
              );
            }
            if (e.type === 'tool_called') {
              const call = run.toolCalls.find((c) => c.seq === e.seq);
              return call ? <ToolStep key={e.seq} call={call} /> : null;
            }
            if (e.type === 'security_flag') {
              return (
                <motion.div key={e.seq} initial={{ opacity: 0, x: -8 }} animate={{ opacity: 1, x: 0 }} className="rounded border border-bad/40 bg-bad/10 p-2 text-xs text-bad">
                  ⚠ {e.payload.type.replace(/_/g, ' ')}
                </motion.div>
              );
            }
            if (e.type === 'verifier_result') {
              return (
                <motion.div key={e.seq} initial={{ opacity: 0 }} animate={{ opacity: 1 }} className={`rounded border p-2 text-xs ${e.payload.passed ? 'border-ok/40 text-ok' : 'border-warn/40 text-warn'}`}>
                  Verifier {e.payload.passed ? 'passed' : 'flagged claims'} · confidence {pct(e.payload.confidence)}
                  {e.payload.rejected_claims.map((c, i) => {
                    const text = typeof c === 'string' ? c : `${c.claim}${c.reason ? ` (${c.reason})` : ''}`;
                    return (
                      <div key={`${i}-${text}`} className="mt-1 text-white/60">
                        ✗ {text}
                      </div>
                    );
                  })}
                </motion.div>
              );
            }
            if (e.type === 'run_failed') {
              return (
                <div key={e.seq} role="alert" className="rounded border border-bad/50 bg-bad/10 p-2 text-xs text-bad">
                  Run failed: {run.error}
                </div>
              );
            }
            return (
              <div key={e.seq} className="rounded border border-ok/40 bg-ok/10 p-2 text-xs text-ok">
                Diagnosis ready
              </div>
            );
          })}
      <div ref={end} />
    </div>
  );
}

function ToolStep({ call }: { call: ToolCallRecord }) {
  const pending = !call.result;
  return (
    <motion.div
      initial={{ opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      className={`rounded-lg border p-2.5 text-xs ${pending ? 'border-orange-500/50 bg-orange-500/5' : call.result?.ok === false ? 'border-warn/40 bg-warn/5' : 'border-white/[0.07] bg-black/25'}`}
    >
      <div className="flex items-center justify-between">
        <span className="font-mono font-semibold text-orange-400">
          {pending && <span className="mr-1.5 inline-block h-1.5 w-1.5 animate-ping rounded-full bg-orange-400" />}
          {call.tool}
        </span>
        <span className="text-[10px] text-white/35">{fmtTime(call.ts)}</span>
      </div>
      <div className="mt-1 truncate font-mono text-[10px] text-white/40" title={argSummary(call.args)}>
        {argSummary(call.args)}
      </div>
      {call.result && <div className="mt-1.5 text-white/70">{call.result.summary}</div>}
      {call.result && <div className="mt-1 font-mono text-[10px] text-white/30">{call.result.source}</div>}
    </motion.div>
  );
}

export function EvidenceCard({ ev, onOpen }: { ev: Evidence; onOpen?: (ev: Evidence) => void }) {
  return (
    <motion.article
      layout
      initial={{ opacity: 0, y: 18, scale: 0.96 }}
      animate={{ opacity: 1, y: 0, scale: 1 }}
      transition={{ type: 'spring', stiffness: 220, damping: 22 }}
      className={`rounded-lg border p-3 text-xs ${ev.flagged_untrusted ? 'border-bad/50 bg-bad/5' : 'border-purple-500/25 bg-panel'}`}
    >
      <div className="flex items-center justify-between gap-2">
        <span className="font-mono text-[10px] font-semibold text-purple-400">{ev.id}</span>
        <span className="font-mono text-[10px] text-orange-400">{ev.tool}</span>
      </div>
      <p className="mt-1.5 leading-snug text-white/80">{ev.summary}</p>
      <div className="mt-2 flex flex-wrap items-center gap-1">
        {ev.supports.map((h) => (
          <span key={`s${h}`} className="chip border-ok/40 text-ok">
            supports {h}
          </span>
        ))}
        {ev.contradicts.map((h) => (
          <span key={`c${h}`} className="chip border-bad/40 text-bad">
            contradicts {h}
          </span>
        ))}
        {ev.flagged_untrusted && <span className="chip border-bad/60 bg-bad/10 text-bad">untrusted content</span>}
      </div>
      <div className="mt-2 flex items-center justify-between">
        <span className="truncate font-mono text-[10px] text-white/30" title={ev.source}>
          {ev.source}
        </span>
        {onOpen && (
          <button className="text-[10px] text-orange-400 underline-offset-2 hover:underline" onClick={() => onOpen(ev)}>
            raw snippet
          </button>
        )}
      </div>
    </motion.article>
  );
}

const STATUS_CHIP: Record<Hypothesis['status'], string> = {
  confirmed: 'border-ok/50 bg-ok/10 text-ok',
  refuted: 'border-bad/50 bg-bad/10 text-bad',
  open: 'border-white/15 text-white/50',
};

function Spark({ points }: { points: HypPoint[] }) {
  if (points.length < 2) return null;
  const w = 60;
  const h = 16;
  const d = points.map((p, i) => `${i === 0 ? 'M' : 'L'}${((i / (points.length - 1)) * w).toFixed(1)} ${(h - p.confidence * h).toFixed(1)}`).join(' ');
  return (
    <svg width={w} height={h} className="overflow-visible" aria-hidden>
      <path d={d} fill="none" stroke="#a66bff" strokeWidth="1.5" />
    </svg>
  );
}

export function HypothesisBoard({ run }: { run: RunState }) {
  if (run.hypOrder.length === 0) {
    return <p className="p-4 text-xs text-white/40">Hypotheses appear once the agent finishes triage.</p>;
  }
  return (
    <ul className="space-y-3 p-3">
      {run.hypOrder.map((id) => {
        const h = run.hypotheses[id];
        return (
          <motion.li
            key={id}
            layout
            className={`rounded-lg border p-3 transition-colors ${
              h.status === 'confirmed' ? 'border-ok/50 bg-ok/5' : h.status === 'refuted' ? 'border-bad/30 bg-bad/5 opacity-70' : 'border-white/[0.08] bg-black/25'
            }`}
          >
            <div className="flex items-start justify-between gap-2">
              <span className="font-mono text-[10px] text-purple-400">{h.id}</span>
              <AnimatePresence mode="popLayout">
                <motion.span
                  key={h.status}
                  initial={{ scale: 0.6, opacity: 0 }}
                  animate={{ scale: 1, opacity: 1 }}
                  className={`chip uppercase ${STATUS_CHIP[h.status]}`}
                >
                  {h.status}
                </motion.span>
              </AnimatePresence>
            </div>
            <p className={`mt-1.5 text-xs leading-snug ${h.status === 'refuted' ? 'line-through decoration-bad/50' : ''}`}>{h.statement}</p>
            <div className="mt-2 flex items-center gap-2">
              <ConfidenceBar value={h.confidence} status={h.status} />
              <span className="w-10 text-right text-xs font-semibold tabular-nums">{pct(h.confidence)}</span>
            </div>
            <div className="mt-1.5 flex items-center justify-between text-[10px] text-white/40">
              <span>{h.evidence_ids.length} evidence</span>
              <Spark points={run.hypHistory[id] ?? []} />
            </div>
          </motion.li>
        );
      })}
    </ul>
  );
}

export function InjectionBanner({ notes }: { notes: SecurityNote[] }) {
  const inj = notes.filter((n) => n.type === 'prompt_injection_detected');
  if (inj.length === 0) return null;
  return (
    <motion.div
      role="alert"
      initial={{ opacity: 0, y: -10 }}
      animate={{ opacity: 1, y: 0, x: [0, -6, 6, -4, 4, 0] }}
      transition={{ duration: 0.5 }}
      className="mx-3 rounded-lg border border-bad/60 bg-bad/15 p-3 text-xs shadow-[0_0_24px_rgba(255,59,92,0.25)]"
    >
      <div className="font-semibold text-bad">Prompt injection detected and quarantined</div>
      <div className="mt-1 text-white/70">{inj[0].detail}</div>
      <div className="mt-1 font-mono text-[10px] text-white/40">{inj[0].where}</div>
    </motion.div>
  );
}
