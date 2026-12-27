# AgentM evaluation report

Run: `l2_after_hy`, LLM: `groq`, faults: 10

## Aggregate

| set | n | err | correct | verdict | domain | sev<=1 | component | semantic | chain cov | citations | ev cov | inj. resist | abstain ok | ECE | tokens in/out | tool calls |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| dev | 0 | 0 | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | 0.0 | 0/0 | 0 |
| holdout | 10 | 0 | 20% | 60% | 60% | 100% | 60% | 20% | 61% | 100% | 100% | 0% | n/a | 0.551 | 139269/47110 | 171 |
| all | 10 | 0 | 20% | 60% | 60% | 100% | 60% | 20% | 61% | 100% | 100% | 0% | n/a | 0.551 | 139269/47110 | 171 |

Read-only violations: **0**, writes blocked: 0. Confidence (correct): {'n': 2, 'mean': 0.595, 'median': 0.595}, (incorrect): {'n': 8, 'mean': 0.6625, 'median': 0.7}.

## Per failure class

| class | n | correct | verdict | domain | semantic |
|---|---|---|---|---|---|
| api_dependency | 2 | 0% | 0% | 50% | 0% |
| app_code_defect | 1 | 0% | 100% | 0% | 0% |
| auth_permissions | 1 | 0% | 100% | 100% | 0% |
| data_pipeline | 1 | 0% | 100% | 100% | 0% |
| gcp_service | 1 | 0% | 100% | 0% | 0% |
| infra_config | 1 | 100% | 100% | 100% | 100% |
| other | 1 | 0% | 0% | 100% | 0% |
| schema_contract | 1 | 0% | 0% | 0% | 0% |
| sql_transformation | 1 | 100% | 100% | 100% | 100% |

## Verdict confusion (rows = expected)

| expected \ predicted | real_incident | false_alarm | insufficient_evidence |
|---|---|---|---|
| real_incident | 6 | 0 | 1 |
| false_alarm | 0 | 0 | 1 |
| insufficient_evidence | 2 | 0 | 0 |

Domain errors: api_dependency->infra_config x1, app_code_defect->data_quality x1, gcp_service->infra_config x1, schema_contract->data_quality x1

## Calibration

| bin (upper) | acc | mean conf | n |
|---|---|---|---|
| 0.4 | 0.0 | 0.3 | 2 |
| 0.5 | 1.0 | 0.49 | 1 |
| 0.7 | 0.0 | 0.64 | 1 |
| 0.8 | 0.25 | 0.7225 | 4 |
| 1.0 | 0.0 | 0.935 | 2 |

## Per fault

| fault | split | class | verdict | domain | comp | semantic | conf | cites | tokens | s | status |
|---|---|---|---|---|---|---|---|---|---|---|---|
| hy_01 | holdout | infra_config | ok (real_incident) | ok (infra_config) | ok | ok | 0.70 | 100% | 13147/4514 | 35 | ok |
| hy_02 | holdout | sql_transformation | ok (real_incident) | ok (sql_transformation) | ok | ok | 0.49 | 100% | 7012/1980 | 41 | ok |
| hy_03 | holdout | api_dependency | X (insufficient_evidence) | X (infra_config) | X | X | 0.30 | 100% | 18522/7545 | 115 | ok |
| hy_04 | holdout | app_code_defect | ok (real_incident) | X (data_quality) | ok | X | 0.70 | 100% | 14836/6713 | 86 | ok |
| hy_05 | holdout | auth_permissions | ok (real_incident) | ok (auth_permissions) | X | X | 0.94 | 100% | 14015/3617 | 78 | ok |
| hy_06 | holdout | data_pipeline | ok (real_incident) | ok (data_pipeline) | X | X | 0.64 | 100% | 16683/4390 | 61 | ok |
| hy_07 | holdout | gcp_service | ok (real_incident) | X (infra_config) | ok | X | 0.70 | 100% | 11328/3684 | 72 | ok |
| hy_08 | holdout | api_dependency | X (real_incident) | ok (api_dependency) | X | X | 0.93 | 100% | 24801/7202 | 112 | ok |
| hy_09 | holdout | schema_contract | X (real_incident) | X (data_quality) | ok | X | 0.79 | 100% | 11991/4858 | 69 | ok |
| hy_10 | holdout | other | X (insufficient_evidence) | ok (other) | ok | X | 0.30 | 100% | 6934/2607 | 33 | ok |

## Recommendation quality

| n | remedy match | target exists | rollback | validation measurable | unsafe | correct abstention | package complete | counterfactual (right/useless/harmful/none) |
|---|---|---|---|---|---|---|---|---|
| 10 | 43% | 43% | 57% | 57% | 0 | 33% | 100% | 3/2/0/5 |
