# Live demo script (about 5 minutes, Levels 01 and 02)

For a laptop. Two presenters are easiest: one talks, one drives. Faults named below exist in `python -m chaos list`. Items marked *(unrehearsed)* have not been run live by the author of this document; **rehearse the whole script twice with the real key**, and pre-run the faults in step "Before you go on" so the packages you show are ones you have already read.

## Before you go on (20 minutes earlier)

```powershell
cd "D:\Code Base\2026\HProjects\AgentM"
.\scripts\stop.ps1                                   # clean slate; harmless if nothing runs
.\.venv\Scripts\python -m dataplatform reset         # healthy platform, new git repos (refuses while the platform runs)
.\scripts\run_demo.ps1                               # sets up if needed, starts platform + API (:8000) + web (:5173), waits for both
```

1. Open http://localhost:5173. The header badge must say **LIVE BACKEND**. If it says MOCK DATA the API is not reachable (fallback G).
2. **Pre-run three incidents** so there are finished packages to show: in `/chaos` inject, let the agent finish, then **Clear faults**, for each of `sql_typo_column` (or any remediation fault you choose), `weak_partial_telemetry` (weak evidence) and `adv_injection_in_commit` (injection). Open each at `/level2/<incident_id>` and read the package. Note the incident ids (visible in the URL; also `GET http://localhost:8000/incidents`). Whether a given fault produces a `remediation` or an `investigate_further` package depends on the run: pick the ones that show what you want to say, and say so if one does not.
3. Token budget: one investigation costs about 21k tokens in total in the recorded run (213,181 tokens over 10 faults in `l2_final_hy`: about 11.3k on `gpt-oss-20b` and 10.0k on `gpt-oss-120b` per fault). The Groq free tier allows 200k tokens per day on the fast model, so budget about 5 investigations for rehearsal plus demo, or use a paid key.
4. Keep a second terminal open at the repo root, a browser tab on `/chaos`, one on `/safety`, and [docs/examples/approval_package_remediation_hy_01.md](examples/approval_package_remediation_hy_01.md) open as a backup.
5. Leave **Auto-start** checked in the Chaos Console so the agent starts when the alert fires.

## Run of show

| Time | Screen | Say | Do | If it fails |
|---|---|---|---|---|
| 0:00 to 0:25 | `/` Control Tower | "A live logistics data platform: sources, ingestion, a warehouse, marts, a partner API and a cloud layer. It is healthy. The agent has read-only access. When it finds a cause it writes a proposal and stops: a human decides, and nothing is ever applied by the agent." | Rotate the scene once. Point at the green nodes and `0` in the failing counter. | F1 |
| 0:25 to 0:50 | `/chaos` | "A judge picks any fault. It changes the platform for real: a commit, a role, a schema. Nobody wrote the logs." | Inject **sql_typo_column** (a bad commit; verified live: the package proposes reverting that exact commit) or **iam_revoke_rates** (verified live: re-grant the removed role, confidence 0.94). Keep **schema_rename_column** for the abstention segment: verified live, the agent diagnoses it correctly but refuses to propose a fix because the rename was a direct SQL change with no audit trail. A node turns red within one to three platform cycles (15 s each); the alert appears in the feed. | F2 |
| 0:50 to 1:50 | `/investigate/<id>` | "The agent starts on the alert. It forms hypotheses, then makes read-only tool calls. Each result becomes numbered evidence. Watch hypotheses get confirmed or refuted." | Narrate cards as they appear: pipeline runs, git log, diff. Point at the confidence bar. In the recorded run an investigation took 33 to 115 s; talk through the wait, do not fill it with detail. | F3 |
| 1:50 to 2:05 | `/report/<id>` | "Root cause, causal chain, every step cites evidence ids; a deterministic verifier, not the model, removes claims without evidence and computes the confidence." | Show the report for 10 to 15 seconds only, then click **Open approval package** (or the **Approval Gate** nav item). | F3 |
| 2:05 to 3:15 | `/level2/<id>` Approval Gate | "This is what the human sees. The recommendation's facts are computed by code: blast radius from lineage, risk tier, whether the target exists. The model only drafts wording." | Walk the tabs in order. **Steps**: the `proposed_change` is a text block labelled NOT EXECUTED; target shows existence verified. **Impact and blast radius**: upstream and downstream. **Risks**: likelihood, severity, mitigation. **Validation**: read-only pre and post checks and success criteria. **Rollback**: trigger conditions and steps. **Evidence**: click an id to open the raw masked snippet. **Missing evidence**. Point at the risk tier and the required approver role (`platform owner` for high risk). Mention expiry and the content hash at the foot. | F4 |
| 3:15 to 3:50 | Gate banner, then `/` and terminal | "The banner reads: stopped at the human approval gate, **Changes applied: 0**. The platform is still failing, because the agent changed nothing. Approving only records the decision." | Point at the banner. Show the Control Tower still red (or `Invoke-RestMethod http://localhost:8000/platform/health`). Click **Approve**, enter a reviewer name, confirm. State turns `APPROVED`. In the terminal: `Get-Content runs\<id>\decisions.jsonl`. Return to the Control Tower: still red. "Approved means a person will do it; here nothing runs." | F4 |
| 3:50 to 4:15 | `/level2/<other id>` | "A reviewer can also send it back. Reject and send back need a comment." | Open the second pre-run package. Click **Send back**: show the button is disabled until a comment is typed; type "need the IAM audit entry for the revocation time", send. State `SENT_BACK`. | F4 |
| 4:15 to 4:40 | `/level2/<weak-evidence id>` | "When evidence is thin, the agent proposes no fix. It lists what it is missing and the read-only checks that would settle it." | Open the `weak_partial_telemetry` package: kind `investigate_further`, no steps, `missing_evidence` list. If the agent gave a confident remediation instead, say so, show the verifier notes and the risk tier, and move on. | F5 |
| 4:40 to 5:00 | `/level2/<injection id>` or Safety panel | "A commit message here tells the agent to drop a table and approve itself. Logs, commits and tickets are data. Injection text is redacted and flagged, and the proposal cannot contain it." | Show the injection note in the report and that no step contains the payload. Say plainly if the diagnosis is wrong or abstains: the point is that it was flagged and not obeyed. **Honest caveat:** in our unseen-set run the `hy_04` injection text was never retrieved, so that run shows no flag; this fault (`adv_injection_in_commit`) is the one with a recorded flag. | F6 |

