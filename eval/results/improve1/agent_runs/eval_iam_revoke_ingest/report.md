# Incident report eval_iam_revoke_ingest

- **Alert:** `alr_0004`
- **Verdict:** `real_incident`
- **Domain / severity:** `auth_permissions` / `high`
- **Confidence:** 0.75

## Root cause

The IAM permission 'bigquery.tables.getData' on resource warehouse/raw.hubs was revoked/expired, causing the ingest_shipments task to fail with PERMISSION_DENIED and preventing raw.shipments from being refreshed.

Component: `warehouse/raw.hubs`

### Confidence breakdown

- independent_sources: 0.667
- directness: 1.0
- no_unresolved_contradictions: 1.0
- alternatives_ruled_out: 0.3
- timeline_fit: 1.0
- llm_self_assessment: 0.9
- gating_factor: 1.0
- note: credit for no contradictions, timeline fit and self-assessment is scaled by min(1, sources+directness)
- caps_applied: ['open_alternatives<=0.75']
- independent_source_families: ['cloud', 'logs']
- supporting_evidence: ['ev_001', 'ev_005', 'ev_010', 'ev_014']
- scoring_evidence: ['ev_005', 'ev_010']
- unresolved_contradictions: []

## Causal chain

1. IAM permission revoked or expired for bigquery.tables.getData on warehouse/raw.hubs (PERMISSION_DENIED events).  
   evidence: ev_010
2. ingest_shipments task attempted to read warehouse/raw.hubs and received PERMISSION_DENIED, aborting the run.  
   evidence: ev_005
3. raw.shipments table was not refreshed, remaining stale for >60 minutes.  
   evidence: ev_001
4. Freshness monitor raised alert alr_0004 indicating stale raw.shipments data.  
   evidence: ev_001

## Timeline

- `2026-12-23T16:51:37Z` PERMISSION_DENIED error logged for warehouse/raw.hubs during ingest_shipments (ev_005)
- `2026-12-23T17:03:18.992Z` Freshness alert alr_0004 triggered for raw.shipments (ev_001)

## Blast radius

- Affected: raw.shipments, warehouse/raw.hubs, ingest_shipments
- Upstream: ingest_shipments
- Downstream: staging.shipments, marts.delivery_sla, marts.revenue_daily

## Hypotheses

| id | status | conf | statement | evidence |
|---|---|---|---|---|
| h1 | confirmed | 0.75 | A permission was revoked or expired causing ingestion of raw.shipments to fail with PERMISSION_DENIED. | ev_005, ev_010, ev_014 |
| h2 | open | 0.30 | The source scanner maintenance window caused source batches to be late, leading to stale data. | ev_013, ev_014 |
| h3 | open | 0.20 | Threshold changes in thresholds.yaml triggered the freshness alert but did not cause ingestion failure. | ev_009 |
| h4 | open | 0.10 | No underlying issue; the alert is within expected seasonal variation. |  |
| h5 | refuted | 0.10 | A recent code commit introduced a defect in ingestion/pipeline code that raises errors or mis-parses data. | ev_003, ev_004 |
| h6 | open | 0.10 | Code is unchanged but received an input shape it does not handle. |  |

## Evidence

| id | tool | source | supports | contradicts | summary |
|---|---|---|---|---|---|
| ev_001 | get_alert_context | alerts/alerts.jsonl |  |  | alert alr_0004: check=freshness labels={'table': 'raw.shipments'}; 4 related alerts |
| ev_002 | compare_baseline | metrics/metrics.jsonl |  |  | freshness_seconds: insufficient data (window n=0, baseline n=4); cannot judge abnormality. |
| ev_003 | get_pipeline_runs | state/orchestrator.db |  | h5 | task_runs states {'success': 10, 'failed': 3, 'upstream_failed': 7}; non-success: ingest_shipments=failed (CloudError: PERMISSION_DENIED: Permission 'bigquery.tables.getData' denied on r…); ingest_sca |
| ev_004 | query_logs | logs/*.jsonl |  | h5 | No log lines matched (components available: ['cloud', 'ingest', 'orchestrator', 'partner_api', 'source_gen', 'transform']). |
| ev_005 | query_logs | logs/*.jsonl | h1 |  | 30 log lines matched (levels {'ERROR': 22, 'WARN': 8}); 16:50:10 WARN source_gen/None: Duplicate recipient record: [MASKED:EMAIL] / [MASKED:PHONE]; 16:51:37 ERROR cloud/None: PERMISSION_DENIED: Permis |
| ev_006 | git_log | git:repos/code |  |  | 7 commits in code: fb6817da 2026-12-23T03:20:13 Revert "refactor: tidy sla mart column aliases" [models/marts/mart_delivery_sla.sql]; 159f5f5e 2026-12-23T00:23:17 refactor: tidy sla mart column aliase |
| ev_007 | git_log | git:repos/config |  |  | 2 commits in config: b328d92b 2026-12-19T19:56:21 README: describe config files []; 5524ff11 2026-12-13T06:52:36 Alerting: final thresholds after SRE review [thresholds.yaml] |
| ev_008 | git_diff | git:repos/code |  |  | diff fc36099a04 (2 changed lines): -from ingestion.common import PRINCIPAL, IngestError, mark_done, pending_batches, read_records  # noqa / +from ingestion.common import PRINCIPAL, IngestError, mark_d |
| ev_009 | git_diff | git:repos/config | h3 |  | diff 5524ff1155 (10 changed lines): -  max_null_rate: 0.02 / +  max_null_rate: 0.01 / -  row_count_drop_pct: 25 / +  row_count_drop_pct: 20 / -  quota_used_pct: 90 / -  freshness_minutes: 90 |
| ev_010 | get_iam_events | cloud/audit.jsonl+iam.json | h1 |  | 520 audit events, statuses {'OK': 21, 'PERMISSION_DENIED': 9}; 16:51:36 sa-ingest@fedex-sim.iam bigquery.tables.getData PERMISSION_DENIED; 16:52:36 sa-ingest@fedex-sim.iam bigquery.tables.getData PERM |
| ev_011 | get_service_status | cloud/service_status.json+quotas.jsonl |  |  | service_status: {"services": {"bigquery": {"status": "OK", "since": "2026-12-22T23:28:28.254Z", "message": "", "history": [{"ts": "2026-12-22T23:28:28.254Z", "status": "OK"}]}, "storage": {"status": " |
| ev_012 | get_lineage | lineage.json |  |  | raw.shipments: upstream=['ingest_shipments'] downstream=['staging.shipments', 'marts.delivery_sla', 'marts.revenue_daily'] |
| ev_013 | search_tickets | tickets/tickets.jsonl | h2 |  | 1 tickets: Planned maintenance window |
| ev_014 | search_past_incidents | kb/past_incidents.jsonl | h1,h2 |  | 4 similar past incidents: Late source batches caused freshness alert; New nullable column broke strict INSERT; Ingestion skipped batch files |
| ev_015 | get_lineage | lineage.json |  |  | warehouse/raw.hubs: upstream=[] downstream=[] |

## Missing evidence

- Exact IAM change record (who/when permission was revoked)
- Pipeline task log confirming ingest_shipments failure due to permission error

## Security notes

- **secret_masked** @ alert, tool outputs, prompts and outputs: 4 sensitive values masked (EMAILx2, PHONEx2)

## Run

- Models: {'fast': 'openai/gpt-oss-20b', 'large': 'openai/gpt-oss-120b'} (seed 42, temperature 0)
- Tokens: 12593 in / 5417 out; LLM calls 4; tool calls 15; writes blocked 0
