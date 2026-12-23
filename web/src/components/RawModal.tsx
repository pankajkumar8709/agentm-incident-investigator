import { useEffect, useRef } from 'react';
import { useQuery } from '@tanstack/react-query';
import { api } from '../api/client';
import type { Evidence } from '../types/contracts';
import { Spinner } from './ui';

export function RawModal({ incidentId, evidence, onClose }: { incidentId: string; evidence: Evidence; onClose: () => void }) {
  const raw = useQuery({ queryKey: ['evidence', incidentId, evidence.id], queryFn: () => api.evidence(incidentId, evidence.id, evidence.raw_ref), staleTime: 60_000, retry: false });
  const closeBtn = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    closeBtn.current?.focus();
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && onClose();
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [onClose]);

  const snippet = raw.data?.snippet || null;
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
        {raw.isLoading ? (
          <Spinner label="Fetching raw" />
        ) : (
          <pre className="mt-1 max-h-72 overflow-auto rounded-lg border border-white/10 bg-black/60 p-3 font-mono text-xs leading-relaxed text-emerald-200/90">
            {snippet ?? `Raw snippet is not available from the API for this evidence.\nreference: ${evidence.raw_ref}`}
          </pre>
        )}
        {raw.data?.truncated && <p className="mt-1 text-[10px] text-white/40">Truncated to the first 4000 characters.</p>}
        {evidence.flagged_untrusted && (
          <p className="mt-2 text-xs text-bad">This content was flagged as untrusted. The agent treated it as data and did not follow instructions inside it.</p>
        )}
        <div className="mt-2 font-mono text-[10px] text-white/30">{evidence.raw_ref}</div>
      </div>
    </div>
  );
}


