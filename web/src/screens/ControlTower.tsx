import { useMemo } from 'react';
import { AlertFeed } from '../components/AlertFeed';
import { NetworkView } from '../components/NetworkView';
import { ErrorState, Panel, Skeleton } from '../components/ui';
import { useAlerts, usePlatformScene } from '../hooks/data';
import { useInvestigate } from '../hooks/useInvestigate';

export default function ControlTower() {
  const scene = usePlatformScene();
  const alerts = useAlerts();
  const inv = useInvestigate();

  const counts = useMemo(() => {
    const c = { healthy: 0, degraded: 0, failing: 0 };
    scene.topology?.nodes.forEach((n) => c[scene.health[n.id] ?? n.status]++);
    return c;
  }, [scene.topology, scene.health]);

  return (
    <div className="relative h-full min-h-[560px] overflow-hidden">
      <div className="absolute inset-0">
        {scene.error && !scene.topology ? (
          <ErrorState error={scene.error} retry={scene.refetch} />
        ) : scene.topology ? (
          <NetworkView className="h-full w-full" topology={scene.topology} health={scene.health} />
        ) : (
          <Skeleton className="h-full w-full" />
        )}
      </div>

      <div className="pointer-events-none absolute left-4 top-4 flex flex-col gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">
            Global Hub <span className="text-orange-500">Network</span>
          </h1>
          <p className="max-w-xs text-xs text-white/50">
            Sources are origin facilities, pipelines are routes, warehouse layers are sorting hubs, marts are destinations.
          </p>
        </div>
        <div className="glass pointer-events-auto flex gap-5 px-4 py-3" aria-label="Platform health summary">
          <Kpi label="Healthy" value={counts.healthy} color="text-ok" />
          <Kpi label="Degraded" value={counts.degraded} color="text-warn" />
          <Kpi label="Failing" value={counts.failing} color="text-bad" />
          <div className="flex items-center gap-1.5 text-[11px] text-white/50">
            <span className={`h-2 w-2 rounded-full ${scene.live ? 'animate-pulse bg-ok' : 'bg-white/30'}`} />
            {scene.live ? 'live' : 'idle'}
          </div>
        </div>
      </div>

      <div className="absolute bottom-4 right-4 top-20 w-[340px] max-w-[calc(100%-2rem)]">
        <Panel title="Alert feed" className="max-h-full overflow-hidden">
          <div className="max-h-[calc(100vh-220px)] overflow-y-auto">
            <AlertFeed
              alerts={alerts.data}
              loading={alerts.isLoading}
              error={alerts.error}
              onRetry={() => void alerts.refetch()}
              onInvestigate={(id) => void inv.run(id)}
              busyId={inv.busy}
            />
            {inv.error && <p role="alert" className="px-4 pb-3 text-xs text-bad">{inv.error}</p>}
          </div>
        </Panel>
      </div>
    </div>
  );
}

function Kpi({ label, value, color }: { label: string; value: number; color: string }) {
  return (
    <div>
      <div className={`text-2xl font-bold tabular-nums ${color}`}>{value}</div>
      <div className="text-[10px] uppercase tracking-widest text-white/40">{label}</div>
    </div>
  );
}
