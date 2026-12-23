import type { NodeLayer, Topology, TopologyEdge } from '../types/contracts';

export type Vec3 = [number, number, number];

const LAYER_X: Record<NodeLayer, number> = {
  source: -11,
  api: -11,
  ingest: -6.6,
  raw: -2.2,
  staging: 2.2,
  mart: 6.6,
  cloud: 0,
};

/** Deterministic hub-network layout: layers run left to right, cloud services sit in the foreground. */
export function computeLayout(topo: Pick<Topology, 'nodes'>): Record<string, Vec3> {
  const byCol = new Map<string, string[]>();
  for (const n of topo.nodes) {
    const key = n.layer === 'api' ? 'source' : n.layer;
    byCol.set(key, [...(byCol.get(key) ?? []), n.id]);
  }
  const out: Record<string, Vec3> = {};
  for (const [layer, ids] of byCol) {
    ids.forEach((id, i) => {
      const spread = layer === 'cloud' ? 7 : 3.6;
      const z = layer === 'cloud' ? 8 : (i - (ids.length - 1) / 2) * spread;
      const x = layer === 'cloud' ? (i - (ids.length - 1) / 2) * 8 : LAYER_X[layer as NodeLayer];
      const y = layer === 'cloud' ? 0.4 : Math.sin(i * 1.7 + x) * 0.25;
      out[id] = [x, y, z];
    });
  }
  return out;
}

/** Quadratic bezier control point lifted above the chord so routes arc over the ground. */
export function controlPoint(a: Vec3, b: Vec3, lift = 0.22): Vec3 {
  const dx = b[0] - a[0];
  const dz = b[2] - a[2];
  const len = Math.hypot(dx, dz) || 1;
  return [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2 + 0.8 + len * lift, (a[2] + b[2]) / 2];
}

export function bezier(a: Vec3, c: Vec3, b: Vec3, t: number, out: Vec3 = [0, 0, 0]): Vec3 {
  const u = 1 - t;
  out[0] = u * u * a[0] + 2 * u * t * c[0] + t * t * b[0];
  out[1] = u * u * a[1] + 2 * u * t * c[1] + t * t * b[1];
  out[2] = u * u * a[2] + 2 * u * t * c[2] + t * t * b[2];
  return out;
}

export function edgeKey(e: Pick<TopologyEdge, 'from' | 'to'>) {
  return `${e.from}>${e.to}`;
}

/** Sampled polyline for a path of node ids (uses an arc per hop, follows edge direction). */
export function pathPoints(path: string[], layout: Record<string, Vec3>, samples = 14): Vec3[] {
  const pts: Vec3[] = [];
  for (let i = 0; i < path.length - 1; i++) {
    const a = layout[path[i]];
    const b = layout[path[i + 1]];
    if (!a || !b) continue;
    const c = controlPoint(a, b);
    for (let s = i === 0 ? 0 : 1; s <= samples; s++) pts.push(bezier(a, c, b, s / samples, [0, 0, 0]));
  }
  if (pts.length === 0 && path.length === 1 && layout[path[0]]) pts.push(layout[path[0]], layout[path[0]]);
  return pts;
}
