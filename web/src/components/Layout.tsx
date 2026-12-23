import { Suspense } from 'react';
import { NavLink, Outlet, useLocation } from 'react-router-dom';
import { ErrorBoundary } from './ErrorBoundary';
import { ReadOnlyBadge, Spinner } from './ui';
import { useMode } from '../hooks/data';
import { ConnectionBanner } from './ConnectionBanner';
import { useUi } from '../store/ui';

const NAV = [
  { to: '/', n: '01', label: 'Control Tower', end: true },
  { to: '/investigate', n: '02', label: 'Investigation' },
  { to: '/report', n: '03', label: 'Diagnosis Report' },
  { to: '/replay', n: '04', label: 'Timeline Replay' },
  { to: '/safety', n: '05', label: 'Safety Panel' },
  { to: '/chaos', n: '06', label: 'Chaos Console' },
  { to: '/scoreboard', n: '07', label: 'Scoreboard' },
  { to: '/level2', n: '08', label: 'Level 02 Preview', dim: true },
];

export function Layout() {
  const mode = useMode();
  const { reducedMotion, setReducedMotion, speed, setSpeed, currentIncident } = useUi();
  const loc = useLocation();

  const href = (to: string) => (currentIncident && ['/investigate', '/report', '/replay'].includes(to) ? `${to}/${currentIncident}` : to);

  return (
    <div className="flex h-full bg-void text-white">
      <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:left-2 focus:top-2 focus:z-50 focus:rounded focus:bg-orange-500 focus:px-3 focus:py-1 focus:text-black">
        Skip to content
      </a>
      <aside className="hidden w-56 shrink-0 flex-col border-r border-white/5 bg-panel/60 md:flex" aria-label="Primary">
        <div className="flex items-center gap-3 px-5 py-5">
          <div className="relative h-8 w-8">
            <div className="absolute inset-0 rounded-full border-2 border-purple-500 shadow-glow" />
            <div className="absolute inset-[9px] rounded-full bg-orange-500 shadow-glowOrange" />
          </div>
          <div>
            <div className="text-[15px] font-bold tracking-wide">AgentM</div>
            <div className="text-[10px] uppercase tracking-[0.18em] text-white/40">Control Tower</div>
          </div>
        </div>
        <nav className="flex flex-1 flex-col gap-0.5 px-2">
          {NAV.map((item) => (
            <NavLink
              key={item.to}
              to={href(item.to)}
              end={item.end}
              className={({ isActive }) =>
                `group flex items-center gap-3 rounded-lg px-3 py-2 text-sm transition ${
                  isActive || (item.to !== '/' && loc.pathname.startsWith(item.to))
                    ? 'bg-purple-700/30 text-white shadow-[inset_2px_0_0_#ff6200]'
                    : 'text-white/55 hover:bg-white/5 hover:text-white'
                } ${item.dim ? 'opacity-60' : ''}`
              }
            >
              <span className="font-mono text-[10px] text-purple-400">{item.n}</span>
              {item.label}
            </NavLink>
          ))}
        </nav>
        <div className="space-y-2 border-t border-white/5 p-4 text-[11px] text-white/40">
          <div>Hackathon: Self-Healing Platform</div>
          <div>IITM · FedEx SMART Center</div>
        </div>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex flex-wrap items-center gap-3 border-b border-white/5 bg-panel/40 px-4 py-2.5">
          <nav className="flex gap-1 overflow-x-auto md:hidden" aria-label="Primary mobile">
            {NAV.map((i) => (
              <NavLink key={i.to} to={href(i.to)} end={i.end} className="rounded px-2 py-1 text-xs text-white/70 aria-[current=page]:bg-purple-700/40">
                {i.n}
              </NavLink>
            ))}
          </nav>
          <div className="flex-1" />
          {mode.data && (
            <span
              className={`chip ${mode.data === 'mock' ? 'border-orange-500/50 bg-orange-500/10 text-orange-400' : 'border-ok/50 bg-ok/10 text-ok'}`}
              title={mode.data === 'mock' ? 'Simulated platform running in the browser' : 'Connected to the live backend'}
            >
              ● {mode.data === 'mock' ? 'MOCK DATA' : 'LIVE BACKEND'}
            </span>
          )}
          {mode.data === 'mock' && (
            <label className="flex items-center gap-1.5 text-[11px] text-white/50">
              Speed
              <select
                value={speed}
                onChange={(e) => setSpeed(Number(e.target.value))}
                className="rounded border border-white/10 bg-black/40 px-1.5 py-0.5 text-xs text-white"
                aria-label="Mock stream playback speed"
              >
                <option value={0.5}>0.5×</option>
                <option value={1}>1×</option>
                <option value={2}>2×</option>
                <option value={4}>4×</option>
              </select>
            </label>
          )}
          <button
            className="btn !px-2.5 !py-1 text-xs"
            aria-pressed={reducedMotion}
            onClick={() => setReducedMotion(!reducedMotion)}
            title="Switch between the 3D scene and a static 2D view"
          >
            {reducedMotion ? '2D · reduced motion' : '3D · full motion'}
          </button>
          <ReadOnlyBadge />
        </header>
        <ConnectionBanner />
        <main id="main" className="min-h-0 flex-1 overflow-auto" tabIndex={-1}>
          <ErrorBoundary label="this screen" key={loc.pathname}>
            <Suspense fallback={<Spinner label="Loading screen" />}>
              <Outlet />
            </Suspense>
          </ErrorBoundary>
        </main>
      </div>
    </div>
  );
}

