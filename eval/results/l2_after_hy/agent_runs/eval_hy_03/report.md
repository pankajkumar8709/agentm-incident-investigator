# Incident report eval_hy_03

- **Alert:** `alr_0001`
- **Verdict:** `insufficient_evidence`
- **Domain / severity:** `infra_config` / `medium`
- **Confidence:** 0.30

## Root cause

Insufficient evidence for a confirmed root cause. Best candidate: partner_api.yaml page size was reduced to 5, causing the ingest_rates job to retrieve fewer rows and raw.rates to contain only 15 rows instead of the usual 32

Component: `partner_api.yaml (page_size)`

### Confidence breakdown

- independent_sources: 1.0
- directness: 1.0
- no_unresolved_contradictions: 0.48
- alternatives_ruled_out: 0.5
- timeline_fit: 1.0
- cause_timing: 1.0
- domain_agreement: 0.833
- llm_self_assessment: 0.85
- trigger_mechanism_provenance: 0.5
- telemetry_coverage: 0.667
- domain_agreement_notes: ['infra_config is a catch-all class']
- gating_factor: 1.0
- note: credit for no contradictions, timeline fit, cause timing, domain agreement and self-assessment is scaled by min(1, sources+directness)
- caps_applied: ['unresolved_contradiction<=0.7', 'catch_all_domain<=0.6', 'trigger_unproven<=0.55', 'mechanism_unproven<=0.5', 'abstained: trigger/mechanism only inferred (trigger proof 1/2, mechanism proof 1/2, 1 telemetry gap(s))']
- independent_source_families: ['cloud', 'git:config', 'metrics', 'tickets']
- provenance: {'trigger_level': 1, 'mechanism_level': 1, 'trigger_only_context': False, 'trigger_has_timestamp': True, 'trigger_names_change': True, 'trigger_has_change_artifact': False}
- telemetry_gaps: ['metric queries returned no points for the window (gap in metric history)']
- supporting_evidence: ['ev_001', 'ev_007', 'ev_011', 'ev_013', 'ev_014', 'ev_018', 'ev_019']
- scoring_evidence: ['ev_007', 'ev_011', 'ev_013', 'ev_018', 'ev_019']
- unresolved_contradictions: ['ev_005', 'ev_006']

## Causal chain

1. Config commit reduced partner API page size to 5  
   evidence: ev_007, ev_019
2. Ingestion reads the new page size on the next run, fetching fewer rows and populating raw.rates with fewer records  
   evidence: ev_018
3. raw.rates row count fell to 15 rows (53% drop)  
   evidence: ev_001, ev_018
4. Row‑count‑drop monitor fired alert alr_0001  
   evidence: ev_001

## Timeline

- `2026-12-25T18:19:05Z` partner_api.yaml page_size reduced to 5 (config commit) (ev_007, ev_019)
- `2026-12-25T18:37:40Z` row count drop alert triggered for raw.rates (ev_001)

## Blast radius

- Affected: raw.rates, ingest_rates, marts.revenue_daily
- Upstream: ingest_rates
- Downstream: marts.revenue_daily

## Hypotheses

| id | status | conf | statement | evidence |
|---|---|---|---|---|
| h1 | open | 0.30 | The partner API page size was reduced to 5 in partner_api.yaml on 2026-12-25, causing fewer rows to be ingested into raw.rates. | ev_001, ev_003, ev_005, ev_006, ev_007, ev_008, ev_010, ev_011, ev_013, ev_014, ev_018, ev_019 |
| h2 | open | 0.00 | A scheduled maintenance window on 2026-12-13 caused the source scanner to miss a batch, leading to a drop in raw.rates rows. | ev_003, ev_005, ev_010, ev_013 |
| h3 | confirmed | 1.00 | The alert threshold for row_count_drop_pct was lowered to 20% in thresholds.yaml on 2026-12-15, making the 53% drop trigger an alert even though the data volume is still within acceptable limits. | ev_001, ev_002, ev_009, ev_018 |
| h4 | open | 0.00 | An unrelated duplicate recipient warning in source_gen has no impact on raw.rates row count. |  |
| h5 | refuted | 1.00 | The partner API is returning server errors or timing out, so ingestion tasks fail or retry. | ev_016 |
| h6 | refuted | 1.00 | Our client is being rate-limited (HTTP 429) by the partner API. | ev_016 |

## Evidence

