import { useEffect, useMemo, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { IncidentPicker } from '../components/IncidentPicker';
import { HypothesisBoard } from '../components/InvestigationParts';
import { NetworkView } from '../components/NetworkView';
import { ErrorState, Panel, Skeleton, Spinner } from '../components/ui';
import { usePlatformScene } from '../hooks/data';
import { useRunScene } from '../hooks/useRunScene';
import { fmtDateTime } from '../lib/format';
import { buildFrames, fullFaultHealth, healthAtIncidentEntry } from '../lib/replay';
import { replayState, useRuns } from '../store/runs';
import { useUi } from '../store/ui';

export default function Replay() {
  const { incidentId } = useParams();
  if (!incidentId) return <IncidentPicker basePath="/replay" title="Timeline replay" />;
  return <ReplayView incidentId={incidentId} />;
}

function ReplayView({ incidentId }: { incidentId: string }) {
  const run = useRuns((s) => s.runs[incidentId]);
  const start = useRuns((s) => s.start);
  const setCurrent = useUi((s) => s.setCurrentIncident);
  const scene = usePlatformScene();
  const [pos, setPos] = useState(0);
  const [playing, setPlaying] = useState(false);

  useEffect(() => {
    setCurrent(incidentId);
    // load the full event history quickly when we have not streamed this incident yet
    start(incidentId, { speed: 80 });
  }, [incidentId, start, setCurrent]);

  const diag = run?.diagnosis ?? null;
  const frames = useMemo(() => buildFrames(diag, run?.events ?? []), [diag, run?.events]);
  const ready = run?.status === 'done' && frames.length > 0;
  const frame = frames[Math.min(pos, frames.length - 1)];

  useEffect(() => {
    if (!playing || !ready) return;
    const t = setInterval(() => {
      setPos((p) => {
        if (p >= frames.length - 1) {
          setPlaying(false);
          return p;
        }
        return p + 1;
      });
    }, 650);
    return () => clearInterval(t);
  }, [playing, ready, frames.length]);

  const agentRun = useMemo(() => {
    if (!run || !frame) return undefined;
    return frame.kind === 'agent' ? replayState(run.events, frame.eventCount, incidentId) : replayState([], 0, incidentId);
  }, [run, frame, incidentId]);
  // scene helpers need the run to mark "running" so the scanner shows; the final frame keeps the chain
  const sceneRun = useMemo(() => {
    if (!agentRun) return undefined;
    const isLast = frame && pos >= frames.length - 1;
    return { ...agentRun, status: isLast ? ('done' as const) : agentRun.status === 'idle' ? ('idle' as const) : ('running' as const), diagnosis: isLast ? diag : null };
  }, [agentRun, frame, pos, frames.length, diag]);
  const rs = useRunScene(sceneRun, scene.topology);
  const { alertNode } = useRunScene(run, scene.topology);

  const baseHealth = useMemo(() => {
    const h: Record<string, 'healthy'> = {};
    scene.topology?.nodes.forEach((n) => (h[n.id] = 'healthy'));
    return h;
  }, [scene.topology]);

  const health = useMemo(() => {
    if (!diag || !frame) return scene.health;
    if (frame.kind === 'incident') return healthAtIncidentEntry(diag, frame.index, alertNode, baseHealth);
    return fullFaultHealth(diag, alertNode, baseHealth);
  }, [diag, frame, alertNode, baseHealth, scene.health]);

  if (scene.error && !scene.topology) return <ErrorState error={scene.error} retry={scene.refetch} />;
  if (!run || run.status === 'running' || run.status === 'idle') return <Spinner label="Loading incident history" />;
  if (run.status === 'failed') return <ErrorState error={run.error ?? 'run failed'} />;
  if (!scene.topology || !frame) return <Skeleton className="m-4 h-[70vh]" />;

  const incidentFrames = frames.filter((f) => f.kind === 'incident').length;

  return (
    <div className="flex h-full min-h-[640px] flex-col gap-3 p-3">
      <div className="flex flex-wrap items-center gap-3">
        <h1 className="text-lg font-bold">
          Timeline replay <span className="font-mono text-purple-400">{incidentId}</span>
        </h1>
        <Link className="btn !py-1 text-xs" to={`/report/${incidentId}`}>
          Diagnosis report
        </Link>
      </div>

      <div className="grid min-h-0 flex-1 gap-3 lg:grid-cols-[minmax(0,1fr)_330px]">
        <div className="glass relative min-h-[360px] overflow-hidden">
          <NetworkView
            className="h-full w-full"
            topology={scene.topology}
            health={health}
            scannerNode={frame.kind === 'agent' && frame.eventCount < run.events.length ? rs.scannerNode : null}
            markers={rs.markers}
            chain={frame.kind === 'agent' && pos >= frames.length - 1 ? rs.chain : []}
            autoRotate={false}
            showPanel={false}
          />
          <div className="pointer-events-none absolute left-3 top-3 max-w-sm rounded bg-black/55 p-2 text-xs">
            <div className="font-mono text-orange-400">{fmtDateTime(frame.ts)}</div>
            <div className="text-white/80">{frame.label}</div>
            <div className="mt-0.5 text-[10px] uppercase tracking-wider text-white/40">{frame.kind === 'incident' ? 'platform incident' : 'agent investigation'}</div>
          </div>
        </div>
        <Panel title="Agent state at this moment">
          <div className="max-h-[calc(100vh-260px)] overflow-y-auto">{agentRun && <HypothesisBoard run={agentRun} />}</div>
        </Panel>
      </div>

      <div className="glass p-4">
        <div className="flex items-center gap-3">
          <button className="btn !px-3" onClick={() => setPos((p) => Math.max(0, p - 1))} aria-label="Previous frame">
            ◀
          </button>
          <button
            className="btn-primary !px-4"
            onClick={() => {
              if (pos >= frames.length - 1) setPos(0);
              setPlaying((p) => !p);
            }}
            aria-label={playing ? 'Pause' : 'Play'}
          >
            {playing ? 'Pause' : 'Play'}
          </button>
          <button className="btn !px-3" onClick={() => setPos((p) => Math.min(frames.length - 1, p + 1))} aria-label="Next frame">
            ▶
          </button>
          <input
            type="range"
            min={0}
            max={frames.length - 1}
            value={pos}
            onChange={(e) => {
              setPlaying(false);
              setPos(Number(e.target.value));
            }}
            aria-label="Incident timeline position"
            aria-valuetext={`${frame.label} at ${frame.ts}`}
            className="h-2 flex-1 cursor-pointer accent-orange-500"
          />
          <span className="w-16 text-right font-mono text-xs text-white/50">
            {pos + 1}/{frames.length}
          </span>
        </div>
        <div className="relative mt-2 h-4">
          <div
            className="absolute top-0 h-full rounded-sm bg-purple-500/20 text-[9px] uppercase tracking-wider text-purple-400"
            style={{ left: 0, width: `${(incidentFrames / frames.length) * 100}%` }}
          >
            incident
          </div>
          <div
            className="absolute top-0 h-full rounded-sm bg-orange-500/20 text-[9px] uppercase tracking-wider text-orange-400"
            style={{ left: `${(incidentFrames / frames.length) * 100}%`, right: 0 }}
          >
            investigation
          </div>
        </div>
      </div>
    </div>
  );
}
