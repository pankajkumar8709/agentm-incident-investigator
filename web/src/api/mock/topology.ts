import type { Topology, TopologyEdge, TopologyNode } from '../../types/contracts';

const n = (id: string, label: string, layer: TopologyNode['layer']): TopologyNode => ({
  id,
  label,
  layer,
  status: 'healthy',
});

export const MOCK_NODES: TopologyNode[] = [
  n('src.shipments_feed', 'Shipments Feed', 'source'),
  n('src.scan_gateway', 'Scan Gateway', 'source'),
  n('api.partner_rates', 'Partner Rates API', 'api'),
  n('ingest_shipments', 'Ingest Shipments', 'ingest'),
  n('ingest_scans', 'Ingest Scans', 'ingest'),
  n('ingest_rates', 'Ingest Rates', 'ingest'),
  n('raw.shipments', 'Raw Shipments', 'raw'),
  n('raw.scan_events', 'Raw Scan Events', 'raw'),
  n('raw.hubs', 'Raw Hubs', 'raw'),
  n('raw.rates', 'Raw Rates', 'raw'),
  n('staging.shipments', 'Stg Shipments', 'staging'),
  n('staging.scan_events', 'Stg Scan Events', 'staging'),
  n('staging.hub_status', 'Stg Hub Status', 'staging'),
  n('marts.delivery_sla', 'Delivery SLA', 'mart'),
  n('marts.hub_throughput', 'Hub Throughput', 'mart'),
  n('marts.revenue_daily', 'Revenue Daily', 'mart'),
  n('cloud.iam', 'IAM', 'cloud'),
  n('cloud.warehouse', 'Warehouse Service', 'cloud'),
];

const d = (from: string, to: string): TopologyEdge => ({ from, to, kind: 'data' });
const dep = (from: string, to: string): TopologyEdge => ({ from, to, kind: 'dependency' });

export const MOCK_EDGES: TopologyEdge[] = [
  d('src.shipments_feed', 'ingest_shipments'),
  d('src.scan_gateway', 'ingest_scans'),
  d('api.partner_rates', 'ingest_rates'),
  d('ingest_shipments', 'raw.shipments'),
  d('ingest_shipments', 'raw.hubs'),
  d('ingest_scans', 'raw.scan_events'),
  d('ingest_rates', 'raw.rates'),
  d('raw.shipments', 'staging.shipments'),
  d('raw.scan_events', 'staging.scan_events'),
  d('raw.hubs', 'staging.hub_status'),
  d('raw.scan_events', 'staging.hub_status'),
  d('staging.shipments', 'marts.delivery_sla'),
  d('staging.scan_events', 'marts.delivery_sla'),
  d('staging.scan_events', 'marts.hub_throughput'),
  d('staging.hub_status', 'marts.hub_throughput'),
  d('staging.shipments', 'marts.revenue_daily'),
  d('raw.rates', 'marts.revenue_daily'),
  dep('cloud.iam', 'ingest_shipments'),
  dep('cloud.iam', 'ingest_scans'),
  dep('cloud.warehouse', 'raw.scan_events'),
  dep('cloud.warehouse', 'marts.delivery_sla'),
];

export function mockTopology(): Topology {
  return { nodes: MOCK_NODES.map((x) => ({ ...x })), edges: MOCK_EDGES.map((e) => ({ ...e })) };
}

/** All nodes reachable via `data` edges from `id` (excluding id), breadth-first order. */
export function downstreamOf(id: string, edges: TopologyEdge[] = MOCK_EDGES): string[] {
  const seen = new Set<string>([id]);
  const out: string[] = [];
  let frontier = [id];
  while (frontier.length) {
    const next: string[] = [];
    for (const cur of frontier) {
      for (const e of edges) {
        if (e.kind === 'data' && e.from === cur && !seen.has(e.to)) {
          seen.add(e.to);
          out.push(e.to);
          next.push(e.to);
        }
      }
    }
    frontier = next;
  }
  return out;
}

export function upstreamOf(id: string, edges: TopologyEdge[] = MOCK_EDGES): string[] {
  const seen = new Set<string>([id]);
  const out: string[] = [];
  let frontier = [id];
  while (frontier.length) {
    const next: string[] = [];
    for (const cur of frontier) {
      for (const e of edges) {
        if (e.kind === 'data' && e.to === cur && !seen.has(e.from)) {
          seen.add(e.from);
          out.push(e.from);
          next.push(e.from);
        }
      }
    }
    frontier = next;
  }
  return out;
}
