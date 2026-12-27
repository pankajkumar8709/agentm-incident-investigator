# Incident report eval_hy_03

- **Alert:** `alr_0001`
- **Verdict:** `insufficient_evidence`
- **Domain / severity:** `infra_config` / `medium`
- **Confidence:** 0.30

## Root cause

Insufficient evidence for a confirmed root cause. Best candidate: A config change reduced the partner API page size to 5, causing the ingest_rates task to load only 15 rows instead of the usual 32, which triggered the row‑count‑drop alert.

Component: `partner_api.yaml (commit 6076f2f0)`

### Confidence breakdown

- independent_sources: 1.0
- directness: 0.8
- no_unresolved_contradictions: 0.2
- alternatives_ruled_out: 0.667
- timeline_fit: 1.0
- cause_timing: 1.0
- domain_agreement: 0.375
- llm_self_assessment: 0.9
- trigger_mechanism_provenance: 0.0
- telemetry_coverage: 1.0
- domain_agreement_notes: ['triage says data_pipeline', 'sweep signature says data_quality', 'infra_config is a catch-all class']
- gating_factor: 1.0
- note: credit for no contradictions, timeline fit, cause timing, domain agreement and self-assessment is scaled by min(1, sources+directness)
- caps_applied: ['catch_all_domain<=0.6', 'trigger_unproven<=0.55', 'mechanism_unproven<=0.5', 'abstained: trigger/mechanism only inferred (trigger proof 0/2, mechanism proof 0/2, 0 telemetry gap(s))']
- independent_source_families: ['cloud', 'git:config', 'logs']
- provenance: {'trigger_level': 0, 'mechanism_level': 0, 'trigger_only_context': False, 'trigger_has_timestamp': True, 'trigger_names_change': True, 'trigger_has_change_artifact': False}
- telemetry_gaps: []
- supporting_evidence: ['ev_001', 'ev_007', 'ev_011', 'ev_015']
- scoring_evidence: ['ev_007', 'ev_011', 'ev_015']
- unresolved_contradictions: ['ev_008', 'ev_009', 'ev_013']

## Causal chain

1. Config change commit 6076f2f0 on 2026-12-26T11:47:14 reduced partner API page size to 5  
   evidence: ev_007
2. Ingestion task ingest_rates reads the new page size, resulting in fewer API requests and only 15 rows loaded (previously 32)  
   evidence: ev_015, ev_011
3. raw.rates row count fell to 15 rows, a 53% drop versus the prior window  
   evidence: ev_001, ev_015
4. Row‑count‑drop monitor fired alert alr_0001  
   evidence: ev_001

## Timeline

- `2026-12-26T09:38:02Z` ingest_rates loaded 32 rows (4 API requests) (ev_015)
- `2026-12-26T11:47:14Z` config commit reduced partner API page size to 5 (ev_007)
- `2026-12-26T12:04:01Z` ingest_rates loaded 15 rows (3 API requests) after config change (ev_015)
- `2026-12-26T12:06:04.959Z` row‑count‑drop alert alr_0001 triggered (ev_001)

## Blast radius

- Affected: raw.rates, ingest_rates, partner_api.yaml, marts.revenue_daily
- Upstream: ingest_rates
- Downstream: marts.revenue_daily

## Hypotheses

| id | status | conf | statement | evidence |
|---|---|---|---|---|
| h1 | refuted | 0.00 | A planned maintenance window caused the source scanner to miss a batch, leading to a 53% drop in raw.rates row count. | ev_003, ev_007, ev_008, ev_009, ev_011, ev_013, ev_015 |
| h2 | refuted | 0.00 | The partner API returned fewer records due to rate limiting, reducing the source batch size. | ev_003, ev_007, ev_008, ev_009, ev_011, ev_013, ev_015 |
| h3 | open | 0.30 | A recent config change reduced the partner API page size to 5, limiting the number of records ingested. | ev_003, ev_007, ev_008, ev_009, ev_011, ev_013, ev_015 |
| h4 | refuted | 0.00 | A code change capped pagination at MAX_PAGES=3, preventing full ingestion of the source batch. | ev_003, ev_007, ev_008, ev_009, ev_011, ev_013, ev_015 |
| h5 | open | 0.00 | The alert threshold for row count drop was lowered to 20%, causing the alert to fire on a normal 53% drop. | ev_003, ev_007, ev_008, ev_009, ev_011, ev_013 |
| h6 | open | 0.00 | The partner API is returning server errors or timing out, so ingestion tasks fail or retry. |  |
| h7 | open | 0.00 | Our client is being rate-limited (HTTP 429) by the partner API. |  |

## Evidence

