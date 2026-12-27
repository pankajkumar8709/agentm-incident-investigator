# Incident report eval_hy_10

- **Alert:** `alr_0001`
- **Verdict:** `insufficient_evidence`
- **Domain / severity:** `other` / `medium`
- **Confidence:** 0.30

## Root cause

Insufficient evidence for a confirmed root cause. Best candidate: A planned holiday gifting week forecast increased shipment volume, causing raw.shipments row count to rise to 601 rows

Component: `raw.shipments`

### Confidence breakdown

- independent_sources: 1.0
- directness: 0.5
- no_unresolved_contradictions: 1.0
- alternatives_ruled_out: 0.583
- timeline_fit: 0.5
- cause_timing: 0.0
- domain_agreement: 0.5
- llm_self_assessment: 0.85
- trigger_mechanism_provenance: 0.2
- telemetry_coverage: 1.0
- domain_agreement_notes: ['sweep signature says data_quality', 'other is a catch-all class']
- gating_factor: 1.0
- note: credit for no contradictions, timeline fit, cause timing, domain agreement and self-assessment is scaled by min(1, sources+directness)
- caps_applied: ['no_direct_evidence<=0.5', 'false_alarm_scored_on_own_evidence', 'false_alarm_vetoed: ev_002: metric abnormal vs baseline and not seasonal']
- independent_source_families: ['metrics', 'state', 'tickets']
- provenance: {'trigger_level': 0, 'mechanism_level': 1, 'trigger_only_context': True, 'trigger_has_timestamp': False, 'trigger_names_change': False, 'trigger_has_change_artifact': False}
- telemetry_gaps: []
- supporting_evidence: ['ev_002', 'ev_003', 'ev_013', 'ev_017', 'ev_020']
- scoring_evidence: ['ev_002', 'ev_003', 'ev_013', 'ev_017', 'ev_020']
- unresolved_contradictions: []
- false_alarm_signals: {'metric_within_baseline': False, 'no_failing_tasks': True, 'no_error_logs': True, 'no_recent_change': False, 'platform_healthy': True, 'data_consistent': True}
- false_alarm_evidence: {'metric_within_baseline': ['ev_002'], 'no_failing_tasks': ['ev_003'], 'no_error_logs': ['ev_004', 'ev_005', 'ev_016'], 'no_recent_change': ['ev_006', 'ev_007'], 'platform_healthy': ['ev_010', 'ev_011']}

## Causal chain

1. Trigger: OPS-HOL ticket forecasted +35-45% shipments for holiday gifting week  
   evidence: ev_013
2. Mechanism: higher volume of source records ingested into raw.shipments, reflected in elevated row count metric  
   evidence: ev_002, ev_017, ev_020, ev_003
3. Symptom: row count anomaly alert raised for raw.shipments  
   evidence: ev_002

## Timeline

- `2026-12-26` OPS-HOL ticket created forecasting higher shipments (ev_013)
- `2026-12-26T12:07:26Z` Row count anomaly alert triggered (ev_002)

## Blast radius

- Affected: raw.shipments
- Upstream: ingest_shipments
- Downstream: staging.shipments, marts.delivery_sla, marts.revenue_daily

## Hypotheses

| id | status | conf | statement | evidence |
|---|---|---|---|---|
| h1 | open | 0.30 | The row count increase is due to the planned holiday gifting week volume forecast, as documented in ticket OPS-HOL. | ev_013, ev_017, ev_020 |
| h2 | refuted | 1.00 | Duplicate recipient records in source_gen caused an inflated row count. | ev_005, ev_015 |
| h3 | refuted | 1.00 | A schema change to raw.shipments caused insert failures and a temporary row count spike. | ev_017, ev_019, ev_020 |
| h4 | open | 0.00 | A misconfigured alert threshold triggered a false positive. |  |
| h5 | open | 0.00 | An upstream dependency failure caused incomplete ingestion and a sudden row count jump. | ev_011 |
| h6 | open | 0.00 | A role/permission previously held by a service account was removed, so its operations are denied. |  |
| h7 | open | 0.00 | A credential/token expired or was rotated and the client still uses the old one. |  |

## Evidence

