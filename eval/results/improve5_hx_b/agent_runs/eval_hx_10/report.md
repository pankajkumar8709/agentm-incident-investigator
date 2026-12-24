# Incident report eval_hx_10

- **Alert:** `alr_0001`
- **Verdict:** `insufficient_evidence`
- **Domain / severity:** `data_pipeline` / `medium`
- **Confidence:** 0.44

## Root cause

Insufficient evidence for a confirmed root cause. Best candidate: Row count for raw.scan_events dropped; evidence shows lower ingestion event volume but no definitive trigger such as a confirmed source‑batch delay or a proven timeout‑induced truncation.

Component: `raw.scan_events`

### Confidence breakdown

- independent_sources: 1.0
- directness: 0.24
- no_unresolved_contradictions: 1.0
- alternatives_ruled_out: 0.4
- timeline_fit: 1.0
- cause_timing: 1.0
- domain_agreement: 0.667
- llm_self_assessment: 0.35
- trigger_mechanism_provenance: 0.5
- telemetry_coverage: 1.0
- domain_agreement_notes: ['sweep signature says data_quality']
- gating_factor: 1.0
- note: credit for no contradictions, timeline fit, cause timing, domain agreement and self-assessment is scaled by min(1, sources+directness)
- caps_applied: ['no_direct_evidence<=0.5', 'ambiguous_domain_pair-0.06']
- independent_source_families: ['git:code', 'metrics', 'tickets']
- provenance: {'trigger_level': 1, 'mechanism_level': 1, 'trigger_only_context': True, 'trigger_has_timestamp': True}
- telemetry_gaps: []
- supporting_evidence: ['ev_001', 'ev_006', 'ev_012', 'ev_013', 'ev_014']
- scoring_evidence: ['ev_006', 'ev_012', 'ev_014']
- unresolved_contradictions: []

## Causal chain

1. Potential trigger: source scanner network maintenance scheduled for 2026‑12‑11 expecting late batches  
   evidence: ev_012
2. Potential trigger: DAG timeout reduced to 120 s in pipeline code commit  
   evidence: ev_006
3. Mechanism: ingestion pipeline processed fewer events (events_ingested metric dropped to 24)  
   evidence: ev_014
4. Symptom: raw.scan_events row count fell to 290 rows  
   evidence: ev_001
5. Alert fired by row‑count monitor  
   evidence: ev_001

## Timeline

- `2026-12-23T13:24:25Z` Pipeline DAG timeout changed to 120 s (commit 0e637d66) (ev_006)
- `2026-12-23T18:37:09Z` WARN log about duplicate recipient (unrelated) (ev_005)
- `2026-12-23T19:07:09Z` Metrics window start for row‑count check (ev_001)
- `2026-12-23T19:37:09.284Z` Row‑count drop alert fired (ev_001)

## Blast radius

- Affected: raw.scan_events, ingest_scans
- Upstream: ingest_scans
- Downstream: staging.scan_events, marts.delivery_sla, marts.hub_throughput, staging.hub_status

## Hypotheses

| id | status | conf | statement | evidence |
|---|---|---|---|---|
| h1 | open | 0.44 | Source scanner network maintenance (ticket 2026-12-11) caused late or truncated scan batches, leading to the row count drop. | ev_002, ev_012, ev_013, ev_014, ev_015, ev_017 |
| h2 | open | 0.70 | The row count drop is a false alarm due to natural variance, as the metric is within the normal baseline range (z=2.58). | ev_002, ev_003, ev_014, ev_017 |
| h3 | open | 0.15 | A recent change in the ingestion pipeline or configuration (e.g., timeout changes in dag.py) altered the ingestion behavior, causing fewer rows to be loaded. | ev_002, ev_003, ev_006, ev_017 |
| h4 | refuted | 0.95 | Data quality issues in the incoming batch (e.g., duplicates or nulls) caused the row count to appear lower, although ingestion code is unchanged. | ev_002, ev_005, ev_014, ev_016 |
| h5 | open | 0.05 | A column used by downstream models was renamed or dropped in the source/raw layer, breaking consumers that reference the old name. |  |
| h6 | open | 0.05 | A column's type or format changed (e.g. string vs timestamp, units), causing conversion failures or wrong values. |  |

## Evidence

