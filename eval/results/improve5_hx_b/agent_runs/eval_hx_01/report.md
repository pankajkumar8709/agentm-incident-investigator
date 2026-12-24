# Incident report eval_hx_01

- **Alert:** `alr_0001`
- **Verdict:** `real_incident`
- **Domain / severity:** `sql_transformation` / `high`
- **Confidence:** 0.50

## Root cause

Commit 06953c30 added a service_band column (and associated join/filter) to models/marts/mart_delivery_sla.sql, reducing the rows produced by the mart_delivery_sla model.

Component: `models/marts/mart_delivery_sla.sql`

### Confidence breakdown

- independent_sources: 0.667
- directness: 0.7
- no_unresolved_contradictions: 1.0
- alternatives_ruled_out: 0.6
- timeline_fit: 1.0
- cause_timing: 1.0
- domain_agreement: 0.667
- llm_self_assessment: 0.85
- trigger_mechanism_provenance: 0.8
- telemetry_coverage: 1.0
- domain_agreement_notes: ['sweep signature says data_quality']
- gating_factor: 1.0
- note: credit for no contradictions, timeline fit, cause timing, domain agreement and self-assessment is scaled by min(1, sources+directness)
- caps_applied: ['mechanism_unproven<=0.5']
- independent_source_families: ['git:code', 'metrics']
- provenance: {'trigger_level': 2, 'mechanism_level': 1, 'trigger_only_context': False, 'trigger_has_timestamp': True}
- telemetry_gaps: []
- supporting_evidence: ['ev_002', 'ev_006', 'ev_008']
- scoring_evidence: ['ev_002', 'ev_006', 'ev_008']
- unresolved_contradictions: []

## Causal chain

1. Trigger: Commit 06953c30 at 2026-12-23T19:18:40 added service_band column to mart_delivery_sla model (ev_008).  
   evidence: ev_008
2. Mechanism: The new SQL logic introduced a join/filter that excluded rows, altering the transformation output (ev_008).  
   evidence: ev_008
3. Symptom: Row count for marts.delivery_sla fell to 176 rows, a 52% drop (ev_002).  
   evidence: ev_002
4. Alert: Row count monitor raised a high‑severity alert for marts.delivery_sla (derived from ev_002).  
   evidence: ev_002

## Timeline

- `2026-12-23T19:18:40Z` Commit 06953c30 modifies mart_delivery_sla.sql (add service_band). (ev_008)
- `2026-12-23T19:37:28.912Z` Row count monitor detected drop and emitted alert. (ev_002)

## Blast radius

- Affected: marts.delivery_sla, models/marts/mart_delivery_sla.sql
- Upstream: staging.scan_events, staging.shipments, raw.scan_events, raw.shipments, ingest_scans, ingest_shipments
- Downstream: n/a

## Hypotheses

| id | status | conf | statement | evidence |
|---|---|---|---|---|
| h1 | confirmed | 0.50 | Commit 06953c30 modified mart_delivery_sla.sql, changing the query logic (e.g., added service band join or filter) that caused the row count to drop. | ev_002, ev_006, ev_008 |
| h2 | refuted | 0.95 | An upstream data shift in staging.scan_events or staging.shipments caused fewer rows to be available for the mart, leading to the drop. | ev_012, ev_013, ev_015, ev_016 |
| h3 | open | 0.15 | Data quality issues (e.g., nulls in a filter column) caused the query to exclude many rows. |  |
| h4 | open | 0.10 | A recent infra_config change (threshold adjustment) triggered the alert but did not cause the drop. |  |
| h5 | open | 0.10 | A column used by downstream models was renamed or dropped in the source/raw layer, breaking consumers that reference the old name. |  |
| h6 | open | 0.10 | A column's type or format changed (e.g. string vs timestamp, units), causing conversion failures or wrong values. |  |

## Evidence

