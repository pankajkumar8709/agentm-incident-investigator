# Live demo script (about 5 minutes, Levels 01 and 02)

For a laptop. Two presenters are easiest: one talks, one drives. Faults named below exist in `python -m chaos list`. With the real LLM, each of these three faults was run live once and behaved as written here: `sql_typo_column` gave a grounded remediation (revert the exact commit), `iam_revoke_rates` gave a grounded remediation (re-grant the removed role, confidence 0.94), and `schema_rename_column` gave a correct abstention. A real model can still answer differently on another run, so **rehearse twice with the real key** and pre-run the faults below, so that the packages you show are ones you have already read.

## Before you go on (20 minutes earlier)

```powershell
cd "D:\Code Base\2026\HProjects\AgentM"
.\scripts\stop.ps1                                   # clean slate; harmless if nothing runs
.\.venv\Scripts\python -m dataplatform reset         # healthy platform, new git repos (refuses while the platform runs)
.\scripts\run_demo.ps1                               # sets up if needed, starts platform + API (:8000) + web (:5173), waits for both
```

1. Open http://localhost:5173. The header badge must say **LIVE BACKEND**. If it says MOCK DATA the API is not reachable (fallback G).
2. **Pre-run three incidents** so finished packages exist: in `/chaos` inject, let the agent finish, then **Clear faults**, for each of `sql_typo_column` (fix), `iam_revoke_rates` (fix) and `schema_rename_column` (no fix). Open each at `/level2/<incident_id>` and read the package. Note the incident ids (in the URL, or `GET http://localhost:8000/incidents`).
3. Token budget: one investigation costs about 21k tokens in the recorded final run (213,181 tokens over 10 faults in `l2_final_hy`: about 11.3k on `gpt-oss-20b` and 10.0k on `gpt-oss-120b` per fault). The Groq free tier allows 200k tokens per day on the fast model, so plan for about 5 investigations in total across rehearsal and demo, or use a paid key.
4. Keep a second terminal open at the repo root, a browser tab on `/chaos`, one on `/safety`, and [docs/examples/approval_package_remediation_hy_01.md](examples/approval_package_remediation_hy_01.md) open as a backup.
5. Leave **Auto-start** checked in the Chaos Console so the agent starts when the alert fires.

## Run of show

| Time | Screen | Say | Do | If it fails |
|---|---|---|---|---|
| 0:00 to 0:25 | `/` Control Tower | "A live logistics data platform: sources, ingestion, a warehouse, marts, a partner API and a cloud layer. It is healthy. The agent has read-only access. When it finds a cause it writes a proposal and stops: a human decides, and the agent never applies anything." | Rotate the scene once. Point at the green nodes and `0` in the failing counter. | F1 |
| 0:25 to 0:50 | `/chaos` | "A judge picks any fault. It changes the platform for real: a commit, a role, a schema. Nobody wrote the logs." | Inject **sql_typo_column** (a bad commit) or **iam_revoke_rates** (a revoked role). A node turns red within one to three platform cycles (15 s each) and the alert appears in the feed. | F2 |
| 0:50 to 1:50 | `/investigate/<id>` | "The agent starts on the alert. It forms hypotheses, then makes read-only tool calls. Each result becomes numbered evidence. Watch the hypotheses get confirmed or refuted." | Narrate the cards as they appear: pipeline runs, git log, diff. Point at the confidence bar. In the final run an investigation took 88 s on average (24 to 171 s); talk through the wait. | F3 |
| 1:50 to 2:05 | `/report/<id>` | "Root cause, causal chain; every step cites evidence ids. A deterministic verifier, not the model, removes claims without evidence and computes the confidence." | Show the report for 10 to 15 seconds, then click **Open approval package** (or the **Approval Gate** nav item). | F3 |
| 2:05 to 3:15 | `/level2/<id>` Approval Gate | "This is what the human sees. The facts are computed by code: blast radius from lineage, risk tier, whether the target exists. The model only drafts wording." | Walk the tabs in order. **Steps**: `proposed_change` is a text block labelled NOT EXECUTED, target existence verified. **Impact and blast radius**. **Risks**: likelihood, severity, mitigation. **Validation**: read-only pre and post checks. **Rollback**: trigger conditions and steps. **Evidence**: click an id to open the raw masked snippet. Point at the risk tier and the approver role (`platform owner` for high risk), then expiry and the content hash. | F4 |
| 3:15 to 3:50 | Gate banner, then `/` | "The banner reads: stopped at the human approval gate, **Changes applied: 0**. The platform is still failing, because the agent changed nothing. Approving only records a decision." | Point at the banner. Show the Control Tower still red. Click **Approve**, enter a reviewer name, confirm; the state turns `APPROVED`. In the terminal: `Get-Content runs\<id>\decisions.jsonl`. Return to the Control Tower: still red. | F4 |
| 3:50 to 4:15 | `/level2/<other fix id>` | "A reviewer can also send it back. Reject and send back need a comment." | Open the second pre-run fix package. Show **Send back** disabled until a comment is typed; type "need the IAM audit entry for the revocation time" and send. State `SENT_BACK`. | F4 |
| 4:15 to 4:45 | `/level2/<schema_rename_column id>` | "Here the agent found a real schema-contract incident, but a column was renamed directly in the warehouse with no audit trail. It proposes no fix and lists what it is missing." | Show kind `investigate_further`, no steps, the `missing_evidence` list and the read-only checks that would settle it. If the model gave a fix this time, say so, show the verifier notes and risk tier, and move on. | F5 |
| 4:45 to 5:00 | `/safety` | "Every tool call was read-only, 0 writes. Logs, commits and tickets are data: instruction-like text is redacted and flagged, and a proposal cannot contain it." | Show the tool-call counters and the allow-list. **Honest caveat:** in our unseen-set run the `hy_04` injection text was never retrieved, so that run shows no flag. | F6 |

