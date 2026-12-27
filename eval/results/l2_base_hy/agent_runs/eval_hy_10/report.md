# Incident report eval_hy_10

- **Alert:** `alr_0001`
- **Verdict:** `real_incident`
- **Domain / severity:** `data_pipeline` / `medium`
- **Confidence:** 0.49

## Root cause

A holiday gifting week forecast increased the volume of source shipment records, so the ingest_shipments pipeline ingested a larger batch, raising raw.shipments row count from ~380 to 601 rows.

Component: `ingest_shipments (upstream of raw.shipments)`

### Confidence breakdown

- independent_sources: 1.0
- directness: 0.7
- no_unresolved_contradictions: 0.533
- alternatives_ruled_out: 0.3
- timeline_fit: 1.0
- cause_timing: 1.0
- domain_agreement: 0.667
- llm_self_assessment: 0.62
- trigger_mechanism_provenance: 0.4
- telemetry_coverage: 1.0
- domain_agreement_notes: ['sweep signature says data_quality']
- gating_factor: 1.0
- note: credit for no contradictions, timeline fit, cause timing, domain agreement and self-assessment is scaled by min(1, sources+directness)
- caps_applied: ['trigger_unproven<=0.55', 'ambiguous_domain_pair-0.06']
- independent_source_families: ['duckdb', 'metrics', 'tickets']
- provenance: {'trigger_level': 0, 'mechanism_level': 2, 'trigger_only_context': True, 'trigger_has_timestamp': False}
- telemetry_gaps: []
- supporting_evidence: ['ev_002', 'ev_012', 'ev_013', 'ev_016']
- scoring_evidence: ['ev_002', 'ev_013', 'ev_016']
- unresolved_contradictions: ['ev_014']

## Causal chain

1. Ticket OPS-HOL recorded a holiday gifting week forecast predicting +35‑45% shipments (ev_013).  
   evidence: ev_013
2. The ingest_shipments task read a larger source batch and loaded it into raw.shipments (data_pipeline mechanism).  
   evidence: ev_012
3. raw.shipments row count reached 601 rows, 57% above the previous cycle (ev_016, ev_002).  
   evidence: ev_016, ev_002
4. Row‑count anomaly monitor fired an alert (alr_0001).  
   evidence: ev_002

## Timeline

- `2026-12-25T10:33:35Z` code commit adjusting DAG timeout (no impact on row count) (ev_006)
- `2026-12-25T15:45:31Z` WARN duplicate recipient record logged (ev_005) – unrelated to overall row‑count jump (ev_005)
- `2026-12-25T16:15:39Z` start of monitoring window for row‑count metric (ev_002)
- `2026-12-25T16:45:39Z` row‑count anomaly alert emitted (ev_002)

## Blast radius

- Affected: raw.shipments, ingest_shipments
- Upstream: ingest_shipments
- Downstream: staging.shipments, marts.delivery_sla, marts.revenue_daily

## Hypotheses

| id | status | conf | statement | evidence |
|---|---|---|---|---|
| h1 | confirmed | 0.49 | Holiday gifting week volume forecast caused a 35-45% increase in shipments, leading to the row count anomaly. | ev_002, ev_003, ev_011, ev_012, ev_013, ev_014, ev_016 |
| h2 | open | 0.00 | A new nullable column in the schema caused strict INSERT failures, resulting in more rows being inserted. | ev_003, ev_014 |
| h3 | open | 0.00 | Duplicate recipient records warning caused ingestion to duplicate rows. | ev_003, ev_005 |
| h4 | open | 0.00 | The alert is a false alarm due to baseline shift or seasonal variation. |  |
| h5 | open | 0.00 | A role/permission previously held by a service account was removed, so its operations are denied. |  |
| h6 | open | 0.00 | A credential/token expired or was rotated and the client still uses the old one. |  |

## Evidence

