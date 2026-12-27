"""One LLM call can do triage + hypotheses + first investigate step; domain follows the root-cause origin and can change at diagnosis."""
import json

from agent.config import load_config
from agent.llm.fake import FakeLLM
from agent.playbooks import PlaybookRegistry
from agent.prompts import load_prompt
from agent.safety.masking import Masker
from agent.runner import run_investigation
from tests.agent.test_graph_e2e import go

MERGED = {
    "verdict": "real_incident", "domain": "schema_contract", "severity": "high", "confidence": 0.8, "entity": "stg_scan_events",
    "reasons": ["task failing with Binder Error (ev_003)"],
    "hypotheses": [{"statement": "A commit renamed a column the staging model reads", "playbook_id": None, "prior": 0.5},
                   {"statement": "Upstream data shift", "playbook_id": None, "prior": 0.2},
                   {"statement": "Benign variation", "playbook_id": None, "prior": 0.1}],
    "assessments": [{"evidence_id": "ev_003", "summary": "stg_scan_events failed: Binder Error", "supports": ["h1"], "contradicts": ["h3"],
                     "strength": "direct", "event_ts": None}],
    "hypothesis_updates": [{"id": "h1", "status": "open", "confidence": 0.6}, {"id": "h3", "status": "refuted", "confidence": 0.05}],
    "decision": "stop", "stop_reason": "enough", "next_call": None,
}


def test_triage_call_supplies_hypotheses_and_first_step(make_platform, tmp_path):
    root, alert = make_platform("schema")
    diag, events, llm = go(root, alert, tmp_path / "runs", script={"triage": MERGED})
    assert "hypothesize" not in llm.counters                          # no separate hypothesize call
    assert llm.counters.get("investigate_step", 0) == 0                # first step came with the triage reply (decision: stop)
    by = {e.id: e for e in diag.evidence}
    assert by["ev_003"].supports == ["h1"] and by["ev_003"].contradicts == ["h3"]
    assert [h.statement for h in diag.hypotheses][:2] == [MERGED["hypotheses"][0]["statement"], MERGED["hypotheses"][1]["statement"]]


def test_missing_first_step_falls_back_to_separate_calls(make_platform, tmp_path):
    root, alert = make_platform("schema")
    plain = {k: v for k, v in MERGED.items() if k not in ("assessments", "hypothesis_updates", "decision", "next_call")}
    _, _, llm = go(root, alert, tmp_path / "runs", script={"triage": plain})
    assert "hypothesize" not in llm.counters and llm.counters.get("investigate_step", 0) >= 1


def test_diagnosis_may_reclassify_domain_after_evidence(make_platform, tmp_path):
    root, alert = make_platform("schema")

    def diag_script(ctx):
        base = FakeLLM._default_diagnose(FakeLLM.__new__(FakeLLM), ctx)
        base["domain"] = "app_code_defect"
        return base
    diag, _, _ = go(root, alert, tmp_path / "runs", script={"triage": {**MERGED, "domain": "data_pipeline"}, "diagnose": diag_script})
    assert diag.classification.domain == "app_code_defect"


def test_prompts_ask_for_earliest_cause_and_origin_domain():
    cfg = load_config()
    for name in ("system_base.v2.txt", "triage.v2.txt", "diagnose.v2.txt"):
        t = load_prompt(name).lower()
        assert "earliest" in t, name
    # round 4: the domain is the mechanism that produced the symptom; a change is only the trigger\n    assert "mechanism rule" in load_prompt("triage.v2.txt").lower() and "mechanism rule" in load_prompt("diagnose.v2.txt").lower()
    d = load_prompt("diagnose.v2.txt").lower()
    assert "trigger" in d and "mechanism" in d and "symptom" in d and "alert" in d
    assert "{{guide}}" in load_prompt("triage.v2.txt") and "{{guide}}" in load_prompt("diagnose.v2.txt")


def test_domain_guide_lists_every_registered_class_including_new_ones(tmp_path):
    (tmp_path / "x.yaml").write_text("failure_class: queue_backlog\ntitle: q\norigin_rule: \"a message queue backlog grew\"\n", encoding="utf-8")
    reg = PlaybookRegistry([tmp_path])
    g = reg.domain_guide()
    assert "queue_backlog: a message queue backlog grew" in g
    for c in PlaybookRegistry().classes():
        assert f"- {c}:" in g


def test_triage_prompt_contains_guide_and_sweep_digests(make_platform, tmp_path):
    root, alert = make_platform("schema")
    _, _, llm = go(root, alert, tmp_path / "runs")
    p = llm.seen_prompts[0]["messages"][1]["content"]
    assert "- sql_transformation:" in p and "- schema_contract:" in p and "ev_003" in p and "git_log" in p


def test_token_footprint_of_a_fake_investigation_is_compact(make_platform, tmp_path):
    root, alert = make_platform("schema")
    diag, _, llm = go(root, alert, tmp_path / "runs", script={"triage": MERGED})
    total_in = sum(len(m["content"]) for p in llm.seen_prompts if p["task"] != "recommend" for m in p["messages"]) / 4   # Level 01 budget; Level 02 adds the recommend call
    assert total_in <= 9000, total_in
