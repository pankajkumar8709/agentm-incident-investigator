import { getMock, openLiveStream, resolveMode, type StreamHandlers } from './client';
import { playScript } from './mock/stream';

export interface OpenOptions {
  /** Mock playback speed, 1 = scripted pacing. */
  speed?: number;
}

/** Opens the incident event stream in whichever mode is active. Returns a close function. */
export function openIncidentStream(incidentId: string, h: StreamHandlers, opts: OpenOptions = {}): () => void {
  let close: () => void = () => undefined;
  let cancelled = false;
  void resolveMode().then((mode) => {
    if (cancelled) return;
    if (mode === 'live') {
      close = openLiveStream(incidentId, h);
      return;
    }
    const mock = getMock();
    const script = mock.getScript(incidentId);
    if (!script) {
      h.onEvent({
        seq: 1,
        ts: new Date().toISOString(),
        incident_id: incidentId,
        type: 'run_failed',
        node: null,
        payload: { error: `unknown incident ${incidentId}` },
      });
      return;
    }
    h.onStatus?.('open');
    close = playScript(
      script,
      incidentId,
      (e) => {
        mock.observe(e);
        h.onEvent(e);
      },
      { speed: opts.speed ?? 1, onDone: () => h.onStatus?.('closed') },
    );
  });
  return () => {
    cancelled = true;
    close();
  };
}
