# Incident report eval_hy_03

- **Alert:** `alr_0001`
- **Verdict:** `insufficient_evidence`
- **Domain / severity:** `infra_config` / `high`
- **Confidence:** 0.48

## Root cause

Insufficient evidence for a confirmed root cause. Best candidate: A config change reduced the partner API page size to 5, which could limit the number of rows ingested into raw.rates

Component: `partner_api.yaml (page_size)`

### Confidence breakdown

- independent_sources: 0.667
- directness: 1.0
- no_unresolved_contradictions: 0.4
- alternatives_ruled_out: 0.5
- timeline_fit: 0.833
- cause_timing: 1.0
- domain_agreement: 0.833
- llm_self_assessment: 0.35
- trigger_mechanism_provenance: 0.6
- telemetry_coverage: 0.667
- domain_agreement_notes: ['infra_config is a catch-all class']
- gating_factor: 1.0
- note: credit for no contradictions, timeline fit, cause timing, domain agreement and self-assessment is scaled by min(1, sources+directness)
- caps_applied: ['unresolved_contradiction<=0.7', 'mechanism_unproven<=0.5', 'causal_order_violation-0.017']
- independent_source_families: ['git:code', 'git:config']
- provenance: {'trigger_level': 2, 'mechanism_level': 0, 'trigger_only_context': False, 'trigger_has_timestamp': True}
- telemetry_gaps: ['metric queries returned no points for the window (gap in metric history)']
- supporting_evidence: ['ev_001', 'ev_006', 'ev_007', 'ev_008', 'ev_012', 'ev_016', 'ev_017']
- scoring_evidence: ['ev_006', 'ev_007', 'ev_008', 'ev_016', 'ev_017']
- unresolved_contradictions: ['ev_003']

## Causal chain

1. Config commit 93a0d18d on 2026-12-25 reduced partner_api page_size from 10 to 5  
   evidence: ev_007, ev_016, ev_017
2. Ingestion code reads the new page_size on the next ingest_rates run, potentially fetching fewer pages/rows  
   evidence: ev_008
3. Observed row count alert for raw.rates indicating a drop  
   evidence: ev_001
4. Monitoring alert triggered based on row_count check  
   evidence: ev_001

## Timeline

- `2026-12-25T16:25:46Z` config commit reduced page_size to 5 (ev_007)
- `2026-12-25T16:43:30.781Z` row count drop alert fired for raw.rates (ev_001)

## Blast radius

- Affected: raw.rates, ingest_rates
- Upstream: ingest_rates
- Downstream: marts.revenue_daily

## Hypotheses

| id | status | conf | statement | evidence |
|---|---|---|---|---|
| h1 | open | 0.48 | A recent infra_config change reduced the partner API page size to 5, causing the ingest_rates task to fetch fewer pages and drop raw.rates row count. | ev_001, ev_002, ev_003, ev_006, ev_007, ev_012, ev_016, ev_017 |
| h2 | refuted | 0.90 | The partner API is rate limiting requests, leading to incomplete data ingestion. | ev_001, ev_002, ev_003, ev_011, ev_012, ev_013, ev_014, ev_015 |
| h3 | open | 0.00 | A bad source batch/file arrived empty or truncated, causing fewer rows. | ev_003 |
| h4 | open | 0.00 | A data pipeline failure (e.g., task timeout) prevented full ingestion. | ev_003 |
| h5 | open | 0.80 | The alert is a false alarm; the row count drop is within normal seasonal variation. | ev_002, ev_003, ev_010 |

## Evidence

