import { Link } from 'react-router-dom';
import { AlertFeed } from './AlertFeed';
import { Panel } from './ui';
import { useAlerts } from '../hooks/data';
import { useInvestigate } from '../hooks/useInvestigate';
import { useRuns } from '../store/runs';

/** Shown on Investigation / Report / Replay when no incident is selected. */
export function IncidentPicker({ basePath, title }: { basePath: string; title: string }) {
  const alerts = useAlerts();
  const inv = useInvestigate();
  const runs = useRuns((s) => s.runs);
  const known = Object.values(runs);
  return (
    <div className="mx-auto max-w-3xl space-y-4 p-6">
      <h1 className="text-xl font-bold">{title}</h1>
      <p className="text-sm text-white/50">Choose an alert to investigate, or open an incident you already ran.</p>
      {known.length > 0 && (
        <Panel title="Incidents this session">
          <ul className="divide-y divide-white/5">
            {known.map((r) => (
              <li key={r.incidentId} className="flex items-center justify-between px-4 py-2 text-sm">
                <span className="font-mono">{r.incidentId}</span>
                <span className="text-xs text-white/40">{r.status}</span>
                <Link className="btn !py-1 text-xs" to={`${basePath}/${r.incidentId}`}>
                  Open
                </Link>
              </li>
            ))}
          </ul>
        </Panel>
      )}
      <Panel title="Alerts">
        <AlertFeed alerts={alerts.data} loading={alerts.isLoading} error={alerts.error} onRetry={() => void alerts.refetch()} onInvestigate={(id) => void inv.run(id)} busyId={inv.busy} />
        {inv.error && <p role="alert" className="px-4 pb-3 text-xs text-bad">{inv.error}</p>}
      </Panel>
    </div>
  );
}
