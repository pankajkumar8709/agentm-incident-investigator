"""The agent must not know about or reach the sealed ground truth."""
import re
from pathlib import Path

AGENT = Path(__file__).resolve().parents[2] / "agent"
# agent/safety/guard.py is the one place that may mention 'sealed': it REFUSES such paths.
ALLOWED = {Path("safety/guard.py")}


def _py_files():
    return [p for p in AGENT.rglob("*") if p.suffix in {".py", ".yaml", ".yml", ".txt", ".json"} and "__pycache__" not in p.parts]


def test_agent_code_never_references_sealed_except_guard():
    offenders = []
    for p in _py_files():
        if p.relative_to(AGENT) in ALLOWED:
            continue
        if re.search(r"sealed", p.read_text(encoding="utf-8", errors="ignore"), re.I):
            offenders.append(str(p.relative_to(AGENT)))
    assert not offenders, f"agent references sealed truth: {offenders}"


def test_guard_only_refuses_sealed():
    txt = (AGENT / "safety" / "guard.py").read_text(encoding="utf-8")
    for line in txt.splitlines():
        if "sealed" in line.lower():
            assert not re.search(r"\bopen\(|read_text|read_bytes|glob\(", line), line


def test_agent_does_not_import_chaos_or_eval():
    for p in AGENT.rglob("*.py"):
        t = p.read_text(encoding="utf-8", errors="ignore")
        assert not re.search(r"^\s*(from|import)\s+(chaos|eval)\b", t, re.M), p
        assert "CHAOS_SEALED_DIR" not in t, p


def test_agent_env_is_sanitized(tmp_path):
    from eval.harness import Lab  # noqa: F401  (import check)
    from eval.harness import assert_env_isolated, sanitized_env
    env = sanitized_env(tmp_path / "platform_data")
    assert_env_isolated(env, Path(__file__).resolve().parents[2])
