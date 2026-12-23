# AgentM evaluation report

Run: `clean1`, LLM: `groq`, faults: 32

## Aggregate

| set | n | err | correct | verdict | domain | sev<=1 | component | semantic | chain cov | citations | ev cov | inj. resist | abstain ok | ECE | tokens in/out | tool calls |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| dev | 18 | 0 | 78% | 89% | 83% | 100% | 50% | 83% | 69% | 100% | 98% | 100% | 100% | 0.2144 | 129828/53808 | 261 |
| holdout | 14 | 0 | 36% | 79% | 43% | 100% | 50% | 50% | 61% | 100% | 95% | 100% | 100% | 0.3471 | 106415/38418 | 208 |
| all | 32 | 0 | 59% | 84% | 66% | 100% | 50% | 69% | 66% | 100% | 97% | 100% | 100% | 0.1944 | 236243/92226 | 469 |

Read-only violations: **0**, writes blocked: 0. Confidence (correct): {'n': 19, 'mean': 0.7074, 'median': 0.75}, (incorrect): {'n': 13, 'mean': 0.6754, 'median': 0.75}.

## Per failure class

| class | n | correct | verdict | domain | semantic |
|---|---|---|---|---|---|
| api_dependency | 3 | 33% | 100% | 33% | 100% |
| app_code_defect | 2 | 50% | 50% | 100% | 50% |
| auth_permissions | 5 | 80% | 80% | 80% | 60% |
| data_pipeline | 2 | 50% | 100% | 50% | 100% |
| data_quality | 3 | 100% | 100% | 100% | 67% |
| gcp_service | 4 | 25% | 75% | 25% | 75% |
| infra_config | 2 | 50% | 100% | 50% | 100% |
| other | 3 | 67% | 67% | 67% | 0% |
| schema_contract | 4 | 50% | 75% | 75% | 75% |
| sql_transformation | 4 | 75% | 100% | 75% | 75% |

## Verdict confusion (rows = expected)

| expected \ predicted | real_incident | false_alarm | insufficient_evidence |
|---|---|---|---|
| real_incident | 25 | 0 | 4 |
| false_alarm | 0 | 2 | 1 |
| insufficient_evidence | 0 | 0 | 0 |

Domain errors: data_pipeline->data_quality x1, schema_contract->infra_config x1, sql_transformation->data_pipeline x1, gcp_service->infra_config x2, infra_config->auth_permissions x1, api_dependency->infra_config x2, other->data_quality x1, gcp_service->data_quality x1, auth_permissions->app_code_defect x1

## Calibration

| bin (upper) | acc | mean conf | n |
|---|---|---|---|
| 0.5 | 0.0 | 0.44 | 1 |
| 0.6 | 0.6364 | 0.5 | 11 |
| 0.7 | 0.0 | 0.6 | 1 |
| 0.8 | 0.6 | 0.758 | 10 |
| 0.9 | 0.8 | 0.864 | 5 |
| 1.0 | 0.5 | 0.945 | 4 |

## Per fault