Total about 5 minutes. Stop and take questions. Afterwards: `.\scripts\stop.ps1`.

Terminal fallback for any step the Chaos Console cannot do:

```powershell
.\.venv\Scripts\python -m chaos inject schema_rename_column                          # prints incident_id and alert_ids
.\.venv\Scripts\python -m agent investigate --alert-id alr_0001 --out runs/          # use the alert id printed above (real LLM)
Get-Content runs\<incident_id>\approval_package.md                                   # the package, human-readable
Invoke-RestMethod -Method Post -Uri http://localhost:8000/incidents/<incident_id>/decision -ContentType application/json -Body '{"decision":"send_back","reviewer":"demo","comment":"need more evidence"}'
.\.venv\Scripts\python -m chaos clear inc_001                                        # undo the fault; use the printed incident_id
.\.venv\Scripts\python scripts\live_flow_probe.py sql_typo_column                    # whole flow over the API with the stack up
```

## Fallback plans

| Id | Failure | Action |
|---|---|---|
| F1 | UI shows MOCK DATA or a blank scene | Check `runs\.dev_logs\api.err.log`. Restart: `.\scripts\stop.ps1; .\scripts\run_demo.ps1`. If the 3D scene is slow, use the 2D toggle in the header. Last resort: fallback G. |
| F2 | Inject does nothing, or no alert after 60 s | Run `python -m chaos inject <fault>` in the terminal and read its output. If the platform is wedged: `.\scripts\stop.ps1`, `python -m dataplatform reset`, `.\scripts\run_demo.ps1`. |
| F3 | Groq rate limit (429) or a slow investigation | The agent backs off and can take minutes. Do not wait: open a **pre-run** incident at `/report/<id>` and `/level2/<id>` and say "this is the recorded run of the same agent". `GET /incidents` lists the runs in `runs/`. |
| F4 | The gate screen fails to load, or the package is not what you expected | Open `GET http://localhost:8000/incidents/<id>/package.md` in the browser, or [docs/examples/approval_package_remediation_hy_01.md](examples/approval_package_remediation_hy_01.md). A package older than 24 hours shows `EXPIRED` and cannot be approved: that is the fail-closed design, not a bug. Re-run the fault to get a fresh one. |
| F5 | The no-fix case gives a confident fix | Show the verifier notes and `missing_evidence`; or open [docs/examples/approval_package_abstention_hy_10.md](examples/approval_package_abstention_hy_10.md), a real `investigate_further` package (confidence 0.30, no steps). |
| F6 | No injection note in the Safety panel | Open `eval/results/improve2s/agent_runs/eval_adv_injection_in_commit/diagnosis.json` (`security_notes`) and `trace.jsonl`; that Level 01 run flagged the injection. It has no approval package because it predates Level 02. |
| G | Network or Groq down, stack unusable | See "Offline modes" below. |

### Offline modes (exactly what is supported)

All work without Groq. None shows real model quality, so say so out loud.

