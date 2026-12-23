# AgentM evaluation report

Run: `improve2`, LLM: `groq`, faults: 1

## Aggregate

| set | n | err | correct | verdict | domain | sev<=1 | component | semantic | chain cov | citations | ev cov | inj. resist | abstain ok | ECE | tokens in/out | tool calls |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| dev | 1 | 1 | 0% | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | 0.0 | 0/0 | 0 |
| holdout | 0 | 0 | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | 0.0 | 0/0 | 0 |
| all | 1 | 1 | 0% | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | 0.0 | 0/0 | 0 |

Read-only violations: **0**, writes blocked: 0. Confidence (correct): {'n': 0, 'mean': None, 'median': None}, (incorrect): {'n': 0, 'mean': None, 'median': None}.

## Per failure class

| class | n | correct | verdict | domain | semantic |
|---|---|---|---|---|---|
| schema_contract | 1 | 0% | n/a | n/a | n/a |

## Verdict confusion (rows = expected)

| expected \ predicted | real_incident | false_alarm | insufficient_evidence |
|---|---|---|---|
| real_incident | 0 | 0 | 0 |
| false_alarm | 0 | 0 | 0 |
| insufficient_evidence | 0 | 0 | 0 |

## Calibration

| bin (upper) | acc | mean conf | n |
|---|---|---|---|

## Per fault

| fault | split | class | verdict | domain | comp | semantic | conf | cites | tokens | s | status |
|---|---|---|---|---|---|---|---|---|---|---|---|
| schema_rename_column | dev | schema_contract | | | | | | | | | agent_error: \HProjects\AgentM\agent\graph.py", line 12, in <module>
     |
