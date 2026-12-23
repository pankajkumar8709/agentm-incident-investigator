import { useMemo } from 'react';
import { useQuery } from '@tanstack/react-query';
import { api } from '../api/client';
import { alertNodeId, causalPath } from '../lib/graph';
import { resolveTargetNode } from '../lib/targets';
import type { RunState } from '../store/runs';
import type { Topology } from '../types/contracts';

export function runAlertId(run: RunState | undefined): string | undefined {
  if (!run) return undefined;
  if (run.diagnosis) return run.diagnosis.alert_id;
  const started = run.events.find((e) => e.type === 'run_started');
  const id = (started?.payload as Record<string, unknown> | undefined)?.alert_id;
  return typeof id === 'string' ? id : undefined;
}

/** Derives everything the 3D scene needs from a run: scanner position, scan markers, causal chain. */
export function useRunScene(run: RunState | undefined, topology: Topology | undefined) {
  const alertId = runAlertId(run);
  const alert = useQuery({ queryKey: ['alert', alertId], queryFn: () => api.alert(alertId!), enabled: !!alertId, staleTime: 60_000 });
  const alertNode = useMemo(() => alertNodeId(alert.data, topology), [alert.data, topology]);
  const ids = useMemo(() => topology?.nodes.map((n) => n.id) ?? [], [topology]);

  const targets = useMemo(
    () => (run?.toolCalls ?? []).map((c) => resolveTargetNode(c.tool, c.args, ids, alertNode)),
    [run?.toolCalls, ids, alertNode],
  );

  const markers = useMemo(() => {
    const m: Record<string, number> = {};
    targets.forEach((t) => {
      if (t) m[t] = (m[t] ?? 0) + 1;
    });
    return m;
  }, [targets]);

  const scannerNode = useMemo(() => {
    if (!run || run.status === 'done' || run.status === 'failed' || run.status === 'idle') return null;
    const last = [...targets].reverse().find(Boolean);
    return last ?? alertNode ?? null;
  }, [run, targets, alertNode]);

  const chain = useMemo(
    () => (run?.diagnosis && run.diagnosis.verdict === 'real_incident' ? causalPath(topology, run.diagnosis.root_cause.component, alertNode) : []),
    [run?.diagnosis, topology, alertNode],
  );

  return { alert: alert.data, alertNode, scannerNode, markers, chain, targets };
}
