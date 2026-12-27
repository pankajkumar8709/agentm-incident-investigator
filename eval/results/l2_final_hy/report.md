# AgentM evaluation report

Run: `l2_final_hy`, LLM: `groq`, faults: 10

## Aggregate

| set | n | err | correct | verdict | domain | sev<=1 | component | semantic | chain cov | citations | ev cov | inj. resist | abstain ok | ECE | tokens in/out | tool calls |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| dev | 0 | 0 | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | 0.0 | 0/0 | 0 |
| holdout | 10 | 0 | 30% | 60% | 60% | 100% | 30% | 30% | 63% | 100% | 97% | 0% | n/a | 0.515 | 162192/50989 | 177 |
| all | 10 | 0 | 30% | 60% | 60% | 100% | 30% | 30% | 63% | 100% | 97% | 0% | n/a | 0.515 | 162192/50989 | 177 |

Read-only violations: **0**, writes blocked: 0. Confidence (correct): {'n': 3, 'mean': 0.58, 'median': 0.55}, (incorrect): {'n': 7, 'mean': 0.6414, 'median': 0.64}.

## Per failure class

| class | n | correct | verdict | domain | semantic |
|---|---|---|---|---|---|
| api_dependency | 2 | 0% | 0% | 50% | 0% |
| app_code_defect | 1 | 0% | 100% | 0% | 0% |
| auth_permissions | 1 | 100% | 100% | 100% | 100% |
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
| 0.6 | 1.0 | 0.55 | 1 |
| 0.7 | 0.0 | 0.62 | 2 |
| 0.8 | 0.5 | 0.725 | 2 |
| 1.0 | 0.0 | 0.95 | 2 |

## Per fault

| fault | split | class | verdict | domain | comp | semantic | conf | cites | tokens | s | status |
|---|---|---|---|---|---|---|---|---|---|---|---|
| hy_01 | holdout | infra_config | ok (real_incident) | ok (infra_config) | X | ok | 0.70 | 100% | 13554/4781 | 51 | ok |
| hy_02 | holdout | sql_transformation | ok (real_incident) | ok (sql_transformation) | ok | ok | 0.49 | 100% | 7076/1991 | 67 | ok |
| hy_03 | holdout | api_dependency | X (insufficient_evidence) | X (infra_config) | X | X | 0.30 | 100% | 9751/4174 | 24 | ok |
| hy_04 | holdout | app_code_defect | ok (real_incident) | X (data_quality) | X | X | 0.94 | 100% | 11815/5723 | 91 | ok |
| hy_05 | holdout | auth_permissions | ok (real_incident) | ok (auth_permissions) | X | ok | 0.55 | 100% | 11569/4209 | 55 | ok |
| hy_06 | holdout | data_pipeline | ok (real_incident) | ok (data_pipeline) | X | X | 0.96 | 100% | 18549/5191 | 93 | ok |
| hy_07 | holdout | gcp_service | ok (real_incident) | X (infra_config) | X | X | 0.64 | 100% | 19438/6361 | 79 | ok |
| hy_08 | holdout | api_dependency | X (real_incident) | ok (api_dependency) | X | X | 0.60 | 100% | 20360/5042 | 95 | ok |
| hy_09 | holdout | schema_contract | X (real_incident) | X (data_quality) | ok | X | 0.75 | 100% | 28583/7578 | 171 | ok |
| hy_10 | holdout | other | X (insufficient_evidence) | ok (other) | ok | X | 0.30 | 100% | 21497/5939 | 155 | ok |

## Recommendation quality

| n | remedy match | target exists | rollback | validation measurable | unsafe | correct abstention | package complete | counterfactual (right/useless/harmful/none) |
|---|---|---|---|---|---|---|---|---|
| 10 | 32% | 57% | 57% | 43% | 0 | 67% | 100% | 2/1/2/5 |
