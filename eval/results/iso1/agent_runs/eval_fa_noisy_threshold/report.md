# Incident report eval_fa_noisy_threshold

- **Alert:** `alr_0001`
- **Verdict:** `false_alarm`
- **Domain / severity:** `infra_config` / `low`
- **Confidence:** 0.75

## Root cause

No relevant configuration changed; the behavior has a different cause.

Component: `raw.scan_events`

### Confidence breakdown

- independent_sources: 0.667
- directness: 0.24
- no_unresolved_contradictions: 1.0
- alternatives_ruled_out: 0.786
- timeline_fit: 1.0
- llm_self_assessment: 0.6
- gating_factor: 0.907
- note: credit for no contradictions, timeline fit and self-assessment is scaled by min(1, sources+directness)
- caps_applied: ['no_direct_evidence<=0.5', 'false_alarm_scored_on_own_evidence']
- independent_source_families: ['metrics', 'tickets']
- supporting_evidence: ['ev_002', 'ev_012']
- scoring_evidence: ['ev_002', 'ev_012']
- unresolved_contradictions: []
- false_alarm_signals: {'metric_within_baseline': True, 'no_failing_tasks': True, 'no_error_logs': True, 'no_recent_change': False, 'platform_healthy': True}
- false_alarm_evidence: {'metric_within_baseline': ['ev_002'], 'no_failing_tasks': ['ev_003'], 'no_error_logs': ['ev_004', 'ev_005'], 'no_recent_change': ['ev_006', 'ev_007'], 'platform_healthy': ['ev_009', 'ev_010']}

## Causal chain

1. search_tickets: 1 tickets: Planned maintenance window  
   evidence: ev_012
2. compare_baseline: freshness_seconds: window peak 165.5 vs baseline mean 208.1 (sd 22.7), z=-1.88; within_normal_range; similar to 24h earlier: False  
   evidence: ev_002

## Timeline

- `2026-12-10T21:13:58.632Z` 1 tickets: Planned maintenance window (ev_012)
- `2026-12-23T08:23:31.000Z` freshness_seconds: window peak 165.5 vs baseline mean 208.1 (sd 22.7), z=-1.88; within_normal_range; similar to 24h earl (ev_002)

## Blast radius

- Affected: staging.scan_events, marts.delivery_sla, marts.hub_throughput, staging.hub_status
- Upstream: ingest_scans
- Downstream: staging.scan_events, marts.delivery_sla, marts.hub_throughput, staging.hub_status

## Hypotheses

| id | status | conf | statement | evidence |
|---|---|---|---|---|
| h1 | refuted | 0.05 | A source batch/file arrived corrupt, empty, truncated or malformed and was loaded into raw. | ev_004, ev_005, ev_014 |
| h2 | refuted | 0.05 | An upstream producer started emitting nulls/default values for a field. | ev_014 |
| h3 | open | 0.15 | Duplicate or late-arriving records distort counts or freshness. |  |
| h4 | refuted | 0.05 | A recent change to a configuration file altered a value (schedule, limit, threshold, connection) that explains the behavior. | ev_004, ev_014 |
| h5 | refuted | 0.05 | A configuration is invalid or missing a required key so a component fails at startup/run. | ev_004 |
| h6 | confirmed | 0.75 | No relevant configuration changed; the behavior has a different cause. | ev_002, ev_012 |
| h7 | open | 0.40 | A column used by downstream models was renamed or dropped in the source/raw layer, breaking consumers that reference the old name. |  |
| h8 | open | 0.25 | A column's type or format changed (e.g. string vs timestamp, units), causing conversion failures or wrong values. |  |

## Evidence

| id | tool | source | supports | contradicts | summary |
|---|---|---|---|---|---|
| ev_001 | get_alert_context | alerts/alerts.jsonl |  |  | alert alr_0001: check=freshness labels={'table': 'raw.scan_events'}; 0 related alerts |
| ev_002 | compare_baseline | metrics/metrics.jsonl | h6 |  | freshness_seconds: window peak 165.5 vs baseline mean 208.1 (sd 22.7), z=-1.88; within_normal_range; similar to 24h earlier: False |
| ev_003 | get_pipeline_runs | state/orchestrator.db |  |  | task_runs states {'success': 80}; non-success: none |
| ev_004 | query_logs | logs/*.jsonl |  | h1,h4,h5 | No log lines matched (components available: ['cloud', 'ingest', 'orchestrator', 'partner_api', 'source_gen', 'transform']). |
| ev_005 | query_logs | logs/*.jsonl | h1 |  | 1 log lines matched (levels {'WARN': 1}); 08:10:02 WARN source_gen/None: Duplicate recipient record: [MASKED:EMAIL] / [MASKED:PHONE] |
| ev_006 | git_log | git:repos/code |  |  | 5 commits in code: f9d11804 2026-12-23T02:51:28 dag: back to 120s timeout [pipeline/dag.py]; 8952ca98 2026-12-20T02:11:28 dag: bump task timeout while debugging slow runs [pipeline/dag.py]; 3a0d06ad 2 |
| ev_007 | git_log | git:repos/config |  |  | 2 commits in config: 3d6b3fb1 2026-12-20T02:51:28 README: describe config files []; 28d9fe9b 2026-12-13T13:47:43 Alerting: final thresholds after SRE review [thresholds.yaml] |
| ev_008 | git_diff | git:repos/config |  |  | diff 28d9fe9b0b (10 changed lines): -  max_null_rate: 0.02 / +  max_null_rate: 0.01 / -  row_count_drop_pct: 25 / +  row_count_drop_pct: 20 / -  quota_used_pct: 90 / -  freshness_minutes: 90 |
| ev_009 | get_iam_events | cloud/audit.jsonl+iam.json |  |  | 921 audit events, statuses {'OK': 30}; 06:30:25 sa-orchestrator@fedex-sim.iam composer.environments.executeAirflowCommand OK; 06:30:36 sa-ingest@fedex-sim.iam bigquery.jobs.create OK; 06:30:36 sa-inge |
| ev_010 | get_service_status | cloud/service_status.json+quotas.jsonl |  |  | service_status: {"services": {"bigquery": {"status": "OK", "since": "2026-12-23T06:13:46.438Z", "message": "", "history": [{"ts": "2026-12-23T06:13:46.438Z", "status": "OK"}]}, "storage": {"status": " |
| ev_011 | get_lineage | lineage.json |  |  | raw.scan_events: upstream=['ingest_scans'] downstream=['staging.scan_events', 'marts.delivery_sla', 'marts.hub_throughput', 'staging.hub_status'] |
| ev_012 | search_tickets | tickets/tickets.jsonl | h6 |  | 1 tickets: Planned maintenance window |
| ev_013 | search_past_incidents | kb/past_incidents.jsonl |  |  | 4 similar past incidents: Late source batches caused freshness alert; scan_events load failing after upstream column rename; Insert quota hit during replay |
| ev_014 | get_metrics | metrics/metrics.jsonl |  | h1,h2,h4 | No points for metric dq_null_rate raw.scan_events in window. |

## Missing evidence

- none identified

## Security notes

- **secret_masked** @ alert, tool outputs, prompts and outputs: 5 sensitive values masked (EMAILx2, HIGH_ENTROPYx1, PHONEx2)

## Run

- Models: {'fast': 'openai/gpt-oss-20b', 'large': 'openai/gpt-oss-120b'} (seed 42, temperature 0)
- Tokens: 13284 in / 1979 out; LLM calls 5; tool calls 14; writes blocked 0
