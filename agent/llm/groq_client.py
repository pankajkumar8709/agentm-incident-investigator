"""Groq chat-completions client with tenacity retry/backoff (honours Retry-After) and JSON mode."""
from __future__ import annotations

import os
import time
from pathlib import Path
from typing import Optional

import groq
from tenacity import RetryCallState, retry, retry_if_exception, stop_after_attempt

from ..safety.masking import Masker
from .base import BaseLLM, DeadlineExceeded, LLMError, QuotaExhausted

_last_call = 0.0


def _retry_after(e: BaseException) -> float:
    try:
        h = getattr(getattr(e, "response", None), "headers", None)
        if h and h.get("retry-after"):
            return float(h["retry-after"])
    except Exception:
        pass
    return 0.0


def _retryable(e: BaseException) -> bool:
    if isinstance(e, groq.RateLimitError):
        return True   # long waits are turned into QuotaExhausted by the caller before sleeping
    if isinstance(e, (groq.APIConnectionError, groq.APITimeoutError, groq.InternalServerError)):
        return True
    if isinstance(e, groq.BadRequestError) and "json_validate_failed" in str(e):
        return True
    return False


class GroqLLM(BaseLLM):
    provider = "groq"

    def __init__(self, cfg: dict, masker: Masker, cache_dir: Optional[Path] = None):
        super().__init__(cfg, masker, cache_dir)
        from ..config import load_env
        load_env()
        key = os.environ.get("GROQ_API_KEY")
        if not key:
            raise LLMError("GROQ_API_KEY is not set (expected in repo-root .env)")
        self.client = groq.Groq(api_key=key, max_retries=0, timeout=self.llm_cfg.get("timeout_s", 90))
        self.retry_cfg = self.llm_cfg.get("retry", {})
        self.retries = 0

    def _wait(self, rs: RetryCallState) -> float:
        cfg = self.retry_cfg
        base = min(cfg.get("max_wait_s", 60), cfg.get("min_wait_s", 2) * (2 ** (rs.attempt_number - 1)))
        exc = rs.outcome.exception() if rs.outcome else None
        ra = 0.0
        try:
            h = getattr(getattr(exc, "response", None), "headers", None)
            if h and h.get("retry-after"):
                ra = float(h["retry-after"]) + 0.5
        except Exception:
            ra = 0.0
        import random
        self.retries += 1
        wait = min(max(base, ra) + random.uniform(0, 1), max(cfg.get("max_wait_s", 60), ra))
        if isinstance(exc, groq.RateLimitError) and (ra > cfg.get("max_retry_after_s", 60) or "per day" in str(exc).lower()):
            raise QuotaExhausted(f"rate limit: retry-after {ra:.0f}s ({str(exc)[:120]})")
        if wait >= self.time_left():
            raise DeadlineExceeded(f"deadline would pass while waiting {wait:.0f}s for rate limit")
        return wait

    def _generate_model(self, model, task, role, messages, context):
        return self._generate_one(model, role, messages)

    def _generate_one(self, model, role, messages):
        global _last_call
        gap = self.llm_cfg.get("min_interval_s", 0.0)
        if gap:
            time.sleep(max(0.0, gap - (time.time() - _last_call)))
        kwargs = dict(model=model, messages=messages, temperature=self.llm_cfg.get("temperature", 0),
                      seed=self.llm_cfg.get("seed", 42), response_format={"type": "json_object"},
                      max_completion_tokens=self.llm_cfg.get("max_completion_tokens", {}).get(role, 3000),
                      timeout=max(5.0, min(self.llm_cfg.get("timeout_s", 90), self.time_left())))
        effort = self.llm_cfg.get("reasoning_effort", {}).get(role)
        if effort and "gpt-oss" in model:
            kwargs["reasoning_effort"] = effort

        @retry(retry=retry_if_exception(_retryable), wait=self._wait,
               stop=stop_after_attempt(self.retry_cfg.get("max_attempts", 7)), reraise=True)
        def go():
            return self.client.chat.completions.create(**kwargs)

        try:
            r = go()
        except (QuotaExhausted, DeadlineExceeded):
            raise
        except groq.RateLimitError as e:
            raise QuotaExhausted(f"rate limit persisted after retries: {str(e)[:160]}")
        except groq.BadRequestError as e:  # model produced invalid JSON; surface partial text for the repair loop
            fg = ""
            try:
                fg = e.body["error"].get("failed_generation", "") if isinstance(e.body, dict) else ""
            except Exception:
                pass
            if fg:
                return fg, 0, 0
            raise LLMError(f"groq bad request: {str(e)[:300]}")
        except groq.APIStatusError as e:
            raise LLMError(f"groq error {e.status_code}: {str(e)[:300]}")
        except (groq.APIConnectionError, groq.APITimeoutError) as e:
            raise LLMError(f"groq connection error: {str(e)[:200]}")
        _last_call = time.time()
        fp = getattr(r, "system_fingerprint", None)
        if fp:
            self.fingerprints.add(fp)
        u = r.usage
        return (r.choices[0].message.content or ""), int(u.prompt_tokens), int(u.completion_tokens)
