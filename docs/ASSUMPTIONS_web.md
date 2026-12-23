# Web assumptions (owner: web)

Contract gaps filled with the smallest assumption. None change an existing contract field.

1. `tool_result` payload is not defined. Assumed `{tool?, ok, summary, source, raw_ref, truncated?}` (ToolResult without `data`). Reducer pairs it with the latest unresolved `tool_called`.
2. `run_started` payload is assumed to carry `alert_id`. If absent, the UI gets the alert from `diagnosis.alert_id` once available, and the scanner falls back to the first/default node.
3. Which platform node a tool call targets is not in the contract. The scanner beam resolves it heuristically from tool args (node ids, `stg_*`/`mart_*` task names, `partner_api`), then per-tool defaults (`get_iam_events` → `cloud.iam`), then the alert's node (`labels.table` / `labels.task`).
4. Raw snippet for an evidence item: RESOLVED in integration. The UI calls `GET /incidents/{id}/evidence/{evidence_id}` (see ASSUMPTIONS_api.md item 11) and shows `snippet` (masked, max 4000 chars, "truncated" note). The mock derives the same shape from its trace rows.
5. `POST /chaos/clear` body: the contract gives none. The Chaos Console sends `{}`; the API clears every fault it injected (ASSUMPTIONS_api.md item 12).
6. `POST /chaos/inject` returns `incident_id` (chaos' sealed id, e.g. `inc_004`) plus `alert_ids`; the agent run needs an `alert_id` and gets its own id (`inc_0001`). With auto-start on (default), the UI runs `POST /incidents/run` on `alert_ids[0]` right away; if the API returns no alert ids it waits for a new alert in `GET /alerts`.
7. `GET /eval/results`: shapes of `sets.<name>` and `per_class` are open. Accepted: `sets.X = {n, <numeric metrics…>}`; `per_class = {cls: number}` or `{cls: {acc|accuracy, n?}}`. Unknown numeric fields are displayed.
8. `GET /incidents/{id}/usage` and `/trace` are typed as free-form JSON.
9. SSE: frames are plain `data: <json>` (default `message` event). The client closes on `diagnosis_ready`/`run_failed` and reconnects with backoff otherwise. Replayed events after reconnect are dropped by `seq`. No `Last-Event-ID` is sent.
10. Timeline replay: incident timeline frames come from `diagnosis.timeline`; per-node health during replay is derived (root degrades, fails, downstream spreads) because no historical health endpoint exists. Agent frames replay the stored `AgentEvent`s.
11. Level 02 screen is a local simulation; it never calls the API.
12. Fault catalogue/titles in the mock are invented; holdout titles are generic.
13. Added dependency not in the brief: `react-router-dom` (required for the router).
14. With auto mode, the browser console shows one `ERR_CONNECTION_REFUSED` for the probe to `:8000` when the backend is down. Set `VITE_USE_MOCK=true` to avoid it.

## Integration phase (real backend)
15. Connection banner (live mode only): `GET /platform/health` every 2 s with a 5 s timeout. Two failed probes in a row show a red banner (`API unreachable` or, on 503, `platform not running`); the first successful probe hides it and invalidates every query, so screens refetch without a reload. Two probes are required because the software-rendered 3D scene can delay timers.
16. Alert feed is sorted newest first (the API returns alerts in file order).
17. Diagnosis causal path on the 3D scene: if the alert sits on the root-cause node itself (common for a failed ingest task), the path runs from the root to the farthest `affected_components` node instead of being empty.
18. Confidence breakdown in the report shows only numeric factors (the agent also stores `weights`, `note`, lists, which rendered as `NaN%`).
19. Scoreboard: count metrics (`n_*`, tokens, calls, violations, errors, cost) are shown as numbers; only ratios are shown as percentages (`n_false_alarm: 1` used to read `100.0%`).
20. React Router v7 future flags are enabled to silence the console warnings. The remaining console warnings under headless Chrome are SwiftShader `GPU stall due to ReadPixels` driver messages; they do not occur with a hardware GPU.