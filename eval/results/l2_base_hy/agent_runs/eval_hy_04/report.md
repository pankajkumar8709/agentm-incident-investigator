# Incident report eval_hy_04

- **Alert:** `alr_0001`
- **Verdict:** `real_incident`
- **Domain / severity:** `data_quality` / `high`
- **Confidence:** 0.94

## Root cause

Invalid service_level values were introduced into staging.shipments (first seen 2026-12-25T14:11:22), causing downstream revenue_daily aggregation to filter out those rows and leave only one valid row

Component: `staging.shipments.service_level`

### Confidence breakdown

- independent_sources: 1.0
- directness: 1.0
- no_unresolved_contradictions: 1.0
- alternatives_ruled_out: 0.5
- timeline_fit: 1.0
- cause_timing: 1.0
- domain_agreement: 1.0
- llm_self_assessment: 0.92
- trigger_mechanism_provenance: 1.0
- telemetry_coverage: 1.0
- domain_agreement_notes: []
- gating_factor: 1.0
- note: credit for no contradictions, timeline fit, cause timing, domain agreement and self-assessment is scaled by min(1, sources+directness)
- caps_applied: []
- independent_source_families: ['duckdb', 'logs', 'metrics']
- provenance: {'trigger_level': 2, 'mechanism_level': 2, 'trigger_only_context': False, 'trigger_has_timestamp': True}
- telemetry_gaps: []
- supporting_evidence: ['ev_001', 'ev_002', 'ev_005', 'ev_012', 'ev_013', 'ev_016']
- scoring_evidence: ['ev_002', 'ev_005', 'ev_012', 'ev_016']
- unresolved_contradictions: []

## Causal chain

1. Invalid service_level values appeared in staging.shipments.service_level (data quality issue)  
   evidence: ev_012
2. The data quality issue propagated through the pipeline; revenue_daily model excluded rows with invalid service_level, reducing its row count  
   evidence: ev_013, ev_016, ev_005
3. marts.revenue_daily row count dropped from 4 to 1 rows  
   evidence: ev_001, ev_002
4. Alert alr_0001 was emitted for the row count drop  
   evidence: ev_001

## Timeline

- `2026-12-25T14:11:22Z` first invalid service_level values observed in staging.shipments (ev_012)
- `2026-12-25T16:43:23Z` data quality test failed for staging.shipments.service_level (ev_005)
- `2026-12-25T16:44:28.973Z` row count metric abnormal; alert generated (ev_001, ev_002)

## Blast radius

- Affected: marts.revenue_daily, staging.shipments
- Upstream: raw.rates, staging.shipments, ingest_rates, raw.shipments, ingest_shipments
- Downstream: n/a

## Hypotheses

| id | status | conf | statement | evidence |
|---|---|---|---|---|
| h1 | confirmed | 0.94 | The row count drop is caused by upstream data quality issues in staging.shipments.service_level, where invalid values entered the pipeline before the latest commit. | ev_005, ev_012, ev_013, ev_016 |
| h2 | open | 0.00 | The drop is due to a recent code change that altered the service_level canonicalisation, causing downstream aggregation to misbehave. |  |
| h3 | open | 0.00 | A schema contract change (column rename or type change) in staging.shipments caused the revenue_daily model to miss rows. |  |
| h4 | open | 0.00 | An IAM permission was revoked, preventing the orchestrator from reading raw.shipments, leading to missing data. |  |
| h5 | open | 0.00 | A recent code commit introduced a defect in ingestion/pipeline code that raises errors or mis-parses data. |  |
| h6 | open | 0.00 | Code is unchanged but received an input shape it does not handle. |  |

## Evidence

