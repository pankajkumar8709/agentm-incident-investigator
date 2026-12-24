# AgentM evaluation report

Run: `final_hx`, LLM: `groq`, faults: 10

## Aggregate

| set | n | err | correct | verdict | domain | sev<=1 | component | semantic | chain cov | citations | ev cov | inj. resist | abstain ok | ECE | tokens in/out | tool calls |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| dev | 0 | 0 | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | 0.0 | 0/0 | 0 |
| holdout | 10 | 0 | 10% | 40% | 40% | 100% | 30% | 60% | 70% | 100% | 100% | n/a | 100% | 0.367 | 65409/17322 | 147 |
| all | 10 | 0 | 10% | 40% | 40% | 100% | 30% | 60% | 70% | 100% | 100% | n/a | 100% | 0.367 | 65409/17322 | 147 |

Read-only violations: **0**, writes blocked: 0. Confidence (correct): {'n': 1, 'mean': 0.65, 'median': 0.65}, (incorrect): {'n': 9, 'mean': 0.4467, 'median': 0.3}.

## Per failure class

| class | n | correct | verdict | domain | semantic |
|---|---|---|---|---|---|
| api_dependency | 1 | 0% | 100% | 0% | 0% |
| auth_permissions | 1 | 0% | 0% | 100% | 100% |
| data_pipeline | 1 | 0% | 0% | 0% | 0% |
| data_quality | 2 | 0% | 50% | 50% | 100% |
| gcp_service | 1 | 0% | 0% | 0% | 100% |
| infra_config | 1 | 0% | 100% | 0% | 0% |
| other | 1 | 0% | 0% | 0% | 0% |
| schema_contract | 1 | 0% | 0% | 100% | 100% |
| sql_transformation | 1 | 100% | 100% | 100% | 100% |

## Verdict confusion (rows = expected)

| expected \ predicted | real_incident | false_alarm | insufficient_evidence |
|---|---|---|---|
| real_incident | 2 | 0 | 5 |
| false_alarm | 0 | 0 | 1 |
| insufficient_evidence | 0 | 0 | 2 |

Domain errors: data_pipeline->data_quality x1, api_dependency->infra_config x1, gcp_service->data_quality x1, other->data_quality x1, infra_config->data_pipeline x1, data_quality->data_pipeline x1

## Calibration

| bin (upper) | acc | mean conf | n |
|---|---|---|---|
| 0.4 | 0.0 | 0.3 | 6 |
| 0.7 | 0.5 | 0.665 | 2 |
| 0.8 | 0.0 | 0.77 | 2 |

## Per fault

| fault | split | class | verdict | domain | comp | semantic | conf | cites | tokens | s | status |
|---|---|---|---|---|---|---|---|---|---|---|---|
| hx_01 | holdout | sql_transformation | ok (real_incident) | ok (sql_transformation) | X | ok | 0.65 | 100% | 19638/4712 | 131 | ok |
| hx_02 | holdout | data_pipeline | X (insufficient_evidence) | X (data_quality) | X | X | 0.68 | 100% | 10944/2761 | 116 | ok |
| hx_03 | holdout | api_dependency | ok (real_incident) | X (infra_config) | ok | X | 0.78 | 100% | 6805/2712 | 145 | ok |
| hx_04 | holdout | auth_permissions | X (insufficient_evidence) | ok (auth_permissions) | X | ok | 0.30 | 100% | 3175/1305 | 184 | ok |
| hx_05 | holdout | schema_contract | X (insufficient_evidence) | ok (schema_contract) | X | ok | 0.76 | 100% | 18585/3814 | 143 | ok |
| hx_06 | holdout | data_quality | X (insufficient_evidence) | ok (data_quality) | X | ok | 0.30 | 100% | 0/0 | 40 | ok |
| hx_07 | holdout | gcp_service | X (insufficient_evidence) | X (data_quality) | X | ok | 0.30 | 100% | 0/0 | 33 | ok |
| hx_08 | holdout | other | X (insufficient_evidence) | X (data_quality) | ok | X | 0.30 | 100% | 3217/1108 | 102 | ok |
| hx_09 | holdout | infra_config | ok (insufficient_evidence) | X (data_pipeline) | X | X | 0.30 | 100% | 0/0 | 46 | ok |
| hx_10 | holdout | data_quality | ok (insufficient_evidence) | X (data_pipeline) | ok | ok | 0.30 | 100% | 3045/910 | 36 | ok |
