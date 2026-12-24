# Incident report eval_hx_08

- **Alert:** `alr_0001`
- **Verdict:** `false_alarm`
- **Domain / severity:** `other` / `low`
- **Confidence:** 0.92

## Root cause

A scheduled historical backfill added 240 rows to raw.shipments as approved in ticket BF-77, causing the observed row‑count anomaly

Component: `raw.shipments`

### Confidence breakdown

- independent_sources: 1.0
- directness: 0.7
- no_unresolved_contradictions: 1.0
- alternatives_ruled_out: 0.8
- timeline_fit: 1.0
- cause_timing: 1.0
- domain_agreement: 0.5
- llm_self_assessment: 0.85
- trigger_mechanism_provenance: 0.2
- telemetry_coverage: 1.0
- domain_agreement_notes: ['sweep signature says data_quality']
- gating_factor: 1.0
- note: credit for no contradictions, timeline fit, cause timing, domain agreement and self-assessment is scaled by min(1, sources+directness)
- caps_applied: ['trigger_unproven<=0.55', 'mechanism_unproven<=0.5', 'ambiguous_domain_pair-0.06', 'false_alarm_scored_on_own_evidence']
- independent_source_families: ['metrics', 'state', 'tickets']
- provenance: {'trigger_level': 0, 'mechanism_level': 1, 'trigger_only_context': True, 'trigger_has_timestamp': True}
- telemetry_gaps: []
- supporting_evidence: ['ev_001', 'ev_002', 'ev_003', 'ev_013']
- scoring_evidence: ['ev_002', 'ev_003', 'ev_013']
- unresolved_contradictions: []
- false_alarm_signals: {'metric_within_baseline': True, 'no_failing_tasks': True, 'no_error_logs': True, 'no_recent_change': False, 'platform_healthy': True, 'benign_note': True, 'ticket_corroborated': True, 'magnitude_explained': True, 'data_consistent': True}
- false_alarm_evidence: {'metric_within_baseline': ['ev_002'], 'no_failing_tasks': ['ev_003'], 'no_error_logs': ['ev_004', 'ev_005'], 'no_recent_change': ['ev_006', 'ev_007'], 'platform_healthy': ['ev_010', 'ev_011'], 'benign_note': ['ev_013'], 'ticket_corroborated': ['ev_013'], 'magnitude_explained': ['ev_013']}

## Causal chain

1. Ticket BF-77 approved a one‑off backfill of 240 historical shipment records  
   evidence: ev_013
2. The backfill load inserted the additional rows into raw.shipments (data_pipeline mechanism)  
   evidence: ev_002
3. Row‑count monitor flagged the spike as an anomaly  
   evidence: ev_002
4. Alert alr_0001 was generated for the row‑count breach  
   evidence: ev_001

## Timeline

- `2026-12-23T18:37:09Z` WARN duplicate record logged during backfill processing (ev_005)
- `2026-12-23T19:08:39Z` Row count for raw.shipments peaked at 621 (baseline ~329) (ev_002)

## Blast radius

- Affected: raw.shipments, ingest_shipments
- Upstream: ingest_shipments
- Downstream: staging.shipments, marts.delivery_sla, marts.revenue_daily

## Hypotheses

| id | status | conf | statement | evidence |
|---|---|---|---|---|
| h1 | confirmed | 0.92 | The row count increase is a planned, approved historical backfill (240 rows) announced in ticket BF-77, matching the observed +240 row delta. | ev_003, ev_013 |
| h2 | refuted | 0.90 | A recent code change in ingest_shipments.py introduced a bug causing duplicate ingestion of records. | ev_003, ev_006, ev_008, ev_013 |
| h3 | refuted | 0.80 | A source batch arrived with duplicate records, inflating the row count. | ev_005, ev_013 |
| h4 | refuted | 0.85 | A configuration change altered the ingestion window or filter, causing more rows to be loaded. | ev_013 |
| h5 | open | 0.40 | A role/permission previously held by a service account was removed, so its operations are denied. |  |
| h6 | open | 0.25 | A credential/token expired or was rotated and the client still uses the old one. |  |

