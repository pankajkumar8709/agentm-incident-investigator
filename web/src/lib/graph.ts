import type { Alert, Topology, TopologyEdge } from '../types/contracts';

/** Shortest path over `data` edges (directed). Returns [] when unreachable. */
export function shortestPath(edges: TopologyEdge[], from: string, to: string): string[] {
  if (from === to) return [from];
  const prev = new Map<string, string>();
  const seen = new Set([from]);
  let frontier = [from];
  while (frontier.length) {
    const next: string[] = [];
    for (const cur of frontier) {
      for (const e of edges) {
        if (e.kind !== 'data' || e.from !== cur || seen.has(e.to)) continue;
        seen.add(e.to);
        prev.set(e.to, cur);
        if (e.to === to) {
          const path = [to];
          let p = cur;
          while (p !== from) {
            path.unshift(p);
            p = prev.get(p)!;
          }
          path.unshift(from);
          return path;
        }
        next.push(e.to);
      }
    }
    frontier = next;
  }
  return [];
}

/** Maps an alert's labels (table / task) to a topology node id. */
export function alertNodeId(alert: Pick<Alert, 'labels'> | undefined, topo: Topology | undefined): string | undefined {
  if (!alert || !topo) return undefined;
  const ids = new Set(topo.nodes.map((n) => n.id));
  const { table, task } = alert.labels;
  if (table && ids.has(table)) return table;
  if (task) {
    if (ids.has(task)) return task;
    const mapped = taskToNode(task);
    if (mapped && ids.has(mapped)) return mapped;
  }
  return undefined;
}

/** stg_scan_events -> staging.scan_events, mart_delivery_sla -> marts.delivery_sla */
export function taskToNode(task: string): string | undefined {
  if (task.startsWith('stg_')) return `staging.${task.slice(4)}`;
  if (task.startsWith('mart_')) return `marts.${task.slice(5)}`;
  return undefined;
}

/** Path root cause -> alert node along data edges. Falls back to the two endpoints. */
export function causalPath(topo: Topology | undefined, root: string | undefined, alertNode: string | undefined): string[] {
  if (!topo || !root) return [];
  if (!alertNode) return [root];
  const p = shortestPath(topo.edges, root, alertNode);
  return p.length ? p : root === alertNode ? [root] : [root, alertNode];
}
