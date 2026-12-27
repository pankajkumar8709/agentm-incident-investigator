from datetime import datetime, timedelta, timezone

import pytest

from agent.rec_schemas import (ApprovalPackage, Decision, InvalidTransition, Recommendation, apply_decision,
                               content_hash, default_expiry, effective_state)


def _pkg(**kw) -> ApprovalPackage:
    p = ApprovalPackage(package_id="pkg_1", incident_id="inc_1", created_at="2026-01-01T00:00:00Z",
                        expires_at=default_expiry(), recommendation=Recommendation(incident_id="inc_1"), **kw)
    return p.model_copy(update={"content_sha256": content_hash(p)})


def test_approve_records_decision_and_applies_nothing():
    p = apply_decision(_pkg(), Decision(decision="approve", reviewer="alice"))
    assert p.state == "APPROVED" and p.applied_changes == 0 and p.decisions[0].reviewer == "alice"


def test_reject_and_send_back_need_comment():
    for kind in ("reject", "send_back"):
        with pytest.raises(InvalidTransition):
            apply_decision(_pkg(), Decision(decision=kind, reviewer="bob"))
    assert apply_decision(_pkg(), Decision(decision="send_back", reviewer="bob", comment="need rollback test")).state == "SENT_BACK"


def test_decided_package_is_final():
    p = apply_decision(_pkg(), Decision(decision="reject", reviewer="bob", comment="no"))
    with pytest.raises(InvalidTransition):
        apply_decision(p, Decision(decision="approve", reviewer="bob"))


def test_expired_fails_closed():
    p = _pkg()
    late = datetime.now(timezone.utc) + timedelta(days=3)
    assert effective_state(p, late) == "EXPIRED"
    with pytest.raises(InvalidTransition):
        apply_decision(p, Decision(decision="approve", reviewer="a"), late)


def test_tamper_detected():
    p = _pkg()
    bad = p.model_copy(update={"incident_id": "other"})
    with pytest.raises(InvalidTransition):
        apply_decision(bad, Decision(decision="approve", reviewer="a"))


def test_reviewer_required():
    with pytest.raises(InvalidTransition):
        apply_decision(_pkg(), Decision(decision="approve", reviewer="  "))


def test_hash_ignores_state_and_decisions():
    p = _pkg()
    q = apply_decision(p, Decision(decision="approve", reviewer="a"))
    assert content_hash(q) == p.content_sha256
