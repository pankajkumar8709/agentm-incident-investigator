"""LLM abstraction: masking of every prompt, disk cache keyed by prompt hash, usage accounting, JSON repair loop."""
from __future__ import annotations

import hashlib
import json
import re
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Optional

from pydantic import BaseModel, ValidationError

from ..safety.masking import Masker


def sha(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


@dataclass
class LLMRecord:
    n: int
    task: str
    role: str
    model: str
    prompt_sha256: str
    response_sha256: str
    tokens_in: int
    tokens_out: int
    cached: bool
    latency_s: float
    ok: bool
    error: str = ""


class LLMError(RuntimeError):
    pass


class QuotaExhausted(LLMError):
    """The model's quota is used up (daily limit or a Retry-After too long to wait for)."""


class DeadlineExceeded(LLMError):
    """The per-run wall-clock deadline passed."""


def extract_json(text: str) -> Any:
    t = text.strip()
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", t, flags=re.S)
    try:
        return json.loads(t)
    except ValueError:
        pass
    i, j = t.find("{"), t.rfind("}")
    if i >= 0 and j > i:
        return json.loads(t[i:j + 1])
    raise ValueError("no JSON object found")


class BaseLLM:
    provider = "base"

    def __init__(self, cfg: dict, masker: Masker, cache_dir: Optional[Path] = None):
        self.cfg = cfg
        self.llm_cfg = cfg["llm"]
        self.masker = masker
        self.cache_dir = cache_dir
        self.records: list[LLMRecord] = []
        self.usage: dict[str, dict[str, int]] = {}
        self.on_record: Optional[Callable[[LLMRecord, str, str], None]] = None  # (record, masked_prompt, response)
        self.fingerprints: set[str] = set()
        self.last_model: Optional[str] = None
        self.deadline: Optional[float] = None            # epoch seconds; set by the run
        self.exhausted: dict[str, str] = {}               # model -> reason (quota/unsupported), skipped for the rest of the run
        self.fallbacks_used: list[dict] = []              # {task, from, to, reason}

    # --------------------------------------------------------- properties
    def chain(self, role: str) -> list[str]:
        """Primary model for the role followed by configured fallbacks (llm.fallback_models.<role>)."""
        out = [self.llm_cfg["models"][role]] + list(self.llm_cfg.get("fallback_models", {}).get(role, []))
        for other in self.llm_cfg["models"]:       # last resort: any model configured for another role
            if other != role:
                out += [self.llm_cfg["models"][other]] + list(self.llm_cfg.get("fallback_models", {}).get(other, []))
        return list(dict.fromkeys(out))

    def model_for(self, role: str) -> str:
        """First model of the chain that is not exhausted. Raises QuotaExhausted when none is left."""
        for m in self.chain(role):
            if m not in self.exhausted:
                return m
        raise QuotaExhausted(f"all models exhausted for role {role}: {self.exhausted}")

    def mark_exhausted(self, model: str, reason: str, task: str = "") -> None:
        self.exhausted[model] = reason
        self.fallbacks_used.append({"task": task, "from": model, "reason": reason[:160]})

    def time_left(self) -> float:
        return float("inf") if self.deadline is None else self.deadline - time.time()

    @property
    def models_used(self) -> list[str]:
        return list(self.usage)

    @property
    def tokens_used(self) -> int:
        return sum(u["in"] + u["out"] for u in self.usage.values())

    @property
    def calls(self) -> int:
        return len(self.records)

    # --------------------------------------------------------- hooks
    def _generate(self, task: str, role: str, messages: list[dict], context: dict) -> tuple[str, int, int]:
        raise NotImplementedError

    def _generate_model(self, model: str, task: str, role: str, messages: list[dict], context: dict) -> tuple[str, int, int]:
        """Call one specific model. Default: delegate to _generate (providers without a chain, e.g. the fake LLM)."""
        return self._generate(task, role, messages, context)

    def _generate_chain(self, task: str, role: str, messages: list[dict], context: dict) -> tuple[str, int, int]:
        """Try the role's models in order; a model whose quota is exhausted is skipped for the rest of the run."""
        while True:
            model = self.model_for(role)       # raises QuotaExhausted when the chain is used up
            try:
                out = self._generate_model(model, task, role, messages, context)
                self.last_model = model
                return out
            except QuotaExhausted as e:
                self.mark_exhausted(model, str(e), task)

    def _cache_key(self, role: str, messages: list[dict]) -> str:
        p = {"m": self.chain(role), "msgs": messages, "t": self.llm_cfg.get("temperature"), "s": self.llm_cfg.get("seed"),
             "re": self.llm_cfg.get("reasoning_effort", {}).get(role), "mx": self.llm_cfg.get("max_completion_tokens", {}).get(role)}
        return sha(json.dumps(p, sort_keys=True))

    # --------------------------------------------------------- public API
    def complete_json(self, task: str, role: str, system: str, user: str, out_model: type[BaseModel],
                      context: Optional[dict] = None) -> BaseModel:
        """Return a validated pydantic object. One automatic repair retry on invalid JSON."""
        system_m, user_m = self.masker.mask_text(system), self.masker.mask_text(user)
        messages = [{"role": "system", "content": system_m}, {"role": "user", "content": user_m}]
        last_err = ""
        for attempt in range(2):
            msgs = messages if attempt == 0 else messages + [
                {"role": "user", "content": f"Your previous reply was invalid ({last_err[:300]}). Reply with ONLY one JSON object "
                                            f"that follows the required schema."}]
            text, rec = self._call(task, role, msgs, context or {})
            try:
                obj = extract_json(text)
                return out_model.model_validate(obj)
            except (ValueError, ValidationError) as e:
                last_err = str(e)
                rec.ok, rec.error = False, "invalid_json: " + last_err[:200]
        raise LLMError(f"{task}: model output invalid after repair: {last_err[:300]}")

    def _call(self, task: str, role: str, messages: list[dict], context: dict) -> tuple[str, LLMRecord]:
        prompt_text = json.dumps(messages, ensure_ascii=False)
        key = self._cache_key(role, messages)
        t0 = time.time()
        cached, text, tin, tout = False, "", 0, 0
        cached_model = None
        cp = self.cache_dir / f"{key}.json" if self.cache_dir else None
        if cp and cp.exists() and self.provider != "fake":
            try:
                c = json.loads(cp.read_text(encoding="utf-8"))
                text, tin, tout, cached = c["text"], c["tokens_in"], c["tokens_out"], True
                cached_model = c.get("model")
            except Exception:
                cached = False
        if self.time_left() <= 0:
            raise DeadlineExceeded("per-run wall-clock deadline reached")
        if not cached:
            self.last_model = None
            text, tin, tout = self._generate_chain(task, role, messages, context)
            text = self.masker.mask_text(text)
            if cp and self.provider != "fake":
                cp.parent.mkdir(parents=True, exist_ok=True)
                cp.write_text(json.dumps({"text": text, "tokens_in": tin, "tokens_out": tout, "model": self.last_model or self.model_for(role)}),
                              encoding="utf-8")
        model = (cached_model if cached else self.last_model) or self.model_for(role)
        u = self.usage.setdefault(model, {"in": 0, "out": 0, "calls": 0, "cached_calls": 0})
        if cached:
            u["cached_calls"] += 1
        else:
            u["in"] += tin
            u["out"] += tout
            u["calls"] += 1
        rec = LLMRecord(len(self.records) + 1, task, role, model, sha(prompt_text), sha(text), tin, tout, cached,
                        round(time.time() - t0, 3), True)
        self.records.append(rec)
        if self.on_record:
            self.on_record(rec, prompt_text, text)
        return text, rec