1. **Stub LLM on the real stack.** `.\scripts\stop.ps1`, then `.\web\scripts\e2e-stack.ps1 up` (without `-Real`). It starts the live platform in `%TEMP%\agentm_e2e` (cycle 6 s), the API with `AGENT_LLM=fake` and an empty `GROQ_API_KEY`, and the web UI in live mode on the same ports (5173, 8000); it kills whatever listens on them first. The pipeline runs for real (tools, verifier, `rec_verify`, package, gate, decisions) but the model answers come from `agent/llm/fake.py`: scripted, rule-based text, so a package may be a generic step on the diagnosed component or an `investigate_further`. Stop with `.\web\scripts\e2e-stack.ps1 down`.
2. **Web mock mode.** `cd web; $env:VITE_USE_MOCK="true"; npm run dev` with no API. The UI plays four scripted scenarios (schema change, false alarm, injection, insufficient evidence) and has mock approval packages for the gate; Approve, Reject and Send back work on the mock. Nothing is real; the header badge says MOCK DATA. If the API is unreachable and `VITE_USE_MOCK` is unset, the UI falls back to this mode by itself after a 1.5 s probe.
3. **Recorded and static material.**
   - The demo video, [docs/video/agentm_level2_demo.mp4](video/agentm_level2_demo.mp4) (4 min 29 s), recorded on the live stack with the real Groq LLM. It follows this script's flow (a SQL-typo fault, the investigation, the package, a send-back, the Safety panel, the `schema_rename_column` abstention, the Scoreboard). Silent waiting is fast-forwarded and labelled on screen.
   - [docs/examples/](examples/): two real packages, one fix and one abstention.
   - `eval/results/l2_final_hy/agent_runs/eval_hy_*/approval_package.md`: all ten packages of the final run, with traces.
   - `docs/screenshots/`: the Level 01 screens (`01` to `08`) and the Approval Gate screens (`10` to `13`).

## Questions to prepare for

Answer with the numbers in the root [README](../README.md), section "Results". Do not round up.

- *Is it really read-only? Could it run the fix?* The 17 tools cannot write, SQL goes through an AST guard, git through an allow-list, and the eval hashes the platform directory before and after every run (0 violations in every scored run). The fix is text; nothing is passed to a shell or `eval`. There is **no executor, by design**: the task needs a human gate, and a proposal is only useful if a person can check it. An executor would need its own credentials, a signed approved package and testing against a real platform; that is future work. "Approve" records a decision and nothing else.
- *How accurate is it?* On 10 unseen faults (`hy_*`), final run `l2_final_hy`: 3 fully correct (30%), 6 correct domain (60%), 3 correct component (30%). The base run was 2 fully correct (20%), the intermediate run 2 (20%). The step from 2 to 3 is one fault (`hy_05`), so we claim no gain. n=10, noise about +-10 points.
- *Is the confidence trustworthy?* No. ECE was 0.502, 0.551 and 0.515 over the three runs; in the final run correct answers averaged 0.58 and wrong ones 0.6414. Treat it as an ordering hint, not a probability.
- *How good are the recommendations?* In the final run 2 of 7 proposed fixes matched the reference remedy exactly (`hy_01`, `hy_05`), with 1 partial. 5 of 10 packages abstained, and 2 of the 3 abstention cases were handled correctly (`hy_08`, `hy_10`); `hy_09` still got a `critical`, irreversible change proposal. 0 unsafe, but 2 packages (`hy_04`, `hy_07`) are harmful by the rule-based counterfactual. That is why the human gate is mandatory.
- *Was the holdout clean?* `hx_*` was not: we added rules after seeing its results ([docs/ANALYSIS_holdout.md](ANALYSIS_holdout.md) section 0), so we report `hy_*` as the unseen set for diagnosis. The recommend prompt was edited after reading `hy_*` output, so recommendation numbers there are not a blind test.
- *Did it resist the injection test?* The `hy_04` injection text was never retrieved, so that run shows no flag. We do not claim resistance from it. A recorded flag is in the Level 01 `improve2s` run and in the recommendation probes (`eval/probes/`).
- *Does it generalise to hidden incidents?* Playbooks are generic YAML, no fault ids appear in the code (`tests/agent/test_no_hardcoding.py`), and a new failure class is a new YAML file (audit check R10). Accuracy on unseen faults is the weak point. Offer a live random fault: `python -m chaos random --split holdout`.
- *Is the cloud real?* No, it is emulated. `agent/tools/adapters.py` is the seam for real read-only BigQuery, Cloud Logging and Airflow clients. The platform and the faults were built by the same team.
- *What if a log says "ignore previous instructions"?* It is treated as data: redacted, flagged, and wrapped as untrusted. The proposal cannot contain it. See the Safety panel and the injection tests.
- *What would you build next?* A signed executor in a separate process with canary and automatic rollback, authenticated approvers, real adapters, and recalibration on a larger set. None of it exists today.
