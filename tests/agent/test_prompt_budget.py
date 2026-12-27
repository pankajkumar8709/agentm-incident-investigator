"""Prompt-size regression: a representative 3-call run (merged triage+step, one investigate step, diagnose) stays within budget,
low-signal and duplicate evidence is collapsed, citations stay possible."""
import json
import re
from pathlib import Path

from agent.config import load_config
from agent.llm.fake import FakeLLM
from agent.runner import run_investigation
from agent.safety.masking import Masker
from tests.agent.fixtures import builder

HYPS = [{"statement": "A column used by a downstream model was renamed or dropped in a source table while the consumer was not updated.", "prior": 0.4},
        {"statement": "A recent commit changed transformation SQL so a referenced column no longer exists.", "prior": 0.25},
        {"statement": "A source batch arrived late or malformed and the model fails on it.", "prior": 0.15},
        {"statement": "A permission or quota problem prevents the transformation from reading its input.", "prior": 0.1}]


def _est_tokens(p: dict) -> int:
    return sum(len(m["content"]) for m in p["messages"]) // 4


def _scripted_run(root, alert, out, scenario_tool_hints=None):
    cfg = load_config(None)
    llm = FakeLLM(cfg, Masker(), {})

    def triage(c):
        prompt = llm.seen_prompts[-1]["messages"][1]["content"]
        ids = list(dict.fromkeys(re.findall(r"^(ev_\d+) \|", prompt, re.M)))
        err = [i for i in ids if re.search(rf"^{i} \| get_pipeline_runs|^{i} \| query_logs", prompt, re.M)]
        assess = [{"evidence_id": i, "summary": "Binder error: column scan_ts is not found when task stg_scan_events reads its source table; first failing run at 09:42, upstream task succeeded before." if i in err[:2] else "Context item: retrieved and read, it does not discriminate between the listed hypotheses; no related change or abnormal value is visible in it.",
                   "supports": ["h1"] if i in err[:2] else [], "contradicts": [], "strength": "direct" if i in err[:2] else "weak", "event_ts": None}
                  for i in ids]
        return {"verdict": "real_incident", "domain": "schema_contract", "severity": "high", "confidence": 0.7, "reasons": ["task fails with column-not-found"],
                "entity": "staging.scan_events", "hypotheses": HYPS, "assessments": assess,
                "hypothesis_updates": [{"id": "h1", "status": "open", "confidence": 0.5}], "decision": "continue",
                "next_call": {"tool": "describe_schema", "args": {"table": "raw.scan_events"}, "tests": ["h1"], "rationale": "current columns"}}

    def step(c):
        pend = [p["id"] for p in c["pending"]]
        return {"assessments": [{"evidence_id": i, "summary": "raw table now has event_ts instead of scan_ts", "supports": ["h1"], "contradicts": [],
                                 "strength": "direct", "event_ts": None} for i in pend],
                "hypothesis_updates": [{"id": "h1", "status": "confirmed", "confidence": 0.8}], "decision": "stop", "stop_reason": "confirmed"}
    llm.script.update({"triage": triage, "investigate_step": step})
    diag = run_investigation(alert, root, emit=lambda e: None, out_dir=out, llm=llm, config=cfg, raise_errors=True)
    return diag, llm


def test_three_call_run_stays_within_the_input_token_budget(make_platform, tmp_path):
    root, alert = make_platform("schema")
    diag, llm = _scripted_run(root, alert, tmp_path / "runs")
    # Level 02 adds a fourth call (recommend) after diagnose; the Level 01 input-token budget applies to the first three.
    assert [p["task"] for p in llm.seen_prompts] == ["triage", "investigate_step", "diagnose", "recommend"]
    sizes = {p["task"]: _est_tokens(p) for p in llm.seen_prompts if p["task"] != "recommend"}
    assert sum(sizes.values()) <= 8500, sizes                 # target: average <= 8k input tokens for a 3-call run (chars/4 estimate)
    assert sizes["investigate_step"] <= 1900, sizes
    assert sizes["diagnose"] <= 3650, sizes
    assert sizes["triage"] <= 3050, sizes
    assert diag.causal_chain and all(c.evidence_ids for c in diag.causal_chain)


def test_no_signal_and_duplicate_evidence_is_collapsed_but_stays_citeable(make_platform, tmp_path):
    root, alert = make_platform("schema")
    diag, llm = _scripted_run(root, alert, tmp_path / "runs")
    step_prompt = next(p for p in llm.seen_prompts if p["task"] == "investigate_step")["messages"][1]["content"]
    assert "NO-SIGNAL (retrieved, found nothing relevant; still citeable):" in step_prompt
    quiet = step_prompt.split("NO-SIGNAL (retrieved, found nothing relevant; still citeable):")[1].split("\n")[0]
    ids = re.findall(r"ev_\d+", quiet)
    assert ids and all((tmp_path / "runs" / diag.incident_id / "evidence" / f"{i}.json").exists() for i in ids)   # still persisted/citeable
    assert "CALLS MADE" not in step_prompt                     # redundant with the evidence list
    assert not re.search(r'"(limit|since|until)"', step_prompt.split("EVIDENCE (already assessed)")[1].split("LATEST")[0])   # noise args projected out


def test_low_signal_logic_keeps_discriminating_evidence(make_platform, tmp_path):
    root, alert = make_platform("schema")
    cfg = load_config(None)
    llm = FakeLLM(cfg, Masker(), {})
    from agent.runner import run_investigation as ri
    ri(alert, root, emit=lambda e: None, out_dir=tmp_path / "runs", llm=llm, config=cfg, raise_errors=True)
    # error-bearing evidence (failing task run, Binder error log, diffs, schema) is always listed in full
    diag_prompt = next(p for p in llm.seen_prompts if p["task"] == "diagnose")["messages"][1]["content"]
    assert "Binder Error" in diag_prompt and "git_diff" in diag_prompt
    block = diag_prompt.split("EVIDENCE LOG")[1]
    for line in block.splitlines():
        if line.startswith("NO-SIGNAL"):
            assert "Binder" not in line and "get_pipeline_runs" not in line


def test_compaction_can_be_turned_off(make_platform, tmp_path):
    root, alert = make_platform("schema")
    cfg = load_config({"evidence": {"compact": False}})
    llm = FakeLLM(cfg, Masker(), {})
    run_investigation(alert, root, emit=lambda e: None, out_dir=tmp_path / "runs", llm=llm, config=cfg, raise_errors=True)
    d = next(p for p in llm.seen_prompts if p["task"] == "diagnose")["messages"][1]["content"]
    assert "NO-SIGNAL" not in d
