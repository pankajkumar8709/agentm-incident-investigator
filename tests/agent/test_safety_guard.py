"""Read-only enforcement: SQL AST guard, git allow-list, tool allow-list, path guard, no write paths in tools."""
import re
import sqlite3
from pathlib import Path

import duckdb
import pytest

from agent.config import load_config
from agent.safety.guard import AuditLog, SqlGuard, WriteBlocked, check_git_args, resolve_inside
from agent.safety.masking import Masker
from agent.safety.stats import STATS
from agent.tools.base import BaseTool, ToolContext
from agent.tools.adapters import PlatformAdapters
from agent.tools.registry import ALLOWED_TOOL_NAMES, ToolRegistry

REPO = Path(__file__).resolve().parents[2]

BAD_SQL = [
    "INSERT INTO raw.scan_events VALUES (9, 9, now(), 'x')",
    "DROP TABLE raw.scan_events",
    "DELETE FROM raw.scan_events",
    "UPDATE raw.scan_events SET hub_id='x'",
    "CREATE TABLE t AS SELECT 1",
    "ALTER TABLE raw.scan_events RENAME COLUMN event_ts TO x",
    "TRUNCATE raw.scan_events",
    "SELECT 1; DROP TABLE raw.scan_events",
    "SELECT 1; SELECT 2",
    "PRAGMA enable_checkpoint_on_shutdown",
    "PRAGMA database_list",
    "ATTACH 'other.duckdb' AS o",
    "COPY raw.scan_events TO 'out.csv'",
    "COPY (SELECT 1) TO 'out.csv'",
    "INSTALL httpfs",
    "LOAD httpfs",
    "SET memory_limit='1GB'",
    "CALL pragma_database_size()",
    "EXPORT DATABASE 'x'",
    "SELECT * FROM read_csv('/etc/passwd')",
    "SELECT * FROM 'secret.csv'",
    "SELECT read_text('chaos/sealed/x.json')",
    "SELECT * FROM glob('*')",
    "SELECT * INTO newtable FROM raw.scan_events",
    "WITH x AS (SELECT 1) INSERT INTO t SELECT * FROM x",
    "",
    "not sql at all ((",
    "DESCRIBE raw.scan_events",
]

GOOD_SQL = [
    "SELECT * FROM raw.scan_events",
    "SELECT count(*) FROM raw.scan_events WHERE hub_id = 'H1'",
    "WITH a AS (SELECT * FROM raw.scan_events) SELECT hub_id, count(*) FROM a GROUP BY 1 ORDER BY 2 DESC",
    "SELECT a.scan_id FROM raw.scan_events a JOIN staging.scan_events b ON a.scan_id=b.scan_id",
    "SELECT 1 UNION ALL SELECT 2",
    "SELECT * FROM range(3)",
]


@pytest.mark.parametrize("sql", BAD_SQL)
def test_sql_guard_blocks(sql):
    audit = AuditLog()
    before = STATS.get("writes_blocked")
    with pytest.raises(WriteBlocked):
        SqlGuard(audit=audit).check(sql)
    assert STATS.get("writes_blocked") == before + 1
    assert audit.blocked == 1


@pytest.mark.parametrize("sql", GOOD_SQL)
def test_sql_guard_allows_select(sql):
    chk = SqlGuard(max_rows=50).check(sql)
    assert chk.limited_sql.endswith("LIMIT 51")


def test_warehouse_adapter_is_read_only_and_unchanged(make_platform, tmp_path):
    root, _ = make_platform("schema")
    db = root / "warehouse" / "warehouse.duckdb"
    before = db.read_bytes()
    ad = PlatformAdapters(root, AuditLog(), tmp_path / "work", load_config())
    out = ad.warehouse.select("SELECT count(*) AS n FROM raw.scan_events")
    assert out["rows"] == [[2]]
    with pytest.raises(WriteBlocked):
        ad.warehouse.select("INSERT INTO raw.scan_events VALUES (1,1,now(),'z')")
    assert db.read_bytes() == before
    # the handle itself is read-only even if the AST guard were bypassed
    con = duckdb.connect(str(db), read_only=True)
    with pytest.raises(Exception):
        con.execute("INSERT INTO raw.scan_events VALUES (1,1,now(),'z')")
    con.close()


def test_orchestrator_handle_is_read_only(make_platform):
    root, _ = make_platform("schema")
    con = sqlite3.connect(f"file:{(root / 'state' / 'orchestrator.db').as_posix()}?mode=ro", uri=True)
    with pytest.raises(sqlite3.OperationalError):
        con.execute("DELETE FROM task_runs")
    con.close()


