"""Fix 1: truncation keeps head and tail of long lists; the digest never claims 'no failing runs' when failures were cut."""
from agent.digest import digest, hidden_failures
from agent.tools.registry import shrink


def _runs(n=60, bad_at=(57,)):
    rows = [{"task_id": f"t{i}", "state": "failed" if i in bad_at else "success", "started_at": f"2026-01-01T{i // 60:02d}:{i % 60:02d}:00",
             "error": "boom" if i in bad_at else None, "pad": "x" * 40} for i in range(n)]
    counts: dict = {}
    for r in rows:
        counts[r["state"]] = counts.get(r["state"], 0) + 1
    return {"task_runs": rows, "state_counts": counts}


def test_shrink_keeps_first_and_last_of_chronological_list():
    data = {"items": list(range(60)), "pad": "y"}
    out, changed = shrink(data, 120)
    items = out["items"]
    assert changed and items[0] == 0 and items[-1] == 59 and len(items) < 60
    assert items == sorted(items)          # order preserved


def test_shrink_leaves_small_payload_untouched():
    out, changed = shrink({"a": [1, 2, 3]}, 1000)
    assert out == {"a": [1, 2, 3]} and not changed


def test_digest_names_failed_run_that_sits_in_the_tail():
    data, _ = shrink(_runs(), 1500)
    assert any(r["state"] == "failed" for r in data["task_runs"])
    assert "t57=failed" in digest("get_pipeline_runs", data, "")


def test_digest_reports_failures_not_shown_instead_of_no_failing():
    data = _runs()
    data["task_runs"] = [r for r in data["task_runs"] if r["state"] == "success"]    # failing row was cut away
    assert hidden_failures(data) == 1
    text = digest("get_pipeline_runs", data, "")
    assert "1 failing run(s) not shown" in text and "no failing task_runs" not in text


def test_digest_still_says_no_failing_when_none_exist():
    assert "no failing task_runs" in digest("get_pipeline_runs", _runs(bad_at=()), "")
