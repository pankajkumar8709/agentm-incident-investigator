# Incident report eval_hx_04

- **Alert:** `alr_0001`
- **Verdict:** `real_incident`
- **Domain / severity:** `auth_permissions` / `high`
- **Confidence:** 0.92

## Root cause

The service account sa-orchestrator@fedex-sim.iam was disabled (or its effective permission revoked), causing PERMISSION_DENIED responses for all calls it makes.

Component: `sa-orchestrator@fedex-sim.iam`

### Confidence breakdown

- independent_sources: 0.667
- directness: 1.0
- no_unresolved_contradictions: 1.0
- alternatives_ruled_out: 0.8
- timeline_fit: 1.0
- cause_timing: 1.0
- domain_agreement: 1.0
- llm_self_assessment: 0.7
- trigger_mechanism_provenance: 1.0
- telemetry_coverage: 1.0
- domain_agreement_notes: []
- gating_factor: 1.0
- note: credit for no contradictions, timeline fit, cause timing, domain agreement and self-assessment is scaled by min(1, sources+directness)
- caps_applied: []
- independent_source_families: ['cloud', 'logs']
- provenance: {'trigger_level': 2, 'mechanism_level': 2, 'trigger_only_context': False, 'trigger_has_timestamp': True}
- telemetry_gaps: []
- supporting_evidence: ['ev_001', 'ev_004', 'ev_008']
- scoring_evidence: ['ev_004', 'ev_008']
- unresolved_contradictions: []

## Causal chain

1. Trigger: service account sa-orchestrator@fedex-sim.iam became disabled or lost effective permission (inferred from IAM denial events).  
   evidence: ev_008
2. Mechanism: calls made by the account now return PERMISSION_DENIED errors.  
   evidence: ev_004
3. Symptom: ingest_rates task fails with CloudError PERMISSION_DENIED.  
   evidence: ev_004, ev_001
4. Alert: monitoring raised task_failure alert alr_0001 for ingest_rates.  
   evidence: ev_001

## Timeline

- `2026-12-23T19:34:03Z` PERMISSION_DENIED error logged for ingest_rates task (ev_004)
- `2026-12-23T19:34:14Z` Alert alr_0001 generated (task_failure) (ev_001)

## Blast radius

- Affected: ingest_rates task, raw.rates table, marts.revenue_daily table
- Upstream: n/a
- Downstream: raw.rates, marts.revenue_daily

## Hypotheses

| id | status | conf | statement | evidence |
|---|---|---|---|---|
| h1 | confirmed | 0.92 | The service account sa-orchestrator@fedex-sim.iam was disabled or its IAM role was revoked, causing PERMISSION_DENIED errors for the ingest_rates task. | ev_004, ev_008, ev_009 |
| h2 | refuted | 0.90 | A recent code or config change altered the service account reference or permissions in the pipeline configuration, leading to access denial. | ev_005, ev_006, ev_007 |
| h3 | refuted | 0.80 | A GCP service quota or limit was exhausted, causing the service account to be temporarily disabled or denied access. | ev_004, ev_008, ev_009 |
| h4 | refuted | 0.90 | The alert is a false positive due to a transient network issue or a misconfigured alert threshold. | ev_004, ev_008 |
| h5 | open | 0.45 | A recent code commit introduced a defect in ingestion/pipeline code that raises errors or mis-parses data. |  |
| h6 | open | 0.20 | Code is unchanged but received an input shape it does not handle. |  |

## Evidence

| id | tool | source | supports | contradicts | summary |
|---|---|---|---|---|---|
| ev_001 | get_alert_context | alerts/alerts.jsonl |  |  | alert alr_0001: check=task_failure labels={'task': 'ingest_rates', 'dag': 'logistics_daily'}; 2 related alerts |
| ev_002 | compare_baseline | metrics/metrics.jsonl |  |  | task_failure: window peak 1 vs baseline mean 0 (sd 0), z=None; abnormal; similar to 24h earlier: False |
| ev_003 | get_pipeline_runs | state/orchestrator.db |  |  | task_runs states {'success': 80, 'failed': 3, 'upstream_failed': 7}; non-success: dq_tests=upstream_failed (upstream failed: mart_delivery_sla, mart_hub_throughput, mart_revenue_daily); stg_hub_status |
| ev_004 | query_logs | logs/*.jsonl | h1 | h3,h4 | 8 log lines matched (levels {'ERROR': 7, 'WARN': 1}); 19:34:03 ERROR cloud/None: PERMISSION_DENIED: Service account sa-orchestrator@fedex-sim.iam is disabled or does not …; 19:34:04 ERROR orchestrator |
| ev_005 | git_log | git:repos/code |  | h2 | 5 commits in code: 0e637d66 2026-12-23T13:24:25 dag: back to 120s timeout [pipeline/dag.py]; b7f83f42 2026-12-20T12:44:25 dag: bump task timeout while debugging slow runs [pipeline/dag.py]; 9bbd50af 2 |
| ev_006 | git_log | git:repos/config |  | h2 | 2 commits in config: d6ad3dd2 2026-12-20T13:24:25 README: describe config files []; 1f433658 2026-12-14T00:20:40 Alerting: final thresholds after SRE review [thresholds.yaml] |
| ev_007 | git_diff | git:repos/config |  | h2 | diff d6ad3dd210 (0 changed lines):  |
| ev_008 | get_iam_events | cloud/audit.jsonl+iam.json | h1 | h3,h4 | 962 audit events, statuses {'OK': 21, 'PERMISSION_DENIED': 9} / PERMISSION GAP: sa-orchestrator@fedex-sim.iam denied composer.environments.executeAirflowCommand although a current role grants it; 19:3 |
| ev_009 | get_service_status | cloud/service_status.json+quotas.jsonl | h3 | h1 | service_status: {"services": {"bigquery": {"status": "OK", "since": "2026-12-23T16:44:12.669Z", "message": "", "history": [{"ts": "2026-12-23T16:44:12.669Z", "status": "OK"}]}, "storage": {"status": " |
| ev_010 | get_lineage | lineage.json |  |  | ingest_rates: upstream=[] downstream=['raw.rates', 'marts.revenue_daily'] |
| ev_011 | search_tickets | tickets/tickets.jsonl |  |  | 1 tickets: Planned maintenance window |
| ev_012 | search_past_incidents | kb/past_incidents.jsonl |  |  | 4 similar past incidents: Wrong partner base URL in connections; Partner API very slow; Partner rate payload field renamed |
| ev_013 | get_lineage | lineage.json |  |  | sa-orchestrator@fedex-sim.iam: upstream=[] downstream=[] |

## Missing evidence

- Explicit IAM audit log entry showing the service account was disabled or its role removed, with timestamp

## Security notes

- **secret_masked** @ alert, tool outputs, prompts and outputs: 1 sensitive values masked (HIGH_ENTROPYx1)

## Run

- Models: {'fast': 'openai/gpt-oss-20b', 'large': 'openai/gpt-oss-120b'} (seed 42, temperature 0)
- Tokens: 6937 in / 3448 out; LLM calls 2; tool calls 13; writes blocked 0