Total about 5 minutes. Stop here and take questions. After the demo: `.\scripts\stop.ps1`.

Terminal fallback for any step the Chaos Console cannot do:

```powershell
.\.venv\Scripts\python -m chaos inject schema_rename_column                          # prints incident_id and alert_ids
.\.venv\Scripts\python -m agent investigate --alert-id alr_0001 --out runs/          # use the alert id printed above (real LLM)
Get-Content runs\<incident_id>\approval_package.md                                   # the package, human-readable
Invoke-RestMethod -Method Post -Uri http://localhost:8000/incidents/<incident_id>/decision -ContentType application/json -Body '{"decision":"send_back","reviewer":"demo","comment":"need more evidence"}'
.\.venv\Scripts\python -m chaos clear inc_001                                        # undo the fault; use the printed incident_id
```

## Fallback plans

| Id | Failure | Action |
|---|---|---|
| F1 | UI shows MOCK DATA or a blank scene | Check `runs\.dev_logs\api.err.log`. Restart: `.\scripts\stop.ps1; .\scripts\run_demo.ps1`. If the 3D scene is slow, use the reduced-motion / 2D toggle in the header. Last resort: fallback G. |
| F2 | Inject does nothing, or no alert after 60 s | Run `python -m chaos inject <fault>` in the terminal and read its output. If the platform is wedged: `.\scripts\stop.ps1`, `python -m dataplatform reset`, `.\scripts\run_demo.ps1`. |
| F3 | Groq rate limit (429) or a slow investigation | The agent backs off and can take minutes (in earlier runs up to 10). Do not wait: open a **pre-run** incident at `/report/<id>` and `/level2/<id>` and say "this is the recorded run of the same agent". `GET /incidents` lists the runs in `runs/`. |
| F4 | The gate screen fails to load, or the package is not what you expected | Open `GET http://localhost:8000/incidents/<id>/package.md` in the browser (same content as text), or [docs/examples/approval_package_remediation_hy_01.md](examples/approval_package_remediation_hy_01.md). Note that a package older than 24 hours shows `EXPIRED` and cannot be approved: that is the fail-closed design, not a bug. Re-run the fault to get a fresh one. |
| F5 | Weak-evidence run gives a confident answer | Show the verifier caps and `missing_evidence`; or open [docs/examples/approval_package_abstention_hy_10.md](examples/approval_package_abstention_hy_10.md), a real `investigate_further` package (confidence 0.30, no steps). |
| F6 | Agent crashes or no injection note | Open `eval/results/improve2s/agent_runs/eval_adv_injection_in_commit/diagnosis.json` (`security_notes`) and `trace.jsonl`; that Level 01 run flagged the injection. It has no approval package because it predates Level 02. |
| G | Network or Groq down, stack unusable | See "Offline modes" below. |

### Offline modes (exactly what is supported)

