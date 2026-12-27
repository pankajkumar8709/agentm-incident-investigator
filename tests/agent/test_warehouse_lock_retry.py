"""A live platform holds the warehouse file lock while a cycle writes (on Windows even copying fails). The read-only adapter must
retry with backoff and succeed once the lock is released, and must give up with the original error if it never is."""
import duckdb
import pytest

import agent.tools.adapters as adapters
from agent.safety.guard import AuditLog


def _warehouse(root):
    (root / "warehouse").mkdir(parents=True)
    con = duckdb.connect(str(root / "warehouse" / "warehouse.duckdb"))
    con.execute("CREATE SCHEMA raw; CREATE TABLE raw.t AS SELECT 1 AS a")
    con.close()


def _adapter(tmp_path):
    root = tmp_path / "plat"
    _warehouse(root)
    return adapters.WarehouseAdapter(root, AuditLog(), tmp_path / "work") if hasattr(adapters, "WarehouseAdapter") else None


def test_open_retries_until_lock_is_released(tmp_path, monkeypatch):
    wh = _adapter(tmp_path)
    assert wh is not None
    monkeypatch.setattr(adapters.time, "sleep", lambda s: None)
    real = wh._open_once
    calls = {"n": 0}

    def flaky():
        calls["n"] += 1
        if calls["n"] < 4:
            raise PermissionError(13, "Permission denied (locked by live writer)")
        return real()

    monkeypatch.setattr(wh, "_open_once", flaky)
    out = wh.select("SELECT a FROM raw.t")
    assert out["rows"] == [[1]] and calls["n"] == 4


def test_open_gives_up_after_retries_and_raises_original_error(tmp_path, monkeypatch):
    wh = _adapter(tmp_path)
    monkeypatch.setattr(adapters.time, "sleep", lambda s: None)
    monkeypatch.setattr(wh, "_open_once", lambda: (_ for _ in ()).throw(PermissionError(13, "locked")))
    with pytest.raises(PermissionError):
        wh.select("SELECT a FROM raw.t")


def test_open_does_not_retry_other_errors(tmp_path, monkeypatch):
    wh = _adapter(tmp_path)
    calls = {"n": 0}

    def boom():
        calls["n"] += 1
        raise ValueError("not a lock problem")

    monkeypatch.setattr(wh, "_open_once", boom)
    with pytest.raises(ValueError):
        wh.select("SELECT a FROM raw.t")
    assert calls["n"] == 1
