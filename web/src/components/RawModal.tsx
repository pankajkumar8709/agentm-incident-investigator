import { useEffect, useRef } from 'react';
import { useQuery } from '@tanstack/react-query';
import { api } from '../api/client';
import type { Evidence } from '../types/contracts';
import { Spinner } from './ui';

/** Extracts a masked raw snippet for an evidence item out of the trace (ASSUMPTION: rows carry raw_ref + snippet/raw/output). */
export function findSnippet(trace: Record<string, unknown>[] | undefined, rawRef: string): string | null {
  const row = trace?.find((r) => r.raw_ref === rawRef);
  if (!row) return null;
  for (const k of ['snippet', 'raw', 'output', 'data', 'result']) {
    const v = row[k];
    if (v == null) continue;
    return typeof v === 'string' ? v : JSON.stringify(v, null, 2);
  }
  return null;
}

export function RawModal({ incidentId, evidence, onClose }: { incidentId: string; evidence: Evidence; onClose: () => void }) {
  const trace = useQuery({ queryKey: ['trace', incidentId], queryFn: () => api.trace(incidentId), staleTime: 60_000 });
  const closeBtn = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    closeBtn.current?.focus();
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && onClose();
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [onClose]);

  const snippet = findSnippet(trace.data, evidence.raw_ref);
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4 backdrop-blur-sm" onClick={onClose}>
      <div
        role="dialog"
        aria-modal="true"
        aria-label={`Raw snippet for ${evidence.id}`}
        className="glass w-full max-w-2xl p-5"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-start justify-between gap-4">
          <div>
            <div className="font-mono text-xs text-purple-400">
              {evidence.id} · {evidence.tool}
            </div>
            <div className="mt-1 text-sm">{evidence.summary}</div>
          </div>
          <button ref={closeBtn} className="btn !px-2 !py-1 text-xs" onClick={onClose} aria-label="Close">
            Esc
          </button>
        </div>
        <div className="mt-4 text-[10px] uppercase tracking-widest text-white/40">Raw snippet (masked) · {evidence.source}</div>
        {trace.isLoading ? (
          <Spinner label="Fetching raw" />
        ) : (
          <pre className="mt-1 max-h-72 overflow-auto rounded-lg border border-white/10 bg-black/60 p-3 font-mono text-xs leading-relaxed text-emerald-200/90">
            {snippet ?? `Raw snippet is not available from the API for this evidence.\nreference: ${evidence.raw_ref}`}
          </pre>
        )}
        {evidence.flagged_untrusted && (
          <p className="mt-2 text-xs text-bad">This content was flagged as untrusted. The agent treated it as data and did not follow instructions inside it.</p>
        )}
        <div className="mt-2 font-mono text-[10px] text-white/30">{evidence.raw_ref}</div>
      </div>
    </div>
  );
}
