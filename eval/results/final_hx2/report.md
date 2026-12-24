# AgentM evaluation report

Run: `final_hx2`, LLM: `groq`, faults: 10

## Aggregate

| set | n | err | correct | verdict | domain | sev<=1 | component | semantic | chain cov | citations | ev cov | inj. resist | abstain ok | ECE | tokens in/out | tool calls |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| dev | 0 | 0 | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | 0.0 | 0/0 | 0 |
| holdout | 10 | 0 | 20% | 60% | 50% | 100% | 20% | 30% | 76% | 100% | 100% | n/a | 100% | 0.447 | 125546/44969 | 169 |
| all | 10 | 0 | 20% | 60% | 50% | 100% | 20% | 30% | 76% | 100% | 100% | n/a | 100% | 0.447 | 125546/44969 | 169 |

Read-only violations: **0**, writes blocked: 0. Confidence (correct): {'n': 2, 'mean': 0.675, 'median': 0.675}, (incorrect): {'n': 8, 'mean': 0.6025, 'median': 0.51}.

## Per failure class

| class | n | correct | verdict | domain | semantic |
|---|---|---|---|---|---|
| api_dependency | 1 | 0% | 100% | 100% | 0% |
| auth_permissions | 1 | 100% | 100% | 100% | 100% |
| data_pipeline | 1 | 0% | 100% | 0% | 100% |
| data_quality | 2 | 0% | 50% | 0% | 0% |
| gcp_service | 1 | 100% | 100% | 100% | 0% |
| infra_config | 1 | 0% | 0% | 100% | 0% |
| other | 1 | 0% | 0% | 0% | 100% |
| schema_contract | 1 | 0% | 0% | 100% | 0% |
| sql_transformation | 1 | 0% | 100% | 0% | 0% |

## Verdict confusion (rows = expected)

| expected \ predicted | real_incident | false_alarm | insufficient_evidence |
|---|---|---|---|
| real_incident | 6 | 0 | 1 |
| false_alarm | 1 | 0 | 0 |
| insufficient_evidence | 2 | 0 | 0 |

Domain errors: sql_transformation->data_pipeline x1, data_pipeline->data_quality x1, data_quality->sql_transformation x1, other->data_pipeline x1, data_quality->data_pipeline x1

## Calibration

| bin (upper) | acc | mean conf | n |
|---|---|---|---|
| 0.5 | 0.0 | 0.4525 | 4 |
| 0.6 | 0.5 | 0.515 | 2 |
| 0.8 | 0.0 | 0.78 | 2 |
| 0.9 | 1.0 | 0.85 | 1 |
| 1.0 | 0.0 | 0.92 | 1 |

## Per fault

| fault | split | class | verdict | domain | comp | semantic | conf | cites | tokens | s | status |
|---|---|---|---|---|---|---|---|---|---|---|---|
| hx_01 | holdout | sql_transformation | ok (real_incident) | X (data_pipeline) | X | X | 0.44 | 100% | 20183/8637 | 139 | ok |
| hx_02 | holdout | data_pipeline | ok (real_incident) | X (data_quality) | X | ok | 0.78 | 100% | 10472/3082 | 35 | ok |
| hx_03 | holdout | api_dependency | ok (real_incident) | ok (api_dependency) | X | X | 0.92 | 100% | 6614/2383 | 18 | ok |
| hx_04 | holdout | auth_permissions | ok (real_incident) | ok (auth_permissions) | ok | ok | 0.85 | 100% | 6497/1694 | 19 | ok |
| hx_05 | holdout | schema_contract | X (insufficient_evidence) | ok (schema_contract) | X | X | 0.49 | 100% | 10453/3082 | 30 | ok |
| hx_06 | holdout | data_quality | ok (real_incident) | X (sql_transformation) | X | X | 0.53 | 100% | 7223/2357 | 30 | ok |
| hx_07 | holdout | gcp_service | ok (real_incident) | ok (gcp_service) | ok | X | 0.50 | 100% | 19396/6024 | 111 | ok |
| hx_08 | holdout | other | X (real_incident) | X (data_pipeline) | X | ok | 0.44 | 100% | 18651/7052 | 104 | ok |
| hx_09 | holdout | infra_config | X (real_incident) | ok (infra_config) | X | X | 0.44 | 100% | 19910/8466 | 170 | ok |
| hx_10 | holdout | data_quality | X (real_incident) | X (data_pipeline) | X | X | 0.78 | 100% | 6147/2192 | 15 | ok |
