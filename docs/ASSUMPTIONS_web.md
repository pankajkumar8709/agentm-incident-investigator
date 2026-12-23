# Web assumptions (owner: web)

Contract gaps filled with the smallest assumption. None change an existing contract field.

1. `tool_result` payload is not defined. Assumed `{tool?, ok, summary, source, raw_ref, truncated?}` (ToolResult without `data`). Reducer pairs it with the latest unresolved `tool_called`.
2. `run_started` payload is assumed to carry `alert_id`. If absent, the UI gets the alert from `diagnosis.alert_id` once available, and the scanner falls back to the first/default node.
3. Which platform node a tool call targets is not in the contract. The scanner beam resolves it heuristically from tool args (node ids, `stg_*`/`mart_*` task names, `partner_api`), then per-tool defaults (`get_iam_events` → `cloud.iam`), then the alert's node (`labels.table` / `labels.task`).
4. Raw snippet for an evidence item: no endpoint exists. The UI reads `GET /incidents/{id}/trace` and looks for a row whose `raw_ref` equals the evidence `raw_ref`, using the first of `snippet|raw|output|data|result`. Otherwise it shows "not available" and the ref. Suggest the integration phase adds this to trace rows or adds `GET /incidents/{id}/evidence/{eid}`.
5. `POST /chaos/clear` body: the contract gives none. The client sends `{}` (clear all) or `{"incident_id": "..."}`.
6. `POST /chaos/inject` returns `incident_id`, but the agent run needs an `alert_id`. The UI waits for a new alert in `GET /alerts` after injection and calls `POST /incidents/run` (auto-start checkbox, default on).
7. `GET /eval/results`: shapes of `sets.<name>` and `per_class` are open. Accepted: `sets.X = {n, <numeric metrics…>}`; `per_class = {cls: number}` or `{cls: {acc|accuracy, n?}}`. Unknown numeric fields are displayed.
8. `GET /incidents/{id}/usage` and `/trace` are typed as free-form JSON.
9. SSE: frames are plain `data: <json>` (default `message` event). The client closes on `diagnosis_ready`/`run_failed` and reconnects with backoff otherwise. Replayed events after reconnect are dropped by `seq`. No `Last-Event-ID` is sent.
10. Timeline replay: incident timeline frames come from `diagnosis.timeline`; per-node health during replay is derived (root degrades, fails, downstream spreads) because no historical health endpoint exists. Agent frames replay the stored `AgentEvent`s.
11. Level 02 screen is a local simulation; it never calls the API.
12. Fault catalogue/titles in the mock are invented; holdout titles are generic.
13. Added dependency not in the brief: `react-router-dom` (required for the router).
14. With auto mode, the browser console shows one `ERR_CONNECTION_REFUSED` for the probe to `:8000` when the backend is down. Set `VITE_USE_MOCK=true` to avoid it.
