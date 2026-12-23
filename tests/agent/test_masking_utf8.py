"""Masking keeps identities/resources needed for diagnosis; UTF-8 survives the whole pipeline."""
import json
import subprocess
import sys
from pathlib import Path

import pytest

from agent.safety.masking import Masker, is_service_identity
from tests.agent.fixtures import builder
from tests.agent.test_graph_e2e import go

KEEP = ["sa-ingest@fedex-sim.iam", "sa-transform@proj-1.iam.gserviceaccount.com", "svc-etl@corp.example.com",
        "ci-runner@example.org", "etl.loader@proj.iam"]
MASK = ["john.smith@gmail.com", "cindy@example.com", "maria.garcia@acme.io"]


@pytest.mark.parametrize("addr", KEEP)
def test_service_account_principals_are_kept(addr):
    m = Masker()
    out = m.mask_text(f"principal {addr} denied bigquery.tables.updateData on warehouse/raw.rates")
    assert addr in out and "[MASKED" not in out


@pytest.mark.parametrize("addr", MASK)
def test_personal_emails_are_masked(addr):
    out = Masker().mask_text(f"contact {addr} please")
    assert addr not in out and "[MASKED:EMAIL]" in out


def test_secrets_phones_keys_still_masked_but_component_names_are_not():
    m = Masker()
    text = ("ingest_rates task_token_rotated service_level staging.scan_events mart_delivery_sla raw.rates "
            "password=hunter2xyz key gsk_A1b2C3d4E5f6G7h8I9j0K1l2M3n4 call +1 415-555-0133 "
            "postgres://user:s3cretpw@db.internal:5432/x")
    out = m.mask_text(text)
    for keep in ("ingest_rates", "task_token_rotated", "service_level", "staging.scan_events", "mart_delivery_sla", "raw.rates"):
        assert keep in out
    for gone in ("hunter2xyz", "gsk_A1b2", "415-555-0133", "s3cretpw"):
        assert gone not in out


def test_service_identity_heuristic_is_not_fooled_by_names_starting_like_prefixes():
    assert not is_service_identity("cindy@example.com") and not is_service_identity("sandra@example.com")
    assert is_service_identity("sa-x@p.iam") and is_service_identity("anything@p.iam.gserviceaccount.com")


def test_masking_is_idempotent_and_keeps_unicode():
    m = Masker()
    t = "Zürich Köln 日本語 ✓ naïve – café ‑ john@gmail.com"
    once = m.mask_text(t)
    assert m.mask_text(once) == once and "Zürich" in once and "日本語" in once and "✓" in once and "john@gmail.com" not in once


def test_non_ascii_text_survives_logs_prompts_evidence_and_outputs(make_platform, tmp_path):
    root, alert = make_platform("schema")
    p = root / "logs" / "transform.jsonl"
    row = {"ts": "2026-01-05T09:43:00.000Z", "level": "ERROR", "component": "transform", "run_id": "run_0042", "task_id": "stg_scan_events",
           "message": "stg_scan_events failed for hub Zürich-Köln 日本語 ✓ – café", "attrs": {}}
    p.write_text(p.read_text(encoding="utf-8") + json.dumps(row, ensure_ascii=False) + "\n", encoding="utf-8")
    diag, _, llm = go(root, alert, tmp_path / "runs")
    run_dir = tmp_path / "runs" / diag.incident_id
    prompts = json.dumps([p["messages"] for p in llm.seen_prompts], ensure_ascii=False)
    assert "Zürich-Köln 日本語 ✓" in prompts
    raw = "".join(f.read_text(encoding="utf-8") for f in (run_dir / "evidence").glob("*.json"))
    assert "Zürich-Köln" in raw or "Z\\u00fcrich-K\\u00f6ln" in raw
    for f in list((run_dir / "llm").glob("*.json")) + [run_dir / "report.md", run_dir / "diagnosis.json", run_dir / "trace.jsonl"]:
        txt = f.read_text(encoding="utf-8")            # must decode as UTF-8
        assert "Ã" not in txt and "â€" not in txt     # no mojibake


def test_git_commit_with_non_ascii_subject_is_read_as_utf8(make_platform, tmp_path):
    from datetime import datetime, timezone
    root, alert = make_platform("schema")
    builder.make_repo(root, "code", [(datetime(2026, 1, 5, 9, 41, tzinfo=timezone.utc), "fix: Müller–Straße mapping ✓",
                                      {"transform/stg_scan_events.sql": builder.STG_SQL_OLD + "-- ü\n"})])
    diag, _, _ = go(root, alert, tmp_path / "runs")
    assert any("Müller–Straße" in e.summary or "Müller–Straße" in json.dumps(
        json.loads((tmp_path / "runs" / diag.incident_id / e.raw_ref).read_text(encoding="utf-8")), ensure_ascii=False)
        for e in diag.evidence if e.tool in ("git_log", "git_diff"))


def test_cli_streams_are_utf8_even_when_console_codepage_is_legacy():
    root = Path(__file__).resolve().parents[2]
    env = {k: v for k, v in __import__("os").environ.items() if k not in ("PYTHONUTF8", "PYTHONIOENCODING")}
    r = subprocess.run([sys.executable, "-c", "import agent; print('Zürich ✓ 日本語')"], cwd=root, env=env, capture_output=True)
    assert r.stdout.decode("utf-8").strip() == "Zürich ✓ 日本語"