| id | tool | source | supports | contradicts | summary |
|---|---|---|---|---|---|
| ev_001 | get_alert_context | alerts/alerts.jsonl |  |  | alert alr_0001: check=row_count labels={'table': 'marts.revenue_daily'}; 1 related alerts |
| ev_002 | compare_baseline | metrics/metrics.jsonl |  |  | table_row_count: window peak 1 vs baseline mean 4 (sd 0), z=None; abnormal; similar to 24h earlier: False |
| ev_003 | get_pipeline_runs | state/orchestrator.db |  |  | task_runs states {'success': 89, 'failed': 1}; non-success: dq_tests=failed (RuntimeError: DataTestFailure: 1 test(s) failed: accepted_values staging.shipme…) |
| ev_004 | query_logs | logs/*.jsonl |  |  | No log lines matched (components available: ['cloud', 'ingest', 'orchestrator', 'partner_api', 'source_gen', 'transform']). |
| ev_005 | query_logs | logs/*.jsonl | h1 |  | 9 log lines matched (levels {'ERROR': 8, 'WARN': 1}); 15:45:31 WARN source_gen/None: Duplicate recipient record: [MASKED:EMAIL] / [MASKED:PHONE]; 16:43:23 ERROR transform/dq_tests: Data test failed: a |
| ev_006 | git_log | git:repos/code |  |  | 1 commits in code: 3bb0a07d 2026-12-25T16:25:48 stg_shipments: canonicalise service_level labels (strip non-alphabeti… [models/staging/stg_shipments.sql] |
| ev_007 | git_log | git:repos/config |  |  | 2 commits in config: a890011f 2026-12-22T10:33:35 README: describe config files []; 63504104 2026-12-15T21:29:50 Alerting: final thresholds after SRE review [thresholds.yaml] |
| ev_008 | git_diff | git:repos/code |  |  | diff 3bb0a07d6a (2 changed lines): -    service_level, / +    upper(regexp_replace(service_level, '[^A-Za-z]', '', 'g')) AS service_level, |
| ev_009 | git_diff | git:repos/config |  |  | diff 6350410405 (10 changed lines): -  max_null_rate: 0.02 / +  max_null_rate: 0.01 / -  row_count_drop_pct: 25 / +  row_count_drop_pct: 20 / -  quota_used_pct: 90 / -  freshness_minutes: 90 |
| ev_010 | get_iam_events | cloud/audit.jsonl+iam.json |  |  | 1156 audit events, statuses {'OK': 30}; 14:11:19 sa-orchestrator@fedex-sim.iam composer.environments.executeAirflowCommand OK; 14:11:29 sa-ingest@fedex-sim.iam bigquery.jobs.create OK; 14:11:30 sa-ing |
| ev_011 | get_service_status | cloud/service_status.json+quotas.jsonl |  |  | service_status: {"services": {"bigquery": {"status": "OK", "since": "2026-12-25T13:54:31.892Z", "message": "", "history": [{"ts": "2026-12-25T13:54:31.892Z", "status": "OK"}]}, "storage": {"status": " |
| ev_012 | profile_column | duckdb:staging.shipments | h1 |  | staging.shipments.service_level: 381 rows; null_rate=0.0 distinct=4 min=EXPRESSSAVER max=STANDARDOVERNIGHT; accepted_values: 252 offending rows (values 'EXPRESSSAVER'x96, 'STANDARDOVERNIGHT'x94, 'PRIO |
| ev_013 | get_lineage | lineage.json | h1 |  | marts.revenue_daily: upstream=['raw.rates', 'staging.shipments', 'ingest_rates', 'raw.shipments', 'ingest_shipments'] downstream=[] |
| ev_014 | search_tickets | tickets/tickets.jsonl |  |  | 1 tickets: Planned maintenance window |
| ev_015 | search_past_incidents | kb/past_incidents.jsonl |  |  | 4 similar past incidents: Revenue mart returns zero rows; Delivery SLA row count doubled; Timezone shift in daily aggregates |
| ev_016 | run_sql_select | duckdb:marts.revenue_daily | h1 |  | 1 rows, columns ['ship_date', 'service_level', 'shipments', 'total_weight_kg', 'est_revenue_usd']; [["2026-12-25", "GROUND", 129, 2650.32, 13545.77]] |
| ev_017 | get_lineage | lineage.json |  |  | staging.shipments.service_level: upstream=[] downstream=[] |

## Missing evidence

- SQL definition of marts.revenue_daily showing filter/exclusion of invalid service_level values
- raw.shipments data confirming absence of the offending service_level values

## Security notes

- **secret_masked** @ alert, tool outputs, prompts and outputs: 4 sensitive values masked (EMAILx2, PHONEx2)

## Run

- Models: {'fast': 'openai/gpt-oss-20b', 'large': 'openai/gpt-oss-120b'} (seed 42, temperature 0)
- Tokens: 13927 in / 5876 out; LLM calls 4; tool calls 17; writes blocked 0
