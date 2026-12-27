# Incident report eval_hy_10

- **Alert:** `alr_0001`
- **Verdict:** `insufficient_evidence`
- **Domain / severity:** `other` / `low`
- **Confidence:** 0.30

## Root cause

Insufficient evidence for a confirmed root cause. Best candidate: Row count rise in raw.shipments was caused by a higher shipment volume due to the holiday gifting week forecast (OPS‑HOL ticket).

Component: `raw.shipments`

### Confidence breakdown

- independent_sources: 1.0
- directness: 0.5
- no_unresolved_contradictions: 1.0
- alternatives_ruled_out: 0.5
- timeline_fit: 0.6
- cause_timing: 1.0
- domain_agreement: 0.5
- llm_self_assessment: 0.82
- trigger_mechanism_provenance: 0.2
- telemetry_coverage: 1.0
- domain_agreement_notes: ['sweep signature says data_quality', 'other is a catch-all class']
- gating_factor: 1.0
- note: credit for no contradictions, timeline fit, cause timing, domain agreement and self-assessment is scaled by min(1, sources+directness)
- caps_applied: ['no_direct_evidence<=0.5', 'false_alarm_scored_on_own_evidence', 'false_alarm_vetoed: ev_002: metric abnormal vs baseline and not seasonal']
- independent_source_families: ['metrics', 'state', 'tickets']
- provenance: {'trigger_level': 0, 'mechanism_level': 1, 'trigger_only_context': True, 'trigger_has_timestamp': False, 'trigger_names_change': False, 'trigger_has_change_artifact': False}
- telemetry_gaps: []
- supporting_evidence: ['ev_001', 'ev_002', 'ev_003', 'ev_013']
- scoring_evidence: ['ev_002', 'ev_003', 'ev_013']
- unresolved_contradictions: []
- false_alarm_signals: {'metric_within_baseline': False, 'no_failing_tasks': True, 'no_error_logs': True, 'no_recent_change': False, 'platform_healthy': True, 'data_consistent': True}
- false_alarm_evidence: {'metric_within_baseline': ['ev_002'], 'no_failing_tasks': ['ev_003'], 'no_error_logs': ['ev_004', 'ev_005'], 'no_recent_change': ['ev_006', 'ev_007'], 'platform_healthy': ['ev_010', 'ev_011']}

## Causal chain

1. Trigger: business forecast ticket OPS‑HOL announced a +35‑45% shipment volume increase for the holiday gifting week.  
   evidence: ev_013
2. Mechanism: the source batch delivered more rows, raising raw.shipments count from ~381 to 601 within the monitoring window.  
   evidence: ev_002, ev_003
3. Symptom: monitoring alert flagged a row‑count anomaly for raw.shipments.  
   evidence: ev_001
4. Alert: row_count monitor generated alr_0001 at 2026‑12‑25T18:37:47Z.  
   evidence: ev_001

## Timeline

- `2026-12-25` OPS‑HOL ticket published forecasting higher shipment volume (ev_013)
- `2026-12-25T18:07:47Z` Start of monitoring window; raw.shipments row count begins rising (ev_002)
- `2026-12-25T18:37:47Z` Row‑count alert alr_0001 triggered (ev_001)

## Blast radius

- Affected: raw.shipments, staging.shipments, marts.delivery_sla, marts.revenue_daily
- Upstream: ingest_shipments
- Downstream: staging.shipments, marts.delivery_sla, marts.revenue_daily

## Hypotheses

| id | status | conf | statement | evidence |
|---|---|---|---|---|
| h1 | open | 0.30 | The row count increase is due to the holiday gifting week volume forecast (+35-45%) announced in ticket OPS-HOL, which explains the 57% rise as a planned seasonal spike. | ev_002, ev_013 |
| h2 | open | 0.00 | Duplicate recipient records in the source batch caused an inflated row count. |  |
| h3 | open | 0.00 | A schema change added a nullable column, breaking strict INSERT and causing more rows to be loaded. |  |
| h4 | open | 0.00 | An ingestion task failure led to partial load and row count anomaly. |  |
| h5 | open | 0.40 | A role/permission previously held by a service account was removed, so its operations are denied. |  |
| h6 | open | 0.25 | A credential/token expired or was rotated and the client still uses the old one. |  |

## Evidence

