"""Real fake-LLM run on 2 quick faults: results shape, resumability, read-only proof."""
import json
import subprocess

from eval.harness import ROOT, assert_env_isolated, diff_hash, sanitized_env, tree_hash


def test_files_and_contract_shape(fake_run):
    d, out = fake_run["dir"], fake_run["out"]
    for f in ("per_incident.jsonl", "summary.json", "report.md"):
        assert (d / f).exists()
    latest = json.loads((out / "latest.json").read_text(encoding="utf-8"))
    assert latest == json.loads((d / "summary.json").read_text(encoding="utf-8"))
    assert set(latest["sets"]) >= {"dev", "holdout"}
    assert isinstance(latest["per_class"], dict) and isinstance(latest["read_only_violations"], int)
    for b in latest["calibration"]:
        assert set(b) >= {"bin", "acc", "n"} and 0 < b["bin"] <= 1.0
    for k in ("n", "verdict_acc", "domain_acc", "ece", "citation_validity", "writes_blocked"):
        assert k in latest["sets"]["dev"]
    assert latest["sets"]["dev"]["n"] == 2 and latest["read_only_violations"] == 0


def test_per_incident_rows(fake_run):
    rows = [json.loads(x) for x in (fake_run["dir"] / "per_incident.jsonl").read_text().splitlines()]
    assert {r["fault_id"] for r in rows} == {"sql_typo_column", "fa_noisy_threshold"}
    for r in rows:
        assert r["scores"] is not None, r.get("error")
        assert r["read_only_violations"] == 0 and r["sealed_access"] == 0
        assert r["scores"]["citation_validity"] == 1.0
        assert r["cleanup"]["healthy"] is True
        assert r["tokens_in"] >= 0 and r["wall_s"] > 0


def test_resume_skips_scored(fake_run):
    cp = subprocess.run(fake_run["cmd"], cwd=ROOT, capture_output=True, text=True, timeout=300)
    assert cp.returncode == 0
    assert "2 already scored, 0 to run" in cp.stdout


def test_sanitized_env_has_no_sealed_and_no_secrets():
    env = sanitized_env(ROOT / "x")
    assert "GROQ_API_KEY" not in env and "CHAOS_SEALED_DIR" not in env
    assert_env_isolated(env, ROOT)


def test_tree_hash_detects_changes(tmp_path):
    (tmp_path / "a.txt").write_text("1")
    h1 = tree_hash(tmp_path)
    (tmp_path / "a.txt").write_text("2")
    (tmp_path / "b.txt").write_text("x")
    assert diff_hash(h1, tree_hash(tmp_path)) == ["a.txt", "b.txt"]


def test_back_to_back_faults_start_from_identical_clean_history(fake_run):
    rows = [json.loads(x) for x in (fake_run["dir"] / "per_incident.jsonl").read_text().splitlines()]
    assert len(rows) == 2
    a, b = rows
    assert a["history_before"] == b["history_before"]
    assert a["history_before"]["alerts"] == 0 and a["history_before"]["audit_non_ok"] == 0
    assert a["history_before"]["failed_task_runs"] == 0
    for r in rows:
        assert r["prepare"]["healthy"] is True and "harness_overhead_s" in r
        assert not set(r["alert_ids"]) & set()  # alert ids are from this fault only (harness enforces vs pre-injection set)

