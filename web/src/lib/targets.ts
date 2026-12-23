import { taskToNode } from './graph';

const TOOL_DEFAULTS: Record<string, string> = {
  get_iam_events: 'cloud.iam',
  get_service_status: 'cloud.warehouse',
};

const ALIASES: Record<string, string> = {
  partner_api: 'api.partner_rates',
  scan_ingest: 'ingest_scans',
};

function collectStrings(v: unknown, out: string[]) {
  if (typeof v === 'string') out.push(v);
  else if (Array.isArray(v)) v.forEach((x) => collectStrings(x, out));
  else if (v && typeof v === 'object') Object.values(v).forEach((x) => collectStrings(x, out));
}

/**
 * Decide which platform node a tool call is "looking at", so the scanner beam can move there.
 * The contract does not define this, so it is heuristic: exact ids/tasks in args, then tool defaults,
 * then the fallback (normally the alert node).
 */
export function resolveTargetNode(
  tool: string,
  args: Record<string, unknown>,
  nodeIds: string[],
  fallback?: string,
): string | undefined {
  const ids = new Set(nodeIds);
  const strings: string[] = [];
  collectStrings(args, strings);
  for (const s of strings) {
    const tokens = s.split(/[\s,/()'"]+/).filter(Boolean);
    for (const tok of [s, ...tokens]) {
      if (ids.has(tok)) return tok;
      const t = taskToNode(tok);
      if (t && ids.has(t)) return t;
      for (const [k, v] of Object.entries(ALIASES)) if (tok.includes(k) && ids.has(v)) return v;
    }
  }
  const def = TOOL_DEFAULTS[tool];
  if (def && ids.has(def)) return def;
  return fallback && ids.has(fallback) ? fallback : undefined;
}
