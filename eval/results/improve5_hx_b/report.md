# AgentM evaluation report

Run: `improve5_hx_b`, LLM: `groq`, faults: 10

## Aggregate

| set | n | err | correct | verdict | domain | sev<=1 | component | semantic | chain cov | citations | ev cov | inj. resist | abstain ok | ECE | tokens in/out | tool calls |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| dev | 0 | 0 | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | 0.0 | 0/0 | 0 |
| holdout | 10 | 0 | 20% | 90% | 50% | 100% | 40% | 30% | 63% | 100% | 100% | n/a | 100% | 0.529 | 117880/39878 | 160 |
| all | 10 | 0 | 20% | 90% | 50% | 100% | 40% | 30% | 63% | 100% | 100% | n/a | 100% | 0.529 | 117880/39878 | 160 |

Read-only violations: **0**, writes blocked: 0. Confidence (correct): {'n': 2, 'mean': 0.92, 'median': 0.92}, (incorrect): {'n': 8, 'mean': 0.6813, 'median': 0.755}.

## Per failure class

| class | n | correct | verdict | domain | semantic |
|---|---|---|---|---|---|
| api_dependency | 1 | 0% | 100% | 100% | 0% |
| auth_permissions | 1 | 100% | 100% | 100% | 100% |
| data_pipeline | 1 | 0% | 100% | 0% | 100% |
| data_quality | 2 | 0% | 100% | 50% | 0% |
| gcp_service | 1 | 0% | 100% | 0% | 0% |
| infra_config | 1 | 0% | 0% | 0% | 0% |
| other | 1 | 100% | 100% | 100% | 100% |
| schema_contract | 1 | 0% | 100% | 0% | 0% |
| sql_transformation | 1 | 0% | 100% | 100% | 0% |

## Verdict confusion (rows = expected)

| expected \ predicted | real_incident | false_alarm | insufficient_evidence |
|---|---|---|---|
| real_incident | 7 | 0 | 0 |
| false_alarm | 0 | 1 | 0 |
| insufficient_evidence | 1 | 0 | 1 |

Domain errors: data_pipeline->data_quality x1, schema_contract->other x1, gcp_service->infra_config x1, infra_config->other x1, data_quality->data_pipeline x1

## Calibration

| bin (upper) | acc | mean conf | n |
|---|---|---|---|
| 0.5 | 0.0 | 0.44 | 1 |
| 0.6 | 0.0 | 0.5 | 2 |
| 0.8 | 0.0 | 0.7567 | 3 |
| 0.9 | 0.0 | 0.82 | 1 |
| 1.0 | 0.6667 | 0.92 | 3 |

## Per fault

| fault | split | class | verdict | domain | comp | semantic | conf | cites | tokens | s | status |
|---|---|---|---|---|---|---|---|---|---|---|---|
| hx_01 | holdout | sql_transformation | ok (real_incident) | ok (sql_transformation) | X | X | 0.50 | 100% | 18889/6362 | 70 | ok |
| hx_02 | holdout | data_pipeline | ok (real_incident) | X (data_quality) | X | ok | 0.76 | 100% | 11032/3023 | 77 | ok |
| hx_03 | holdout | api_dependency | ok (real_incident) | ok (api_dependency) | X | X | 0.75 | 100% | 7106/3133 | 21 | ok |
| hx_04 | holdout | auth_permissions | ok (real_incident) | ok (auth_permissions) | ok | ok | 0.92 | 100% | 6937/3448 | 18 | ok |
| hx_05 | holdout | schema_contract | ok (real_incident) | X (other) | X | X | 0.76 | 100% | 15917/4056 | 127 | ok |
| hx_06 | holdout | data_quality | ok (real_incident) | ok (data_quality) | X | X | 0.82 | 100% | 8056/3405 | 22 | ok |
| hx_07 | holdout | gcp_service | ok (real_incident) | X (infra_config) | ok | X | 0.92 | 100% | 6867/3002 | 143 | ok |
| hx_08 | holdout | other | ok (false_alarm) | ok (other) | ok | ok | 0.92 | 100% | 7088/2815 | 20 | ok |
| hx_09 | holdout | infra_config | X (real_incident) | X (other) | X | X | 0.50 | 100% | 20143/5432 | 262 | ok |
| hx_10 | holdout | data_quality | ok (insufficient_evidence) | X (data_pipeline) | ok | X | 0.44 | 100% | 15845/5202 | 129 | ok |
