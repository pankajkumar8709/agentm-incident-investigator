# Presentation outline

Ten slides, about 8 minutes of talk plus the live demo from `docs/demo_script.md`. Dark background, purple and orange accents to match the app; no FedEx logos. Numbers on slides must come from `eval/results/<run>/report.md` of the run you actually show; the values below are the ones recorded when this file was written. Update them after the final evaluation run.

| # | Slide | On the slide | Speaker notes | Screenshot or asset |
|---|---|---|---|---|
| 1 | **Title** | "AgentM: a read-only incident investigator for live data platforms". Team name, hackathon name, **GitHub: `https://github.com/pankajkumar8709/agentm-incident-investigator`** (large, with QR code), Level 01: Observe, Detect, Diagnose. | One sentence pitch: "Give it an alert, it tells you what broke, why, how sure it is, and shows its evidence, without ever being able to change anything." | Control Tower hero (`docs/screenshots/01-control-tower-healthy.png`). QR code of the repo URL. |
| 2 | **The problem** | Alerts name symptoms; causes are upstream and earlier. Teams lose time correlating logs, commits, IAM and quotas. Risks of an AI helper: it writes, it hallucinates, it obeys log text, it leaks secrets. | Frame the five rules from the organizers as the design brief. | Simple diagram: alert, then 5 systems to check. |
| 3 | **What we built** | Live platform (ours, since none was supplied), chaos injector, read-only agent, API, 3D UI, eval harness. | Explain "real": faults are produced by actually changing the platform, so evidence is authentic. Say the cloud layer is emulated. | Architecture diagram from README (export the Mermaid). |
| 4 | **How the agent thinks** | Graph: mask, triage, hypothesize, investigate loop, diagnose, verify, report. 16 read-only tools. Playbooks per failure class. | Mention the deterministic sweep first, then LLM-planned steps, budgets. Two models: 20b for planning, 120b for diagnosis, via Groq. | `docs/screenshots/03b-investigation-later.png` |
| 5 | **Grounded, calibrated, honest** | Every claim cites an evidence id. Deterministic verifier rejects uncited claims. Confidence is computed (6 factors, caps). Weak evidence gives `insufficient_evidence` and a missing-evidence list. | Show the confidence breakdown. Say the weights are set by judgement and calibration is not yet good. | `docs/screenshots/04-diagnosis-report.png` |
| 6 | **Safety by construction** | Allow-listed tools; SQL AST guard; read-only handles; git allow-list; audit log; zero-write proof by hashing the platform dir. Masking before every LLM call and output. Injection stripped and flagged. | Give the one-line proof: eval compares SHA-256 of the platform directory before and after every run, `read_only_violations` = 0 in all recorded runs. State that filters are pattern-based. | `docs/screenshots/05-safety-panel.png` |
| 7 | **Generalising to hidden incidents** | 32 faults: 18 dev, 14 opaque holdout. 9 classes, false alarms, injection, weak evidence, compound. Add a failure class by adding one YAML. Chaos Console injects a random fault live. | Be clear that holdout was not used for tuning but was written by us. Mention the YAML playbook demo if asked. | `docs/screenshots/06-chaos-console.png` |
| 8 | **Honest results** | Chart: base, intermediate and final run on the unseen set `hy_*` (`l2_base_hy`, `l2_after_hy`, `l2_final_hy`): fully correct 20%, 20%, 30%; verdict 60% in all three; domain 50%, 60%, 60%; ECE 0.502, 0.551, 0.515; read-only violations 0. Do not oversell. Explain what failed (domain labels, calibration, two harmful packages back in the final run) and that n=10 noise is about +-10 points. | `docs/screenshots/07-scoreboard.png`; a one-row bar chart of verdict/domain/citations. |
| 9 | **Live demo** | One line: "Inject, investigate, verify, abstain, prove read-only." | Switch to the demo. Time box 6 minutes. Fallback video ready. | none |
| 10 | **Level 02 and close** | Schema slots exist: `recommendation`, `approval`. Plan: recommend node, approval package, executor in a separate process accepting only signed approved packages. Ask: feedback on real platform adapters. GitHub link again. | Say what we would do with more time: full holdout run, better origin hints, calibration, real BigQuery and Airflow adapters. | `docs/screenshots/09-level2-preview.png` |

## What to screenshot (retake after the final run)

Existing captures are in `web/shots/` (git-ignored, copy them into the deck). Retake with the live backend, not the mock, after the last code change:

1. `/` Control Tower healthy, and the same view with a red hub after injecting a fault.
2. `/investigate/<id>` mid-run (scanner beam, evidence cards, hypotheses) and at the end.
3. `/report/<id>` with the confidence breakdown and one expanded evidence snippet.
4. `/safety` with writes blocked = 0 and non-zero masked and injection counters.
5. The injection incident's security note.
6. `/scoreboard` for the run you quote, including the calibration curve.
7. A terminal with `python -m agent investigate ... --llm groq` output and the `runs/<id>/` file listing.
8. `eval/results/<run>/report.md` aggregate table (proof of where the numbers come from).

## Before you submit the deck

- Put the real GitHub URL on slide 1 and in the speaker notes; check it opens while logged out.
- Every number on slides 5, 6 and 8 matches `eval/results/<run>/report.md` and `docs/usage.md`.
- Keep slide 8 even if the numbers are weak. Judges will see the Scoreboard anyway.
