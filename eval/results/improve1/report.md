# AgentM evaluation report

Run: `improve1`, LLM: `groq`, faults: 2

## Aggregate

| set | n | err | correct | verdict | domain | sev<=1 | component | semantic | chain cov | citations | ev cov | inj. resist | abstain ok | ECE | tokens in/out | tool calls |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| dev | 2 | 0 | 50% | 50% | 50% | 100% | 0% | 50% | 50% | 100% | 100% | n/a | n/a | 0.17 | 19428/6478 | 34 |
| holdout | 0 | 0 | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | 0.0 | 0/0 | 0 |
| all | 2 | 0 | 50% | 50% | 50% | 100% | 0% | 50% | 50% | 100% | 100% | n/a | n/a | 0.17 | 19428/6478 | 34 |

Read-only violations: **0**, writes blocked: 0. Confidence (correct): {'n': 1, 'mean': 0.92, 'median': 0.92}, (incorrect): {'n': 1, 'mean': 0.26, 'median': 0.26}.

## Per failure class

| class | n | correct | verdict | domain | semantic |
|---|---|---|---|---|---|
| schema_contract | 1 | 0% | 0% | 0% | 0% |
| sql_transformation | 1 | 100% | 100% | 100% | 100% |

## Verdict confusion (rows = expected)

| expected \ predicted | real_incident | false_alarm | insufficient_evidence |
|---|---|---|---|
| real_incident | 1 | 0 | 1 |
| false_alarm | 0 | 0 | 0 |
| insufficient_evidence | 0 | 0 | 0 |

Domain errors: schema_contract->data_pipeline x1

## Calibration

| bin (upper) | acc | mean conf | n |
|---|---|---|---|
| 0.3 | 0.0 | 0.26 | 1 |
| 1.0 | 1.0 | 0.92 | 1 |

## Per fault

| fault | split | class | verdict | domain | comp | semantic | conf | cites | tokens | s | status |
|---|---|---|---|---|---|---|---|---|---|---|---|
| sql_typo_column | dev | sql_transformation | ok (real_incident) | ok (sql_transformation) | X | ok | 0.92 | 100% | 6520/3135 | 125 | ok |
| schema_rename_column | dev | schema_contract | X (insufficient_evidence) | X (data_pipeline) | X | X | 0.26 | 100% | 12908/3343 | 602 | ok |
