"""Generic mechanism tie-breaks in origin.py and the single precedence rule in the diagnose prompt."""
from pathlib import Path

from agent.origin import _resource_at_ceiling, _task_crash_without_violation, reconcile_domain

ROOT = Path(__file__).resolve().parents[2]
ALERT = ("get_alert_context", {"alert": {"check": "task_failure"}})
CRASH = ("get_pipeline_runs", {"task_runs": [{"task_id": "t", "state": "failed", "error": "ValueError: bad value"}]})


def test_resource_ceiling_uses_usage_not_names_of_a_specific_resource():
    hot = ("get_metrics", {"name": "any_quota_used_pct", "stats": {"max": 90}})
    cold = ("get_metrics", {"name": "any_quota_used_pct", "stats": {"max": 40}})
    assert _resource_at_ceiling([hot]) == "get_metrics" and _resource_at_ceiling([cold]) is None
    status = ("get_service_status", {"quotas": [{"used_pct": 99}]})
    assert _resource_at_ceiling([status]) == "get_service_status"
    assert reconcile_domain("other", [hot], [])[0] == "gcp_service"


def test_execution_failure_without_violations_beats_data_quality():
    assert _task_crash_without_violation([CRASH], [ALERT, CRASH])
    viol = ("profile_column", {"offending": [{"count": 2}]})
    assert not _task_crash_without_violation([CRASH], [ALERT, CRASH, viol])
    assert not _task_crash_without_violation([CRASH], [("get_alert_context", {"alert": {"check": "dq_null_rate"}}), CRASH])


def test_prompt_has_exactly_one_precedence_rule_for_bad_input_values():
    text = (ROOT / "prompts" / "diagnose.v2.txt").read_text(encoding="utf-8")
    assert text.count("PRECEDENCE for bad input values") == 1
    assert "Data tests: offending values found" not in text      # the old, conflicting statement is gone


def test_schema_playbook_uses_neutral_wording():
    assert "VARCHAR" not in (ROOT / "agent" / "playbooks" / "definitions" / "schema_contract.yaml").read_text(encoding="utf-8")
