# Incident report eval_hx_07

- **Alert:** `alr_0001`
- **Verdict:** `real_incident`
- **Domain / severity:** `infra_config` / `high`
- **Confidence:** 0.92

## Root cause

A config change on 2026-12-20 reduced the BigQuery queries per hour quota limit from 600 to 240 in quotas.yaml, causing the usage percentage to jump and trigger the quota alert

Component: `quotas.yaml`

### Confidence breakdown

- independent_sources: 1.0
- directness: 1.0
- no_unresolved_contradictions: 1.0
- alternatives_ruled_out: 0.8
- timeline_fit: 1.0
- cause_timing: 1.0
- domain_agreement: 0.625
- llm_self_assessment: 0.9
- trigger_mechanism_provenance: 1.0
- telemetry_coverage: 1.0
- domain_agreement_notes: ['sweep signature says data_quality', 'infra_config is a catch-all class']
- gating_factor: 1.0
- note: credit for no contradictions, timeline fit, cause timing, domain agreement and self-assessment is scaled by min(1, sources+directness)
- caps_applied: []
- independent_source_families: ['cloud', 'git:config', 'metrics']
- provenance: {'trigger_level': 2, 'mechanism_level': 2, 'trigger_only_context': False, 'trigger_has_timestamp': True}
- telemetry_gaps: []
- supporting_evidence: ['ev_002', 'ev_006', 'ev_008', 'ev_010', 'ev_012']
- scoring_evidence: ['ev_002', 'ev_006', 'ev_008', 'ev_010']
- unresolved_contradictions: []

## Causal chain

1. Trigger: config commit dd05e855 modified quotas.yaml limit from 600 to 240  
   evidence: ev_008
2. Mechanism: system reads the new lower limit, so subsequent usage calculations compare against 240 instead of 600  
   evidence: ev_002, ev_010
3. Symptom: quota_used_pct rose to 87% (peak 94%) and usage samples showed 1511% of the new limit  
   evidence: ev_002, ev_010

## Timeline

- `2026-12-20T19:18:37Z` Config commit reduced quota limit (ev_008)
- `2026-12-23T20:57:49.813Z` Quota usage percentage exceeded threshold, alert generated (ev_002, ev_010)

## Blast radius

- Affected: quotas.yaml, bigquery_queries_per_hour
- Upstream: n/a
- Downstream: n/a

## Hypotheses

| id | status | conf | statement | evidence |
|---|---|---|---|---|
| h1 | confirmed | 0.92 | A recent config change reduced the BigQuery query quota limit from 600 to 240, causing the quota to appear nearly exhausted (94%) despite normal usage patterns. | ev_002, ev_006, ev_008, ev_010, ev_012 |
| h2 | refuted | 0.90 | A recent code change introduced a query loop or inefficient SQL that increased query volume, exhausting the existing quota. | ev_002, ev_003, ev_005, ev_008 |
| h3 | refuted | 0.90 | A GCP service degradation or quota enforcement bug caused false quota exhaustion alerts. | ev_008, ev_010 |
| h4 | refuted | 0.85 | The alert is a false positive due to a monitoring threshold misconfiguration or baseline drift. | ev_002 |
| h5 | open | 0.35 | A cloud quota was exhausted (or lowered), so calls are rejected with RESOURCE_EXHAUSTED. |  |
| h6 | open | 0.30 | A cloud service dependency was degraded or unavailable during the window. |  |

## Evidence

| id | tool | source | supports | contradicts | summary |
|---|---|---|---|---|---|
| ev_001 | get_alert_context | alerts/alerts.jsonl |  |  | alert alr_0001: check=quota labels={'quota': 'bigquery_queries_per_hour'}; 0 related alerts |
| ev_002 | compare_baseline | metrics/metrics.jsonl | h1,h2 | h4 | quota_used_pct: window peak 87.08 vs baseline mean 14.21 (sd 19.7), z=3.71; abnormal; similar to 24h earlier: False |
| ev_003 | get_pipeline_runs | state/orchestrator.db |  | h2 | task_runs states {'success': 130}; non-success: none |
| ev_004 | query_logs | logs/*.jsonl |  |  | 2 log lines matched (levels {'WARN': 2}); 18:37:09 WARN source_gen/None: Duplicate recipient record: [MASKED:EMAIL] / [MASKED:PHONE]; 19:54:08 WARN partner_api/None: Auth debug: Authorization: Bearer  |
| ev_005 | git_log | git:repos/code |  | h2 | 6 commits in code: 950c704b 2026-12-23T19:19:08 schema.yml: add not_null contracts on raw tables (data contract rollo… [models/schema.yml]; 0e637d66 2026-12-23T13:24:25 dag: back to 120s timeout [pipe |
| ev_006 | git_log | git:repos/config | h1 |  | 3 commits in config: dd05e855 2026-12-20T19:18:37 Quota: right-size BigQuery query reservation (FinOps review) [quotas.yaml]; d6ad3dd2 2026-12-20T13:24:25 README: describe config files []; 1f433658 20 |
| ev_007 | git_diff | git:repos/code |  |  | diff 950c704b98 (4 changed lines): +    not_null: [shipment_id, customer_id, service_level, origin_hub, dest_hub, weight_kg, declared_value_usd, zone, created_at, promised_at] / +    not_null: [event_ |
| ev_008 | git_diff | git:repos/config | h1 | h2,h3 | diff dd05e8558f (2 changed lines): -    limit: 600 / +    limit: 240 |
| ev_009 | get_iam_events | cloud/audit.jsonl+iam.json |  |  | 1756 audit events, statuses {'OK': 30}; 17:00:34 sa-orchestrator@fedex-sim.iam composer.environments.executeAirflowCommand OK; 17:00:42 sa-ingest@fedex-sim.iam bigquery.jobs.create OK; 17:00:43 sa-ing |
| ev_010 | get_service_status | cloud/service_status.json+quotas.jsonl | h1 | h3 | service_status: {"services": {"bigquery": {"status": "OK", "since": "2026-12-23T16:44:12.669Z", "message": "", "history": [{"ts": "2026-12-23T16:44:12.669Z", "status": "OK"}]}, "storage": {"status": " |
| ev_011 | search_tickets | tickets/tickets.jsonl |  |  | 1 tickets: Planned maintenance window |
| ev_012 | search_past_incidents | kb/past_incidents.jsonl | h1 |  | 2 similar past incidents: Quota exhausted for BigQuery queries per hour; Insert quota hit during replay |
| ev_013 | get_lineage | lineage.json |  |  | quotas.yaml: upstream=[] downstream=[] |

## Missing evidence

- Direct evidence that the BigQuery service reads quotas.yaml at runtime
- Log entry linking the config change to the quota calculation engine

## Security notes

- **secret_masked** @ alert, tool outputs, prompts and outputs: 7 sensitive values masked (BEARER_TOKENx2, EMAILx2, HIGH_ENTROPYx1, PHONEx2)

## Verifier rejected claims

- Alert: monitor emitted a high‑severity "Quota nearly exhausted" alert: no evidence ids cited

## Run

- Models: {'fast': 'openai/gpt-oss-20b', 'large': 'openai/gpt-oss-120b'} (seed 42, temperature 0)
- Tokens: 6867 in / 3002 out; LLM calls 2; tool calls 13; writes blocked 0
