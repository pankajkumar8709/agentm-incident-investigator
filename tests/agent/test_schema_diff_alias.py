"""schema_diff resolves SQL aliases / ref() models to real tables and attaches the model file's own commit."""
from datetime import datetime, timedelta, timezone

import pytest

from agent.config import load_config
from agent.safety.guard import AuditLog
from agent.tools.adapters import PlatformAdapters
from agent.tools.base import ToolContext
from agent.tools.schema_diff import SchemaDiff, SchemaDiffArgs, alias_map, render_sql, resolve_model
from tests.agent.fixtures import builder

KNOWN = {"staging.scan_events", "raw.scan_events", "marts.delivery_sla"}
GOOD = "SELECT s.scan_id, s.scan_ts FROM {{ ref('stg_scan_events') }} AS s\n"
TYPO = "SELECT s.scan_id, s.scan_tss FROM {{ ref('stg_scan_events') }} AS s\n"


def test_ref_resolves_to_the_staging_table_not_raw():
    assert resolve_model("stg_scan_events", KNOWN) == "staging.scan_events"
    assert resolve_model("scan_events_unknown", KNOWN) == "scan_events_unknown"
    assert "staging.scan_events" in render_sql(GOOD, KNOWN) and "{{" not in render_sql(GOOD, KNOWN)


def test_alias_resolves_to_real_table_and_cte_is_marked():
    sql = "WITH d AS (SELECT 1 AS k) SELECT s.scan_id FROM {{ ref('stg_scan_events') }} AS s JOIN d ON d.k = s.scan_id"
    m = alias_map(sql, KNOWN)
    assert m["s"] == "staging.scan_events" and m["d"] == "cte:d"


@pytest.fixture()
def platform(tmp_path):
    root = tmp_path / "p"
    builder.build(root, "schema")
    t = datetime(2026, 1, 5, 9, 40, tzinfo=timezone.utc)
    builder.make_repo(root, "code", [(t - timedelta(days=2), "add mart", {"models/marts/mart_x.sql": GOOD}),
                                     (t - timedelta(minutes=30), "refactor: tidy aliases", {"models/marts/mart_x.sql": TYPO})])
    cfg = load_config()
    ad = PlatformAdapters(root, AuditLog(tmp_path / "audit.jsonl"), tmp_path / "_work", cfg)
    return SchemaDiff(ToolContext(adapters=ad, cfg=cfg))


def test_missing_column_is_attributed_to_the_table_behind_the_alias(platform):
    res = platform.run(SchemaDiffArgs(file="models/marts/mart_x.sql"))
    f = res.data["contract_violations"][0]
    assert f["table"] == "staging.scan_events"                      # not a table called "s"
    assert f["missing_in_table"] == ["scan_tss"] and f["alias_map"]["s"] == "staging.scan_events"
    assert f["probable_renames"]["scan_tss"] == ["scan_ts"]
    own = f["own_recent_commits"][0]
    assert own["subject"] == "refactor: tidy aliases" and any("scan_tss" in ln for ln in own["changed_lines"])
    assert "real table staging.scan_events" in res.summary and "scan_tss" in res.summary


def test_valid_model_reports_no_violation_and_requires_an_argument(platform):
    ok = platform.run(SchemaDiffArgs(table="staging.scan_events"))
    assert ok.ok and ok.data["contract_violations"]            # the typo'd file reads this table
    assert not platform.run(SchemaDiffArgs()).ok
