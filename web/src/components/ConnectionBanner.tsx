import { useEffect, useRef, useState } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { pingBackend } from '../api/client';
import { useMode } from '../hooks/data';

/** Live mode only: shows a banner while the backend is unreachable and refreshes every query once it is back. */
export function ConnectionBanner() {
  const mode = useMode();
  const qc = useQueryClient();
  const live = mode.data === 'live';
  const ping = useQuery({ queryKey: ['backend-ping'], queryFn: pingBackend, enabled: live, refetchInterval: 2000, retry: false, gcTime: 0 });
  const was = useRef('ok');
  const bad = useRef(0);
  const [shown, setShown] = useState<string>('ok');
  useEffect(() => {
    if (!ping.data) return;
    // A busy main thread (3D scene) can fire the abort timer late: require two bad probes in a row before alarming.
    bad.current = ping.data === 'ok' ? 0 : bad.current + 1;
    if (ping.data === 'ok' || bad.current >= 2) setShown(ping.data);
    if (ping.data === 'ok' && was.current !== 'ok') void qc.invalidateQueries({ predicate: (q) => q.queryKey[0] !== 'backend-ping' });
    was.current = ping.data;
  }, [ping.data, ping.dataUpdatedAt, qc]);
  if (!live || shown === 'ok') return null;
  return (
    <div role="alert" data-testid="connection-banner" className="flex items-center gap-2 border-b border-bad/40 bg-bad/15 px-4 py-1.5 text-xs text-bad">
      <span className="inline-block h-2 w-2 animate-pulse rounded-full bg-bad" />
      {shown === 'down'
        ? 'Backend unreachable. Check that the API is running (python -m api). Retrying every 2 s, data resumes automatically.'
        : 'The API is up but the data platform is not running (python -m dataplatform up). Retrying every 2 s.'}
    </div>
  );
}