| id | tool | source | supports | contradicts | summary |
|---|---|---|---|---|---|
| ev_001 | get_alert_context | alerts/alerts.jsonl |  |  | alert alr_0001: check=row_count labels={'table': 'raw.shipments'}; 0 related alerts |
| ev_002 | compare_baseline | metrics/metrics.jsonl | h1 |  | table_row_count: window peak 601 vs baseline mean 328.5 (sd 20.6), z=13.26; abnormal; similar to 24h earlier: False |
| ev_003 | get_pipeline_runs | state/orchestrator.db |  |  | task_runs states {'success': 90}; non-success: none |
| ev_004 | query_logs | logs/*.jsonl |  |  | No log lines matched (components available: ['cloud', 'ingest', 'orchestrator', 'partner_api', 'source_gen', 'transform']). |
| ev_005 | query_logs | logs/*.jsonl |  |  | 1 log lines matched (levels {'WARN': 1}); 17:36:32 WARN source_gen/None: Duplicate recipient record: [MASKED:EMAIL] / [MASKED:PHONE] |
| ev_006 | git_log | git:repos/code |  |  | 5 commits in code: 03fb11ea 2026-12-25T12:23:18 dag: back to 120s timeout [pipeline/dag.py]; fdace02c 2026-12-22T11:43:18 dag: bump task timeout while debugging slow runs [pipeline/dag.py]; 9526e911 2 |
| ev_007 | git_log | git:repos/config |  |  | 2 commits in config: 8c976b49 2026-12-22T12:23:18 README: describe config files []; 3c8f048c 2026-12-15T23:19:33 Alerting: final thresholds after SRE review [thresholds.yaml] |
| ev_008 | git_diff | git:repos/code |  |  | diff 68530b4656 (2 changed lines): -from ingestion.common import PRINCIPAL, IngestError, mark_done, pending_batches, read_records  # noqa / +from ingestion.common import PRINCIPAL, IngestError, mark_d |
| ev_009 | git_diff | git:repos/config |  |  | diff 8c976b49d7 (0 changed lines):  |
| ev_010 | get_iam_events | cloud/audit.jsonl+iam.json |  |  | 1040 audit events, statuses {'OK': 30}; 15:59:56 sa-orchestrator@fedex-sim.iam composer.environments.executeAirflowCommand OK; 16:00:05 sa-ingest@fedex-sim.iam bigquery.jobs.create OK; 16:00:05 sa-ing |
| ev_011 | get_service_status | cloud/service_status.json+quotas.jsonl |  |  | service_status: {"services": {"bigquery": {"status": "OK", "since": "2026-12-25T15:43:25.541Z", "message": "", "history": [{"ts": "2026-12-25T15:43:25.541Z", "status": "OK"}]}, "storage": {"status": " |
| ev_012 | get_lineage | lineage.json |  |  | raw.shipments: upstream=['ingest_shipments'] downstream=['staging.shipments', 'marts.delivery_sla', 'marts.revenue_daily'] |
| ev_013 | search_tickets | tickets/tickets.jsonl | h1 |  | 2 tickets: Planned maintenance window; OPS-HOL: holiday gifting week volume forecast |
| ev_014 | search_past_incidents | kb/past_incidents.jsonl |  |  | 4 similar past incidents: Holiday gifting week volume alert on raw.shipments; New nullable column broke strict INSERT; Ingestion skipped batch files |

## Missing evidence

- Direct source‑system metrics showing the actual shipment volume for the window would confirm the volume surge
- false-alarm check not run or inconclusive: benign note
- false-alarm claim contradicted: ev_002: metric abnormal vs baseline and not seasonal
- direct evidence of the mechanism (error text, diff or audit event stating the cause)
- timestamps proving the cause precedes the effect
- trigger not evidenced: no retrieved diff, audit event or log line shows the change/event named as the first cause (and it has no timestamp)
- mechanism link not evidenced: no retrieved error text, failed task, denied event or offending rows connect the trigger to the symptom
- most plausible hypotheses (unproven): The row count increase is due to the holiday gifting week volume forecast (+35-45%) announced in ticket OPS-HO | Duplicate recipient records in the source batch caused an inflated row count. | A schema change added a nullable column, breaking strict INSERT and causing more rows to be loaded.
- checks to rule out alternative hypotheses ['h2', 'h3', 'h4', 'h5', 'h6']
- playbook key evidence not confirmed: data-level evidence (query result) showing the anomaly
- playbook key evidence not confirmed: onset aligned with a batch/load run
- playbook key evidence not confirmed: no code or config change in the window

## Security notes

- **secret_masked** @ alert, tool outputs, prompts and outputs: 5 sensitive values masked (EMAILx2, HIGH_ENTROPYx1, PHONEx2)

## Run

- Models: {'fast': 'openai/gpt-oss-20b', 'large': 'openai/gpt-oss-120b'} (seed 42, temperature 0)
- Tokens: 6934 in / 2607 out; LLM calls 2; tool calls 14; writes blocked 0
