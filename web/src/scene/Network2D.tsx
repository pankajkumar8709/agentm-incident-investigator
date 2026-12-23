import { useMemo } from 'react';
import { computeLayout } from './layout';
import { STATUS_HEX, type SceneProps } from './theme';

/** Static, accessible 2D rendering of the same network. Used for reduced motion and when WebGL fails. */
export function Network2D({ topology, health, scannerNode, markers, chain, selected, onSelect, compact }: SceneProps) {
  const layout = useMemo(() => computeLayout(topology), [topology]);
  const chainSet = useMemo(() => {
    const s = new Set<string>();
    if (chain) for (let i = 0; i < chain.length - 1; i++) s.add(`${chain[i]}>${chain[i + 1]}`);
    return s;
  }, [chain]);

  return (
    <svg viewBox="-14.5 -8 29 18.5" className="h-full w-full" role="img" aria-label="Network of platform components with health status">
      <defs>
        <radialGradient id="n2d-bg" cx="50%" cy="50%" r="60%">
          <stop offset="0%" stopColor="#1a1030" />
          <stop offset="100%" stopColor="#07060d" />
        </radialGradient>
      </defs>
      <rect x="-14.5" y="-8" width="29" height="18.5" fill="url(#n2d-bg)" />
      {topology.edges.map((e) => {
        const a = layout[e.from];
        const b = layout[e.to];
        if (!a || !b) return null;
        const bad = health[e.from] === 'failing' || health[e.to] === 'failing';
        const onChain = chainSet.has(`${e.from}>${e.to}`);
        return (
          <line
            key={`${e.from}>${e.to}`}
            x1={a[0]}
            y1={a[2]}
            x2={b[0]}
            y2={b[2]}
            stroke={onChain ? '#ff6200' : bad ? '#ff3b5c' : e.kind === 'data' ? '#6a22d6' : '#3a2370'}
            strokeWidth={onChain ? 0.16 : 0.07}
            strokeDasharray={e.kind === 'dependency' ? '0.25 0.2' : undefined}
            opacity={0.9}
          />
        );
      })}
      {topology.nodes.map((n) => {
        const p = layout[n.id];
        const st = health[n.id] ?? n.status;
        const color = STATUS_HEX[st];
        const isSel = selected === n.id;
        return (
          <g
            key={n.id}
            transform={`translate(${p[0]} ${p[2]})`}
            tabIndex={0}
            role="button"
            aria-label={`${n.label}, ${st}${markers?.[n.id] ? `, ${markers[n.id]} scans` : ''}`}
            aria-pressed={isSel}
            onClick={() => onSelect?.(isSel ? null : n.id)}
            onKeyDown={(e) => {
              if (e.key === 'Enter' || e.key === ' ') {
                e.preventDefault();
                onSelect?.(isSel ? null : n.id);
              }
            }}
            style={{ cursor: 'pointer', outline: 'none' }}
            className="focus-visible:[&>circle:first-child]:stroke-white"
          >
            <circle r={0.85} fill="#120a24" stroke={isSel ? '#ffffff' : color} strokeWidth={isSel ? 0.14 : 0.1} />
            <circle r={0.32} fill={color} />
            {scannerNode === n.id && <circle r={1.25} fill="none" stroke="#ff8a3d" strokeWidth={0.1} strokeDasharray="0.3 0.2" />}
            {!!markers?.[n.id] && (
              <text y={-1.1} textAnchor="middle" fontSize={0.55} fill="#ff8a3d">
                ◆{markers[n.id]}
              </text>
            )}
            {!compact && (
              <text y={1.55} textAnchor="middle" fontSize={0.5} fill="#cbbfe6" fontFamily="Consolas, monospace">
                {n.label}
              </text>
            )}
          </g>
        );
      })}
    </svg>
  );
}
