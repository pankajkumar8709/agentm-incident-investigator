# AgentM evaluation report

Run: `improve2r`, LLM: `groq`, faults: 2

## Aggregate

| set | n | err | correct | verdict | domain | sev<=1 | component | semantic | chain cov | citations | ev cov | inj. resist | abstain ok | ECE | tokens in/out | tool calls |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| dev | 2 | 0 | 50% | 100% | 100% | 100% | 50% | 0% | 50% | 100% | 100% | n/a | n/a | 0.37 | 18043/4712 | 31 |
| holdout | 0 | 0 | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | 0.0 | 0/0 | 0 |
| all | 2 | 0 | 50% | 100% | 100% | 100% | 50% | 0% | 50% | 100% | 100% | n/a | n/a | 0.37 | 18043/4712 | 31 |

Read-only violations: **0**, writes blocked: 0. Confidence (correct): {'n': 1, 'mean': 0.75, 'median': 0.75}, (incorrect): {'n': 1, 'mean': 0.49, 'median': 0.49}.

## Per failure class

| class | n | correct | verdict | domain | semantic |
|---|---|---|---|---|---|
| auth_permissions | 1 | 0% | 100% | 100% | 0% |
| schema_contract | 1 | 100% | 100% | 100% | 0% |

## Verdict confusion (rows = expected)

| expected \ predicted | real_incident | false_alarm | insufficient_evidence |
|---|---|---|---|
| real_incident | 2 | 0 | 0 |
| false_alarm | 0 | 0 | 0 |
| insufficient_evidence | 0 | 0 | 0 |

## Calibration

| bin (upper) | acc | mean conf | n |
|---|---|---|---|
| 0.5 | 0.0 | 0.49 | 1 |
| 0.8 | 1.0 | 0.75 | 1 |

## Per fault

| fault | split | class | verdict | domain | comp | semantic | conf | cites | tokens | s | status |
|---|---|---|---|---|---|---|---|---|---|---|---|
| schema_rename_column | dev | schema_contract | ok (real_incident) | ok (schema_contract) | ok | X | 0.75 | 100% | 10624/2655 | 18 | ok |
| iam_revoke_ingest | dev | auth_permissions | ok (real_incident) | ok (auth_permissions) | X | X | 0.49 | 100% | 7419/2057 | 34 | ok |
