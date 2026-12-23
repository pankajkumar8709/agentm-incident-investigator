import { useEffect, useRef, useState } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { api } from '../api/client';
import { AlertFeed } from '../components/AlertFeed';
import { NetworkView } from '../components/NetworkView';
import { EmptyState, ErrorState, Panel, Skeleton } from '../components/ui';
import { useAlerts, useFaults, usePlatformScene } from '../hooks/data';
import { useInvestigate } from '../hooks/useInvestigate';
import { titleCase } from '../lib/format';

export default function Chaos() {
  const faults = useFaults();
  const alerts = useAlerts();
  const scene = usePlatformScene();
  const inv = useInvestigate();
  const qc = useQueryClient();
  const [selected, setSelected] = useState<string | null>(null);
  const [auto, setAuto] = useState(true);
  const [log, setLog] = useState<string[]>([]);
  const baseline = useRef<Set<string> | null>(null);
  const lastInjected = useRef<string | null>(null);
  const handled = useRef(false);

  const inject = useMutation({
    mutationFn: (req: { fault_id?: string; random?: boolean }) => api.inject(req),
    onSuccess: (r, req) => {
      lastInjected.current = r.incident_id;
      baseline.current = new Set((alerts.data ?? []).map((a) => a.alert_id));
      handled.current = false;
      // The API returns the alert(s) the fault raised: start the agent right away. Otherwise wait for a new alert.
      const first = r.alert_ids?.[0];
      if (first && auto) {
        handled.current = true;
        void inv.run(first);
      }
      setLog((l) => [`${new Date().toISOString().slice(11, 19)}  injected ${req.random ? 'random fault' : req.fault_id} → ${r.incident_id}`, ...l].slice(0, 8));
      void qc.invalidateQueries({ queryKey: ['health'] });
    },
  });
  const clear = useMutation({
    // POST /chaos/clear {} clears every fault injected through the API (waits for the platform to recover, can take a while).
    mutationFn: () => api.clear(),
    onSuccess: () => {
      baseline.current = null;
      setLog((l) => [`${new Date().toISOString().slice(11, 19)}  cleared all faults`, ...l].slice(0, 8));
      void qc.invalidateQueries({ queryKey: ['health'] });
    },
  });

  // When the monitor raises the alert for our injected fault, optionally start the agent automatically.
  useEffect(() => {
    if (!auto || handled.current || !baseline.current || !alerts.data) return;
    const fresh = alerts.data.find((a) => !baseline.current!.has(a.alert_id));
    if (fresh) {
      handled.current = true;
      void inv.run(fresh.alert_id);
    }
  }, [alerts.data, auto, inv]);

  return (
    <div className="grid h-full min-h-[620px] gap-3 p-3 lg:grid-cols-[320px_minmax(0,1fr)_330px]">
      <Panel title="Fault catalogue">
        <div className="flex h-full max-h-[calc(100vh-170px)] flex-col">
          <div className="min-h-0 flex-1 overflow-y-auto p-3">
            {faults.isLoading ? (
              <Skeleton className="h-40" />
            ) : faults.error ? (
              <ErrorState error={faults.error} retry={() => void faults.refetch()} />
            ) : !faults.data?.length ? (
              <EmptyState title="No faults available" />
            ) : (
              <fieldset>
                <legend className="sr-only">Choose a fault</legend>
                <ul className="space-y-1.5">
                  {faults.data.map((f) => (
                    <li key={f.fault_id}>
                      <label
                        className={`flex cursor-pointer items-start gap-2 rounded-lg border p-2.5 text-xs transition ${
                          selected === f.fault_id ? 'border-orange-500/70 bg-orange-500/10' : 'border-white/[0.07] hover:border-purple-500/50'
                        }`}
                      >
                        <input type="radio" name="fault" className="mt-0.5 accent-orange-500" checked={selected === f.fault_id} onChange={() => setSelected(f.fault_id)} />
                        <span className="min-w-0 flex-1">
                          <span className="block font-medium text-white/90">{f.title}</span>
                          <span className="mt-1 flex flex-wrap gap-1">
                            <span className="chip border-purple-500/40 text-purple-400">{titleCase(f.failure_class)}</span>
                            <span className={`chip ${f.split === 'holdout' ? 'border-orange-500/50 text-orange-400' : 'border-white/20 text-white/50'}`}>{f.split}</span>
                          </span>
                        </span>
                      </label>
                    </li>
                  ))}
                </ul>
              </fieldset>
            )}
          </div>
          <div className="space-y-2 border-t border-white/5 p-3">
            <button className="btn-primary w-full" disabled={!selected || inject.isPending} onClick={() => selected && inject.mutate({ fault_id: selected })}>
              ⚡ Inject selected fault
            </button>
            <div className="flex gap-2">
              <button className="btn flex-1" disabled={inject.isPending} onClick={() => inject.mutate({ random: true })}>
                🎲 Random
              </button>
              <button className="btn-danger flex-1" disabled={clear.isPending} onClick={() => clear.mutate()}>
                Clear faults
              </button>
            </div>
            <label className="flex items-center gap-2 text-xs text-white/60">
              <input type="checkbox" className="accent-orange-500" checked={auto} onChange={(e) => setAuto(e.target.checked)} />
              Auto-start the agent when the alert fires
            </label>
            {clear.isPending && <p className="text-xs text-white/50">Clearing faults and waiting for the platform to recover...</p>}
            {(inject.error || clear.error) && <p role="alert" className="text-xs text-bad">{(inject.error ?? clear.error)?.message}</p>}
          </div>
        </div>
      </Panel>

      <div className="glass relative min-h-[420px] overflow-hidden">
        {scene.topology ? <NetworkView className="h-full w-full" topology={scene.topology} health={scene.health} /> : <Skeleton className="h-full w-full" />}
        <div className="pointer-events-none absolute bottom-3 left-3 max-w-md space-y-0.5 font-mono text-[11px] text-white/60" aria-live="polite">
          {log.map((l) => (
            <div key={l} className="rounded bg-black/50 px-2 py-0.5">
              {l}
            </div>
          ))}
        </div>
      </div>

      <Panel title="Alerts">
        <div className="max-h-[calc(100vh-170px)] overflow-y-auto">
          <AlertFeed alerts={alerts.data} loading={alerts.isLoading} error={alerts.error} onRetry={() => void alerts.refetch()} onInvestigate={(id) => void inv.run(id)} busyId={inv.busy} />
          {inv.error && <p role="alert" className="px-4 pb-3 text-xs text-bad">{inv.error}</p>}
        </div>
      </Panel>
    </div>
  );
}


