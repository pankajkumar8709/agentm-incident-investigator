import { useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { AnimatePresence } from 'framer-motion';
import { NetworkView } from '../components/NetworkView';
import { IncidentPicker } from '../components/IncidentPicker';
import { RawModal } from '../components/RawModal';
import { EvidenceCard, HypothesisBoard, InjectionBanner, NodeStepper, StepTimeline } from '../components/InvestigationParts';
import { EmptyState, ErrorState, Panel, Skeleton } from '../components/ui';
import { usePlatformScene } from '../hooks/data';
import { useRunScene } from '../hooks/useRunScene';
import { useRuns } from '../store/runs';
import { useUi } from '../store/ui';
import type { Evidence } from '../types/contracts';

export default function Investigation() {
  const { incidentId } = useParams();
  if (!incidentId) return <IncidentPicker basePath="/investigate" title="Investigation" />;
  return <InvestigationView incidentId={incidentId} />;
}

function InvestigationView({ incidentId }: { incidentId: string }) {
  const run = useRuns((s) => s.runs[incidentId]);
  const start = useRuns((s) => s.start);
  const speed = useUi((s) => s.speed);
  const setCurrent = useUi((s) => s.setCurrentIncident);
  const scene = usePlatformScene();
  const rs = useRunScene(run, scene.topology);
  const [open, setOpen] = useState<Evidence | null>(null);

  useEffect(() => {
    setCurrent(incidentId);
    start(incidentId, { speed });
    // do not stop the stream on unmount; runs keep going in the background
  }, [incidentId, start, setCurrent, speed]);

  if (scene.error && !scene.topology) return <ErrorState error={scene.error} retry={scene.refetch} />;
  if (!run || !scene.topology) return <Skeleton className="m-4 h-[70vh]" />;

  const reconnecting = run.conn === 'reconnecting';

  return (
    <div className="flex h-full min-h-[640px] flex-col gap-3 p-3">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <h1 className="text-lg font-bold">
            Investigation <span className="font-mono text-purple-400">{incidentId}</span>
          </h1>
          <span
            className={`chip ${run.status === 'running' ? 'border-orange-500/50 text-orange-400' : run.status === 'done' ? 'border-ok/50 text-ok' : run.status === 'failed' ? 'border-bad/50 text-bad' : 'border-white/20 text-white/50'}`}
          >
            {run.status === 'running' ? '● live' : run.status}
          </span>
          {reconnecting && <span className="chip border-warn/50 text-warn">reconnecting…</span>}
        </div>
        <NodeStepper run={run} />
        <div className="flex gap-2">
          <button className="btn !py-1 text-xs" onClick={() => start(incidentId, { speed, force: true })} disabled={run.status === 'running'}>
            Replay run
          </button>
          {run.status === 'done' && (
            <>
              <Link className="btn-primary !py-1 text-xs" to={`/report/${incidentId}`}>
                View diagnosis
              </Link>
              <Link className="btn !py-1 text-xs" to={`/replay/${incidentId}`}>
                Timeline replay
              </Link>
            </>
          )}
        </div>
      </div>

      <InjectionBanner notes={run.securityNotes} />

      <div className="grid min-h-0 flex-1 grid-cols-1 gap-3 lg:grid-cols-[290px_minmax(0,1fr)_330px]">
        <Panel title="Agent steps" className="max-h-[78vh] lg:max-h-none">
          <div className="h-full max-h-[calc(100vh-190px)] overflow-y-auto">
            <StepTimeline run={run} />
          </div>
        </Panel>

        <div className="flex min-h-0 flex-col gap-3">
          <div className="glass relative h-[46vh] min-h-[320px] overflow-hidden lg:h-auto lg:flex-1">
            <NetworkView
              className="h-full w-full"
              topology={scene.topology}
              health={scene.health}
              scannerNode={rs.scannerNode}
              markers={rs.markers}
              chain={rs.chain}
              autoRotate={false}
            />
            <div className="pointer-events-none absolute left-3 top-3 text-[11px] text-white/50">
              {run.status === 'running' && rs.scannerNode && (
                <span className="rounded bg-black/50 px-2 py-1">
                  scanner → <span className="font-mono text-orange-400">{rs.scannerNode}</span>
                </span>
              )}
              {run.status === 'done' && rs.chain.length > 1 && (
                <span className="rounded bg-black/50 px-2 py-1 text-orange-400">causal path: {rs.chain.join(' → ')}</span>
              )}
            </div>
          </div>
          <Panel title={`Evidence (${run.evidence.length})`} className="max-h-[34vh]">
            <div className="max-h-[30vh] overflow-y-auto p-3">
              {run.evidence.length === 0 ? (
                <EmptyState title="No evidence yet" hint="Each tool call that returns usable data drops a card here." />
              ) : (
                <div className="grid gap-2 sm:grid-cols-2 xl:grid-cols-3">
                  <AnimatePresence initial={false}>
                    {run.evidence.map((ev) => (
                      <EvidenceCard key={ev.id} ev={ev} onOpen={setOpen} />
                    ))}
                  </AnimatePresence>
                </div>
              )}
            </div>
          </Panel>
        </div>

        <Panel title="Hypothesis board" className="max-h-[78vh] lg:max-h-none">
          <div className="h-full max-h-[calc(100vh-190px)] overflow-y-auto">
            <HypothesisBoard run={run} />
          </div>
        </Panel>
      </div>
      {open && <RawModal incidentId={incidentId} evidence={open} onClose={() => setOpen(null)} />}
    </div>
  );
}
