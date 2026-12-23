import json

from eval import calibration as C


def test_ece_perfect_and_worst():
    assert C.ece([(1.0, True)] * 5 + [(0.0, False)] * 5) == 0.0
    assert C.ece([(0.9, False)] * 10) == 0.9
    assert C.ece([]) == 0.0


def test_bins_shape():
    b = C.bins([(0.95, True), (0.92, False), (0.15, False), (1.0, True)])
    assert [x["bin"] for x in b] == [0.2, 1.0]
    top = b[-1]
    assert top["n"] == 3 and abs(top["acc"] - 0.6667) < 1e-3
    assert set(b[0]) >= {"bin", "acc", "n"}


def test_conf_stats():
    s = C.conf_stats([(0.9, True), (0.7, True), (0.5, False)])
    assert s["correct"]["mean"] == 0.8 and s["incorrect"]["median"] == 0.5


def test_platt_reduces_ece_for_overconfident():
    pairs = [(0.9, i % 3 == 0) for i in range(30)] + [(0.3, False)] * 10
    m = C.fit_platt(pairs)
    assert m["fitted"]
    after = C.ece([(C.apply_platt(c, m), k) for c, k in pairs])
    assert after < C.ece(pairs)


def test_proposal_overconfident_lowers_caps(tmp_path):
    rows = [{"fault_id": f"f{i}", "llm": "x", "scores": {"confidence": 0.9, "correct": i % 3 == 0},
             "confidence_breakdown": {"independent_sources": 0.5 + 0.4 * (i % 3 == 0), "directness": 0.7}} for i in range(12)]
    p = C.propose(rows)
    assert p["overconfidence_gap"] > 0.3 and p["cap_scale_factor"] < 1.0
    cur = p["current"]["caps"]
    assert all(p["suggested_caps"][k] <= cur[k] for k in cur)
    assert abs(sum(p["suggested_weights"].values()) - 1.0) < 0.02
    d = tmp_path / "r1"
    d.mkdir()
    (d / "per_incident.jsonl").write_text("\n".join(json.dumps(r) for r in rows), encoding="utf-8")
    out = C.calibrate_cmd(tmp_path)
    assert out.name == "calibration_proposal.json" and json.loads(out.read_text())["n"] == 12


def test_proposal_empty():
    assert C.propose([])["notes"] == ["no scored incidents"]
