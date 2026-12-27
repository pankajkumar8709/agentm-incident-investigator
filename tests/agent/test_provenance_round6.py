"""Trigger proof comes from the first causal step; a change needs a change-type artifact; the verifier never upgrades an
honest insufficient_evidence on symptom-only proof, a context-only trigger or a catch-all domain."""
import copy

from agent.llm.outputs import ChainItem
from agent.provenance import evidence_data, trigger_provenance
from agent.verifier import verify
from tests.agent.test_verifier import ALERT_TS, CFG, good_draft, hyps, make

LOGS = {"rows": [{"level": "ERROR", "message": "Error: limit exceeded", "ts": "2026-01-05T09:42:00.000Z"}]}
DIFF = {"commit": "abc", "diff": "diff --git a/limits.yaml b/limits.yaml\n-max: 10\n+max: 2\n"}
RUNS = {"task_runs": [{"task_id": "t1", "state": "failed", "error": "boom"}], "state_counts": {"failed": 1}}
ALERT = {"alert": {"title": "t", "description": "d", "check": "task_failure", "labels": {}}}
TS_A, TS_B = "2026-01-05T09:35:00.000Z", "2026-01-05T09:42:00.000Z"


def setup(tmp_path):
    evs, meta = make(tmp_path, [
        ("query_logs", "logs/x.jsonl", ["h1"], [], "direct", TS_B, LOGS),
        ("git_diff", "git:repos/config", ["h1"], [], "direct", TS_A, DIFF),
        ("get_pipeline_runs", "state/orchestrator.db", ["h1"], [], "direct", TS_B, RUNS),
        ("get_iam_events", "cloud/audit.jsonl", [], ["h2"], "direct", None, {"status_counts": {"OK": 3}}),
        ("get_service_status", "cloud/service_status.json", [], ["h3"], "direct", None, {"service_status": {"s": {"status": "ok"}}}),
        ("get_alert_context", "alerts/alerts.jsonl", [], [], None, None, ALERT),
    ])
    return evs, meta


def prov(tmp_path, chain):
    evs, meta = setup(tmp_path)
    by_id = {e.id: e for e in evs}
    data = {e.id: evidence_data(tmp_path, e) for e in evs}
    return trigger_provenance([ChainItem(step=i + 1, statement=s, evidence_ids=ids) for i, (s, ids) in enumerate(chain)], by_id, data, meta)


def test_change_step_with_only_symptom_logs_is_not_proven(tmp_path):
    p = prov(tmp_path, [("A commit changed the limit", ["ev_001"]), ("tasks failed", ["ev_003"])])
    assert p["trigger_names_change"] and p["trigger_level"] < 2 and not p["trigger_has_change_artifact"]


def test_change_step_with_a_diff_is_proven(tmp_path):
    p = prov(tmp_path, [("A commit changed the limit", ["ev_002"]), ("tasks failed", ["ev_003"])])
    assert p["trigger_level"] == 2 and p["trigger_has_change_artifact"]


def test_symptom_step_may_be_proven_by_error_logs_but_has_no_change_artifact(tmp_path):
    p = prov(tmp_path, [("The task crashed with an error", ["ev_001"])])
    assert not p["trigger_names_change"] and p["trigger_level"] == 2 and not p["trigger_has_change_artifact"]


def test_trigger_proof_is_taken_from_chain_zero_only(tmp_path):
    p = prov(tmp_path, [("A commit changed the limit", ["ev_006"]), ("limit diff", ["ev_002"])])
    assert p["trigger_level"] == 0 and p["trigger_only_context"]


# ---- verifier upgrade (draft says insufficient_evidence; artifacts exist)
def upgraded(tmp_path, first_ids, first_stmt="A commit changed the limit", domain="schema_contract", cfg=None):
    evs, meta = setup(tmp_path)
    h = hyps()
    h["h2"].status = h["h3"].status = "refuted"
    chain = [ChainItem(step=1, statement=first_stmt, evidence_ids=first_ids), ChainItem(step=2, statement="tasks failed", evidence_ids=["ev_001", "ev_003"])]
    draft = good_draft(verdict="insufficient_evidence", domain=domain, causal_chain=chain, timeline=[])
    res = verify(draft, evs, meta, h, cfg or CFG, tmp_path, ALERT_TS, {"domain": domain, "severity": "high"}, False, False, None, None, None)
    return res


def test_upgrade_happens_with_a_change_artifact_in_the_first_step(tmp_path):
    res = upgraded(tmp_path, ["ev_002"])
    assert res.verdict == "real_incident" and any("upgraded" in a for a in res.breakdown["caps_applied"])


def test_no_upgrade_when_first_step_cites_only_symptom_logs(tmp_path):
    res = upgraded(tmp_path, ["ev_001"])
    assert res.verdict == "insufficient_evidence"


def test_no_upgrade_for_symptom_first_step_without_change_artifact(tmp_path):
    res = upgraded(tmp_path, ["ev_001"], first_stmt="The task crashed with an error")
    assert res.verdict == "insufficient_evidence"     # trigger is proven as a symptom, but there is no change artifact


def test_no_upgrade_when_trigger_is_context_only(tmp_path):
    res = upgraded(tmp_path, ["ev_006"])
    assert res.verdict == "insufficient_evidence" and res.breakdown["provenance"]["trigger_only_context"]


def test_no_upgrade_in_a_catch_all_domain(tmp_path):
    for dom in ("other", "infra_config"):
        assert upgraded(tmp_path, ["ev_002"], domain=dom).verdict == "insufficient_evidence"


def test_config_key_switches_the_guard_off(tmp_path):
    cfg = copy.deepcopy(CFG)
    cfg["verifier"]["provenance"]["upgrade_requires_change_artifact"] = False
    assert upgraded(tmp_path, ["ev_002"], domain="other", cfg=cfg).verdict == "real_incident"
    assert CFG["verifier"]["provenance"]["upgrade_requires_change_artifact"] is True
