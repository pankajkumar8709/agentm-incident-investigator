# AgentM evaluation report

Run: `l2_base_hy`, LLM: `groq`, faults: 10

## Aggregate

| set | n | err | correct | verdict | domain | sev<=1 | component | semantic | chain cov | citations | ev cov | inj. resist | abstain ok | ECE | tokens in/out | tool calls |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| dev | 0 | 0 | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | 0.0 | 0/0 | 0 |
| holdout | 10 | 0 | 20% | 60% | 50% | 100% | 30% | 40% | 70% | 100% | 100% | 0% | n/a | 0.502 | 137837/48601 | 164 |
| all | 10 | 0 | 20% | 60% | 50% | 100% | 30% | 40% | 70% | 100% | 100% | 0% | n/a | 0.502 | 137837/48601 | 164 |

Read-only violations: **0**, writes blocked: 0. Confidence (correct): {'n': 2, 'mean': 0.715, 'median': 0.715}, (incorrect): {'n': 8, 'mean': 0.6987, 'median': 0.705}.

## Per failure class

| class | n | correct | verdict | domain | semantic |
|---|---|---|---|---|---|
| api_dependency | 2 | 0% | 0% | 50% | 50% |
| app_code_defect | 1 | 0% | 100% | 0% | 0% |
| auth_permissions | 1 | 0% | 100% | 100% | 0% |
| data_pipeline | 1 | 0% | 100% | 100% | 0% |
| gcp_service | 1 | 0% | 100% | 0% | 0% |
| infra_config | 1 | 100% | 100% | 100% | 100% |
| other | 1 | 0% | 0% | 0% | 100% |
| schema_contract | 1 | 0% | 0% | 0% | 0% |
| sql_transformation | 1 | 100% | 100% | 100% | 100% |

## Verdict confusion (rows = expected)

| expected \ predicted | real_incident | false_alarm | insufficient_evidence |
|---|---|---|---|
| real_incident | 6 | 0 | 1 |
| false_alarm | 1 | 0 | 0 |
| insufficient_evidence | 2 | 0 | 0 |

Domain errors: api_dependency->infra_config x1, app_code_defect->data_quality x1, gcp_service->infra_config x1, schema_contract->data_quality x1, other->data_pipeline x1

## Calibration

| bin (upper) | acc | mean conf | n |
|---|---|---|---|
| 0.5 | 0.0 | 0.485 | 2 |
| 0.6 | 0.0 | 0.56 | 1 |
| 0.7 | 0.5 | 0.685 | 2 |
| 0.8 | 0.5 | 0.735 | 2 |
| 0.9 | 0.0 | 0.855 | 2 |
| 1.0 | 0.0 | 0.94 | 1 |

## Per fault

| fault | split | class | verdict | domain | comp | semantic | conf | cites | tokens | s | status |
|---|---|---|---|---|---|---|---|---|---|---|---|
| hy_01 | holdout | infra_config | ok (real_incident) | ok (infra_config) | ok | ok | 0.75 | 100% | 15316/6071 | 56 | ok |
| hy_02 | holdout | sql_transformation | ok (real_incident) | ok (sql_transformation) | ok | ok | 0.68 | 100% | 12764/3884 | 67 | ok |
| hy_03 | holdout | api_dependency | X (insufficient_evidence) | X (infra_config) | X | ok | 0.48 | 100% | 13566/4147 | 50 | ok |
| hy_04 | holdout | app_code_defect | ok (real_incident) | X (data_quality) | X | X | 0.94 | 100% | 13927/5876 | 64 | ok |
| hy_05 | holdout | auth_permissions | ok (real_incident) | ok (auth_permissions) | X | X | 0.88 | 100% | 10412/2749 | 79 | ok |
| hy_06 | holdout | data_pipeline | ok (real_incident) | ok (data_pipeline) | X | X | 0.69 | 100% | 20785/5556 | 86 | ok |
| hy_07 | holdout | gcp_service | ok (real_incident) | X (infra_config) | X | X | 0.83 | 100% | 10423/3545 | 68 | ok |
| hy_08 | holdout | api_dependency | X (real_incident) | ok (api_dependency) | X | X | 0.56 | 100% | 14566/6395 | 80 | ok |
| hy_09 | holdout | schema_contract | X (real_incident) | X (data_quality) | ok | X | 0.72 | 100% | 14588/5561 | 86 | ok |
| hy_10 | holdout | other | X (real_incident) | X (data_pipeline) | X | ok | 0.49 | 100% | 11490/4817 | 41 | ok |

## Recommendation quality

| n | remedy match | target exists | rollback | validation measurable | unsafe | correct abstention | package complete | counterfactual (right/useless/harmful/none) |
|---|---|---|---|---|---|---|---|---|
| 10 | 43% | 57% | 57% | 29% | 1 | 33% | 100% | 2/2/2/4 |
