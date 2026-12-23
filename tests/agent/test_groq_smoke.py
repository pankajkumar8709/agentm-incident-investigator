"""Live smoke test against Groq (skipped without GROQ_API_KEY). One tiny call per pinned model."""
import os

import pytest
from pydantic import BaseModel

from agent.config import load_config, load_env
from agent.safety.masking import Masker

load_env()
pytestmark = pytest.mark.skipif(not os.environ.get("GROQ_API_KEY"), reason="GROQ_API_KEY not set")


class Pong(BaseModel):
    ok: bool = False
    echo: str = ""


def test_groq_json_roundtrip_both_models(tmp_path):
    from agent.llm.groq_client import GroqLLM
    cfg = load_config()
    llm = GroqLLM(cfg, Masker(), tmp_path / ".cache")
    for role in ("fast", "large"):
        out = llm.complete_json("smoke", role, "Reply with JSON only.", 'Return {"ok": true, "echo": "pong"}', Pong)
        assert out.ok is True
    allowed = set(llm.chain("fast")) | set(llm.chain("large"))   # a quota-exhausted primary falls back along the chain
    assert llm.tokens_used > 0 and set(llm.usage) <= allowed
    # second identical call is served from the on-disk prompt-hash cache (no new tokens)
    before = llm.tokens_used
    llm.complete_json("smoke", "fast", "Reply with JSON only.", 'Return {"ok": true, "echo": "pong"}', Pong)
    assert llm.tokens_used == before and sum(u["cached_calls"] for u in llm.usage.values()) == 1
    print("groq usage:", llm.usage)
