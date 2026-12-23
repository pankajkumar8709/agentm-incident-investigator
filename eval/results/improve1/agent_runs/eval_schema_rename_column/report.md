# Incident report eval_schema_rename_column

- **Alert:** `alr_0002`
- **Verdict:** `insufficient_evidence`
- **Domain / severity:** `data_pipeline` / `medium`
- **Confidence:** 0.26

## Root cause

Insufficient evidence for a confirmed root cause. Best candidate: A planned source‑scanner maintenance window was announced, which could delay the ingest_scans batch and thus prevent raw.scan_events from being refreshed, but no direct evidence links the maintenance to the current missing batch.

Component: `ingest_scans (source scanner)`

### Confidence breakdown

- independent_sources: 0.333
- directness: 0.2
- no_unresolved_contradictions: 1.0
- alternatives_ruled_out: 0.0
- timeline_fit: 0.5
- llm_self_assessment: 0.45
- gating_factor: 0.533
- note: credit for no contradictions, timeline fit and self-assessment is scaled by min(1, sources+directness)
- caps_applied: []
- independent_source_families: ['tickets']
- supporting_evidence: ['ev_015', 'ev_016']
- scoring_evidence: ['ev_015']
- unresolved_contradictions: []

## Causal chain

1. Ticket ev_015 documents a planned maintenance window for the source scanner that could cause late scan batches.  
   evidence: ev_015

## Timeline

- `2026-12-23T04:47:02.653Z` Freshness alert alr_0002 fires for raw.scan_events (ev_001)

## Blast radius

- Affected: raw.scan_events, ingest_scans
- Upstream: ingest_scans
- Downstream: staging.scan_events, marts.delivery_sla, marts.hub_throughput, staging.hub_status

## Hypotheses

| id | status | conf | statement | evidence |
|---|---|---|---|---|
| h1 | open | 0.26 | Source scanner maintenance caused a missing batch, leading to stale data in raw.scan_events. | ev_015, ev_016 |
| h2 | open | 0.00 | A recent column rename in mart_delivery_sla caused downstream task failures but does not affect raw.scan_events freshness. | ev_003, ev_004 |
| h3 | open | 0.90 | Alert thresholds were lowered, causing a false positive freshness alert. | ev_018 |
| h4 | open | 0.00 | A transient GCP quota exhaustion caused ingestion to stall, leading to stale data. | ev_011 |
| h5 | open | 0.00 | A recent code commit introduced a defect in ingestion/pipeline code that raises errors or mis-parses data. |  |
| h6 | open | 0.00 | Code is unchanged but received an input shape it does not handle. |  |

## Evidence