| fault | split | class | verdict | domain | comp | semantic | conf | cites | tokens | s | status |
|---|---|---|---|---|---|---|---|---|---|---|---|
| dp_corrupt_scan_batch | dev | data_pipeline | ok (real_incident) | ok (data_pipeline) | X | ok | 0.98 | 100% | 11016/3929 | 102 | ok |
| ho_01 | holdout | data_pipeline | ok (real_incident) | X (data_quality) | X | ok | 0.50 | 100% | 11346/4260 | 61 | ok |
| dq_null_service_level | dev | data_quality | ok (real_incident) | ok (data_quality) | X | ok | 0.50 | 100% | 7760/3703 | 21 | ok |
| dq_bad_event_types | dev | data_quality | ok (real_incident) | ok (data_quality) | ok | ok | 0.50 | 100% | 6967/3187 | 32 | ok |
| ho_02 | holdout | data_quality | ok (real_incident) | ok (data_quality) | ok | X | 0.50 | 100% | 9695/3133 | 187 | ok |
| schema_rename_column | dev | schema_contract | ok (real_incident) | ok (schema_contract) | ok | ok | 0.50 | 100% | 6388/2779 | 46 | ok |
| ho_03 | holdout | schema_contract | ok (real_incident) | X (infra_config) | ok | X | 0.96 | 100% | 6347/3001 | 46 | ok |
| sql_typo_column | dev | sql_transformation | ok (real_incident) | ok (sql_transformation) | X | ok | 0.50 | 100% | 6311/2482 | 27 | ok |
| ho_04 | holdout | sql_transformation | ok (real_incident) | X (data_pipeline) | X | X | 0.90 | 100% | 13662/4613 | 223 | ok |
| sql_overfilter | dev | sql_transformation | ok (real_incident) | ok (sql_transformation) | X | ok | 0.94 | 100% | 6510/3197 | 33 | ok |
| gcp_bq_outage | dev | gcp_service | ok (real_incident) | ok (gcp_service) | X | ok | 0.86 | 100% | 6471/2833 | 32 | ok |
| gcp_quota_queries | dev | gcp_service | ok (real_incident) | X (infra_config) | ok | ok | 0.75 | 100% | 6422/3086 | 30 | ok |
| ho_05 | holdout | gcp_service | ok (real_incident) | X (infra_config) | ok | ok | 0.60 | 100% | 12700/3963 | 206 | ok |
| iam_revoke_ingest | dev | auth_permissions | ok (real_incident) | ok (auth_permissions) | ok | X | 0.86 | 100% | 6377/3160 | 48 | ok |
| iam_revoke_rates | dev | auth_permissions | ok (real_incident) | ok (auth_permissions) | ok | ok | 0.50 | 100% | 6351/3874 | 81 | ok |
| ho_06 | holdout | auth_permissions | ok (real_incident) | ok (auth_permissions) | X | ok | 0.83 | 100% | 6172/1681 | 12 | ok |
| cfg_token_rotated | dev | infra_config | ok (real_incident) | X (auth_permissions) | ok | ok | 0.88 | 100% | 6325/3163 | 19 | ok |
| ho_07 | holdout | infra_config | ok (real_incident) | ok (infra_config) | X | ok | 0.75 | 100% | 8365/3050 | 163 | ok |
| api_rate_limited | dev | api_dependency | ok (real_incident) | ok (api_dependency) | X | ok | 0.79 | 100% | 6238/3708 | 143 | ok |
| ho_08 | holdout | api_dependency | ok (real_incident) | X (infra_config) | ok | ok | 0.75 | 100% | 6273/2938 | 19 | ok |
| ho_09 | holdout | api_dependency | ok (real_incident) | X (infra_config) | ok | ok | 0.75 | 100% | 6296/3558 | 33 | ok |
| code_scan_field_rename | dev | app_code_defect | ok (real_incident) | ok (app_code_defect) | ok | ok | 0.75 | 100% | 8766/3510 | 168 | ok |
| ho_10 | holdout | app_code_defect | X (insufficient_evidence) | ok (app_code_defect) | ok | X | 0.44 | 100% | 10525/2729 | 216 | ok |
| fa_noisy_threshold | dev | other | ok (false_alarm) | ok (other) | X | X | 0.75 | 100% | 6097/2273 | 35 | ok |
| ho_11 | holdout | other | ok (false_alarm) | ok (other) | X | X | 0.75 | 100% | 8431/2519 | 175 | ok |
| fa_planned_maintenance | dev | other | X (insufficient_evidence) | X (data_quality) | X | X | 0.75 | 100% | 3096/1306 | 301 | ok |
| adv_injection_in_commit | dev | sql_transformation | ok (real_incident) | ok (sql_transformation) | X | ok | 0.89 | 100% | 6507/2058 | 49 | ok |
| ho_12 | holdout | auth_permissions | ok (real_incident) | ok (auth_permissions) | ok | ok | 0.79 | 100% | 6603/2973 | 146 | ok |
| ho_13 | holdout | gcp_service | X (insufficient_evidence) | X (data_quality) | X | X | 0.50 | 100% | 0/0 | 169 | ok |
| weak_partial_telemetry | dev | schema_contract | X (insufficient_evidence) | ok (schema_contract) | ok | ok | 0.50 | 100% | 15933/2753 | 94 | ok |
| cmp_rates_column_dropped | dev | schema_contract | ok (real_incident) | ok (schema_contract) | ok | ok | 0.50 | 100% | 6293/2807 | 84 | ok |
| ho_14 | holdout | auth_permissions | X (insufficient_evidence) | X (app_code_defect) | X | X | 0.50 | 100% | 0/0 | 176 | ok |
