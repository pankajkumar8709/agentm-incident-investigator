import type { AgentEvent } from '../../types/contracts';
import type { ScriptStep } from './scenarios';

export interface PlayOptions {
  /** Playback speed multiplier. 1 = scripted pacing, 4 = 4x faster. */
  speed?: number;
  /** Skip events whose seq <= fromSeq (used to simulate resuming after a reconnect). */
  fromSeq?: number;
  onDone?: () => void;
}

/** Turns a script into timed AgentEvents (seq starts at 1). Returns a cancel function. */
export function playScript(
  steps: ScriptStep[],
  incidentId: string,
  onEvent: (e: AgentEvent) => void,
  opts: PlayOptions = {},
): () => void {
  const speed = opts.speed && opts.speed > 0 ? opts.speed : 1;
  const from = opts.fromSeq ?? 0;
  let idx = 0;
  let timer: ReturnType<typeof setTimeout> | undefined;
  let cancelled = false;

  const tick = () => {
    if (cancelled) return;
    if (idx >= steps.length) {
      opts.onDone?.();
      return;
    }
    const step = steps[idx];
    const seq = idx + 1;
    idx += 1;
    timer = setTimeout(
      () => {
        if (cancelled) return;
        if (seq > from) {
          onEvent({
            seq,
            ts: new Date().toISOString(),
            incident_id: incidentId,
            type: step.type,
            node: step.node ?? null,
            payload: step.payload,
          } as AgentEvent);
        }
        tick();
      },
      seq <= from ? 0 : step.delay / speed,
    );
  };
  tick();
  return () => {
    cancelled = true;
    if (timer) clearTimeout(timer);
  };
}

/** Synchronously materialises all events (for tests and for static report/replay). */
export function materialize(steps: ScriptStep[], incidentId: string, startMs = Date.now()): AgentEvent[] {
  let t = startMs;
  return steps.map((s, i) => {
    t += s.delay;
    return {
      seq: i + 1,
      ts: new Date(t).toISOString(),
      incident_id: incidentId,
      type: s.type,
      node: s.node ?? null,
      payload: s.payload,
    } as AgentEvent;
  });
}