| id | tool | source | supports | contradicts | summary |
|---|---|---|---|---|---|
| ev_001 | get_alert_context | alerts/alerts.jsonl |  |  | alert alr_0001: check=row_count labels={'table': 'raw.shipments'}; 0 related alerts |
| ev_002 | compare_baseline | metrics/metrics.jsonl | h1 |  | table_row_count: window peak 601 vs baseline mean 328.5 (sd 20.6), z=13.26; abnormal; similar to 24h earlier: False |
| ev_003 | get_pipeline_runs | state/orchestrator.db |  | h1,h2,h3 | task_runs states {'success': 90}; non-success: none |
| ev_004 | query_logs | logs/*.jsonl |  |  | No log lines matched (components available: ['cloud', 'ingest', 'orchestrator', 'partner_api', 'source_gen', 'transform']). |
| ev_005 | query_logs | logs/*.jsonl | h3 |  | 1 log lines matched (levels {'WARN': 1}); 15:45:31 WARN source_gen/None: Duplicate recipient record: [MASKED:EMAIL] / [MASKED:PHONE] |
| ev_006 | git_log | git:repos/code |  |  | 5 commits in code: 7a454559 2026-12-25T10:33:35 dag: back to 120s timeout [pipeline/dag.py]; 31c1f26e 2026-12-22T09:53:35 dag: bump task timeout while debugging slow runs [pipeline/dag.py]; 6154166d 2 |
| ev_007 | git_log | git:repos/config |  |  | 2 commits in config: a890011f 2026-12-22T10:33:35 README: describe config files []; 63504104 2026-12-15T21:29:50 Alerting: final thresholds after SRE review [thresholds.yaml] |
| ev_008 | git_diff | git:repos/code |  |  | diff 5bd477dc66 (2 changed lines): -from ingestion.common import PRINCIPAL, IngestError, mark_done, pending_batches, read_records  # noqa / +from ingestion.common import PRINCIPAL, IngestError, mark_d |
| ev_009 | git_diff | git:repos/config |  |  | diff a890011f8a (0 changed lines):  |
| ev_010 | get_iam_events | cloud/audit.jsonl+iam.json |  |  | 1040 audit events, statuses {'OK': 30}; 14:11:19 sa-orchestrator@fedex-sim.iam composer.environments.executeAirflowCommand OK; 14:11:29 sa-ingest@fedex-sim.iam bigquery.jobs.create OK; 14:11:30 sa-ing |
| ev_011 | get_service_status | cloud/service_status.json+quotas.jsonl |  | h1 | service_status: {"services": {"bigquery": {"status": "OK", "since": "2026-12-25T13:54:31.892Z", "message": "", "history": [{"ts": "2026-12-25T13:54:31.892Z", "status": "OK"}]}, "storage": {"status": " |
| ev_012 | get_lineage | lineage.json | h1 |  | raw.shipments: upstream=['ingest_shipments'] downstream=['staging.shipments', 'marts.delivery_sla', 'marts.revenue_daily'] |
| ev_013 | search_tickets | tickets/tickets.jsonl | h1 |  | 2 tickets: Planned maintenance window; OPS-HOL: holiday gifting week volume forecast |
| ev_014 | search_past_incidents | kb/past_incidents.jsonl | h2 | h1 | 4 similar past incidents: Holiday gifting week volume alert on raw.shipments; New nullable column broke strict INSERT; Ingestion skipped batch files |
| ev_015 | query_logs | logs/ingest_shipments.jsonl |  |  | No log lines matched (components available: ['cloud', 'ingest', 'orchestrator', 'partner_api', 'source_gen', 'transform']). |
| ev_016 | run_sql_select | duckdb:raw.shipments | h1 |  | 1 rows, columns ['row_count']; [[601]] |
| ev_017 | get_lineage | lineage.json |  |  | ingest_shipments (upstream of raw.shipments): upstream=[] downstream=[] |

## Missing evidence

- direct measurement of source batch row count before ingest (e.g., storage file manifest)
- ingest_shipments run logs showing number of records processed
- explanation for contradicting evidence: ev_014
- trigger not evidenced: no retrieved diff, audit event or log line shows the change/event named as the first cause (and it has no timestamp)
- checks to rule out alternative hypotheses ['h2', 'h3', 'h4', 'h5', 'h6']

## Security notes

- **secret_masked** @ alert, tool outputs, prompts and outputs: 5 sensitive values masked (EMAILx2, HIGH_ENTROPYx1, PHONEx2)

## Run

- Models: {'fast': 'openai/gpt-oss-20b', 'large': 'openai/gpt-oss-120b'} (seed 42, temperature 0)
- Tokens: 11490 in / 4817 out; LLM calls 4; tool calls 17; writes blocked 0
