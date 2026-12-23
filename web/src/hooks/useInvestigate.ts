import { useCallback, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { api } from '../api/client';
import { useRuns } from '../store/runs';
import { useUi } from '../store/ui';

/** Starts an investigation for an alert and navigates to the live view. */
export function useInvestigate() {
  const nav = useNavigate();
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const run = useCallback(
    async (alertId: string) => {
      setBusy(alertId);
      setError(null);
      try {
        const { incident_id } = await api.runIncident(alertId);
        useUi.getState().setCurrentIncident(incident_id);
        // Always replay from scratch when the user explicitly asks for an investigation.
        useRuns.getState().start(incident_id, { speed: useUi.getState().speed, force: true });
        nav(`/investigate/${incident_id}`);
      } catch (e) {
        setError(e instanceof Error ? e.message : String(e));
      } finally {
        setBusy(null);
      }
    },
    [nav],
  );
  return { run, busy, error };
}
