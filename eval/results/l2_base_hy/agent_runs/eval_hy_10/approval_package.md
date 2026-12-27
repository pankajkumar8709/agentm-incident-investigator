# Approval package pkg_eval_hy_10_1

## Decision needed

No change is proposed (kind: investigate_further). The decision is whether to accept this read-only follow-up plan. Incident `eval_hy_10`. Risk tier: **low**. Required approver role: **on-call engineer**. Expires at 2026-12-26T13:49:57Z (current state: PENDING_APPROVAL).

**Agent stopped at the human approval gate. Changes applied: 0.**

## Diagnosis

- Verdict: `real_incident`
- Domain / severity: `data_pipeline` / `medium`
- Root cause: A holiday gifting week forecast increased the volume of source shipment records, so the ingest_shipments pipeline ingested a larger batch, raising raw.shipments row count from ~380 to 601 rows.
- Component: `ingest_shipments (upstream of raw.shipments)`
- Confidence: 0.49 (independent_sources=1.0, directness=0.7, no_unresolved_contradictions=0.533, alternatives_ruled_out=0.3, timeline_fit=1.0, cause_timing=1.0, domain_agreement=0.667, llm_self_assessment=0.62, trigger_mechanism_provenance=0.4, telemetry_coverage=1.0, gating_factor=1.0, note=credit for no contradictions, timeline fit, cause timing, domain agreement and self-assessment is scaled by min(1, sources+directness))
- Affected components: raw.shipments, ingest_shipments

Causal chain:

1. Ticket OPS-HOL recorded a holiday gifting week forecast predicting +35‑45% shipments (ev_013). (evidence: ev_013)
2. The ingest_shipments task read a larger source batch and loaded it into raw.shipments (data_pipeline mechanism). (evidence: ev_012)
3. raw.shipments row count reached 601 rows, 57% above the previous cycle (ev_016, ev_002). (evidence: ev_016, ev_002)
4. Row‑count anomaly monitor fired an alert (alr_0001). (evidence: ev_002)

Timeline:

- `2026-12-25T10:33:35Z` code commit adjusting DAG timeout (no impact on row count) (ev_006)
- `2026-12-25T15:45:31Z` WARN duplicate recipient record logged (ev_005) – unrelated to overall row‑count jump (ev_005)
- `2026-12-25T16:15:39Z` start of monitoring window for row‑count metric (ev_002)
- `2026-12-25T16:45:39Z` row‑count anomaly alert emitted (ev_002)

## Evidence supporting the proposal