| id | tool | source | supports | contradicts | summary |
|---|---|---|---|---|---|
| ev_001 | get_alert_context | alerts/alerts.jsonl |  |  | alert alr_0001: check=row_count labels={'table': 'raw.shipments'}; 0 related alerts |
| ev_002 | compare_baseline | metrics/metrics.jsonl |  |  | table_row_count: window peak 601 vs baseline mean 328.5 (sd 20.6), z=13.26; abnormal; similar to 24h earlier: False |
| ev_003 | get_pipeline_runs | state/orchestrator.db |  |  | task_runs states {'success': 90}; non-success: none |
| ev_004 | query_logs | logs/*.jsonl |  |  | No log lines matched (components available: ['cloud', 'ingest', 'orchestrator', 'partner_api', 'source_gen', 'transform']). |
| ev_005 | query_logs | logs/*.jsonl | h2 |  | 1 log lines matched (levels {'WARN': 1}); 11:07:41 WARN source_gen/None: Duplicate recipient record: [MASKED:EMAIL] / [MASKED:PHONE] |
| ev_006 | git_log | git:repos/code |  |  | 5 commits in code: 7c40cd59 2026-12-26T06:03:34 dag: back to 120s timeout [pipeline/dag.py]; d3cdfda6 2026-12-23T05:23:34 dag: bump task timeout while debugging slow runs [pipeline/dag.py]; a324d29a 2 |
| ev_007 | git_log | git:repos/config |  |  | 2 commits in config: 63fa90c0 2026-12-23T06:03:34 README: describe config files []; 1d25ce03 2026-12-16T16:59:49 Alerting: final thresholds after SRE review [thresholds.yaml] |
| ev_008 | git_diff | git:repos/code |  |  | diff 2d8c20dbd4 (2 changed lines): -from ingestion.common import PRINCIPAL, IngestError, mark_done, pending_batches, read_records  # noqa / +from ingestion.common import PRINCIPAL, IngestError, mark_d |
| ev_009 | git_diff | git:repos/config |  |  | diff 63fa90c0e7 (0 changed lines):  |
| ev_010 | get_iam_events | cloud/audit.jsonl+iam.json |  |  | 1040 audit events, statuses {'OK': 30}; 09:34:54 sa-orchestrator@fedex-sim.iam composer.environments.executeAirflowCommand OK; 09:35:04 sa-ingest@fedex-sim.iam bigquery.jobs.create OK; 09:35:04 sa-ing |
| ev_011 | get_service_status | cloud/service_status.json+quotas.jsonl | h5 |  | service_status: {"services": {"bigquery": {"status": "OK", "since": "2026-12-26T09:18:24.717Z", "message": "", "history": [{"ts": "2026-12-26T09:18:24.717Z", "status": "OK"}]}, "storage": {"status": " |
| ev_012 | get_lineage | lineage.json |  |  | raw.shipments: upstream=['ingest_shipments'] downstream=['staging.shipments', 'marts.delivery_sla', 'marts.revenue_daily'] |
| ev_013 | search_tickets | tickets/tickets.jsonl | h1 |  | 2 tickets: Planned maintenance window; OPS-HOL: holiday gifting week volume forecast |
| ev_014 | search_past_incidents | kb/past_incidents.jsonl |  |  | 4 similar past incidents: Holiday gifting week volume alert on raw.shipments; New nullable column broke strict INSERT; Ingestion skipped batch files |
| ev_015 | run_sql_select | duckdb:raw.shipments |  | h2 | 0 rows, columns ['shipment_id', 'cnt']; [] |
| ev_016 | query_logs | logs/ingest.jsonl |  |  | No log lines matched (components available: ['cloud', 'ingest', 'orchestrator', 'partner_api', 'source_gen', 'transform']). |
| ev_017 | get_metrics | metrics/metrics.jsonl | h1,h3 |  | table_row_count: n=8 min=299.0 max=601.0 mean=367.625 last=601.0 |
| ev_018 | get_metrics | metrics/metrics.jsonl |  |  | No points for metric dq_null_rate raw.shipments in window. |
| ev_019 | schema_diff | duckdb:information_schema+git:repos/code |  | h3 | raw.shipments: all columns referenced by 0 SQL file(s) exist in the real tables they read. |
| ev_020 | get_metrics | metrics/metrics.jsonl | h1,h3 |  | table_row_count: n=8 min=299.0 max=601.0 mean=367.625 last=601.0 |

## Missing evidence

- Source ingestion logs or batch row count showing the exact increase in incoming records
- false-alarm check not run or inconclusive: benign note
- false-alarm claim contradicted: ev_002: metric abnormal vs baseline and not seasonal
- direct evidence of the mechanism (error text, diff or audit event stating the cause)
- timestamps proving the cause precedes the effect
- trigger not evidenced: no retrieved diff, audit event or log line shows the change/event named as the first cause (and it has no timestamp)
- mechanism link not evidenced: no retrieved error text, failed task, denied event or offending rows connect the trigger to the symptom
- most plausible hypotheses (unproven): The row count increase is due to the planned holiday gifting week volume forecast, as documented in ticket OPS | A misconfigured alert threshold triggered a false positive. | An upstream dependency failure caused incomplete ingestion and a sudden row count jump.
- checks to rule out alternative hypotheses ['h4', 'h5', 'h6', 'h7']
- investigation budget was exhausted before all checks completed
- playbook key evidence not confirmed: data-level evidence (query result) showing the anomaly
- playbook key evidence not confirmed: onset aligned with a batch/load run
- playbook key evidence not confirmed: no code or config change in the window

## Security notes

- **secret_masked** @ alert, tool outputs, prompts and outputs: 5 sensitive values masked (EMAILx2, HIGH_ENTROPYx1, PHONEx2)

## Verifier rejected claims

- Alert: row count anomaly alert alr_0001: no evidence ids cited
- Row count metric peaked at 601, abnormal vs baseline: unparseable timestamp '2026-12-26T11:37:26Z-2026-12-26T12:07:26Z'

## Run

- Models: {'fast': 'openai/gpt-oss-20b', 'large': 'openai/gpt-oss-120b'} (seed 42, temperature 0)
- Tokens: 21497 in / 5939 out; LLM calls 8; tool calls 20; writes blocked 0
