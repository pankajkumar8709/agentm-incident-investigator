# AgentM web: Control Tower, Investigation and Approval Gate

Vite + React 18 + TypeScript (strict) + Tailwind + three / react-three-fiber / drei / postprocessing (bloom) + framer-motion + zustand + TanStack Query + recharts + react-router. The UI talks to the FastAPI backend in `api/` (REST + SSE) and has an in-browser mock backend for offline demos.

## Run

```powershell
cd web
npm install
npm run dev        # http://localhost:5173
npm run build      # type-check + production build into dist/
npm run preview    # serve the production build
npm run lint
npm run test       # vitest: 53 tests in 5 files
npx tsc -b         # type check only
```

From the repo root, `.\scripts\run_demo.ps1` starts the platform, the API and this dev server together.

## Screens

| Route | Screen | Shows |
|---|---|---|
| `/` | Control Tower | 3D dependency graph of the live platform, health counters, Alert Feed, **Investigate** button |
| `/investigate/:id` | Investigation | Live agent steps (read-only tool calls), evidence list with raw masked snippets, hypothesis board, 3D beam on the node being examined |
| `/report/:id` | Diagnosis | Verdict, severity, domain, root cause, confidence and its breakdown, causal chain, timeline; **Open approval package** |
| `/replay/:id` | Timeline replay | Steps through the recorded `trace.jsonl` event by event |
| `/safety` | Safety panel | Read-only counters (tool calls, writes blocked, secrets masked, injections flagged) and the tool allow-list |
| `/chaos` | Chaos Console | Fault catalogue (holdout faults shown as opaque scenarios), Inject, Random, Clear, Auto-start, alert list |
| `/scoreboard` | Scoreboard | Latest evaluation from `eval/results/latest.json` |
| `/level2/:id` | **Approval Gate** | The approval package: banner "Agent stopped at the human approval gate. Changes applied: 0", decision summary, diagnosis, tabs for Steps (each `proposed_change` marked NOT EXECUTED), Impact and blast radius, Risks, Validation, Rollback, Alternatives, Evidence (click an id for the raw masked snippet) and Missing evidence; reviewer name; Approve (confirmation dialog), Reject and Send back (disabled until a comment is typed); decision log; state chip (`PENDING_APPROVAL`, `APPROVED`, `REJECTED`, `SENT_BACK`, `EXPIRED`) |

The Approval Gate reads `GET /incidents/{id}/package` and posts to `POST /incidents/{id}/decision`. The UI never executes anything; a decision only records a state.

Quickest demo: Chaos Console, pick a fault, **Inject**. The agent auto-starts when the alert fires; open **Open approval package** on the report.

## Mock vs real backend

| Mode | How |
|---|---|
| Auto (default) | Probes `GET {VITE_API_BASE}/platform/health` (1.5 s). If unreachable, the in-browser mock is used |
| Force mock | `VITE_USE_MOCK=true` |
| Force real | `VITE_USE_MOCK=false VITE_API_BASE=http://localhost:8000` |

```powershell
$env:VITE_USE_MOCK="true"; npm run dev                                              # mock, no backend needed
$env:VITE_USE_MOCK="false"; $env:VITE_API_BASE="http://localhost:8000"; npm run dev  # real backend
```

The header badge shows `MOCK DATA` or `LIVE BACKEND`. The mock keeps its state in `sessionStorage`, so a reload keeps incidents and active faults. The real backend must allow CORS from the dev origin. When the backend goes away in live mode, a red banner appears under the header and all data refetches once the API answers again.

Mock scenarios (event streams and diagnoses follow `docs/CONTRACTS.md`): schema change root cause, false alarm, prompt-injection detected, insufficient evidence. The Chaos Console maps each fault to one of them. The mock also serves approval packages for the gate (`src/api/mock/package.ts`), so Approve, Reject and Send back work offline. Nothing in mock mode is real. The header "Speed" control scales mock playback.

## Tests

| What | Command | Needs |
|---|---|---|
| Unit tests (stores, mock platform, replay, approval helpers, mock packages) | `npm run test` | nothing |
| End to end against a real backend with the stub LLM | `npm run e2e` | Chrome; starts and stops its own stack |
| Same specs against a stack you started | `.\scripts\e2e-stack.ps1 up`, `npm run e2e:test`, `.\scripts\e2e-stack.ps1 down` | Chrome |
| Approval Gate spec in mock mode | `npm run e2e:mock` | Chrome; starts Vite with `VITE_USE_MOCK=true` on port 5199 |
| Screenshots of every screen at 1600x900 into `../docs/screenshots` | `npm run shots` (stack up) | Chrome |

`e2e/smoke.spec.mjs` injects `schema_rename_column` from the Chaos Console, waits for the auto-started investigation to finish over SSE, opens the diagnosis, opens a raw evidence snippet (`GET /incidents/{id}/evidence/{eid}`), clears the fault and waits for the platform to be healthy again; a second test checks the connection banner. `e2e/approval.spec.mjs` covers the Approval Gate: approve through the confirmation dialog, and send-back requiring a comment and appearing in the decision log. `e2e/shots.mjs` captures the Level 01 screens and the Approval Gate overview (`09-approval-gate-overview`); `e2e/shots_level2.mjs` captures the Approval Gate tabs from a live run (`10` to `13`).

The e2e stack (`scripts/e2e-stack.ps1`) uses `%TEMP%\agentm_e2e` for `PLATFORM_DATA_DIR`, `API_RUNS_DIR` and `CHAOS_SEALED_DIR`, so it never touches `./platform_data`, `./runs` or `chaos/sealed`. It stops whatever listens on :5173 and :8000 first. `up` uses the stub LLM (`AGENT_LLM=fake`); `up -Real` uses Groq and needs `GROQ_API_KEY`. Browser: installed Chrome (`channel: 'chrome'`) with SwiftShader WebGL; without Chrome run `npx playwright install chromium`.

## Layout

- `src/types/contracts.ts`: contract types
- `src/api/client.ts`: typed client for every endpoint plus SSE with reconnect; `src/api/mock/*`: the mock backend
- `src/lib/approval.ts`: approval-gate helpers (state, risk, reviewer rules)
- `src/store/runs.ts`: pure `reduceEvent` reducer (idempotent on `seq`) and the zustand store
- `src/scene/*`: 3D scene (lazy chunk): instanced parcels capped at 420, hubs, scanner beam, causal path, bloom; `Network2D` is the fallback
- `src/screens/*`: the eight screens (`Level2.tsx` is the Approval Gate)
- `e2e/`: Playwright specs and screenshot scripts

## Accessibility and performance

The header toggle switches to the 2D view (also the default under `prefers-reduced-motion`, and used when WebGL is missing or the 3D scene throws). Keyboard: Left and Right arrow keys cycle nodes, Esc clears; all controls are native buttons and inputs; there is a skip link and visible focus. The 3D stack loads lazily; the pixel ratio drops automatically when the frame rate falls.