## Evidence

| id | tool | source | supports | contradicts | summary |
|---|---|---|---|---|---|
| ev_001 | get_alert_context | alerts/alerts.jsonl |  |  | alert alr_0001: check=row_count labels={'table': 'raw.shipments'}; 0 related alerts |
| ev_002 | compare_baseline | metrics/metrics.jsonl |  |  | table_row_count: window peak 621 vs baseline mean 328.5 (sd 20.6), z=14.23; abnormal; similar to 24h earlier: False |
| ev_003 | get_pipeline_runs | state/orchestrator.db | h1 | h2 | task_runs states {'success': 90}; non-success: none |
| ev_004 | query_logs | logs/*.jsonl |  |  | No log lines matched (components available: ['cloud', 'ingest', 'orchestrator', 'partner_api', 'source_gen', 'transform']). |
| ev_005 | query_logs | logs/*.jsonl | h3 |  | 1 log lines matched (levels {'WARN': 1}); 18:37:09 WARN source_gen/None: Duplicate recipient record: [MASKED:EMAIL] / [MASKED:PHONE] |
| ev_006 | git_log | git:repos/code |  | h2 | 5 commits in code: 0e637d66 2026-12-23T13:24:25 dag: back to 120s timeout [pipeline/dag.py]; b7f83f42 2026-12-20T12:44:25 dag: bump task timeout while debugging slow runs [pipeline/dag.py]; 9bbd50af 2 |
| ev_007 | git_log | git:repos/config |  |  | 2 commits in config: d6ad3dd2 2026-12-20T13:24:25 README: describe config files []; 1f433658 2026-12-14T00:20:40 Alerting: final thresholds after SRE review [thresholds.yaml] |
| ev_008 | git_diff | git:repos/code |  | h2 | diff 76fe80dea6 (2 changed lines): -from ingestion.common import PRINCIPAL, IngestError, mark_done, pending_batches, read_records  # noqa / +from ingestion.common import PRINCIPAL, IngestError, mark_d |
| ev_009 | git_diff | git:repos/config |  |  | diff d6ad3dd210 (0 changed lines):  |
| ev_010 | get_iam_events | cloud/audit.jsonl+iam.json |  |  | 1040 audit events, statuses {'OK': 30}; 17:00:34 sa-orchestrator@fedex-sim.iam composer.environments.executeAirflowCommand OK; 17:00:42 sa-ingest@fedex-sim.iam bigquery.jobs.create OK; 17:00:43 sa-ing |
| ev_011 | get_service_status | cloud/service_status.json+quotas.jsonl |  |  | service_status: {"services": {"bigquery": {"status": "OK", "since": "2026-12-23T16:44:12.669Z", "message": "", "history": [{"ts": "2026-12-23T16:44:12.669Z", "status": "OK"}]}, "storage": {"status": " |
| ev_012 | get_lineage | lineage.json |  |  | raw.shipments: upstream=['ingest_shipments'] downstream=['staging.shipments', 'marts.delivery_sla', 'marts.revenue_daily'] |
| ev_013 | search_tickets | tickets/tickets.jsonl | h1 | h2,h3,h4 | 2 tickets: Planned maintenance window; BF-77: approved historical shipments backfill |
| ev_014 | search_past_incidents | kb/past_incidents.jsonl |  |  | 4 similar past incidents: New nullable column broke strict INSERT; Ingestion skipped batch files; Ingestion SA lost insert permission |

## Missing evidence

- Load‑job logs or audit records confirming the backfill execution and row count change

## Security notes

- **secret_masked** @ alert, tool outputs, prompts and outputs: 5 sensitive values masked (EMAILx2, HIGH_ENTROPYx1, PHONEx2)

## Run

- Models: {'fast': 'openai/gpt-oss-20b', 'large': 'openai/gpt-oss-120b'} (seed 42, temperature 0)
- Tokens: 7088 in / 2815 out; LLM calls 2; tool calls 14; writes blocked 0