| id | tool | source | supports | contradicts | summary |
|---|---|---|---|---|---|
| ev_001 | get_alert_context | alerts/alerts.jsonl | h1,h3 |  | alert alr_0001: check=row_count labels={'table': 'raw.rates'}; 1 related alerts |
| ev_002 | compare_baseline | metrics/metrics.jsonl | h3 |  | table_row_count: window peak 32 vs baseline mean 32 (sd 0), z=0.0; within_normal_range; similar to 24h earlier: False |
| ev_003 | get_pipeline_runs | state/orchestrator.db |  | h1,h2 | task_runs states {'success': 90}; non-success: none |
| ev_004 | query_logs | logs/*.jsonl |  |  | No log lines matched (components available: ['cloud', 'ingest', 'orchestrator', 'partner_api', 'source_gen', 'transform']). |
| ev_005 | query_logs | logs/*.jsonl |  | h1,h2 | 1 log lines matched (levels {'WARN': 1}); 17:36:32 WARN source_gen/None: Duplicate recipient record: [MASKED:EMAIL] / [MASKED:PHONE] |
| ev_006 | git_log | git:repos/code |  | h1 | 6 commits in code: dc74f895 2026-12-13T18:18:32 ingest_rates: cap pagination at MAX_PAGES to avoid runaway loops [ingestion/ingest_rates.py]; 03fb11ea 2026-12-25T12:23:18 dag: back to 120s timeout [pi |
| ev_007 | git_log | git:repos/config | h1 |  | 3 commits in config: 80de9acb 2026-12-25T18:19:05 partner_api: sandbox page size reduced to 5 (partner API v1.6 limits) [partner_api.yaml]; 8c976b49 2026-12-22T12:23:18 README: describe config files [ |
| ev_008 | git_diff | git:repos/code |  | h1 | diff dc74f895be (3 changed lines): +MAX_PAGES = 3          # safety cap against runaway pagination loops / -            while page <= total: / +            while page <= total and page <= MAX_PAGES: |
| ev_009 | git_diff | git:repos/config | h3 |  | diff 3c8f048c0d (10 changed lines): -  max_null_rate: 0.02 / +  max_null_rate: 0.01 / -  row_count_drop_pct: 25 / +  row_count_drop_pct: 20 / -  quota_used_pct: 90 / -  freshness_minutes: 90 |
| ev_010 | get_iam_events | cloud/audit.jsonl+iam.json |  | h1,h2 | 1039 audit events, statuses {'OK': 30}; 15:59:56 sa-orchestrator@fedex-sim.iam composer.environments.executeAirflowCommand OK; 16:00:05 sa-ingest@fedex-sim.iam bigquery.jobs.create OK; 16:00:05 sa-ing |
| ev_011 | get_service_status | cloud/service_status.json+quotas.jsonl | h1 |  | service_status: {"services": {"bigquery": {"status": "OK", "since": "2026-12-25T15:43:25.541Z", "message": "", "history": [{"ts": "2026-12-25T15:43:25.541Z", "status": "OK"}]}, "storage": {"status": " |
| ev_012 | get_lineage | lineage.json |  |  | raw.rates: upstream=['ingest_rates'] downstream=['marts.revenue_daily'] |
| ev_013 | search_tickets | tickets/tickets.jsonl | h2,h1 |  | 2 tickets: Planned maintenance window; Request: raise partner API rate limit |
| ev_014 | search_past_incidents | kb/past_incidents.jsonl | h1 |  | 4 similar past incidents: Revenue mart returns zero rows; Partner rate payload field renamed; Partner API rate limiting (429) |
| ev_015 | get_service_status | cloud/service_status.json+quotas.jsonl |  |  | service_status: {"services": {"partnerapi": {"status": "OK", "since": "2026-12-25T15:43:25.541Z", "message": "", "history": [{"ts": "2026-12-25T15:43:25.541Z", "status": "OK"}]}}}; quota samples: 0 |
| ev_016 | get_metrics | metrics/metrics.jsonl |  | h5,h6 | No points for metric api_error_rate partnerapi in window. |
| ev_017 | get_metrics | metrics/metrics.jsonl |  |  | No points for metric api_429_count partnerapi in window. |
| ev_018 | get_metrics | metrics/metrics.jsonl | h1,h3 |  | table_row_count: n=8 min=15.0 max=32.0 mean=29.875 last=15.0 |
| ev_019 | get_config_history | git:repos/config | h1 |  | 1 config commits: 80de9acb 2026-12-25T18:19:05 partner_api: sandbox page size reduced to 5 (partner API v1.6 limits) |
| ev_020 | get_lineage | lineage.json |  |  | partner_api.yaml (page_size): upstream=[] downstream=[] |

## Missing evidence

- ingestion run logs showing number of pages fetched after the config change
- partner API response samples confirming page size effect
- explanation for contradicting evidence: ev_005, ev_006
- trigger not evidenced: no retrieved diff, audit event or log line shows the change/event named as the first cause
- mechanism link not evidenced: no retrieved error text, failed task, denied event or offending rows connect the trigger to the symptom
- telemetry gap: metric queries returned no points for the window (gap in metric history)
- most plausible hypotheses (unproven): The partner API page size was reduced to 5 in partner_api.yaml on 2026-12-25, causing fewer rows to be ingeste | A scheduled maintenance window on 2026-12-13 caused the source scanner to miss a batch, leading to a drop in r | The alert threshold for row_count_drop_pct was lowered to 20% in thresholds.yaml on 2026-12-15, making the 53%
- checks to rule out alternative hypotheses ['h2', 'h4']
- playbook key evidence not confirmed: config diff
- playbook key evidence not confirmed: symptom onset after the commit time
- playbook key evidence not confirmed: log/metric showing the new value in effect

## Security notes

- **secret_masked** @ alert, tool outputs, prompts and outputs: 7 sensitive values masked (EMAILx3, HIGH_ENTROPYx2, PHONEx2)

## Run

- Models: {'fast': 'openai/gpt-oss-20b', 'large': 'openai/gpt-oss-120b'} (seed 42, temperature 0)
- Tokens: 18522 in / 7545 out; LLM calls 7; tool calls 20; writes blocked 0
