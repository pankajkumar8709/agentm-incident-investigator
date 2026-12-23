import { lazy, Suspense, useCallback, useMemo, useState, type KeyboardEvent } from 'react';
import { ErrorBoundary } from './ErrorBoundary';
import { Network2D } from '../scene/Network2D';
import type { SceneProps } from '../scene/theme';
import { computeLayout } from '../scene/layout';
import { useUi } from '../store/ui';
import { StatusDot } from './ui';

// The whole 3D stack (three, r3f, drei, postprocessing) lives in a separate lazy chunk.
const NetworkScene = lazy(() => import('../scene/NetworkScene'));

function hasWebGL(): boolean {
  try {
    const c = document.createElement('canvas');
    return !!(c.getContext('webgl2') || c.getContext('webgl'));
  } catch {
    return false;
  }
}

export function NetworkView(props: SceneProps & { className?: string; showPanel?: boolean }) {
  const { className = '', showPanel = true, ...scene } = props;
  const reduced = useUi((s) => s.reducedMotion);
  const webgl = useMemo(hasWebGL, []);
  const [internalSel, setInternalSel] = useState<string | null>(null);
  const selected = scene.selected !== undefined ? scene.selected : internalSel;
  const onSelect = scene.onSelect ?? setInternalSel;

  const ordered = useMemo(() => {
    const l = computeLayout(scene.topology);
    return [...scene.topology.nodes].sort((a, b) => l[a.id][0] - l[b.id][0] || l[a.id][2] - l[b.id][2]);
  }, [scene.topology]);

  const onKey = useCallback(
    (e: KeyboardEvent) => {
      if (e.target instanceof HTMLElement && e.target.closest('button,select,input')) return;
      if (e.key === 'Escape') return onSelect(null);
      if (e.key !== 'ArrowRight' && e.key !== 'ArrowLeft') return;
      e.preventDefault();
      const i = ordered.findIndex((n) => n.id === selected);
      const d = e.key === 'ArrowRight' ? 1 : -1;
      const next = ordered[(i + d + ordered.length * 2) % ordered.length];
      onSelect(next.id);
    },
    [ordered, selected, onSelect],
  );

  const sel = scene.topology.nodes.find((n) => n.id === selected);
  const fallback2d = (note?: string) => (
    <div className="relative h-full w-full">
      <Network2D {...scene} selected={selected} onSelect={onSelect} />
      {note && <div className="absolute bottom-2 left-2 rounded bg-black/60 px-2 py-1 text-[11px] text-white/60">{note}</div>}
    </div>
  );

  return (
    <div className={`relative overflow-hidden ${className}`} onKeyDown={onKey}>
      {reduced ? (
        fallback2d('2D mode (reduced motion)')
      ) : !webgl ? (
        fallback2d('WebGL unavailable, showing 2D view')
      ) : (
        <ErrorBoundary label="3D scene" fallback={() => fallback2d('3D scene failed, showing 2D view')}>
          <Suspense fallback={<SceneSkeleton />}>
            <NetworkScene {...scene} selected={selected} onSelect={onSelect} />
          </Suspense>
        </ErrorBoundary>
      )}
      {showPanel && (
        <div className="pointer-events-none absolute right-3 top-3 flex max-w-[240px] flex-col items-end gap-2">
          {sel && (
            <div className="glass pointer-events-auto w-full p-3 text-xs">
              <div className="flex items-center gap-2">
                <StatusDot status={scene.health[sel.id] ?? sel.status} />
                <span className="font-semibold">{sel.label}</span>
              </div>
              <div className="mt-1 font-mono text-white/50">{sel.id}</div>
              <div className="mt-1 text-white/60">
                {sel.layer} · {scene.health[sel.id] ?? sel.status}
              </div>
            </div>
          )}
        </div>
      )}
      <div className="pointer-events-none absolute bottom-2 right-3 hidden text-[10px] text-white/35 sm:block">
        drag to orbit · scroll to zoom · ←/→ cycle nodes
      </div>
    </div>
  );
}

function SceneSkeleton() {
  return (
    <div className="flex h-full w-full items-center justify-center bg-void" role="status" aria-live="polite">
      <div className="flex flex-col items-center gap-3 text-sm text-white/50">
        <div className="h-10 w-10 animate-spin rounded-full border-2 border-purple-500/30 border-t-orange-500" />
        Loading 3D control tower…
      </div>
    </div>
  );
}
