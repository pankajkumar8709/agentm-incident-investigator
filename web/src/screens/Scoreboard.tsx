import { useMemo } from 'react';
import { Bar, BarChart, CartesianGrid, Cell, Line, ReferenceLine, ResponsiveContainer, ComposedChart, Tooltip, XAxis, YAxis } from 'recharts';
import { EmptyState, ErrorState, Panel, ReadOnlyBadge, Skeleton } from '../components/ui';
import { useEval } from '../hooks/data';
import { normalizePerClass, normalizeSets } from '../lib/evalNormalize';
import { pct, titleCase } from '../lib/format';

const tip = { background: '#0e0c1a', border: '1px solid #4d148c', borderRadius: 8, fontSize: 12 };

/** Metrics that are counts, not ratios (a count of 0 or 1 must not be shown as a percentage). */
const COUNT_KEY = /^n(_|$)|tokens|calls|violations|blocked|errors|usd|cost/i;

export default function Scoreboard() {
  const q = useEval();
  const sets = useMemo(() => (q.data ? normalizeSets(q.data.sets) : []), [q.data]);
  const classes = useMemo(() => (q.data ? normalizePerClass(q.data.per_class) : []), [q.data]);

  if (q.isLoading) return <Skeleton className="m-5 h-[70vh]" />;
  if (q.error) return <ErrorState error={q.error} retry={() => void q.refetch()} />;
  if (!q.data) return <EmptyState title="No evaluation results yet" hint="Run the eval harness and reload." />;

  const calib = q.data.calibration.filter((c) => c.n > 0).map((c) => ({ ...c, ideal: c.bin }));
  const violations = q.data.read_only_violations;

  return (
    <div className="mx-auto max-w-[1200px] space-y-5 p-5">
      <header className="flex flex-wrap items-center gap-4">
        <h1 className="text-xl font-bold">Scoreboard</h1>
        <span className={`chip px-3 py-1 text-xs ${violations === 0 ? 'border-ok/50 bg-ok/10 text-ok' : 'border-bad/60 bg-bad/10 text-bad'}`}>
          Read-only violations: {violations}
        </span>
        <ReadOnlyBadge />
      </header>

      {sets.length === 0 ? (
        <EmptyState title="No result sets" />
      ) : (
        <div className="grid gap-4 md:grid-cols-2">
          {sets.map((s) => (
            <Panel key={s.name} title={`${s.name} set`} right={s.n !== undefined ? <span className="text-[11px] text-white/40">{s.n} incidents</span> : undefined}>
              <dl className="grid grid-cols-2 gap-3 p-4 sm:grid-cols-3">
                {s.metrics.map((m) => (
                  <div key={m.key} className="rounded-lg border border-white/[0.06] bg-black/25 p-3">
                    <dd className={`text-2xl font-bold tabular-nums ${s.name === 'holdout' ? 'text-orange-400' : 'text-purple-400'}`}>
                      {COUNT_KEY.test(m.key) || m.value > 1 ? m.value.toLocaleString('en-US') : pct(m.value, 1)}
                    </dd>
                    <dt className="mt-0.5 text-[10px] uppercase tracking-wider text-white/40">{titleCase(m.key)}</dt>
                  </div>
                ))}
              </dl>
            </Panel>
          ))}
        </div>
      )}

      <div className="grid gap-4 lg:grid-cols-2">
        <Panel title="Accuracy per failure class">
          {classes.length === 0 ? (
            <EmptyState title="No per-class data" />
          ) : (
            <div className="h-80 p-3" role="img" aria-label="Bar chart of accuracy per failure class">
              <ResponsiveContainer>
                <BarChart data={classes} layout="vertical" margin={{ left: 24, right: 16 }}>
                  <CartesianGrid stroke="#241d3d" horizontal={false} />
                  <XAxis type="number" domain={[0, 1]} tickFormatter={(v: number) => pct(v)} stroke="#6b5f8f" fontSize={11} />
                  <YAxis type="category" dataKey="cls" width={120} tickFormatter={(v: string) => titleCase(v)} stroke="#6b5f8f" fontSize={11} />
                  <Tooltip contentStyle={tip} formatter={(v: number) => pct(v, 1)} cursor={{ fill: 'rgba(139,61,255,0.1)' }} />
                  <Bar dataKey="acc" radius={[0, 4, 4, 0]} isAnimationActive>
                    {classes.map((c) => (
                      <Cell key={c.cls} fill={c.acc >= 0.9 ? '#3ddc97' : c.acc >= 0.8 ? '#8b3dff' : '#ff6200'} />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </Panel>

        <Panel title="Calibration (confidence vs. accuracy)">
          {calib.length === 0 ? (
            <EmptyState title="No calibration bins" />
          ) : (
            <div className="h-80 p-3" role="img" aria-label="Calibration curve: predicted confidence against observed accuracy">
              <ResponsiveContainer>
                <ComposedChart data={calib} margin={{ left: 4, right: 16, top: 8 }}>
                  <CartesianGrid stroke="#241d3d" />
                  <XAxis dataKey="bin" type="number" domain={[0, 1]} tickFormatter={(v: number) => pct(v)} stroke="#6b5f8f" fontSize={11} label={{ value: 'predicted confidence', position: 'insideBottom', offset: -2, fill: '#6b5f8f', fontSize: 11 }} />
                  <YAxis domain={[0, 1]} tickFormatter={(v: number) => pct(v)} stroke="#6b5f8f" fontSize={11} />
                  <Tooltip contentStyle={tip} formatter={(v: number, name: string) => [name === 'acc' ? pct(v, 1) : v, name === 'acc' ? 'observed accuracy' : name]} />
                  <ReferenceLine segment={[{ x: 0, y: 0 }, { x: 1, y: 1 }]} stroke="#6b5f8f" strokeDasharray="5 5" />
                  <Line type="monotone" dataKey="acc" stroke="#ff6200" strokeWidth={3} dot={{ r: 5, fill: '#ff6200' }} />
                </ComposedChart>
              </ResponsiveContainer>
            </div>
          )}
        </Panel>
      </div>
      <LineChartHint />
    </div>
  );
}

function LineChartHint() {
  return <p className="text-center text-[11px] text-white/35">Dashed line is perfect calibration.</p>;
}

