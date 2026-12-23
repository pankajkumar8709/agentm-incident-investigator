"""Secret / PII masking: named patterns + Luhn-checked card numbers + entropy detector.

Applied before every LLM call and on all outputs, traces and persisted evidence.
Masking is idempotent: placeholders look like [MASKED:TYPE].
"""
from __future__ import annotations

import math
import re
from collections import Counter
from typing import Any

from .stats import STATS

_PLACEHOLDER = re.compile(r"\[MASKED:[A-Z_]+\]")


def shannon_entropy(s: str) -> float:
    if not s:
        return 0.0
    n = len(s)
    return -sum((c / n) * math.log2(c / n) for c in Counter(s).values())


def _luhn(digits: str) -> bool:
    total, alt = 0, False
    for ch in reversed(digits):
        d = int(ch)
        if alt:
            d *= 2
            if d > 9:
                d -= 9
        total += d
        alt = not alt
    return total % 10 == 0


# (type, compiled regex, group to replace (0 = whole match))
_NAMED: list[tuple[str, re.Pattern, int]] = [
    ("PRIVATE_KEY", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(?:-----END [A-Z ]*PRIVATE KEY-----|\Z)", re.S), 0),
    ("BEARER_TOKEN", re.compile(r"(?i)\bbearer\s+([A-Za-z0-9._~+/=-]{8,})"), 1),
    ("BASIC_AUTH", re.compile(r"(?i)\bbasic\s+([A-Za-z0-9+/=]{12,})"), 1),
    ("JWT", re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{4,}\b"), 0),
    ("API_KEY", re.compile(r"\b(?:gsk_[A-Za-z0-9]{16,}|sk-[A-Za-z0-9_-]{16,}|AKIA[0-9A-Z]{16}|ASIA[0-9A-Z]{16}|"
                           r"AIza[0-9A-Za-z_-]{30,}|gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,}|"
                           r"xox[baprs]-[A-Za-z0-9-]{10,}|glpat-[A-Za-z0-9_-]{16,}|ya29\.[A-Za-z0-9_-]{20,}|"
                           r"(?:sk|pk|rk)_(?:live|test)_[A-Za-z0-9]{16,})\b"), 0),
    ("CONNECTION_STRING", re.compile(r"(?i)\b[a-z][a-z0-9+.-]*://[^\s:/@]+:([^\s@/]+)@"), 1),
    ("SECRET_VALUE", re.compile(r"(?i)\b[\w-]*(?:password|passwd|pwd|secret|api[_-]?key|apikey|access[_-]?key|private[_-]?key|"
                                r"auth[_-]?token|access[_-]?token|refresh[_-]?token|client[_-]?secret|token)\b[\"']?\s*[:=]\s*[\"']?"
                                r"([^\s\"',;}{]{4,})"), 1),
    ("EMAIL", re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}\b"), 0),
    ("SSN", re.compile(r"\b\d{3}-\d{2}-\d{4}\b"), 0),
    ("ACCOUNT_NUMBER", re.compile(r"(?i)\b(?:acct|account|iban|routing|a/c)[ _#-]*(?:no|number|num|id)?\.?[\"']?\s*[:=#]?\s*[\"']?([A-Z]{0,2}\d[\d -]{6,30}\d)"), 1),
    ("PHONE", re.compile(r"(?<![\w.])(?:\+\d{1,3}[\s.-]?)?(?:\(\d{2,4}\)[\s.-]?\d{3,4}[\s.-]?\d{3,4}|\d{3}[\s.-]\d{3}[\s.-]\d{4}|\+\d{1,3}[\s.-]?\d{2,5}[\s.-]?\d{4,}[\s.-]?\d{0,4})(?![\w])"), 0),
]
# Identities needed for diagnosis are NOT personal data: IAM service accounts and workload identities.
_SERVICE_DOMAIN = re.compile(r"(?:^|\.)(?:iam|gserviceaccount\.com|iam\.gserviceaccount\.com|internal|local|svc|serviceaccount)$", re.I)
_SERVICE_LOCAL = re.compile(r"^(?:sa|svc|svc-acct|service|serviceaccount|robot|bot|ci|etl|pipeline|airflow|dbt|ingest|ingestion|"
                            r"transform|monitor|batch|job|scheduler|worker|deploy)(?:[-_.][-_.\w]*)?$", re.I)


def is_service_identity(addr: str) -> bool:
    local, _, domain = addr.rpartition("@")
    return bool(_SERVICE_DOMAIN.search(domain)) or bool(_SERVICE_LOCAL.match(local))


_CARD = re.compile(r"(?<![\w-])(?:\d[ -]?){13,19}(?![\w-])")
_TOKENISH = re.compile(r"[A-Za-z0-9+/_=-]{24,}")
_HEX_ONLY = re.compile(r"^[0-9a-fA-F]+$")


class Masker:
    """Stateless apart from per-instance counters (also mirrored in global STATS)."""

    def __init__(self, entropy_threshold: float = 4.0, min_token_len: int = 24, count: bool = True) -> None:
        self.entropy_threshold = entropy_threshold
        self.min_token_len = min_token_len
        self.count = count
        self.counts: Counter = Counter()

    def _hit(self, kind: str) -> None:
        self.counts[kind] += 1
        if self.count:
            STATS.inc("secrets_masked")
            STATS.inc(f"secret:{kind}")

    def mask_text(self, text: str) -> str:
        if not isinstance(text, str) or not text:
            return text

        def repl_named(kind: str, grp: int):
            def _r(m: re.Match) -> str:
                if kind == "EMAIL" and is_service_identity(m.group(0)):
                    return m.group(0)
                if grp and m.group(grp) is not None:
                    inner = m.group(grp)
                    if _PLACEHOLDER.fullmatch(inner):
                        return m.group(0)
                    self._hit(kind)
                    s, e = m.span(grp)
                    off = m.start()
                    return m.group(0)[: s - off] + f"[MASKED:{kind}]" + m.group(0)[e - off:]
                self._hit(kind)
                return f"[MASKED:{kind}]"
            return _r

        out = text
        for kind, rx, grp in _NAMED:
            out = rx.sub(repl_named(kind, grp), out)

        def card(m: re.Match) -> str:
            digits = re.sub(r"\D", "", m.group(0))
            if 13 <= len(digits) <= 19 and _luhn(digits) and len(set(digits)) > 1:
                self._hit("CARD_NUMBER")
                return "[MASKED:CARD_NUMBER]"
            return m.group(0)
        out = _CARD.sub(card, out)

        def entropy(m: re.Match) -> str:
            tok = m.group(0)
            if len(tok) < self.min_token_len or _HEX_ONLY.match(tok):
                return tok  # git SHAs / content hashes are evidence, not secrets
            has = (any(c.islower() for c in tok), any(c.isupper() for c in tok), any(c.isdigit() for c in tok))
            if sum(has) < 3 or shannon_entropy(tok) < self.entropy_threshold:
                return tok
            self._hit("HIGH_ENTROPY")
            return "[MASKED:HIGH_ENTROPY]"
        out = _TOKENISH.sub(entropy, out)
        return out

    def mask(self, obj: Any) -> Any:
        """Recursively mask strings in dict/list/tuple structures (keys with secret-ish names are blanked)."""
        if isinstance(obj, str):
            return self.mask_text(obj)
        if isinstance(obj, dict):
            res = {}
            for k, v in obj.items():
                if isinstance(k, str) and isinstance(v, str) and re.search(
                        r"(?i)(password|passwd|secret|api[_-]?key|token|private[_-]?key|authorization)$", k) and v \
                        and not _PLACEHOLDER.fullmatch(v):
                    self._hit("SECRET_FIELD")
                    res[k] = "[MASKED:SECRET_FIELD]"
                else:
                    res[k] = self.mask(v)
            return res
        if isinstance(obj, (list, tuple)):
            return [self.mask(v) for v in obj]
        return obj


DEFAULT_MASKER = Masker()


def mask_text(text: str) -> str:
    return DEFAULT_MASKER.mask_text(text)


def mask(obj: Any) -> Any:
    return DEFAULT_MASKER.mask(obj)


