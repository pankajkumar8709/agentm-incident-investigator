"""Round 4: mechanism-based domain rules, discriminative confidence, honest quota fallback. FakeLLM/fixtures only."""
import json

from agent.config import load_config
from agent.origin import mechanism_domain, reconcile_domain
from agent.verifier import AMBIGUOUS_PAIRS, domain_agreement, verify
from tests.agent.test_llm_chain_deadline import QuotaLLM, cfg_with_chain
from tests.agent.test_verifier import ALERT_TS, CFG, good_draft, hyps, make, strong_setup
from agent.runner import run_investigation
from agent.safety.masking import Masker


# ------------------------------------------------------------------ domain rules (generic mechanism principle)
QUOTA_LOG = {"lines": ["ERROR task ingest failed: 429 RESOURCE_EXHAUSTED: Quota exceeded for queries per hour"]}
CFG_DIFF = {"diff": "diff --git a/connections.yaml b/connections.yaml\n-  api_token: old-value\n+  api_token: new-value\n"}


def test_cloud_limit_error_beats_the_config_trigger():
    dom, why = mechanism_domain("infra_config", [("query_logs", QUOTA_LOG), ("get_config_history", CFG_DIFF)])
    assert dom == "gcp_service" and "trigger" in why


def test_cloud_limit_rule_never_overrides_a_specific_class():
    for d in ("data_quality", "schema_contract", "sql_transformation", "auth_permissions", "api_dependency"):
        assert mechanism_domain(d, [("query_logs", QUOTA_LOG)])[0] == d


def test_limit_text_in_a_config_diff_alone_is_not_a_cloud_error():
    diff = {"diff": "-quota: 600\n+quota: 20\n RESOURCE_EXHAUSTED"}   # config repo text, not runtime evidence
    assert mechanism_domain("infra_config", [("git_diff", diff)])[0] == "infra_config"


def test_credential_value_changed_with_grant_intact_is_infra_config():
    iam_ok = {"status_counts": {"OK": 12}, "permission_gaps": []}
    dom, why = mechanism_domain("auth_permissions", [("git_diff", CFG_DIFF), ("query_logs", {"l": "401 UNAUTHENTICATED"})],
                                [("get_iam_events", iam_ok)])
    assert dom == "infra_config" and "grant intact" in why


def test_revoked_grant_stays_auth_permissions_even_with_a_config_change():
    iam_bad = {"status_counts": {"OK": 3, "PERMISSION_DENIED": 4}}
    assert mechanism_domain("auth_permissions", [("git_diff", CFG_DIFF)], [("get_iam_events", iam_bad)])[0] == "auth_permissions"


def test_credential_rule_needs_a_credential_line_in_the_diff():
    other = {"diff": "-  timeout: 30\n+  timeout: 5\n"}
    assert mechanism_domain("auth_permissions", [("git_diff", other)], [("get_iam_events", {"status_counts": {"OK": 1}})])[0] == "auth_permissions"


def test_reconcile_domain_applies_mechanism_rules_last():
    assert reconcile_domain("infra_config", [("get_service_status", {"q": "RESOURCE_EXHAUSTED"})], [])[0] == "gcp_service"
    assert reconcile_domain("sql_transformation", [("query_logs", QUOTA_LOG)], [])[0] == "sql_transformation"


# ------------------------------------------------------------------ confidence
def _conf(tmp_path, signals, domain="schema_contract", triage_domain="schema_contract"):
    tmp_path.mkdir(parents=True, exist_ok=True)
    evs, meta = strong_setup(tmp_path)
    h = hyps()
    h["h2"].status = h["h3"].status = "refuted"
    return verify(good_draft(domain=domain), evs, meta, h, CFG, tmp_path, ALERT_TS, {"domain": triage_domain, "severity": "high"},
                  False, False, None, None, signals=signals)


def test_domain_agreement_scores():
    assert domain_agreement("gcp_service", None)[0] == 0.6
    full, _, amb = domain_agreement("gcp_service", {"triage_domain": "gcp_service", "hint_domain": "gcp_service"})
    assert full == 1.0 and not amb
    low, notes, amb = domain_agreement("infra_config", {"triage_domain": "auth_permissions", "hint_domain": "gcp_service", "reclassified": True})
    assert low < 0.3 and amb and any("reconciliation" in n for n in notes)
    assert frozenset(("infra_config", "auth_permissions")) in AMBIGUOUS_PAIRS


def test_agreeing_signals_raise_confidence_and_disagreement_lowers_it(tmp_path):
    good = _conf(tmp_path / "a", {"triage_domain": "schema_contract", "hint_domain": "schema_contract", "reclassified": False})
    bad = _conf(tmp_path / "b", {"triage_domain": "infra_config", "hint_domain": "sql_transformation", "reclassified": True})
    assert good.confidence - bad.confidence >= 0.12, (good.confidence, bad.confidence)
    assert any(c.startswith("ambiguous_domain_pair") for c in bad.breakdown["caps_applied"])
    assert bad.breakdown["domain_agreement"] < good.breakdown["domain_agreement"]


def test_catch_all_domain_is_penalised(tmp_path):
    sig = {"triage_domain": "infra_config", "hint_domain": "infra_config"}
    assert _conf(tmp_path / "a", sig, domain="infra_config").confidence < _conf(tmp_path / "b", {**sig, "triage_domain": "schema_contract", "hint_domain": "schema_contract"}).confidence + 0.0001


