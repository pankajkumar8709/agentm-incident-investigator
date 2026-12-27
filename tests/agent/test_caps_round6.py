"""Calibration caps (generic, synthetic evidence): catch_all_domain, hint_disagreement, uncited_related_change,
self_declared_unknown, and the draft's hypothesis statuses overriding run statuses for open_alternatives."""
from agent.llm.outputs import ChainItem, HypStatus
from agent.verifier import self_declared_unknown, verify
from tests.agent.test_verifier import ALERT_TS, CFG, good_draft, hyps, make, strong_setup


def go(draft, evs, meta, h, tmp_path, signals=None, triage_domain="schema_contract"):
    return verify(draft, evs, meta, h, CFG, tmp_path, ALERT_TS, {"domain": triage_domain, "severity": "high"}, False, False, None, None, signals)


def refuted_hyps():
    h = hyps()
    h["h2"].status = h["h3"].status = "refuted"
    return h


def applied(res):
    return " ".join(res.breakdown["caps_applied"])


def test_caps_exist_in_config():
    caps = CFG["verifier"]["caps"]
    assert (caps["catch_all_domain"], caps["hint_disagreement"], caps["uncited_related_change"], caps["self_declared_unknown"]) == (0.60, 0.70, 0.65, 0.45)


def test_baseline_strong_answer_has_none_of_the_new_caps(tmp_path):
    evs, meta = strong_setup(tmp_path)
    res = go(good_draft(), evs, meta, refuted_hyps(), tmp_path, signals={"triage_domain": "schema_contract", "hint_domain": "schema_contract"})
    for name in ("catch_all_domain", "hint_disagreement", "uncited_related_change", "self_declared_unknown"):
        assert name not in applied(res)
    assert res.confidence >= 0.8


def test_catch_all_domain_caps_when_no_change_artifact_is_cited(tmp_path):
    evs, meta = strong_setup(tmp_path)
    draft = good_draft(domain="other", causal_chain=[ChainItem(step=1, statement="errors seen", evidence_ids=["ev_001"]),
                                                     ChainItem(step=2, statement="task failed", evidence_ids=["ev_003"])])
    res = go(draft, evs, meta, refuted_hyps(), tmp_path)
    assert "catch_all_domain<=0.6" in applied(res) and res.confidence <= 0.60


def test_catch_all_domain_not_applied_when_a_change_diff_is_cited(tmp_path):
    evs, meta = make(tmp_path, [
        ("query_logs", "logs/x.jsonl", ["h1"], [], "direct", "2026-01-05T09:42:00.000Z", "Error: limit exceeded"),
        ("git_diff", "git:repos/config", ["h1"], [], "direct", "2026-01-05T09:35:00.000Z", "diff --git a/x.yaml b/x.yaml\n-a: 1\n+a: 2"),
        ("get_pipeline_runs", "state/orchestrator.db", ["h1"], [], "direct", "2026-01-05T09:42:00.000Z", "failed task"),
        ("get_iam_events", "cloud/audit.jsonl", [], ["h2"], "direct", None, "all OK"),
        ("get_service_status", "cloud/service_status.json", [], ["h3"], "direct", None, "healthy"),
    ])
    res = go(good_draft(domain="infra_config"), evs, meta, refuted_hyps(), tmp_path, triage_domain="infra_config")
    assert "catch_all_domain" not in applied(res)


def test_hint_disagreement_applies_for_any_pair_not_only_ambiguous_ones(tmp_path):
    evs, meta = strong_setup(tmp_path)
    # (schema_contract, auth_permissions) is NOT in AMBIGUOUS_PAIRS, so the old penalty never fired for it
    res = go(good_draft(), evs, meta, refuted_hyps(), tmp_path, signals={"hint_domain": "auth_permissions"})
    assert "hint_disagreement<=0.7" in applied(res) and res.confidence <= 0.70
    res2 = go(good_draft(), evs, meta, refuted_hyps(), tmp_path, signals={"triage_domain": "auth_permissions"})
    assert "hint_disagreement<=0.7" in applied(res2)


