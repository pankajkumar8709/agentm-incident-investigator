# Incident report eval_hy_04

- **Alert:** `alr_0001`
- **Verdict:** `real_incident`
- **Domain / severity:** `data_quality` / `high`
- **Confidence:** 0.70

## Root cause

A SQL transformation in models/staging/stg_shipments.sql (commit 0313fb15) stripped non‑alphabetic characters from service_level, creating values like 'EXPRESSSAVER' that violate the accepted_values test, propagating to a row‑count drop in marts.revenue_daily.

Component: `models/staging/stg_shipments.sql (stg_shipments model)`

### Confidence breakdown

- independent_sources: 1.0
- directness: 1.0
- no_unresolved_contradictions: 0.0
- alternatives_ruled_out: 0.583
- timeline_fit: 0.6
- cause_timing: 1.0
- domain_agreement: 0.667
- llm_self_assessment: 0.8
- trigger_mechanism_provenance: 1.0
- telemetry_coverage: 1.0
- domain_agreement_notes: ['domain was changed by reconciliation']
- gating_factor: 1.0
- note: credit for no contradictions, timeline fit, cause timing, domain agreement and self-assessment is scaled by min(1, sources+directness)
- caps_applied: ['unresolved_contradiction<=0.7']
- independent_source_families: ['duckdb', 'git:code', 'logs', 'metrics', 'state']
- provenance: {'trigger_level': 2, 'mechanism_level': 2, 'trigger_only_context': False, 'trigger_has_timestamp': False, 'trigger_names_change': True, 'trigger_has_change_artifact': True}
- telemetry_gaps: []
- supporting_evidence: ['ev_001', 'ev_002', 'ev_003', 'ev_004', 'ev_005', 'ev_007', 'ev_011']
- scoring_evidence: ['ev_002', 'ev_003', 'ev_004', 'ev_005', 'ev_007', 'ev_011']
- unresolved_contradictions: ['ev_016']

## Causal chain

1. Trigger: code commit 0313fb15 applied on 2026-12-25T18:19:03 modifying stg_shipments model to canonicalise service_level by stripping non‑alphabetic characters  
   evidence: ev_005, ev_007
2. Mechanism: The transformation rewrites service_level values, producing strings without underscores (e.g., 'EXPRESSSAVER'), which are not in the accepted set  
   evidence: ev_007, ev_011
3. Symptom: Data‑quality test accepted_values failed for staging.shipments.service_level (252 offending rows)  
   evidence: ev_003, ev_004, ev_011
4. Alert: Row‑count drop alert for marts.revenue_daily (1 row vs baseline 4)  
   evidence: ev_001, ev_002

## Timeline

- `2026-12-25T15:59:58Z` First offending service_level value observed in staging.shipments.service_level (ev_011)
- `2026-12-25T18:19:03Z` Commit 0313fb15 applied to stg_shipments model (ev_005, ev_007)
- `2026-12-25T18:38:53Z` Data‑quality test failure reported (accepted_values) (ev_003)
- `2026-12-25T18:40:19Z` Error logs from dq_tests task (ev_004)
- `2026-12-25T18:42:51Z` Row‑count drop alert for marts.revenue_daily (ev_001, ev_002)

## Blast radius

- Affected: staging.shipments.service_level, marts.revenue_daily
- Upstream: raw.rates, staging.shipments, ingest_rates, raw.shipments, ingest_shipments
- Downstream: n/a

## Hypotheses

| id | status | conf | statement | evidence |
|---|---|---|---|---|
| h1 | refuted | 0.00 | Bad data in raw.shipments.service_level caused accepted_values violations in staging.shipments, leading to dq_tests failure and a drop in marts.revenue_daily row count. | ev_003, ev_004, ev_011, ev_016 |
| h2 | confirmed | 0.70 | The recent code commit 0313fb15 introduced a transformation that incorrectly canonicalised service_level, producing invalid values. | ev_003, ev_004, ev_011, ev_016 |
| h3 | open | 0.00 | A configuration change to dq thresholds caused the dq_tests to fail on previously acceptable data. | ev_003, ev_004, ev_011, ev_016 |
| h4 | open | 0.00 | An external partner API returned malformed data, which propagated into staging.shipments. | ev_003, ev_004, ev_011, ev_016 |
| h5 | open | 0.00 | The alert is a false alarm due to a scheduled maintenance window that delayed source scans. | ev_003, ev_004, ev_011, ev_016 |
| h6 | open | 0.00 | A recent code commit introduced a defect in ingestion/pipeline code that raises errors or mis-parses data. |  |
| h7 | open | 0.00 | Code is unchanged but received an input shape it does not handle. |  |

## Evidence