| id | tool | source | supports | contradicts | summary |
|---|---|---|---|---|---|
| ev_001 | get_alert_context | alerts/alerts.jsonl |  |  | alert alr_0001: check=row_count labels={'table': 'raw.rates'}; 1 related alerts |
| ev_002 | compare_baseline | metrics/metrics.jsonl |  |  | table_row_count: window peak 32 vs baseline mean 32 (sd 0), z=0.0; within_normal_range; similar to 24h earlier: False |
| ev_003 | get_pipeline_runs | state/orchestrator.db |  | h1,h2,h3,h4,h5 | task_runs states {'success': 90}; non-success: none |
| ev_004 | query_logs | logs/*.jsonl |  |  | No log lines matched (components available: ['cloud', 'ingest', 'orchestrator', 'partner_api', 'source_gen', 'transform']). |
| ev_005 | query_logs | logs/*.jsonl |  |  | 1 log lines matched (levels {'WARN': 1}); 11:07:41 WARN source_gen/None: Duplicate recipient record: [MASKED:EMAIL] / [MASKED:PHONE] |
| ev_006 | git_log | git:repos/code |  |  | 6 commits in code: c76090d9 2026-12-14T11:46:49 ingest_rates: cap pagination at MAX_PAGES to avoid runaway loops [ingestion/ingest_rates.py]; 7c40cd59 2026-12-26T06:03:34 dag: back to 120s timeout [pi |
| ev_007 | git_log | git:repos/config | h3 | h1,h2,h4,h5 | 3 commits in config: 6076f2f0 2026-12-26T11:47:14 partner_api: sandbox page size reduced to 5 (partner API v1.6 limits) [partner_api.yaml]; 63fa90c0 2026-12-23T06:03:34 README: describe config files [ |
| ev_008 | git_diff | git:repos/code | h4 | h1,h2,h3,h5 | diff c76090d96a (3 changed lines): +MAX_PAGES = 3          # safety cap against runaway pagination loops / -            while page <= total: / +            while page <= total and page <= MAX_PAGES: |
| ev_009 | git_diff | git:repos/config | h5 | h1,h2,h3,h4 | diff 1d25ce03c1 (10 changed lines): -  max_null_rate: 0.02 / +  max_null_rate: 0.01 / -  row_count_drop_pct: 25 / +  row_count_drop_pct: 20 / -  quota_used_pct: 90 / -  freshness_minutes: 90 |
| ev_010 | get_iam_events | cloud/audit.jsonl+iam.json |  |  | 1039 audit events, statuses {'OK': 30}; 09:34:54 sa-orchestrator@fedex-sim.iam composer.environments.executeAirflowCommand OK; 09:35:04 sa-ingest@fedex-sim.iam bigquery.jobs.create OK; 09:35:04 sa-ing |
| ev_011 | get_service_status | cloud/service_status.json+quotas.jsonl | h2,h3 | h1,h4,h5 | service_status: {"services": {"bigquery": {"status": "OK", "since": "2026-12-26T09:18:24.717Z", "message": "", "history": [{"ts": "2026-12-26T09:18:24.717Z", "status": "OK"}]}, "storage": {"status": " |
| ev_012 | get_lineage | lineage.json |  |  | raw.rates: upstream=['ingest_rates'] downstream=['marts.revenue_daily'] |
| ev_013 | search_tickets | tickets/tickets.jsonl | h1,h2 | h3,h4,h5 | 2 tickets: Planned maintenance window; Request: raise partner API rate limit |
| ev_014 | search_past_incidents | kb/past_incidents.jsonl |  |  | 4 similar past incidents: Revenue mart returns zero rows; Partner rate payload field renamed; Partner API rate limiting (429) |
| ev_015 | query_logs | logs/ingest.jsonl | h3 | h1,h2,h4 | 9 log lines matched (levels {'INFO': 9}); 09:38:02 INFO ingest/ingest_rates: Loaded 32 rate rows from partner API (4 requests); 09:55:59 INFO ingest/ingest_rates: Loaded 32 rate rows from partner API  |
| ev_016 | get_lineage | lineage.json |  |  | partner_api.yaml (commit 6076f2f0): upstream=[] downstream=[] |

## Missing evidence

- Logs showing the ingestion code reading the page‑size value from partner_api.yaml at runtime
- Explicit metric calculation showing the 53% drop relative to the previous window
- explanation for contradicting evidence: ev_008, ev_009, ev_013
- trigger not evidenced: no retrieved diff, audit event or log line shows the change/event named as the first cause
- mechanism link not evidenced: no retrieved error text, failed task, denied event or offending rows connect the trigger to the symptom
- most plausible hypotheses (unproven): A recent config change reduced the partner API page size to 5, limiting the number of records ingested. | The alert threshold for row count drop was lowered to 20%, causing the alert to fire on a normal 53% drop. | The partner API is returning server errors or timing out, so ingestion tasks fail or retry.
- checks to rule out alternative hypotheses ['h5', 'h6', 'h7']
- playbook key evidence not confirmed: earliest failed task run with error text
- playbook key evidence not confirmed: timeline showing the first failure precedes the alert

## Security notes

- **secret_masked** @ alert, tool outputs, prompts and outputs: 6 sensitive values masked (EMAILx3, HIGH_ENTROPYx1, PHONEx2)

## Run

- Models: {'fast': 'openai/gpt-oss-20b', 'large': 'openai/gpt-oss-120b'} (seed 42, temperature 0)
- Tokens: 9751 in / 4174 out; LLM calls 3; tool calls 16; writes blocked 0