def test_order_violation_is_a_soft_penalty_not_a_plateau(tmp_path):
    from agent.llm.outputs import ChainItem
    evs, meta = strong_setup(tmp_path)
    h = hyps()
    h["h2"].status = h["h3"].status = "refuted"
    d = good_draft(causal_chain=[ChainItem(step=1, statement="symptom first", evidence_ids=["ev_001"]),
                                 ChainItem(step=2, statement="then trigger", evidence_ids=["ev_002"])])
    res = verify(d, evs, meta, h, CFG, tmp_path, ALERT_TS, {"domain": "schema_contract"}, False, False, None, None,
                 signals={"triage_domain": "schema_contract", "hint_domain": "schema_contract"})
    assert res.confidence not in (0.5,) and res.confidence > 0.5
    assert res.breakdown["cause_timing"] == 1.0


def test_trigger_after_alert_stays_capped(tmp_path):
    evs, meta = make(tmp_path, [("git_diff", "git:repos/code", ["h1"], [], "direct", "2026-01-05T11:00:00.000Z", "2026-01-05T11:00:00.000Z x"),
                                ("query_logs", "logs/x.jsonl", ["h1"], [], "direct", "2026-01-05T11:01:00.000Z", "2026-01-05T11:01:00.000Z err")])
    from agent.llm.outputs import ChainItem, TimelineItem
    d = good_draft(causal_chain=[ChainItem(step=1, statement="late cause", evidence_ids=["ev_001"]),
                                 ChainItem(step=2, statement="err", evidence_ids=["ev_002"])],
                   timeline=[TimelineItem(ts="2026-01-05T11:00:00.000Z", event="late", evidence_ids=["ev_001"])])
    res = verify(d, evs, meta, hyps(), CFG, tmp_path, ALERT_TS, {"domain": "schema_contract"}, False, False, None, None)
    assert res.confidence <= 0.5 and res.breakdown["cause_timing"] == 0.0


def test_weights_sum_to_one_and_no_floor_plateau():
    w = CFG["verifier"]["weights"]
    assert abs(sum(w.values()) - 1.0) < 1e-9
    assert CFG["verifier"]["corroboration_floor"] == 0.0
    assert CFG["verifier"]["max_confidence"] <= 0.97


def test_confidence_spread_over_signal_combinations(tmp_path):
    """The score takes many distinct values instead of collapsing onto 0.5."""
    vals = set()
    for i, sig in enumerate((None, {"triage_domain": "schema_contract"}, {"triage_domain": "infra_config", "hint_domain": "sql_transformation"},
                             {"triage_domain": "schema_contract", "hint_domain": "schema_contract"})):
        vals.add(_conf(tmp_path / str(i), sig).confidence)
    assert len(vals) >= 3 and 0.5 not in vals


# ------------------------------------------------------------------ honest fallback
def test_exhausted_fallback_is_best_effort_low_confidence_and_honest(make_platform, tmp_path):
    root, alert = make_platform("schema")
    cfg = cfg_with_chain()
    llm = QuotaLLM(cfg, Masker(), dead={"m-a", "m-b", "m-c"})
    diag = run_investigation(alert, root, out_dir=tmp_path / "runs", llm=llm, config=cfg, raise_errors=True)
    assert diag.verdict == "insufficient_evidence"
    assert diag.root_cause.confidence <= 0.3
    assert "Best-effort classification (unverified)" in diag.root_cause.summary
    assert diag.classification.domain != "other"                       # sweep evidence (column error) gives a real class
    assert any("best-effort classification from sweep evidence" in m for m in diag.missing_evidence)
    assert any("LLM budget cut" in m for m in diag.missing_evidence)
    caps = diag.root_cause.confidence_breakdown["caps_applied"]
    assert any(c.startswith("deterministic_fallback") for c in caps) or diag.root_cause.confidence < 0.3


class _FakeRun:
    """Minimal stand-in for Run: only what best_effort_domain reads."""
    def __init__(self, triage_domain, digests, tmp_path):
        from agent.playbooks import PlaybookRegistry
        self.playbooks = PlaybookRegistry()
        self.triage = {"domain": triage_domain}
        self.hints = []
        self.evidence, self.ev_meta, self.ev_data = [], {}, {}
        from agent.schemas import Evidence
        for i, (tool, dg, data) in enumerate(digests, 1):
            eid = f"ev_{i:03d}"
            self.evidence.append(Evidence(id=eid, tool=tool, source="x", retrieved_at="x", summary=dg[:50], raw_ref=""))
            self.ev_meta[eid] = {"ok": True, "digest": dg}
            self.ev_data[eid] = data


def test_best_effort_prefers_specific_signature_over_catch_all_triage(tmp_path):
    from agent.fallback import best_effort_domain
    r = _FakeRun("infra_config", [("query_logs", "WARN ingest_rates: Partner API returned 429 rate limit exceeded", {"l": "429"})], tmp_path)
    dom, basis = best_effort_domain(r)
    assert dom == "api_dependency" and "sweep signatures" in basis


def test_best_effort_uses_mechanism_rule_for_cloud_limit(tmp_path):
    from agent.fallback import best_effort_domain
    r = _FakeRun("infra_config", [("query_logs", "ERROR ingest failed RESOURCE_EXHAUSTED quota exceeded", QUOTA_LOG)], tmp_path)
    assert best_effort_domain(r)[0] == "gcp_service"


def test_best_effort_keeps_specific_triage(tmp_path):
    from agent.fallback import best_effort_domain
    r = _FakeRun("schema_contract", [("query_logs", "ERROR something unclear", {"l": "x"})], tmp_path)
    assert best_effort_domain(r) == ("schema_contract", "triage")
