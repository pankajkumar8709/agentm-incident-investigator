"""Playbook plugin registry.

A playbook is ONE file (YAML, or a .py module exposing PLAYBOOK = {...}) describing a failure class:
hypothesis templates, discriminating checks and typical evidence signatures. Dropping a new file into
agent/playbooks/definitions/ (or any dir listed in config playbooks.extra_dirs) registers a new failure class;
core code never changes. Playbooks only guide; the LLM may add open-ended hypotheses beyond them.
"""
from __future__ import annotations

import importlib.util
import re
from pathlib import Path
from typing import Any, Optional

import yaml
from pydantic import BaseModel, Field

DEFINITIONS_DIR = Path(__file__).parent / "definitions"


class HypothesisTemplate(BaseModel):
    id: str
    statement: str
    prior: float = 0.2


class Check(BaseModel):
    tool: str
    args: dict[str, Any] = Field(default_factory=dict)
    tests: list[str] = Field(default_factory=list)       # hypothesis template ids this check discriminates
    rationale: str = ""
    confirms_if: str = ""
    refutes_if: str = ""


class Signature(BaseModel):
    pattern: str
    weight: float = 1.0
    meaning: str = ""


class Remediation(BaseModel):
    """GENERIC remediation guidance for a failure class (mechanism-keyed; no incident-specific values)."""
    action_classes: list[str] = Field(default_factory=list)   # typical ActionClass values
    check_before: str = ""        # what to confirm before acting
    typical_risks: str = ""
    validation: str = ""          # validation approach (read-only)
    rollback: str = ""            # rollback approach


class Playbook(BaseModel):
    failure_class: str
    title: str = ""
    description: str = ""
    origin_rule: str = ""      # one line: what an ORIGIN of this class looks like (drives domain classification)
    disambiguation: str = ""   # one line: how to tell this class from its look-alikes (shown in the domain guide)
    alert_keywords: list[str] = Field(default_factory=list)
    evidence_signatures: list[Signature] = Field(default_factory=list)
    hypotheses: list[HypothesisTemplate] = Field(default_factory=list)
    checks: list[Check] = Field(default_factory=list)
    typical_chain: list[str] = Field(default_factory=list)
    key_evidence: list[str] = Field(default_factory=list)  # what must be seen to be confident (feeds missing_evidence)
    remediation: Optional[Remediation] = None              # optional generic guidance for the Level 02 recommendation step


def _load_file(path: Path) -> Optional[Playbook]:
    if path.suffix in (".yaml", ".yml"):
        return Playbook(**yaml.safe_load(path.read_text(encoding="utf-8")))
    if path.suffix == ".py" and not path.name.startswith("_"):
        spec = importlib.util.spec_from_file_location(f"playbook_{path.stem}", path)
        mod = importlib.util.module_from_spec(spec)  # type: ignore[arg-type]
        spec.loader.exec_module(mod)  # type: ignore[union-attr]
        return Playbook(**mod.PLAYBOOK)
    return None


class PlaybookRegistry:
    def __init__(self, extra_dirs: list[str | Path] | None = None):
        self.playbooks: dict[str, Playbook] = {}
        for d in [DEFINITIONS_DIR, *[Path(x) for x in (extra_dirs or [])]]:
            self.load_dir(d)

    def load_dir(self, d: Path) -> None:
        if not d.exists():
            return
        for p in sorted(d.iterdir()):
            pb = _load_file(p)
            if pb:
                self.playbooks[pb.failure_class] = pb

    def classes(self) -> list[str]:
        return sorted(self.playbooks)

    def template_class(self, template_id: Optional[str]) -> Optional[str]:
        for cls, pb in self.playbooks.items():
            if any(h.id == template_id for h in pb.hypotheses):
                return cls
        return None

    def get(self, cls: str) -> Playbook:
        return self.playbooks.get(cls) or self.playbooks.get("other") or next(iter(self.playbooks.values()))

    def score_text(self, text: str, signatures: bool = True, keywords: bool = True) -> dict[str, float]:
        """Keyword/signature score per class over free text (alert or evidence)."""
        scores: dict[str, float] = {}
        for cls, pb in self.playbooks.items():
            s = 0.0
            for kw in (pb.alert_keywords if keywords else []):
                if re.search(kw, text, re.I):
                    s += 1.0
            if signatures:
                for sig in pb.evidence_signatures:
                    if re.search(sig.pattern, text, re.I):
                        s += sig.weight
            if s:
                scores[cls] = s
        return dict(sorted(scores.items(), key=lambda kv: -kv[1]))

    def domain_guide(self, disambiguate: bool = True, focus: "set[str] | None" = None) -> str:
        """One line per class: what a root cause of that class is. Used so the model classifies the ORIGIN, not the failing task."""
        return "\n".join(f"- {c}: {pb.origin_rule or pb.description[:140]}" + (f" DISAMBIGUATE: {pb.disambiguation}" if pb.disambiguation and disambiguate and (focus is None or c in focus) else "")
                         for c, pb in sorted(self.playbooks.items()))

    def remediation_guidance(self, cls: str) -> dict:
        """Generic remediation guidance for a class (falls back to "other"); empty dict if none is defined."""
        pb = self.get(cls)
        rem = pb.remediation or (self.playbooks.get("other").remediation if self.playbooks.get("other") else None)
        return {"failure_class": pb.failure_class, **rem.model_dump()} if rem else {}

    def top_classes(self, text: str, n: int = 2) -> list[str]:
        sc = self.score_text(text)
        return [c for c in list(sc)[:n] if c != "other"] or []

    def guidance(self, classes: list[str], max_checks: int = 5) -> list[dict]:
        out = []
        for c in classes:
            pb = self.get(c)
            out.append({"failure_class": pb.failure_class, "title": pb.title,
                        "hypothesis_templates": [h.model_dump() for h in pb.hypotheses],
                        "checks": [ch.model_dump() for ch in pb.checks[:max_checks]],
                        "typical_chain": pb.typical_chain, "key_evidence": pb.key_evidence})
        return out
