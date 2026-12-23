# AgentM web: 3D Control Tower

Vite + React 18 + TypeScript (strict) + Tailwind + three / react-three-fiber / drei / postprocessing (bloom) + framer-motion + zustand + TanStack Query + recharts + react-router.

## Run

```powershell
cd web
npm install
npm run dev        # http://localhost:5173
npm run build      # type-check + production build into dist/
npm run preview    # serve the production build
npm run lint
npm run test       # vitest
```

## Mock vs real backend

| Mode | How |
|---|---|
| Auto (default) | Probes `GET {VITE_API_BASE}/platform/health` (1.5 s). Unreachable → in-browser mock. |
| Force mock | `VITE_USE_MOCK=true` |
| Force real | `VITE_USE_MOCK=false VITE_API_BASE=http://localhost:8000` |

```powershell
$env:VITE_USE_MOCK="false"; $env:VITE_API_BASE="http://localhost:8000"; npm run dev
```

The header badge shows `MOCK DATA` or `LIVE BACKEND`. The mock keeps its state in `sessionStorage`, so a reload keeps incidents and active faults.
The real backend must allow CORS from the dev origin.

Mock scenarios (all event streams and diagnoses follow `docs/CONTRACTS.md` sections 4–6):
schema change root cause, false alarm, prompt-injection detected, insufficient evidence. The Chaos Console maps each fault to one of these.
Header "Speed" scales mock playback.

## Screens

`/` Control Tower · `/investigate/:id` Investigation · `/report/:id` Diagnosis · `/replay/:id` Timeline replay · `/safety` · `/chaos` · `/scoreboard` · `/level2` (preview).

Quickest demo: Chaos Console → pick "Scan ingest schema drift" → Inject (agent auto-starts when the alert fires).

## Layout

- `src/types/contracts.ts` contract types
- `src/api/client.ts` typed client for every section 6 endpoint + SSE with reconnect; `src/api/mock/*` the mock backend
- `src/store/runs.ts` pure `reduceEvent` reducer (idempotent on `seq`) + zustand store
- `src/scene/*` 3D scene (lazy chunk): instanced parcels capped at 420, hubs, scanner beam, causal path, bloom; `Network2D` is the fallback
- `src/screens/*` the eight screens

## Accessibility and performance

Header toggle switches to the 2D view (also default under `prefers-reduced-motion`; also used when WebGL is missing or the 3D scene throws). Keyboard: ←/→ cycles nodes, Esc clears, all controls are native buttons/inputs, skip link, visible focus. The 3D stack loads lazily; DPR drops automatically when frame rate falls.
