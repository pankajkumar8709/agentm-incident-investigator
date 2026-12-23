"""Model fallback chain, per-run deadline, and clean degradation when every model is exhausted (no network)."""
import json
import os
import time

import httpx
import pytest

from agent.config import load_config
from agent.llm.base import QuotaExhausted
from agent.llm.fake import FakeLLM
from agent.runner import run_investigation
from agent.safety.masking import Masker
from tests.agent.test_graph_e2e import go


class QuotaLLM(FakeLLM):
    """FakeLLM whose listed models raise QuotaExhausted, like a spent daily quota."""
    def __init__(self, cfg, masker, dead=(), **kw):
        super().__init__(cfg, masker, **kw)
        self.dead = set(dead)
        self.called: list[str] = []

    def _generate_model(self, model, task, role, messages, context):
        self.called.append(model)
        if model in self.dead:
            raise QuotaExhausted(f"{model}: requests per day exhausted")
        return self._generate(task, role, messages, context)


def cfg_with_chain():
    return load_config({"llm": {"models": {"fast": "m-a", "large": "m-b"},
                                "fallback_models": {"fast": ["m-c"], "large": ["m-c"]}}})


def test_chain_falls_back_and_records_all_models(make_platform, tmp_path):
    root, alert = make_platform("schema")
    cfg = cfg_with_chain()
    llm = QuotaLLM(cfg, Masker(), dead={"m-a"})
    diag = run_investigation(alert, root, out_dir=tmp_path / "runs", llm=llm, config=cfg, raise_errors=True)
    usage = json.loads((tmp_path / "runs" / diag.incident_id / "usage.json").read_text(encoding="utf-8"))
    assert diag.verdict == "real_incident"
    assert set(usage["models_used"]) == {"m-c", "m-b"}
    assert usage["model_fallbacks"][0]["from"] == "m-a" and "m-a" in usage["models_exhausted"]
    assert llm.called.count("m-a") == 1          # an exhausted model is not retried within the run


def test_all_models_exhausted_gives_clean_deterministic_report(make_platform, tmp_path):
    root, alert = make_platform("schema")
    cfg = cfg_with_chain()
    llm = QuotaLLM(cfg, Masker(), dead={"m-a", "m-b", "m-c"})
    t0 = time.time()
    diag = run_investigation(alert, root, out_dir=tmp_path / "runs", llm=llm, config=cfg, raise_errors=True)
    assert time.time() - t0 < 60
    assert diag.verdict == "insufficient_evidence"
    assert any("LLM budget cut" in m for m in diag.missing_evidence)
    assert diag.evidence and diag.causal_chain          # deterministic report still cites collected evidence
    assert all(c.evidence_ids for c in diag.causal_chain)
    usage = json.loads((tmp_path / "runs" / diag.incident_id / "usage.json").read_text(encoding="utf-8"))
    assert usage["llm_degraded"] and set(usage["models_exhausted"]) == {"m-a", "m-b", "m-c"}
    assert (tmp_path / "runs" / diag.incident_id / "report.md").exists()


def test_deadline_zero_finishes_without_llm_calls(make_platform, tmp_path):
    root, alert = make_platform("schema")
    diag, events, llm = go(root, alert, tmp_path / "runs", overrides={"run": {"deadline_s": 0}})
    assert diag.verdict == "insufficient_evidence"
    assert any("deadline" in m for m in diag.missing_evidence)
    assert llm.calls == 0
    assert events[-1].type == "diagnosis_ready"


def test_groq_long_retry_after_switches_model_instead_of_waiting(monkeypatch, tmp_path):
    groq = pytest.importorskip("groq")
    monkeypatch.setenv("GROQ_API_KEY", "test-key-not-real")
    from agent.llm.groq_client import GroqLLM
    cfg = cfg_with_chain()
    llm = GroqLLM(cfg, Masker(), tmp_path / ".cache")
    seen = []

    class Msg:  content = '{"ok": true}'
    class Choice: message = Msg()
    class Usage: prompt_tokens, completion_tokens = 10, 3
    class Resp: choices = [Choice()]; usage = Usage(); system_fingerprint = "fp"

    def create(**kw):
        seen.append(kw["model"])
        if kw["model"] == "m-a":
            req = httpx.Request("POST", "https://api.groq.com/x")
            raise groq.RateLimitError("Rate limit reached ... on tokens per day (TPD)", response=httpx.Response(429, headers={"retry-after": "900"}, request=req), body=None)
        return Resp()

    monkeypatch.setattr(llm.client.chat.completions, "create", create)
    t0 = time.time()
    text, rec = llm._call("t", "fast", [{"role": "user", "content": "json"}], {})
    assert time.time() - t0 < 5                      # did not sleep for 900 s
    assert seen == ["m-a", "m-c"] and rec.model == "m-c"
    assert llm.exhausted["m-a"].startswith("rate limit: retry-after 900")


def test_groq_short_retry_after_is_retried_on_same_model(monkeypatch, tmp_path):
    groq = pytest.importorskip("groq")
    monkeypatch.setenv("GROQ_API_KEY", "test-key-not-real")
    from agent.llm.groq_client import GroqLLM
    cfg = load_config({"llm": {"retry": {"min_wait_s": 0, "max_wait_s": 1}}})
    llm = GroqLLM(cfg, Masker(), None)
    calls = []

    class Msg:  content = '{"ok": true}'
    class Choice: message = Msg()
    class Usage: prompt_tokens, completion_tokens = 10, 3
    class Resp: choices = [Choice()]; usage = Usage(); system_fingerprint = None

    def create(**kw):
        calls.append(kw["model"])
        if len(calls) == 1:
            req = httpx.Request("POST", "https://api.groq.com/x")
            raise groq.RateLimitError("tokens per minute", response=httpx.Response(429, headers={"retry-after": "1"}, request=req), body=None)
        return Resp()

    monkeypatch.setattr(llm.client.chat.completions, "create", create)
    llm._call("t", "fast", [{"role": "user", "content": "json"}], {})
    assert calls == [cfg["llm"]["models"]["fast"]] * 2 and not llm.exhausted