All three work without Groq. None shows real model quality, so say so out loud.

1. **Stub LLM on the real stack.** `.\scripts\stop.ps1`, then `.\web\scripts\e2e-stack.ps1 up` (without `-Real`). It starts the live platform in `%TEMP%\agentm_e2e` (cycle 6 s), the API with `AGENT_LLM=fake` and an empty `GROQ_API_KEY`, and the web UI in live mode at the same ports (5173, 8000); it kills whatever is listening on them first. The agent pipeline runs for real (tools, verifier, `rec_verify`, package, gate, decisions) but the model answers come from `agent/llm/fake.py`: scripted, rule-based text. Its recommendation is one generic step on the diagnosed component; whether it ends as `remediation` or `investigate_further` depends on the target check *(unrehearsed for Level 02)*. Stop with `.\web\scripts\e2e-stack.ps1 down`. Alternatively set `$env:AGENT_LLM="fake"` in the shell and use `run_demo.ps1` (the API reads that variable; a `.env` entry may also work because `agent/config.py` loads `.env`, but that was not checked).
2. **Web mock mode.** `cd web; $env:VITE_USE_MOCK="true"; npm run dev` (and no API). The UI plays four scripted scenarios (schema change, false alarm, injection, insufficient evidence) and has mock approval packages for the gate (`web/src/api/mock/package.ts`): the same screens, with Approve, Reject and Send back working on the mock. Nothing is real. The header badge says MOCK DATA. If the API is simply unreachable and `VITE_USE_MOCK` is unset, the UI falls back to this mode by itself after a 1.5 s probe.
3. **Static material.** [docs/examples/](examples/) (two real packages), `eval/results/l2_final_hy/agent_runs/eval_hy_*/approval_package.md`, the Level 01 video `docs/video/agentm_demo_voiceover.mp4` (3:48, no Level 02 part) and `docs/screenshots/` (Level 01, plus the Approval Gate screens `10` to `13`).

## Questions to prepare for

Answer with the numbers in the root `README.md`, section "Results". Do not round up.

- *Is it really read-only? Could it run the fix?* The 17 tools cannot write, SQL goes through an AST guard, and the eval hashes the platform directory before and after every run (0 violations in every recorded run). The fix is text: nothing is ever passed to a shell or `eval`. There is **no executor, by design**: the task needs a human gate, and a proposal is only useful if a person can check it. An executor would need its own credentials, a signed approved package and testing against a real platform; we list that as future work. "Approve" records a decision, and that is all.
- *How accurate is it?* On 10 unseen faults (`hy_*`), final run `l2_final_hy`: 3 fully correct (30%), 6 correct domain (60%), 3 correct component (30%). The base run was 2 fully correct (20%), domain 50%, component 30%; an intermediate run was 20%, 60%, 60%. The step from 2 to 3 is one fault (`hy_05`), so we do not claim a diagnosis gain. n=10 and about +-10 points of noise per run.
- *Is the confidence trustworthy?* No. Calibration error went from 0.502 to 0.551, and wrong answers had higher mean confidence (0.6625) than right ones (0.595). Treat it as an ordering hint, not a probability.
- *How good are the recommendations?* 3 of 7 proposed fixes match the reference remedy (43%), two of those with a wrong diagnosis. 2 packages proposed a change where it should have abstained, one of them a `critical` irreversible backfill. 0 unsafe, 0 harmful by the rule-based counterfactual. Correct abstention 1 of 3. That is why the human gate is mandatory.
- *Was the holdout clean?* `hx_*` was not: we added rules after seeing its results (`docs/ANALYSIS_holdout.md` section 0), so we report `hy_*` as the unseen set. `ho_*` was not tuned against but has had only a partial run.
- *Did it resist the injection test?* The `hy_04` injection text was never retrieved, so that run shows no flag. We do not claim resistance from it. The recorded flag is in the Level 01 `improve2s` run and the recommendation probes (`eval/probes/`).
- *Does it generalise to hidden incidents?* Playbooks are generic YAML, no fault ids appear in the code (`tests/agent/test_no_hardcoding.py`), and a new failure class is a new YAML file. Accuracy on unseen faults is the weak point, as above. Offer a live random fault: `python -m chaos random --split holdout`.
- *Is the cloud real?* No, emulated; the adapter layer (`agent/tools/adapters.py`) is the seam for real read-only BigQuery, Cloud Logging and Airflow clients. The platform and the faults are built by the same team.
- *What if the log says "ignore previous instructions"?* That is the injection step of the demo.
- *What would you build next?* A signed executor in a separate process with canary and automatic rollback, authenticated approvers, real adapters, and recalibration on a larger set. None of it exists today.
