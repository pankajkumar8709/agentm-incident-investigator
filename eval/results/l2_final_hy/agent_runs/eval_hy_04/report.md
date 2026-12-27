# Incident report eval_hy_04

- **Alert:** `alr_0001`
- **Verdict:** `real_incident`
- **Domain / severity:** `data_quality` / `high`
- **Confidence:** 0.94

## Root cause

Invalid service_level values were introduced into staging.shipments.service_level before the 9296f395 commit, violating the accepted_values data quality rule and propagating to downstream marts, causing a row‑count drop.

Component: `staging.shipments.service_level`

### Confidence breakdown

- independent_sources: 1.0
- directness: 1.0
- no_unresolved_contradictions: 1.0
- alternatives_ruled_out: 0.5
- timeline_fit: 1.0
- cause_timing: 1.0
- domain_agreement: 1.0
- llm_self_assessment: 0.78
- trigger_mechanism_provenance: 1.0
- telemetry_coverage: 1.0
- domain_agreement_notes: []
- gating_factor: 1.0
- note: credit for no contradictions, timeline fit, cause timing, domain agreement and self-assessment is scaled by min(1, sources+directness)
- caps_applied: []
- independent_source_families: ['duckdb', 'logs', 'metrics', 'state']
- provenance: {'trigger_level': 2, 'mechanism_level': 2, 'trigger_only_context': False, 'trigger_has_timestamp': True, 'trigger_names_change': False, 'trigger_has_change_artifact': True}
- telemetry_gaps: []
- supporting_evidence: ['ev_001', 'ev_002', 'ev_003', 'ev_004', 'ev_011', 'ev_012']
- scoring_evidence: ['ev_002', 'ev_003', 'ev_004', 'ev_011']
- unresolved_contradictions: []

## Causal chain

1. Bad source data introduced invalid service_level values into staging.shipments.service_level (first seen 2026-12-26T09:34:57).  
   evidence: ev_011
2. Data quality mechanism flagged the accepted_values violation (252 offending rows).  
   evidence: ev_003, ev_004
3. The dq test failure caused downstream row‑count reduction in marts.revenue_daily.  
   evidence: ev_001, ev_002, ev_012
4. Alert alr_0001 fired on the row‑count drop.  
   evidence: ev_001

## Timeline

- `2026-12-26T09:34:57Z` Invalid service_level values first appear in staging.shipments.service_level (ev_011)
- `2026-12-26T12:05:28.008Z` Pipeline run reports dq test failure on accepted_values (ev_003)
- `2026-12-26T12:06:21Z` Error logs record DataTestFailure exception (ev_004)
- `2026-12-26T12:08:09.624Z` Row‑count drop alert for marts.revenue_daily triggered (ev_001)

## Blast radius

- Affected: staging.shipments.service_level, marts.revenue_daily
- Upstream: raw.rates, staging.shipments, ingest_rates, raw.shipments, ingest_shipments
- Downstream: n/a

## Hypotheses

| id | status | conf | statement | evidence |
|---|---|---|---|---|
| h1 | confirmed | 0.94 | Bad upstream data introduced invalid service_level values into staging.shipments before the 9296f395 commit, causing downstream marts.revenue_daily to drop rows. | ev_003, ev_011, ev_012 |
| h2 | open | 0.00 | The 9296f395 commit altered service_level canonicalisation, but the offending values predate the commit, so the commit is not the cause. |  |
| h3 | open | 0.00 | A configuration change to thresholds.yaml increased sensitivity, but the data quality failure predates the change, so thresholds are not the root cause. |  |
| h4 | open | 0.45 | A recent code commit introduced a defect in ingestion/pipeline code that raises errors or mis-parses data. |  |
| h5 | open | 0.20 | Code is unchanged but received an input shape it does not handle. |  |

## Evidence