| id | tool | source | supports | contradicts | summary |
|---|---|---|---|---|---|
| ev_001 | get_alert_context | alerts/alerts.jsonl |  |  | alert alr_0001: check=row_count labels={'table': 'marts.delivery_sla'}; 0 related alerts |
| ev_002 | compare_baseline | metrics/metrics.jsonl | h1 |  | table_row_count: window peak 176 vs baseline mean 325.4 (sd 22.5), z=-6.64; abnormal; similar to 24h earlier: False |
| ev_003 | get_pipeline_runs | state/orchestrator.db |  |  | task_runs states {'success': 90}; non-success: none |
| ev_004 | query_logs | logs/*.jsonl |  |  | No log lines matched (components available: ['cloud', 'ingest', 'orchestrator', 'partner_api', 'source_gen', 'transform']). |
| ev_005 | query_logs | logs/*.jsonl |  |  | 1 log lines matched (levels {'WARN': 1}); 18:37:09 WARN source_gen/None: Duplicate recipient record: [MASKED:EMAIL] / [MASKED:PHONE] |
| ev_006 | git_log | git:repos/code | h1 |  | 6 commits in code: 06953c30 2026-12-23T19:18:40 mart_delivery_sla: add service band (zone key cast to varchar for loo… [models/marts/mart_delivery_sla.sql]; 0e637d66 2026-12-23T13:24:25 dag: back to 1 |
| ev_007 | git_log | git:repos/config |  |  | 2 commits in config: d6ad3dd2 2026-12-20T13:24:25 README: describe config files []; 1f433658 2026-12-14T00:20:40 Alerting: final thresholds after SRE review [thresholds.yaml] |
| ev_008 | git_diff | git:repos/code | h1 |  | diff 06953c300e (3 changed lines): +    zb.service_band, / +JOIN (VALUES ('2', 'REGIONAL'), ('3', 'INTERCONTINENTAL'), ('4', 'INTERCONTINENTAL')) AS zb(zone_key, service_band) / +  ON zb.zone_key = CA |
| ev_009 | git_diff | git:repos/config |  |  | diff 1f43365841 (10 changed lines): -  max_null_rate: 0.02 / +  max_null_rate: 0.01 / -  row_count_drop_pct: 25 / +  row_count_drop_pct: 20 / -  quota_used_pct: 90 / -  freshness_minutes: 90 |
| ev_010 | get_iam_events | cloud/audit.jsonl+iam.json |  |  | 1040 audit events, statuses {'OK': 30}; 17:00:34 sa-orchestrator@fedex-sim.iam composer.environments.executeAirflowCommand OK; 17:00:42 sa-ingest@fedex-sim.iam bigquery.jobs.create OK; 17:00:43 sa-ing |
| ev_011 | get_service_status | cloud/service_status.json+quotas.jsonl |  |  | service_status: {"services": {"bigquery": {"status": "OK", "since": "2026-12-23T16:44:12.669Z", "message": "", "history": [{"ts": "2026-12-23T16:44:12.669Z", "status": "OK"}]}, "storage": {"status": " |
| ev_012 | get_lineage | lineage.json | h2 |  | marts.delivery_sla: upstream=['staging.scan_events', 'staging.shipments', 'raw.scan_events', 'raw.shipments', 'ingest_scans', 'ingest_shipments'] downstream=[] |
| ev_013 | search_tickets | tickets/tickets.jsonl |  | h2 | 1 tickets: Planned maintenance window |
| ev_014 | search_past_incidents | kb/past_incidents.jsonl |  |  | 4 similar past incidents: Delivery SLA row count doubled; Revenue mart returns zero rows; Mart build failing after model refactor |
| ev_015 | get_metrics | metrics/metrics.jsonl |  | h2 | table_row_count: n=17 min=283.0 max=506.0 mean=397.7059 last=506.0 |
| ev_016 | get_metrics | metrics/metrics.jsonl |  | h2 | table_row_count: n=17 min=288.0 max=381.0 mean=337.0588 last=381.0 |
| ev_017 | query_logs | logs/transform.jsonl |  |  | No log lines matched (components available: ['cloud', 'ingest', 'orchestrator', 'partner_api', 'source_gen', 'transform']). |
| ev_018 | query_logs | logs/transform.jsonl |  |  | No log lines matched (components available: ['cloud', 'ingest', 'orchestrator', 'partner_api', 'source_gen', 'transform']). |
| ev_019 | get_lineage | lineage.json |  |  | models/marts/mart_delivery_sla.sql: upstream=[] downstream=[] |

## Missing evidence

- Detailed diff of mart_delivery_sla.sql showing join/filter logic; task logs confirming transformation run with new logic; data test results for the mart after change.
- mechanism link not evidenced: no retrieved error text, failed task, denied event or offending rows connect the trigger to the symptom
- checks to rule out alternative hypotheses ['h3', 'h4', 'h5', 'h6']

## Security notes

- **secret_masked** @ alert, tool outputs, prompts and outputs: 4 sensitive values masked (EMAILx2, PHONEx2)

## Run

- Models: {'fast': 'openai/gpt-oss-20b', 'large': 'openai/gpt-oss-120b'} (seed 42, temperature 0)
- Tokens: 18889 in / 6362 out; LLM calls 7; tool calls 19; writes blocked 0
