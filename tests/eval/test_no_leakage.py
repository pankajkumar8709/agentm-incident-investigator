"""No cross-fault leakage: every fault starts from the same healthy snapshot, with nothing left from earlier faults."""
import json

import pytest

from eval.harness import Lab, history_counts


@pytest.fixture(scope="module")
def lab():
    return Lab(seed=7, baseline_cycles=3)


def _text(pd, rel):
    f = pd / rel
    return f.read_text(encoding="utf-8", errors="replace") if f.exists() else ""


def test_second_fault_sees_nothing_from_first(lab):
    from chaos import api as chaos_api
    base = lab.prepare()
    assert base["healthy"]
    clean = lab.history_counts()
    clean_alerts = _text(lab.pd, "alerts/alerts.jsonl")
    # fault 1: iam (PERMISSION_DENIED audit events) then schema (Binder error)
    for fid in ("iam_revoke_ingest", "schema_rename_column"):
        info = chaos_api.inject_full(fid, 0, lab.pd)
        assert info["alert_ids"], fid
        dirty = lab.history_counts()
        assert dirty != clean
        if fid == "iam_revoke_ingest":
            assert "PERMISSION_DENIED" in _text(lab.pd, "cloud/audit.jsonl")
        else:
            assert "Binder" in "".join(_text(lab.pd, f"logs/{c}.jsonl") for c in ("transform", "orchestrator", "ingest"))
        prev_alert_ids = set(info["alert_ids"])
        # next fault's platform
        assert lab.prepare()["healthy"]
        assert lab.history_counts() == clean
        assert "PERMISSION_DENIED" not in _text(lab.pd, "cloud/audit.jsonl")
        assert "Binder" not in "".join(p.read_text(encoding="utf-8", errors="replace") for p in (lab.pd / "logs").glob("*.jsonl"))
        assert _text(lab.pd, "alerts/alerts.jsonl") == clean_alerts
        assert not prev_alert_ids & {json.loads(x)["alert_id"] for x in _text(lab.pd, "alerts/alerts.jsonl").splitlines() if x.strip()}
    assert history_counts(lab.pd)["failed_task_runs"] == 0


def test_alert_ids_come_only_from_this_fault(lab):
    from chaos import api as chaos_api
    lab.prepare()
    pre = {json.loads(x)["alert_id"] for x in _text(lab.pd, "alerts/alerts.jsonl").splitlines() if x.strip()}
    info = chaos_api.inject_full("sql_typo_column", 0, lab.pd)
    assert info["alert_ids"] and not set(info["alert_ids"]) & pre