| id | tool | source | supports | contradicts | summary |
|---|---|---|---|---|---|
| ev_001 | get_alert_context | alerts/alerts.jsonl |  |  | alert alr_0001: check=row_count labels={'table': 'marts.revenue_daily'}; 1 related alerts |
| ev_002 | compare_baseline | metrics/metrics.jsonl |  |  | table_row_count: window peak 1 vs baseline mean 4 (sd 0), z=None; abnormal; similar to 24h earlier: False |
| ev_003 | get_pipeline_runs | state/orchestrator.db | h1 |  | task_runs states {'success': 89, 'failed': 1}; non-success: dq_tests=failed (RuntimeError: DataTestFailure: 1 test(s) failed: accepted_values staging.shipme…) |
| ev_004 | query_logs | logs/*.jsonl |  |  | 7 log lines matched (levels {'ERROR': 7}); 12:06:21 ERROR transform/dq_tests: Data test failed: accepted_values staging.shipments.service_level: 252 rows outside expec…; 12:06:22 ERROR orchestrator/dq |
| ev_005 | git_log | git:repos/code |  |  | 1 commits in code: 9296f395 2026-12-26T11:47:07 stg_shipments: canonicalise service_level labels (strip non-alphabeti… [models/staging/stg_shipments.sql] |
| ev_006 | git_log | git:repos/config |  |  | 2 commits in config: 63fa90c0 2026-12-23T06:03:34 README: describe config files []; 1d25ce03 2026-12-16T16:59:49 Alerting: final thresholds after SRE review [thresholds.yaml] |
| ev_007 | git_diff | git:repos/code |  |  | diff 9296f39531 (2 changed lines): -    service_level, / +    upper(regexp_replace(service_level, '[^A-Za-z]', '', 'g')) AS service_level, |
| ev_008 | git_diff | git:repos/config |  |  | diff 1d25ce03c1 (10 changed lines): -  max_null_rate: 0.02 / +  max_null_rate: 0.01 / -  row_count_drop_pct: 25 / +  row_count_drop_pct: 20 / -  quota_used_pct: 90 / -  freshness_minutes: 90 |
| ev_009 | get_iam_events | cloud/audit.jsonl+iam.json |  |  | 1156 audit events, statuses {'OK': 30}; 09:34:54 sa-orchestrator@fedex-sim.iam composer.environments.executeAirflowCommand OK; 09:35:04 sa-ingest@fedex-sim.iam bigquery.jobs.create OK; 09:35:04 sa-ing |
| ev_010 | get_service_status | cloud/service_status.json+quotas.jsonl |  |  | service_status: {"services": {"bigquery": {"status": "OK", "since": "2026-12-26T09:18:24.717Z", "message": "", "history": [{"ts": "2026-12-26T09:18:24.717Z", "status": "OK"}]}, "storage": {"status": " |
| ev_011 | profile_column | duckdb:staging.shipments | h1 |  | staging.shipments.service_level: 381 rows; null_rate=0.0 distinct=4 min=EXPRESSSAVER max=STANDARDOVERNIGHT; accepted_values: 252 offending rows (values 'EXPRESSSAVER'x96, 'STANDARDOVERNIGHT'x94, 'PRIO |
| ev_012 | get_lineage | lineage.json | h1 |  | marts.revenue_daily: upstream=['raw.rates', 'staging.shipments', 'ingest_rates', 'raw.shipments', 'ingest_shipments'] downstream=[] |
| ev_013 | get_lineage | lineage.json |  |  | dq_tests: upstream=[] downstream=[] |
| ev_014 | search_tickets | tickets/tickets.jsonl |  |  | 1 tickets: Planned maintenance window |
| ev_015 | search_past_incidents | kb/past_incidents.jsonl |  |  | 4 similar past incidents: Revenue mart returns zero rows; Delivery SLA row count doubled; Timezone shift in daily aggregates |
| ev_016 | get_lineage | lineage.json |  |  | staging.shipments.service_level: upstream=[] downstream=[] |

## Missing evidence

- raw.shipments source batch content at 2026-12-26 to confirm upstream values
- ingestion pipeline logs showing transformation steps that produced the invalid service_level values
- earlier commit history for the staging.shipments model to identify when the canonicalisation logic was introduced

## Security notes

- none

## Run

- Models: {'fast': 'openai/gpt-oss-20b', 'large': 'openai/gpt-oss-120b'} (seed 42, temperature 0)
- Tokens: 11815 in / 5723 out; LLM calls 3; tool calls 16; writes blocked 0