| id | tool | source | supports | contradicts | summary |
|---|---|---|---|---|---|
| ev_001 | get_alert_context | alerts/alerts.jsonl |  |  | alert alr_0001: check=row_count labels={'table': 'raw.scan_events'}; 1 related alerts |
| ev_002 | compare_baseline | metrics/metrics.jsonl | h2 | h1,h3,h4 | table_row_count: window peak 482 vs baseline mean 375.2 (sd 41.4), z=2.58; within_normal_range; similar to 24h earlier: False |
| ev_003 | get_pipeline_runs | state/orchestrator.db | h2 | h3 | task_runs states {'success': 90}; non-success: none |
| ev_004 | query_logs | logs/*.jsonl |  |  | No log lines matched (components available: ['cloud', 'ingest', 'orchestrator', 'partner_api', 'source_gen', 'transform']). |
| ev_005 | query_logs | logs/*.jsonl | h4 |  | 1 log lines matched (levels {'WARN': 1}); 18:37:09 WARN source_gen/None: Duplicate recipient record: [MASKED:EMAIL] / [MASKED:PHONE] |
| ev_006 | git_log | git:repos/code | h3 |  | 5 commits in code: 0e637d66 2026-12-23T13:24:25 dag: back to 120s timeout [pipeline/dag.py]; b7f83f42 2026-12-20T12:44:25 dag: bump task timeout while debugging slow runs [pipeline/dag.py]; 9bbd50af 2 |
| ev_007 | git_log | git:repos/config |  |  | 2 commits in config: d6ad3dd2 2026-12-20T13:24:25 README: describe config files []; 1f433658 2026-12-14T00:20:40 Alerting: final thresholds after SRE review [thresholds.yaml] |
| ev_008 | git_diff | git:repos/config |  |  | diff 1f43365841 (10 changed lines): -  max_null_rate: 0.02 / +  max_null_rate: 0.01 / -  row_count_drop_pct: 25 / +  row_count_drop_pct: 20 / -  quota_used_pct: 90 / -  freshness_minutes: 90 |
| ev_009 | get_iam_events | cloud/audit.jsonl+iam.json |  |  | 1040 audit events, statuses {'OK': 30}; 17:00:34 sa-orchestrator@fedex-sim.iam composer.environments.executeAirflowCommand OK; 17:00:42 sa-ingest@fedex-sim.iam bigquery.jobs.create OK; 17:00:43 sa-ing |
| ev_010 | get_service_status | cloud/service_status.json+quotas.jsonl |  |  | service_status: {"services": {"bigquery": {"status": "OK", "since": "2026-12-23T16:44:12.669Z", "message": "", "history": [{"ts": "2026-12-23T16:44:12.669Z", "status": "OK"}]}, "storage": {"status": " |
| ev_011 | get_lineage | lineage.json |  |  | raw.scan_events: upstream=['ingest_scans'] downstream=['staging.scan_events', 'marts.delivery_sla', 'marts.hub_throughput', 'staging.hub_status'] |
| ev_012 | search_tickets | tickets/tickets.jsonl | h1 |  | 1 tickets: Planned maintenance window |
| ev_013 | search_past_incidents | kb/past_incidents.jsonl | h1 |  | 4 similar past incidents: Late source batches caused freshness alert; scan_events load failing after upstream column rename; Insert quota hit during replay |
| ev_014 | get_metrics | metrics/metrics.jsonl | h1,h4 | h2 | events_ingested: n=9 min=18.0 max=283.0 mean=56.2222 last=24.0 |
| ev_015 | get_metrics | metrics/metrics.jsonl |  | h1 | freshness_seconds: n=8 min=162.542953 max=177.335821 mean=168.6799 last=165.042719 |
| ev_016 | run_sql_select | duckdb:raw.scan_events |  | h4 | 1 rows, columns ['total', 'distinct_events', 'dup_count']; [[290, 290, 0]] |
| ev_017 | get_metrics | metrics/metrics.jsonl | h2 | h1,h3 | table_row_count: n=8 min=290.0 max=482.0 mean=377.875 last=290.0 |

## Missing evidence

- Task‑level logs showing whether the ingestion run hit the 120 s timeout and terminated early
- Exact timestamps and row counts of source scan batches arriving during the window
- Audit of any batch truncation or partial load events
- direct evidence of the mechanism (error text, diff or audit event stating the cause)
- trigger not evidenced: no retrieved diff, audit event or log line shows the change/event named as the first cause
- mechanism link not evidenced: no retrieved error text, failed task, denied event or offending rows connect the trigger to the symptom
- most plausible hypotheses (unproven): Source scanner network maintenance (ticket 2026-12-11) caused late or truncated scan batches, leading to the r | The row count drop is a false alarm due to natural variance, as the metric is within the normal baseline range | A recent change in the ingestion pipeline or configuration (e.g., timeout changes in dag.py) altered the inges
- checks to rule out alternative hypotheses ['h2', 'h3', 'h5', 'h6']
- playbook key evidence not confirmed: earliest failed task run with error text
- playbook key evidence not confirmed: timeline showing the first failure precedes the alert

## Security notes

- **secret_masked** @ alert, tool outputs, prompts and outputs: 4 sensitive values masked (EMAILx2, PHONEx2)

## Verifier rejected claims

- Planned source scanner network maintenance ticket created: timestamp 2026-12-11T00:00:00Z not found in cited evidence

## Run

- Models: {'fast': 'openai/gpt-oss-20b', 'large': 'openai/gpt-oss-120b'} (seed 42, temperature 0)
- Tokens: 15845 in / 5202 out; LLM calls 6; tool calls 17; writes blocked 0