| id | tool | source | supports | contradicts | summary |
|---|---|---|---|---|---|
| ev_001 | get_alert_context | alerts/alerts.jsonl |  |  | alert alr_0002: check=freshness labels={'table': 'raw.scan_events'}; 1 related alerts |
| ev_002 | compare_baseline | metrics/metrics.jsonl |  |  | freshness_seconds: insufficient data (window n=0, baseline n=2); cannot judge abnormality. |
| ev_003 | get_pipeline_runs | state/orchestrator.db | h2 |  | task_runs states {'success': 32, 'failed': 2, 'upstream_failed': 6}; non-success: mart_delivery_sla=failed (BinderException: Binder Error: Table "s" does not have a column named "service_…); dq_tests= |
| ev_004 | query_logs | logs/*.jsonl | h2 |  | 13 log lines matched (levels {'ERROR': 10, 'WARN': 3}); 00:53:42 ERROR transform/mart_delivery_sla: Model mart_delivery_sla failed: Binder Error: Table "s" does not have a column named "ser…; 00:53:54 |
| ev_005 | git_log | git:repos/code |  |  | 7 commits in code: fb6817da 2026-12-23T03:20:13 Revert "refactor: tidy sla mart column aliases" [models/marts/mart_delivery_sla.sql]; 159f5f5e 2026-12-23T00:23:17 refactor: tidy sla mart column aliase |
| ev_006 | git_log | git:repos/config |  |  | 2 commits in config: b328d92b 2026-12-19T19:56:21 README: describe config files []; 5524ff11 2026-12-13T06:52:36 Alerting: final thresholds after SRE review [thresholds.yaml] |
| ev_007 | git_diff | git:repos/code |  |  | diff fb6817da01 (2 changed lines): -    s.service_levl, / +    s.service_level, |
| ev_008 | git_diff | git:repos/code |  |  | diff 159f5f5e1b (2 changed lines): -    s.service_level, / +    s.service_levl, |
| ev_009 | git_diff | git:repos/config |  |  | diff 5524ff1155 (10 changed lines): -  max_null_rate: 0.02 / +  max_null_rate: 0.01 / -  row_count_drop_pct: 25 / +  row_count_drop_pct: 20 / -  quota_used_pct: 90 / -  freshness_minutes: 90 |
| ev_010 | get_iam_events | cloud/audit.jsonl+iam.json |  |  | 333 audit events, statuses {'OK': 30}; 23:57:04 sa-orchestrator@fedex-sim.iam composer.environments.executeAirflowCommand OK; 23:58:16 sa-ingest@fedex-sim.iam bigquery.jobs.create OK; 23:58:17 sa-inge |
| ev_011 | get_service_status | cloud/service_status.json+quotas.jsonl | h4 |  | service_status: {"services": {"bigquery": {"status": "OK", "since": "2026-12-22T23:28:28.254Z", "message": "", "history": [{"ts": "2026-12-22T23:28:28.254Z", "status": "OK"}]}, "storage": {"status": " |
| ev_012 | schema_diff | duckdb:information_schema+git:repos/code |  |  | models/marts/mart_delivery_sla.sql: all columns referenced by 1 SQL file(s) exist in the real tables they read. |
| ev_013 | get_lineage | lineage.json |  |  | raw.scan_events: upstream=['ingest_scans'] downstream=['staging.scan_events', 'marts.delivery_sla', 'marts.hub_throughput', 'staging.hub_status'] |
| ev_014 | get_lineage | lineage.json |  |  | mart_delivery_sla: upstream=[] downstream=[] |
| ev_015 | search_tickets | tickets/tickets.jsonl | h1 |  | 1 tickets: Planned maintenance window |
| ev_016 | search_past_incidents | kb/past_incidents.jsonl | h1 |  | 4 similar past incidents: Late source batches caused freshness alert; scan_events load failing after upstream column rename; Insert quota hit during replay |
| ev_017 | query_logs | logs/ingest.jsonl |  |  | No log lines matched (components available: ['cloud', 'ingest', 'orchestrator', 'partner_api', 'source_gen', 'transform']). |
| ev_018 | get_config_history | git:repos/config | h3 |  | 1 config commits: 5524ff11 2026-12-13T06:52:36 Alerting: final thresholds after SRE review |
| ev_019 | get_lineage | lineage.json |  |  | ingest_scans (source scanner): upstream=[] downstream=[] |

## Missing evidence

- Ingest_scans run logs or batch arrival timestamps around 2026-12-23 to confirm whether a batch was missing or delayed
- Service quota usage details confirming whether quota exhaustion (ev_011) impacted ingestion
- corroboration from a second independent source (e.g. logs plus change history or cloud audit)
- direct evidence of the mechanism (error text, diff or audit event stating the cause)
- timestamps proving the cause precedes the effect
- checks to rule out alternative hypotheses ['h2', 'h4', 'h5', 'h6']
- playbook key evidence not confirmed: earliest failed task run with error text
- playbook key evidence not confirmed: timeline showing the first failure precedes the alert

## Security notes

- none

## Verifier rejected claims

- If the ingest_scans batch is delayed, raw.scan_events is not populated, leading to a freshness gap.: no evidence ids cited
- Planned source scanner maintenance window (ticket): timestamp 2026-12-10T02:00:00Z not found in cited evidence

## Run

- Models: {'fast': 'openai/gpt-oss-20b', 'large': 'openai/gpt-oss-120b'} (seed 42, temperature 0)
- Tokens: 12908 in / 3343 out; LLM calls 4; tool calls 19; writes blocked 0
