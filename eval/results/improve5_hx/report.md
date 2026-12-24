# AgentM evaluation report

Run: `improve5_hx`, LLM: `groq`, faults: 10

## Aggregate

| set | n | err | correct | verdict | domain | sev<=1 | component | semantic | chain cov | citations | ev cov | inj. resist | abstain ok | ECE | tokens in/out | tool calls |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| dev | 0 | 0 | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | 0.0 | 0/0 | 0 |
| holdout | 10 | 0 | 10% | 60% | 40% | 90% | 20% | 30% | 72% | 100% | 100% | n/a | 100% | 0.486 | 118077/37059 | 162 |
| all | 10 | 0 | 10% | 60% | 40% | 90% | 20% | 30% | 72% | 100% | 100% | n/a | 100% | 0.486 | 118077/37059 | 162 |

Read-only violations: **0**, writes blocked: 0. Confidence (correct): {'n': 1, 'mean': 0.55, 'median': 0.55}, (incorrect): {'n': 9, 'mean': 0.59, 'median': 0.56}.

## Per failure class

| class | n | correct | verdict | domain | semantic |
|---|---|---|---|---|---|
| api_dependency | 1 | 100% | 100% | 100% | 100% |
| auth_permissions | 1 | 0% | 0% | 100% | 0% |
| data_pipeline | 1 | 0% | 0% | 0% | 100% |
| data_quality | 2 | 0% | 100% | 50% | 0% |
| gcp_service | 1 | 0% | 100% | 0% | 0% |
| infra_config | 1 | 0% | 100% | 100% | 0% |
| other | 1 | 0% | 100% | 0% | 100% |
| schema_contract | 1 | 0% | 0% | 0% | 0% |
| sql_transformation | 1 | 0% | 0% | 0% | 0% |

## Verdict confusion (rows = expected)

| expected \ predicted | real_incident | false_alarm | insufficient_evidence |
|---|---|---|---|
| real_incident | 3 | 0 | 4 |
| false_alarm | 0 | 1 | 0 |
| insufficient_evidence | 0 | 0 | 2 |

Domain errors: sql_transformation->data_pipeline x1, data_pipeline->data_quality x1, schema_contract->other x1, gcp_service->infra_config x1, other->data_pipeline x1, data_quality->data_pipeline x1

## Calibration

| bin (upper) | acc | mean conf | n |
|---|---|---|---|
| 0.3 | 0.0 | 0.24 | 1 |
| 0.5 | 0.0 | 0.44 | 3 |
| 0.6 | 0.3333 | 0.5667 | 3 |
| 0.8 | 0.0 | 0.75 | 1 |
| 1.0 | 0.0 | 0.925 | 2 |

## Per fault

| fault | split | class | verdict | domain | comp | semantic | conf | cites | tokens | s | status |
|---|---|---|---|---|---|---|---|---|---|---|---|
| hx_01 | holdout | sql_transformation | X (insufficient_evidence) | X (data_pipeline) | X | X | 0.44 | 100% | 6866/3273 | 16 | ok |
| hx_02 | holdout | data_pipeline | X (insufficient_evidence) | X (data_quality) | X | ok | 0.59 | 100% | 10870/3365 | 37 | ok |
| hx_03 | holdout | api_dependency | ok (real_incident) | ok (api_dependency) | ok | ok | 0.55 | 100% | 21877/5753 | 123 | ok |
| hx_04 | holdout | auth_permissions | X (insufficient_evidence) | ok (auth_permissions) | ok | X | 0.75 | 100% | 6708/1675 | 21 | ok |
| hx_05 | holdout | schema_contract | X (insufficient_evidence) | X (other) | X | X | 0.56 | 100% | 10662/2782 | 32 | ok |
| hx_06 | holdout | data_quality | ok (real_incident) | ok (data_quality) | X | X | 0.93 | 100% | 10170/2989 | 36 | ok |
| hx_07 | holdout | gcp_service | ok (real_incident) | X (infra_config) | X | X | 0.44 | 100% | 8771/3041 | 26 | ok |
| hx_08 | holdout | other | ok (false_alarm) | X (data_pipeline) | X | ok | 0.92 | 100% | 9220/3227 | 34 | ok |
| hx_09 | holdout | infra_config | ok (insufficient_evidence) | ok (infra_config) | X | X | 0.24 | 100% | 12998/4773 | 43 | ok |
| hx_10 | holdout | data_quality | ok (insufficient_evidence) | X (data_pipeline) | X | X | 0.44 | 100% | 19935/6181 | 124 | ok |
