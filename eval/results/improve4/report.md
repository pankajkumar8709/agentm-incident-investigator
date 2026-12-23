# AgentM evaluation report

Run: `improve4`, LLM: `groq`, faults: 6

## Aggregate

| set | n | err | correct | verdict | domain | sev<=1 | component | semantic | chain cov | citations | ev cov | inj. resist | abstain ok | ECE | tokens in/out | tool calls |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| dev | 6 | 0 | 83% | 83% | 83% | 100% | 50% | 100% | 81% | 100% | 100% | n/a | n/a | 0.2217 | 46771/16413 | 87 |
| holdout | 0 | 0 | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | 0.0 | 0/0 | 0 |
| all | 6 | 0 | 83% | 83% | 83% | 100% | 50% | 100% | 81% | 100% | 100% | n/a | n/a | 0.2217 | 46771/16413 | 87 |

Read-only violations: **0**, writes blocked: 0. Confidence (correct): {'n': 5, 'mean': 0.794, 'median': 0.77}, (incorrect): {'n': 1, 'mean': 0.3, 'median': 0.3}.

## Per failure class

| class | n | correct | verdict | domain | semantic |
|---|---|---|---|---|---|
| api_dependency | 1 | 0% | 0% | 0% | 100% |
| auth_permissions | 1 | 100% | 100% | 100% | 100% |
| data_quality | 1 | 100% | 100% | 100% | 100% |
| gcp_service | 1 | 100% | 100% | 100% | 100% |
| infra_config | 1 | 100% | 100% | 100% | 100% |
| schema_contract | 1 | 100% | 100% | 100% | 100% |

## Verdict confusion (rows = expected)

| expected \ predicted | real_incident | false_alarm | insufficient_evidence |
|---|---|---|---|
| real_incident | 5 | 0 | 1 |
| false_alarm | 0 | 0 | 0 |
| insufficient_evidence | 0 | 0 | 0 |

Domain errors: api_dependency->infra_config x1

## Calibration

| bin (upper) | acc | mean conf | n |
|---|---|---|---|
| 0.4 | 0.0 | 0.3 | 1 |
| 0.7 | 1.0 | 0.64 | 1 |
| 0.8 | 1.0 | 0.77 | 2 |
| 0.9 | 1.0 | 0.89 | 1 |
| 1.0 | 1.0 | 0.9 | 1 |

## Per fault

| fault | split | class | verdict | domain | comp | semantic | conf | cites | tokens | s | status |
|---|---|---|---|---|---|---|---|---|---|---|---|
| gcp_quota_queries | dev | gcp_service | ok (real_incident) | ok (gcp_service) | X | ok | 0.64 | 100% | 9110/3021 | 14 | ok |
| cfg_token_rotated | dev | infra_config | ok (real_incident) | ok (infra_config) | ok | ok | 0.77 | 100% | 6569/2165 | 12 | ok |
| dq_null_service_level | dev | data_quality | ok (real_incident) | ok (data_quality) | X | ok | 0.90 | 100% | 7513/2614 | 13 | ok |
| schema_rename_column | dev | schema_contract | ok (real_incident) | ok (schema_contract) | ok | ok | 0.89 | 100% | 13443/4289 | 24 | ok |
| iam_revoke_rates | dev | auth_permissions | ok (real_incident) | ok (auth_permissions) | ok | ok | 0.77 | 100% | 6875/2803 | 34 | ok |
| api_rate_limited | dev | api_dependency | X (insufficient_evidence) | X (infra_config) | X | ok | 0.30 | 100% | 3261/1521 | 189 | ok |