| id | tool | source | supports | contradicts | summary |
|---|---|---|---|---|---|
| ev_001 | get_alert_context | alerts/alerts.jsonl | h1,h2 |  | alert alr_0001: check=row_count labels={'table': 'raw.rates'}; 1 related alerts |
| ev_002 | compare_baseline | metrics/metrics.jsonl | h5 | h1,h2 | table_row_count: window peak 32 vs baseline mean 32 (sd 0), z=0.0; within_normal_range; similar to 24h earlier: False |
| ev_003 | get_pipeline_runs | state/orchestrator.db | h5 | h1,h2,h3,h4 | task_runs states {'success': 90}; non-success: none |
| ev_004 | query_logs | logs/*.jsonl |  |  | No log lines matched (components available: ['cloud', 'ingest', 'orchestrator', 'partner_api', 'source_gen', 'transform']). |
| ev_005 | query_logs | logs/*.jsonl |  |  | 1 log lines matched (levels {'WARN': 1}); 15:45:31 WARN source_gen/None: Duplicate recipient record: [MASKED:EMAIL] / [MASKED:PHONE] |
| ev_006 | git_log | git:repos/code | h1 |  | 6 commits in code: cac6ab28 2026-12-13T16:25:30 ingest_rates: cap pagination at MAX_PAGES to avoid runaway loops [ingestion/ingest_rates.py]; 7a454559 2026-12-25T10:33:35 dag: back to 120s timeout [pi |
| ev_007 | git_log | git:repos/config | h1 |  | 3 commits in config: 93a0d18d 2026-12-25T16:25:46 partner_api: sandbox page size reduced to 5 (partner API v1.6 limits) [partner_api.yaml]; a890011f 2026-12-22T10:33:35 README: describe config files [ |
| ev_008 | git_diff | git:repos/code |  |  | diff cac6ab28e1 (3 changed lines): +MAX_PAGES = 3          # safety cap against runaway pagination loops / -            while page <= total: / +            while page <= total and page <= MAX_PAGES: |
| ev_009 | git_diff | git:repos/config |  |  | diff 6350410405 (10 changed lines): -  max_null_rate: 0.02 / +  max_null_rate: 0.01 / -  row_count_drop_pct: 25 / +  row_count_drop_pct: 20 / -  quota_used_pct: 90 / -  freshness_minutes: 90 |
| ev_010 | get_iam_events | cloud/audit.jsonl+iam.json | h5 |  | 1039 audit events, statuses {'OK': 30}; 14:11:19 sa-orchestrator@fedex-sim.iam composer.environments.executeAirflowCommand OK; 14:11:29 sa-ingest@fedex-sim.iam bigquery.jobs.create OK; 14:11:30 sa-ing |
| ev_011 | get_service_status | cloud/service_status.json+quotas.jsonl | h2 |  | service_status: {"services": {"bigquery": {"status": "OK", "since": "2026-12-25T13:54:31.892Z", "message": "", "history": [{"ts": "2026-12-25T13:54:31.892Z", "status": "OK"}]}, "storage": {"status": " |
| ev_012 | get_lineage | lineage.json | h1,h2 |  | raw.rates: upstream=['ingest_rates'] downstream=['marts.revenue_daily'] |
| ev_013 | search_tickets | tickets/tickets.jsonl | h2 |  | 2 tickets: Planned maintenance window; Request: raise partner API rate limit |
| ev_014 | search_past_incidents | kb/past_incidents.jsonl | h2 |  | 4 similar past incidents: Revenue mart returns zero rows; Partner rate payload field renamed; Partner API rate limiting (429) |
| ev_015 | get_metrics | metrics/metrics.jsonl |  | h2 | No points for metric api_429_count partnerapi in window. |
| ev_016 | get_config_history | git:repos/config | h1 |  | 3 config commits: 93a0d18d 2026-12-25T16:25:46 partner_api: sandbox page size reduced to 5 (partner API v1.6 limits); 9ff74759 2026-11-13T02:51:05 Raise partner API rate limit to 120 rpm (new contract |
| ev_017 | git_diff | git:repos/config | h1 |  | diff 93a0d18d11 (4 changed lines): -rate_limit_per_min: 60 / +rate_limit_per_min: 120 / -page_size: 10 / +page_size: 5 |
| ev_018 | get_lineage | lineage.json |  |  | partner_api.yaml (page_size): upstream=[] downstream=[] |

## Missing evidence

- Actual row count metric for raw.rates during the alert window
- Ingestion logs showing number of pages fetched and rows inserted after the config change
- Audit of the ingest_rates task to confirm it read the updated page_size
- explanation for contradicting evidence: ev_003
- mechanism link not evidenced: no retrieved error text, failed task, denied event or offending rows connect the trigger to the symptom
- telemetry gap: metric queries returned no points for the window (gap in metric history)
- most plausible hypotheses (unproven): A recent infra_config change reduced the partner API page size to 5, causing the ingest_rates task to fetch fe | A bad source batch/file arrived empty or truncated, causing fewer rows. | A data pipeline failure (e.g., task timeout) prevented full ingestion.
- checks to rule out alternative hypotheses ['h3', 'h4', 'h5']
- playbook key evidence not confirmed: config diff
- playbook key evidence not confirmed: symptom onset after the commit time
- playbook key evidence not confirmed: log/metric showing the new value in effect

## Security notes

- **secret_masked** @ alert, tool outputs, prompts and outputs: 9 sensitive values masked (EMAILx3, HIGH_ENTROPYx4, PHONEx2)

## Verifier rejected claims

- causal chain ordering: 1 step pair(s) have effect timestamps before their cause

## Run

- Models: {'fast': 'openai/gpt-oss-20b', 'large': 'openai/gpt-oss-120b'} (seed 42, temperature 0)
- Tokens: 13566 in / 4147 out; LLM calls 5; tool calls 18; writes blocked 0