| id | tool | source | retrieved_at | summary | raw_ref |
|---|---|---|---|---|---|
| ev_013 | search_tickets | tickets/tickets.jsonl | 2026-12-25T13:49:27.117Z | 2 tickets: Planned maintenance window; OPS-HOL: holiday gifting week volume forecast | evidence/ev_013.json |
| ev_012 | get_lineage | lineage.json | 2026-12-25T13:49:26.762Z | raw.shipments: upstream=['ingest_shipments'] downstream=['staging.shipments', 'marts.delivery_sla', 'marts.revenue_daily'] | evidence/ev_012.json |
| ev_016 | run_sql_select | duckdb:raw.shipments | 2026-12-25T13:49:32.456Z | 1 rows, columns ['row_count']; [[601]] | evidence/ev_016.json |
| ev_002 | compare_baseline | metrics/metrics.jsonl | 2026-12-25T13:49:26.183Z | table_row_count: window peak 601 vs baseline mean 328.5 (sd 20.6), z=13.26; abnormal; similar to 24h earlier: False | evidence/ev_002.json |
| ev_006 | git_log | git:repos/code | 2026-12-25T13:49:26.362Z | 5 commits in code: 7a454559 2026-12-25T10:33:35 dag: back to 120s timeout [pipeline/dag.py]; 31c1f26e 2026-12-22T09:53:35 dag: bump task timeout while debugging slow runs [pipeline/dag.py]; 6154166d 2026-12-19T11:01:35 schema.yml: hub_id is required, restore not_null [models/schema.yml]; bbd5277c 20 | evidence/ev_006.json |
| ev_005 | query_logs | logs/*.jsonl | 2026-12-25T13:49:26.263Z | 1 log lines matched (levels {'WARN': 1}); 15:45:31 WARN source_gen/None: Duplicate recipient record: [MASKED:EMAIL] / [MASKED:PHONE] | evidence/ev_005.json |
| ev_003 | get_pipeline_runs | state/orchestrator.db | 2026-12-25T13:49:26.222Z | task_runs states {'success': 90}; non-success: none | evidence/ev_003.json |
| ev_011 | get_service_status | cloud/service_status.json+quotas.jsonl | 2026-12-25T13:49:26.748Z | service_status: {"services": {"bigquery": {"status": "OK", "since": "2026-12-25T13:54:31.892Z", "message": "", "history": [{"ts": "2026-12-25T13:54:31.892Z", "status": "OK"}]}, "storage": {"status": "OK", "since": "2026-12-25T13:54:31.892Z", "message": "", "history": [{"ts": "2026-12-25T13:54:31.892 | evidence/ev_011.json |
| ev_014 | search_past_incidents | kb/past_incidents.jsonl | 2026-12-25T13:49:27.139Z | 4 similar past incidents: Holiday gifting week volume alert on raw.shipments; New nullable column broke strict INSERT; Ingestion skipped batch files | evidence/ev_014.json |
| diagnosis.affected_components |  |  |  | cited but not present in the diagnosis evidence |  |

## Proposed steps

**No change is proposed.** Evidence does not support a remediation yet (root-cause confidence 0.49 is below the recommendation threshold 0.55). Gather the missing evidence below with read-only checks first.

Next read-only steps:

- see missing evidence below

Preconditions:

- Run the read-only checks listed under missing_evidence and re-run the investigation.

## Impact and blast radius

- Affected components: raw.shipments, ingest_shipments
- Upstream: ingest_shipments
- Downstream: staging.shipments, marts.delivery_sla, marts.revenue_daily
- Blast radius of the change: n/a
- User-visible effect: n/a
- Urgency: medium
- Cost of inaction: n/a
- Computed from: lineage, diagnosis.affected_components

## Risks

Overall risk tier: **low**. Reversibility: **reversible**.

| id | description | likelihood | severity | mitigation |
|---|---|---|---|---|
| _none listed_ | | | | |

## Validation plan

Pre-checks:

- none

Post-checks:

- none

Success criteria:

- none

Observation window: 30 minutes

## Rollback plan

- Reversibility: reversible
- Estimated time: unknown minutes
- Data side effects: none stated

Trigger conditions:

- none

Steps:

- none

## Alternatives considered

- Propose a fix from the leading hypothesis. Not chosen because: The hypothesis is not confirmed by retrieved artifacts; a guessed fix could mask the true cause.

## What happens if declined or ignored

Nothing changes. The incident stays as diagnosed and the open questions below remain unanswered.

## Missing evidence

- direct measurement of source batch row count before ingest (e.g., storage file manifest)
- ingest_shipments run logs showing number of records processed
- explanation for contradicting evidence: ev_014
- trigger not evidenced: no retrieved diff, audit event or log line shows the change/event named as the first cause (and it has no timestamp)
- checks to rule out alternative hypotheses ['h2', 'h3', 'h4', 'h5', 'h6']
- root-cause confidence 0.49 is below the recommendation threshold 0.55
- earliest failed task run with error text
- timeline showing the first failure precedes the alert

## Approval record

- State: **PENDING_APPROVAL**
- Package: `pkg_eval_hy_10_1`
- Created: 2026-12-25T13:49:57Z; expires: 2026-12-26T13:49:57Z
- Content SHA-256: `d09c82cce16f4f3132d688435246c0d09a8c6ab8419cb217f05df15dfa464097`
- Applied changes: 0

Decision log:

- no decision yet

How to decide: `POST /incidents/eval_hy_10/decision` with `{"decision": "approve" | "reject" | "send_back", "reviewer": "<name>", "comment": "<text>"}`. A comment is required to reject or send back. Deciding only records the decision; AgentM never applies the change.