def test_hint_agreement_or_other_hint_is_not_capped(tmp_path):
    evs, meta = strong_setup(tmp_path)
    res = go(good_draft(), evs, meta, refuted_hyps(), tmp_path, signals={"hint_domain": "other", "triage_domain": "schema_contract"})
    assert "hint_disagreement" not in applied(res)


def _with_related_diff(tmp_path, flagged=False):
    specs = [
        ("query_logs", "logs/transform.jsonl", ["h1"], [], "direct", "2026-01-05T09:42:00.000Z", "2026-01-05T09:42:00.000Z Binder Error column"),
        ("git_diff", "git:repos/code", ["h1"], [], "direct", "2026-01-05T09:35:00.000Z", "2026-01-05T09:35:00.000Z rename scan_ts"),
        ("get_pipeline_runs", "state/orchestrator.db", ["h1"], [], "direct", "2026-01-05T09:42:00.000Z", "failed task"),
        ("get_iam_events", "cloud/audit.jsonl", [], ["h2"], "direct", None, "all OK"),
        ("get_service_status", "cloud/service_status.json", [], ["h3"], "direct", None, "healthy"),
        ("get_alert_context", "alerts/alerts.jsonl", [], [], None, None,
         {"alert": {"title": "Task failed", "description": "x", "check": "task_failure", "labels": {"table": "widget_orders"}}}),
        ("git_diff", "git:repos/config", [], [], "direct", "2026-01-05T09:30:00.000Z",
         {"commit": "abc", "diff": "diff --git a/limits/widget_orders.yaml b/limits/widget_orders.yaml\n-max: 10\n+max: 2\n"}),
    ]
    evs, meta = make(tmp_path, specs)
    evs[-1].flagged_untrusted = flagged
    return evs, meta


def test_uncited_related_change_caps(tmp_path):
    evs, meta = _with_related_diff(tmp_path)
    res = go(good_draft(), evs, meta, refuted_hyps(), tmp_path)
    assert "uncited_related_change<=0.65" in applied(res) and res.confidence <= 0.65


def test_cited_related_change_is_not_capped(tmp_path):
    evs, meta = _with_related_diff(tmp_path)
    draft = good_draft(causal_chain=[ChainItem(step=1, statement="limit lowered", evidence_ids=["ev_007"]),
                                     ChainItem(step=2, statement="binder error", evidence_ids=["ev_001", "ev_003"])])
    assert "uncited_related_change" not in applied(go(draft, evs, meta, refuted_hyps(), tmp_path))


def test_flagged_untrusted_related_diff_never_triggers_the_cap(tmp_path):
    evs, meta = _with_related_diff(tmp_path, flagged=True)
    assert "uncited_related_change" not in applied(go(good_draft(), evs, meta, refuted_hyps(), tmp_path))


def test_self_declared_unknown_caps_and_abstains(tmp_path):
    evs, meta = strong_setup(tmp_path)
    draft = good_draft()
    draft.root_cause.summary = "Tasks failed, but the triggering change cannot be identified."
    res = go(draft, evs, meta, refuted_hyps(), tmp_path)
    assert res.verdict == "insufficient_evidence" and res.confidence <= 0.45
    assert "self_declared_unknown<=0.45" in applied(res)


def test_self_declared_unknown_phrase_detection_is_specific():
    assert self_declared_unknown("The root cause remains unverified")
    assert self_declared_unknown("unknown root cause")
    assert not self_declared_unknown("Binder error: unknown column after a rename commit")
    assert not self_declared_unknown("A config commit lowered the limit")


def test_open_alternatives_reads_draft_statuses_over_run_statuses(tmp_path):
    evs, meta = strong_setup(tmp_path)
    evs[0].supports = ["h1", "h2"]
    h = hyps()                     # run-time statuses: everything still open, h2 supported
    res_open = go(good_draft(), evs, meta, h, tmp_path)
    assert "open_alternatives<=0.75" in applied(res_open)
    closed = good_draft(hypothesis_status=[HypStatus(id="h2", status="refuted"), HypStatus(id="h3", status="refuted")])
    res = go(closed, evs, meta, hyps(), tmp_path)
    assert "open_alternatives" not in applied(res)