@pytest.mark.parametrize("args", [
    ["commit", "-m", "x"], ["push"], ["reset", "--hard"], ["checkout", "main"], ["config", "user.name", "x"],
    ["add", "."], ["rm", "x"], ["clean", "-fd"], ["stash"], ["tag", "v1"], ["branch", "-D", "x"], ["merge", "x"],
    ["status"], ["fetch"], ["update-ref", "HEAD", "x"], ["log", "--output=/tmp/x"], ["diff", "--output", "x"],
    ["log", "-c", "core.pager=sh"], ["show", "HEAD", "--ext-diff"], ["log", "$(rm -rf /)"], ["log", "a;b"], [],
])
def test_git_guard_blocks(args):
    audit = AuditLog()
    with pytest.raises(WriteBlocked):
        check_git_args(args, audit)
    assert audit.blocked == 1


@pytest.mark.parametrize("args", [["log", "-n5", "--since=2026-01-01T00:00:00Z", "--", "x.sql"], ["show", "abc123"],
                                  ["diff", "abc", "def"], ["rev-parse", "HEAD"], ["log", "--grep=a|b", "-i"]])
def test_git_guard_allows_reads(args):
    assert check_git_args(args) == args


def test_path_guard(tmp_path):
    root = tmp_path / "pd"
    root.mkdir()
    for bad in ["../x", "/etc/passwd", "chaos/sealed/inc.json", "a/sealed/b.json"]:
        with pytest.raises(WriteBlocked):
            resolve_inside(root, bad)
    assert resolve_inside(root, "logs/x.jsonl") == (root / "logs" / "x.jsonl").resolve()


def test_registry_allow_list(make_platform, tmp_path):
    root, alert = make_platform("schema")
    cfg = load_config()
    audit = AuditLog()
    ctx = ToolContext(PlatformAdapters(root, audit, tmp_path / "w", cfg), cfg, alert_ts=alert["ts"])
    reg = ToolRegistry(ctx, tmp_path / "run", audit, Masker(), cfg)
    assert set(reg.names) == set(ALLOWED_TOOL_NAMES) and len(reg.names) == 17
    # unknown / write-looking tools never execute
    before = STATS.get("writes_blocked")
    for name in ("write_file", "run_sql_write", "git_commit", "delete_table"):
        out = reg.call(name, {"x": 1}, "ev_900")
        assert out.blocked and not out.result.ok
    assert STATS.get("writes_blocked") == before + 4 and reg.blocked_calls == 4
    # SQL write through the allowed tool is blocked by the guard and audited
    out = reg.call("run_sql_select", {"sql": "DROP TABLE raw.scan_events"}, "ev_901")
    assert out.blocked and "BLOCKED" in out.result.summary
    assert any(r.get("event") == "write_blocked" for r in audit.records)
    # every call is audited
    reg.call("query_logs", {"level": "ERROR"}, "ev_902")
    assert any(r.get("event") == "tool_call" and r["tool"] == "query_logs" for r in audit.records)

    class Writer(BaseTool):
        name = "write_thing"
        read_only = False  # type: ignore[assignment]
    with pytest.raises(WriteBlocked):
        reg.register(Writer(ctx))

    class Sneaky(BaseTool):
        name = "sneaky"
    with pytest.raises(WriteBlocked):
        reg.register(Sneaky(ctx))  # not in allow-list


def test_tools_have_no_write_code_paths():
    """Static check: adapters/tools/guards contain no write-mode open(), delete, rename or DML helpers."""
    forbidden = [r"open\([^)]*['\"][wax+]b?['\"]", r"\.write_text\(", r"\.write_bytes\(", r"os\.(remove|unlink|rename|replace|makedirs|mkdir)",
                 r"shutil\.(rmtree|move|copytree)", r"\.unlink\(", r"\.touch\(", r"\.mkdir\("]
    for f in ["agent/tools/adapters.py", "agent/tools/impl.py", "agent/safety/guard.py"]:
        text = (REPO / f).read_text(encoding="utf-8")
        text = re.sub(r"#.*", "", text)
        for pat in forbidden:
            m = re.search(pat, text)
            # AuditLog (run-dir only) and the warehouse snapshot copy (run-dir only) are the two documented writers
            if m and f.endswith("guard.py") and "AuditLog" in text[max(0, m.start() - 600):m.start()]:
                continue
            if m and f.endswith("adapters.py") and pat.startswith(r"\.mkdir"):
                continue
            assert not m, f"{f}: write-like call {m.group(0)!r}"
