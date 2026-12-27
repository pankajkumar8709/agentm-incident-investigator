"""Approval package endpoints: package, package.md, decision. Never touch the platform."""
import json

from agent.config import load_config
from agent.package import build_package, save_package
from tests.agent.package_fixtures import SECRET, make_diag, make_rec
from tests.api.conftest import tree_hash

INC = "inc_0001"


def _seed(tmp_path, kind="remediation", hours=None):
    cfg = load_config({"approval": {"expiry_hours": hours}} if hours is not None else None)
    d = tmp_path / "runs" / INC
    d.mkdir(parents=True)
    save_package(build_package(make_diag(INC), make_rec(kind), d, cfg), d)
    return d


def test_get_package_and_md(client_factory, fx_platform, tmp_path):
    c = client_factory(fx_platform[0])
    _seed(tmp_path)
    r = c.get(f"/incidents/{INC}/package")
    assert r.status_code == 200
    b = r.json()
    assert b["state"] == "PENDING_APPROVAL" and b["applied_changes"] == 0 and b["package_id"] == "pkg_inc_0001_1"
    m = c.get(f"/incidents/{INC}/package.md")
    assert m.status_code == 200 and m.headers["content-type"].startswith("text/markdown")
    assert "NOT EXECUTED" in m.text and SECRET not in m.text


def test_404s_and_422(client_factory, fx_platform, tmp_path):
    c = client_factory(fx_platform[0])
    assert c.get("/incidents/inc_nope/package").status_code == 404
    assert c.post("/incidents/inc_nope/decision", json={"decision": "approve", "reviewer": "a"}).status_code == 404
    (tmp_path / "runs" / "inc_empty").mkdir(parents=True)
    r = c.get("/incidents/inc_empty/package")
    assert r.status_code == 404 and r.json()["error"]["code"] == "package_not_found"
    assert c.get("/incidents/inc_empty/package.md").status_code == 404
    _seed(tmp_path)
    for body in ({"decision": "nuke", "reviewer": "a"}, {"decision": "approve"}, {"decision": "approve", "reviewer": " "},
                 {"decision": "reject", "reviewer": "a", "comment": ""}, {"decision": "approve", "reviewer": "a", "x": 1}):
        assert c.post(f"/incidents/{INC}/decision", json=body).status_code == 422, body
    assert c.get(f"/incidents/{INC}/package").json()["state"] == "PENDING_APPROVAL"


def test_decision_flow_and_409(client_factory, fx_platform, tmp_path):
    c = client_factory(fx_platform[0])
    d = _seed(tmp_path)
    r = c.post(f"/incidents/{INC}/decision",
               json={"decision": "approve", "reviewer": "alice", "comment": f"ok token={SECRET}"})
    assert r.status_code == 200
    b = r.json()
    assert b["state"] == "APPROVED" and b["applied_changes"] == 0 and b["decisions"][0]["reviewer"] == "alice"
    assert SECRET not in json.dumps(b)
    assert c.get(f"/incidents/{INC}/package").json()["state"] == "APPROVED"
    r2 = c.post(f"/incidents/{INC}/decision", json={"decision": "reject", "reviewer": "bob", "comment": "late"})
    assert r2.status_code == 409 and r2.json()["error"]["code"] == "invalid_transition"
    assert len((d / "decisions.jsonl").read_text(encoding="utf-8").splitlines()) == 1


def test_reject_and_send_back(client_factory, fx_platform, tmp_path):
    c = client_factory(fx_platform[0])
    _seed(tmp_path)
    r = c.post(f"/incidents/{INC}/decision", json={"decision": "send_back", "reviewer": "a", "comment": "need rollback test"})
    assert r.status_code == 200 and r.json()["state"] == "SENT_BACK"


def test_expired_fail_closed(client_factory, fx_platform, tmp_path):
    c = client_factory(fx_platform[0])
    _seed(tmp_path, hours=-1)
    assert c.get(f"/incidents/{INC}/package").json()["state"] == "EXPIRED"
    assert "EXPIRED" in c.get(f"/incidents/{INC}/package.md").text
    r = c.post(f"/incidents/{INC}/decision", json={"decision": "approve", "reviewer": "a"})
    assert r.status_code == 409


def test_abstaining_package(client_factory, fx_platform, tmp_path):
    c = client_factory(fx_platform[0])
    _seed(tmp_path, "investigate_further")
    assert "No change is proposed" in c.get(f"/incidents/{INC}/package.md").text


def test_platform_untouched(client_factory, fx_platform, tmp_path):
    root, _ = fx_platform
    c = client_factory(root)
    _seed(tmp_path)
    before = tree_hash(root)
    c.get(f"/incidents/{INC}/package"); c.get(f"/incidents/{INC}/package.md")
    c.post(f"/incidents/{INC}/decision", json={"decision": "approve", "reviewer": "a"})
    c.post(f"/incidents/{INC}/decision", json={"decision": "approve", "reviewer": "a"})
    assert tree_hash(root) == before
