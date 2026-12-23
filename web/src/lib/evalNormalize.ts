import type { EvalResults } from '../types/contracts';

export interface ClassRow {
  cls: string;
  acc: number;
  n?: number;
}
export interface SetSummary {
  name: string;
  n?: number;
  metrics: { key: string; value: number }[];
}

const isNum = (v: unknown): v is number => typeof v === 'number' && Number.isFinite(v);

/** The contract leaves `per_class` values open; accept `{cls: 0.9}` or `{cls: {acc|accuracy, n}}`. */
export function normalizePerClass(per: EvalResults['per_class']): ClassRow[] {
  return Object.entries(per ?? {})
    .map(([cls, v]): ClassRow | null => {
      if (isNum(v)) return { cls, acc: v };
      if (v && typeof v === 'object') {
        const o = v as Record<string, unknown>;
        const acc = [o.acc, o.accuracy, o.verdict_accuracy].find(isNum);
        if (acc !== undefined) return { cls, acc, n: isNum(o.n) ? o.n : undefined };
      }
      return null;
    })
    .filter((r): r is ClassRow => r !== null)
    .sort((a, b) => a.cls.localeCompare(b.cls));
}

/** Likewise `sets.<name>` is an open object: keep every numeric field, surface `n` separately. */
export function normalizeSets(sets: EvalResults['sets']): SetSummary[] {
  return Object.entries(sets ?? {}).map(([name, raw]) => {
    const metrics = Object.entries(raw ?? {})
      .filter(([k, v]) => k !== 'n' && isNum(v))
      .map(([key, value]) => ({ key, value: value as number }));
    return { name, n: isNum(raw?.n) ? raw.n : undefined, metrics };
  });
}
