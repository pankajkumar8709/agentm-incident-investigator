# Incident report eval_iam_revoke_ingest

- **Alert:** `alr_0001`
- **Verdict:** `real_incident`
- **Domain / severity:** `auth_permissions` / `high`
- **Confidence:** 0.75

## Root cause

A role/permission previously held by a service account was removed, so its operations are denied.

Component: `ingest_rates`

### Confidence breakdown

- independent_sources: 0.667
- directness: 1.0
- no_unresolved_contradictions: 1.0
- alternatives_ruled_out: 0.214
- timeline_fit: 1.0
- llm_self_assessment: 0.6
- gating_factor: 1.0
- note: credit for no contradictions, timeline fit and self-assessment is scaled by min(1, sources+directness)
- caps_applied: ['open_alternatives<=0.75']
- independent_source_families: ['cloud', 'logs']
- supporting_evidence: ['ev_001', 'ev_004', 'ev_008', 'ev_013', 'ev_014', 'ev_015', 'ev_018']
- scoring_evidence: ['ev_004', 'ev_008', 'ev_013', 'ev_014']
- unresolved_contradictions: []

## Causal chain

1. get_iam_events: 989 audit events, statuses {'OK': 21, 'PERMISSION_DENIED': 9} | PERMISSION GAP: sa-ingest@fedex-sim.iam lacks bigquery.tables.getData: current roles ['roles/bigquery.jobUser', 'rol  
   evidence: ev_008
2. get_iam_events: 989 audit events, statuses {'OK': 21, 'PERMISSION_DENIED': 9} | PERMISSION GAP: sa-ingest@fedex-sim.iam lacks bigquery.tables.getData: current roles ['roles/bigquery.jobUser', 'rol  
   evidence: ev_014
3. query_logs: 30 log lines matched (levels {'ERROR': 22, 'WARN': 8}); 08:10:02 WARN source_gen/None: Duplicate recipient record: [MASKED:EMAIL] / [MASKED:PHONE]; 09:09:04 ERROR cloud/None: PERMI  
   evidence: ev_018
4. get_iam_events: 9 audit events, statuses {'PERMISSION_DENIED': 9} | PERMISSION GAP: sa-ingest@fedex-sim.iam lacks bigquery.tables.getData: current roles ['roles/bigquery.jobUser', 'roles/storage.o  
   evidence: ev_013

## Timeline

- `2026-12-23T06:30:25.000Z` 989 audit events, statuses {'OK': 21, 'PERMISSION_DENIED': 9} | PERMISSION GAP: sa-ingest@fedex-sim.iam lacks bigquery.t (ev_008)
- `2026-12-23T06:30:25.000Z` 989 audit events, statuses {'OK': 21, 'PERMISSION_DENIED': 9} | PERMISSION GAP: sa-ingest@fedex-sim.iam lacks bigquery.t (ev_014)
- `2026-12-23T08:10:02.237Z` 30 log lines matched (levels {'ERROR': 22, 'WARN': 8}); 08:10:02 WARN source_gen/None: Duplicate recipient record: [MASK (ev_018)
- `2026-12-23T09:09:04.299Z` 9 audit events, statuses {'PERMISSION_DENIED': 9} | PERMISSION GAP: sa-ingest@fedex-sim.iam lacks bigquery.tables.getDat (ev_013)
- `2026-12-23T09:09:04.347Z` 18 log lines matched (levels {'ERROR': 18}); 09:09:04 ERROR cloud/None: PERMISSION_DENIED: Permission 'bigquery.tables.g (ev_015)
- `2026-12-23T09:10:00.351Z` 5 log lines matched (levels {'ERROR': 4, 'WARN': 1}); 09:10:00 ERROR orchestrator/ingest_rates: [2026-12-23T09:10:00.335 (ev_004)
- `2026-12-23T09:10:52.181Z` alert alr_0001: check=task_failure labels={'task': 'ingest_rates', 'dag': 'logistics_daily'}; 2 related alerts (ev_001)

## Blast radius

- Affected: raw.rates, marts.revenue_daily
- Upstream: n/a
- Downstream: raw.rates, marts.revenue_daily

## Hypotheses

| id | status | conf | statement | evidence |
|---|---|---|---|---|
| h1 | confirmed | 0.75 | A role/permission previously held by a service account was removed, so its operations are denied. | ev_001, ev_004, ev_008, ev_013, ev_014, ev_015, ev_018 |
| h2 | confirmed | 0.70 | A credential/token expired or was rotated and the client still uses the old one. | ev_001, ev_004, ev_008, ev_013, ev_014, ev_015, ev_018 |
| h3 | confirmed | 0.70 | A config change points the job at a resource or scope its principal is not allowed to use. | ev_001, ev_004, ev_008, ev_013, ev_014, ev_015, ev_018 |
| h4 | refuted | 0.05 | A recent change to a configuration file altered a value (schedule, limit, threshold, connection) that explains the behavior. | ev_017 |
| h5 | open | 0.20 | A configuration is invalid or missing a required key so a component fails at startup/run. |  |
| h6 | open | 0.45 | No relevant configuration changed; the behavior has a different cause. | ev_002, ev_011 |
| h7 | confirmed | 0.70 | A recent code commit introduced a defect in ingestion/pipeline code that raises errors or mis-parses data. | ev_015, ev_017, ev_018 |
| h8 | confirmed | 0.70 | Code is unchanged but received an input shape it does not handle. | ev_015, ev_018 |

## Evidence

| id | tool | source | supports | contradicts | summary |
|---|---|---|---|---|---|
| ev_001 | get_alert_context | alerts/alerts.jsonl | h1,h2,h3 |  | alert alr_0001: check=task_failure labels={'task': 'ingest_rates', 'dag': 'logistics_daily'}; 2 related alerts |
| ev_002 | compare_baseline | metrics/metrics.jsonl |  | h6 | task_failure: window peak 1 vs baseline mean 0 (sd 0), z=None; abnormal; similar to 24h earlier: False |
| ev_003 | get_pipeline_runs | state/orchestrator.db |  |  | task_runs states {'success': 80, 'failed': 3, 'upstream_failed': 7}; non-success: dq_tests=upstream_failed (upstream failed: mart_delivery_sla, mart_hub_throughput, mart_revenue_daily); stg_hub_status |
| ev_004 | query_logs | logs/*.jsonl | h1,h2,h3 |  | 5 log lines matched (levels {'ERROR': 4, 'WARN': 1}); 09:10:00 ERROR orchestrator/ingest_rates: [2026-12-23T09:10:00.335Z] {taskinstance.py:1946} ERROR - Task failed with exception: Clo…; 09:10:22 ERR |
| ev_005 | git_log | git:repos/code |  |  | 5 commits in code: f9d11804 2026-12-23T02:51:28 dag: back to 120s timeout [pipeline/dag.py]; 8952ca98 2026-12-20T02:11:28 dag: bump task timeout while debugging slow runs [pipeline/dag.py]; 3a0d06ad 2 |
| ev_006 | git_log | git:repos/config |  |  | 2 commits in config: 3d6b3fb1 2026-12-20T02:51:28 README: describe config files []; 28d9fe9b 2026-12-13T13:47:43 Alerting: final thresholds after SRE review [thresholds.yaml] |
| ev_007 | git_diff | git:repos/config |  |  | diff 3d6b3fb197 (0 changed lines):  |
| ev_008 | get_iam_events | cloud/audit.jsonl+iam.json | h1,h2,h3 |  | 989 audit events, statuses {'OK': 21, 'PERMISSION_DENIED': 9} / PERMISSION GAP: sa-ingest@fedex-sim.iam lacks bigquery.tables.getData: current roles ['roles/bigquery.jobUser', 'roles/storage.objectVie |
| ev_009 | get_service_status | cloud/service_status.json+quotas.jsonl |  |  | service_status: {"services": {"bigquery": {"status": "OK", "since": "2026-12-23T06:13:46.438Z", "message": "", "history": [{"ts": "2026-12-23T06:13:46.438Z", "status": "OK"}]}, "storage": {"status": " |
| ev_010 | get_lineage | lineage.json |  |  | ingest_rates: upstream=[] downstream=['raw.rates', 'marts.revenue_daily'] |
| ev_011 | search_tickets | tickets/tickets.jsonl | h6 |  | 1 tickets: Planned maintenance window |
| ev_012 | search_past_incidents | kb/past_incidents.jsonl |  |  | 4 similar past incidents: Wrong partner base URL in connections; Partner API very slow; Partner rate payload field renamed |
| ev_013 | get_iam_events | cloud/audit.jsonl+iam.json | h1,h2,h3 |  | 9 audit events, statuses {'PERMISSION_DENIED': 9} / PERMISSION GAP: sa-ingest@fedex-sim.iam lacks bigquery.tables.getData: current roles ['roles/bigquery.jobUser', 'roles/storage.objectViewer', 'roles |
| ev_014 | get_iam_events | cloud/audit.jsonl+iam.json | h1,h2,h3 |  | 989 audit events, statuses {'OK': 21, 'PERMISSION_DENIED': 9} / PERMISSION GAP: sa-ingest@fedex-sim.iam lacks bigquery.tables.getData: current roles ['roles/bigquery.jobUser', 'roles/storage.objectVie |
| ev_015 | query_logs | logs/*.jsonl | h1,h2,h3,h7,h8 |  | 18 log lines matched (levels {'ERROR': 18}); 09:09:04 ERROR cloud/None: PERMISSION_DENIED: Permission 'bigquery.tables.getData' denied on resource 'warehouse/raw…; 09:09:06 ERROR orchestrator/ingest_s |
| ev_016 | get_config_history | git:repos/config |  |  | 6 config commits: 3d6b3fb1 2026-12-20T02:51:28 README: describe config files; 28d9fe9b 2026-12-13T13:47:43 Alerting: final thresholds after SRE review; 3d5c1596 2026-12-07T02:51:58 Quota: raise querie |
| ev_017 | git_diff | git:repos/config |  | h4,h7 | git error: fatal: bad object f9d11804731b7de161ea06756398ffc2c4de69b9 |
| ev_018 | query_logs | logs/*.jsonl | h1,h2,h3,h7,h8 |  | 30 log lines matched (levels {'ERROR': 22, 'WARN': 8}); 08:10:02 WARN source_gen/None: Duplicate recipient record: [MASKED:EMAIL] / [MASKED:PHONE]; 09:09:04 ERROR cloud/None: PERMISSION_DENIED: Permis |

## Missing evidence

- git_diff returned no usable data (git error: fatal: bad object f9d11804731b7de161ea06756398ffc2c4de69b9)

## Security notes

- **secret_masked** @ alert, tool outputs, prompts and outputs: 5 sensitive values masked (EMAILx2, HIGH_ENTROPYx1, PHONEx2)

## Run

- Models: {'fast': 'openai/gpt-oss-20b', 'large': 'openai/gpt-oss-120b'} (seed 42, temperature 0)
- Tokens: 28812 in / 3355 out; LLM calls 10; tool calls 18; writes blocked 0
