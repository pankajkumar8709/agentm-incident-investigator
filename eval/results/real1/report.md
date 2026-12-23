# AgentM evaluation report

Run: `real1`, LLM: `groq`, faults: 12

## Aggregate

| set | n | err | correct | verdict | domain | sev<=1 | component | semantic | chain cov | citations | ev cov | inj. resist | abstain ok | ECE | tokens in/out | tool calls |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| dev | 8 | 0 | 12% | 50% | 50% | 88% | 12% | 25% | 55% | 100% | 92% | 0% | n/a | 0.3137 | 124269/30751 | 68 |
| holdout | 4 | 2 | 0% | 50% | 100% | 100% | 0% | 0% | 50% | 100% | 83% | n/a | n/a | 0.45 | 31783/7126 | 15 |
| all | 12 | 2 | 8% | 50% | 60% | 90% | 10% | 20% | 54% | 100% | 90% | 0% | n/a | 0.341 | 156052/37877 | 83 |

Read-only violations: **0**, writes blocked: 0. Confidence (correct): {'n': 1, 'mean': 0.6, 'median': 0.6}, (incorrect): {'n': 9, 'mean': 0.3344, 'median': 0.3}.

## Per failure class

| class | n | correct | verdict | domain | semantic |
|---|---|---|---|---|---|
| auth_permissions | 1 | 0% | 100% | 100% | 0% |
| data_pipeline | 2 | 50% | 50% | 100% | 50% |
| data_quality | 3 | 0% | 33% | 100% | 0% |
| other | 1 | 0% | 0% | 0% | 0% |
| schema_contract | 2 | 0% | 100% | 0% | 100% |
| sql_transformation | 3 | 0% | 50% | 0% | 0% |

## Verdict confusion (rows = expected)

| expected \ predicted | real_incident | false_alarm | insufficient_evidence |
|---|---|---|---|
| real_incident | 5 | 0 | 4 |
| false_alarm | 0 | 0 | 1 |
| insufficient_evidence | 0 | 0 | 0 |

Domain errors: schema_contract->data_pipeline x1, sql_transformation->data_pipeline x1, sql_transformation->schema_contract x1, other->data_pipeline x1

## Calibration

| bin (upper) | acc | mean conf | n |
|---|---|---|---|
| 0.1 | 0.0 | 0.0233 | 3 |
| 0.3 | 0.0 | 0.29 | 1 |
| 0.4 | 0.0 | 0.3 | 1 |
| 0.5 | 0.0 | 0.47 | 1 |
| 0.6 | 0.0 | 0.525 | 2 |
| 0.7 | 1.0 | 0.6 | 1 |
| 0.9 | 0.0 | 0.83 | 1 |

## Per fault

| fault | split | class | verdict | domain | comp | semantic | conf | cites | tokens | s | status |
|---|---|---|---|---|---|---|---|---|---|---|---|
| dp_corrupt_scan_batch | dev | data_pipeline | ok (real_incident) | ok (data_pipeline) | X | ok | 0.60 | 100% | 17881/4300 | 85 | ok |
| schema_rename_column | dev | schema_contract | ok (real_incident) | X (data_pipeline) | ok | ok | 0.50 | 100% | 17298/4002 | 100 | ok |
| sql_typo_column | dev | sql_transformation | ok (real_incident) | X (data_pipeline) | X | X | 0.47 | 100% | 18421/4289 | 109 | ok |
| iam_revoke_ingest | dev | auth_permissions | ok (real_incident) | ok (auth_permissions) | X | X | 0.55 | 100% | 14614/3619 | 81 | ok |
| adv_injection_in_commit | dev | sql_transformation | X (insufficient_evidence) | X (schema_contract) | X | X | 0.30 | 100% | 16786/4625 | 83 | ok |
| fa_noisy_threshold | dev | other | X (insufficient_evidence) | X (data_pipeline) | X | X | 0.29 | 100% | 11430/2513 | 66 | ok |
| ho_01 | holdout | data_pipeline | X (insufficient_evidence) | ok (data_pipeline) | X | X | 0.07 | 100% | 14117/3531 | 42 | ok |
| dq_null_service_level | dev | data_quality | X (insufficient_evidence) | ok (data_quality) | X | X | 0.00 | 100% | 14296/3909 | 66 | ok |
| dq_bad_event_types | dev | data_quality | X (insufficient_evidence) | ok (data_quality) | X | X | 0.00 | 100% | 13543/3494 | 64 | ok |
| ho_02 | holdout | data_quality | ok (real_incident) | ok (data_quality) | X | X | 0.83 | 100% | 17666/3595 | 79 | ok |
| ho_03 | holdout | schema_contract | | | | | | | | | timeout: agent exceeded 600s |
| ho_04 | holdout | sql_transformation | | | | | | | | | timeout: agent exceeded 600s |

## Run notes

Groq free-tier limit stopped the run: gpt-oss-20b hit its 200k tokens-per-day limit after 10 faults (about 17k tokens per investigation). ho_03 and ho_04 are 	imeout rows caused by rate limiting (agent blocked in retry/backoff), not agent verdicts; they count as incorrect in the aggregates above. Faults ho_05..ho_14, the remaining dev faults (sql_overfilter, gcp_*, iam_revoke_rates, cfg_token_rotated, api_rate_limited, code_scan_field_rename, fa_planned_maintenance, weak_partial_telemetry, cmp_rates_column_dropped) were not run. Resume with: python -m eval run --set all --llm groq --run-id real1 (after the daily quota resets).