| id | tool | source | supports | contradicts | summary |
|---|---|---|---|---|---|
| ev_001 | get_alert_context | alerts/alerts.jsonl |  |  | alert alr_0001: check=row_count labels={'table': 'marts.revenue_daily'}; 1 related alerts |
| ev_002 | compare_baseline | metrics/metrics.jsonl |  |  | table_row_count: window peak 1 vs baseline mean 4 (sd 0), z=None; abnormal; similar to 24h earlier: False |
| ev_003 | get_pipeline_runs | state/orchestrator.db | h1 | h2,h3,h4,h5 | task_runs states {'success': 89, 'failed': 1}; non-success: dq_tests=failed (RuntimeError: DataTestFailure: 1 test(s) failed: accepted_values staging.shipme…) |
| ev_004 | query_logs | logs/*.jsonl | h1 | h2,h3,h4,h5 | 7 log lines matched (levels {'ERROR': 7}); 18:40:19 ERROR transform/dq_tests: Data test failed: accepted_values staging.shipments.service_level: 252 rows outside expec…; 18:40:21 ERROR orchestrator/dq |
| ev_005 | git_log | git:repos/code |  |  | 1 commits in code: 0313fb15 2026-12-25T18:19:03 stg_shipments: canonicalise service_level labels (strip non-alphabeti… [models/staging/stg_shipments.sql] |
| ev_006 | git_log | git:repos/config |  |  | 2 commits in config: 8c976b49 2026-12-22T12:23:18 README: describe config files []; 3c8f048c 2026-12-15T23:19:33 Alerting: final thresholds after SRE review [thresholds.yaml] |
| ev_007 | git_diff | git:repos/code |  |  | diff 0313fb15b6 (2 changed lines): -    service_level, / +    upper(regexp_replace(service_level, '[^A-Za-z]', '', 'g')) AS service_level, |
| ev_008 | git_diff | git:repos/config |  |  | diff 3c8f048c0d (10 changed lines): -  max_null_rate: 0.02 / +  max_null_rate: 0.01 / -  row_count_drop_pct: 25 / +  row_count_drop_pct: 20 / -  quota_used_pct: 90 / -  freshness_minutes: 90 |
| ev_009 | get_iam_events | cloud/audit.jsonl+iam.json |  |  | 1156 audit events, statuses {'OK': 30}; 15:59:56 sa-orchestrator@fedex-sim.iam composer.environments.executeAirflowCommand OK; 16:00:05 sa-ingest@fedex-sim.iam bigquery.jobs.create OK; 16:00:05 sa-ing |
| ev_010 | get_service_status | cloud/service_status.json+quotas.jsonl |  |  | service_status: {"services": {"bigquery": {"status": "OK", "since": "2026-12-25T15:43:25.541Z", "message": "", "history": [{"ts": "2026-12-25T15:43:25.541Z", "status": "OK"}]}, "storage": {"status": " |
| ev_011 | profile_column | duckdb:staging.shipments | h1 | h2,h3,h4,h5 | staging.shipments.service_level: 381 rows; null_rate=0.0 distinct=4 min=EXPRESSSAVER max=STANDARDOVERNIGHT; accepted_values: 252 offending rows (values 'EXPRESSSAVER'x96, 'STANDARDOVERNIGHT'x94, 'PRIO |
| ev_012 | get_lineage | lineage.json |  |  | marts.revenue_daily: upstream=['raw.rates', 'staging.shipments', 'ingest_rates', 'raw.shipments', 'ingest_shipments'] downstream=[] |
| ev_013 | get_lineage | lineage.json |  |  | dq_tests: upstream=[] downstream=[] |
| ev_014 | search_tickets | tickets/tickets.jsonl |  |  | 1 tickets: Planned maintenance window |
| ev_015 | search_past_incidents | kb/past_incidents.jsonl |  |  | 4 similar past incidents: Revenue mart returns zero rows; Delivery SLA row count doubled; Timezone shift in daily aggregates |
| ev_016 | run_sql_select | duckdb:raw.shipments |  | h1,h2,h3,h4,h5 | 4 rows, columns ['service_level', 'count_star()']; [["STANDARD_OVERNIGHT", 94], ["EXPRESS_SAVER", 96], ["GROUND", 129]] |
| ev_017 | get_lineage | lineage.json |  |  | staging.shipments.service_level: upstream=[] downstream=[] |
| ev_018 | get_lineage | lineage.json |  |  | models/staging/stg_shipments.sql (stg_shipments model): upstream=[] downstream=[] |

## Missing evidence

- Deployment logs showing when the stg_shipments model change was materialised in the data warehouse
- Earlier git history or CI/CD records for stg_shipments.sql prior to 2026-12-25
- Raw shipments ingestion timestamps to confirm source values at the time of offending rows

## Security notes

- none

## Run

- Models: {'fast': 'openai/gpt-oss-20b', 'large': 'openai/gpt-oss-120b'} (seed 42, temperature 0)
- Tokens: 14836 in / 6713 out; LLM calls 4; tool calls 18; writes blocked 0
