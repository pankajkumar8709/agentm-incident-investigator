"""Deterministic FakeLLM for tests and offline runs.

`script` maps task name -> a dict/list of dicts/callable(context)->dict that overrides the default behaviour.
The default handlers are a small rule-based investigator driven only by `context` (hypotheses, playbook checks,
evidence text), so end-to-end runs work without network access. It contains no incident-specific logic.
"""
from __future__ import annotations

import json
import re
from typing import Any, Callable, Optional

from ..safety.masking import Masker
from .base import BaseLLM

_BENIGN = re.compile(r"within_normal_range|abnormal_but_seasonal|similar to 24h earlier: True|maintenance|planned", re.I)


def fill_args(args: dict, known: dict) -> Optional[dict]:
    """Fill {placeholders} from known entities; return None if any placeholder cannot be resolved."""
    out: dict = {}
    for k, v in args.items():
        if isinstance(v, str):
            def sub(m: re.Match) -> str:
                return str(known.get(m.group(1), m.group(0)))
            v = re.sub(r"\{(\w+)\}", sub, v)
            if re.search(r"\{\w+\}", v):
                return None
        out[k] = v
    return out


class FakeLLM(BaseLLM):
    provider = "fake"

    def __init__(self, cfg: dict, masker: Masker, script: Optional[dict] = None, cache_dir=None):
        super().__init__(cfg, masker, None)
        self.script = script or {}
        self.counters: dict[str, int] = {}
        self.seen_prompts: list[dict] = []   # tests inspect what would have been sent to a model

    # -------------------------------------------------------------- core
    def _generate(self, task, role, messages, context):
        self.seen_prompts.append({"task": task, "messages": messages})
        n = self.counters[task] = self.counters.get(task, 0) + 1
        s = self.script.get(task)
        if callable(s):
            out = s(context)
        elif isinstance(s, list):
            out = s[min(n - 1, len(s) - 1)]
            out = out(context) if callable(out) else out
        elif isinstance(s, dict):
            out = s
        else:
            out = getattr(self, f"_default_{task}")(context)
        text = json.dumps(out)
        tin = sum(len(m["content"]) for m in messages) // 4
        return text, tin, len(text) // 4

    # -------------------------------------------------------------- defaults
    def _default_triage(self, c: dict) -> dict:
        scores: dict = c.get("domain_scores", {})
        domain = next((k for k in scores if k != "other"), "other")
        benign = c.get("benign_signals", 0)
        abnormal = c.get("abnormal_signals", 0)
        if benign and not abnormal:
            verdict, conf = "false_alarm", 0.7
        elif abnormal or scores:
            verdict, conf = "real_incident", 0.7
        else:
            verdict, conf = "insufficient_evidence", 0.4
        sev = {"low": "low", "medium": "medium", "high": "high", "critical": "critical"}.get(c.get("severity_hint", "medium"), "medium")
        return {"verdict": verdict, "domain": domain, "severity": sev, "confidence": conf,
                "reasons": [f"rule-based triage: benign_signals={benign} abnormal_signals={abnormal} domain_scores={scores}"],
                "entity": c.get("known", {}).get("component", "")}

    def _default_hypothesize(self, c: dict) -> dict:
        hyps = []
        for g in c.get("guidance", []):
            for t in g["hypothesis_templates"][:3]:
                hyps.append({"statement": t["statement"], "playbook_id": t["id"], "prior": t["prior"], "rationale": f"playbook {g['failure_class']}"})
        return {"hypotheses": hyps[:6]}

    def _default_investigate_step(self, c: dict) -> dict:
        hyps = c["hypotheses"]
        assess, updates = [], {}
        for p in c.get("pending", []):
            text = p["text"]
            sup, con = [], []
            cls_scores = p.get("sig_classes", {})
            mx = max(cls_scores.values()) if cls_scores else 0
            strong = {k for k, v in cls_scores.items() if v >= max(2.0, 0.75 * mx)}
            top = bool(strong)
            benign_hit = bool(_BENIGN.search(text))
            empty = bool(re.search(r"\b(no|0) (points|log lines|rows|commits|tickets|similar|matching)|insufficient data|not available", text, re.I)) or not p.get("ok")
            for h in hyps:
                tpl, cls = h.get("playbook_id") or "", h.get("failure_class")
                if empty:
                    if p["tool"] in h.get("tested_by_tools", []) and "benign" not in tpl:
                        con.append(h["id"])
                    continue
                is_benign = "benign" in tpl or "no_config_change" in tpl or "unrelated" in tpl
                if is_benign:
                    if benign_hit:
                        sup.append(h["id"])
                    elif p.get("ok") and p["tool"] in ("compare_baseline",) and "abnormal" in text:
                        con.append(h["id"])
                elif p.get("ok") and (cls in strong or (cls_scores.get(cls, 0) >= 1 and p["tool"] in h.get("tested_by_tools", []))):
                    sup.append(h["id"])
                elif p["tool"] in h.get("tested_by_tools", []) and (not p.get("ok") or re.search(r"\b(no|0) (log lines|rows|commits|tickets|similar)", text, re.I)):
                    con.append(h["id"])
            strength = "direct" if (sup and p["tool"] in c.get("direct_tools", []) and top) else "circumstantial"
            ts = re.search(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d\d:\d\d)", p.get("data_text", ""))
            assess.append({"evidence_id": p["id"], "summary": text[:200], "supports": sup, "contradicts": con,
                           "strength": strength, "event_ts": ts.group(0) if ts else None})
            for h in sup:
                updates[h] = ("confirmed" if strength == "direct" else "open", 0.7 if strength == "direct" else 0.45)
            for h in con:
                updates.setdefault(h, ("refuted", 0.05))
        done = {x[0] if isinstance(x, (list, tuple)) else x for x in c.get("calls_made_keys", [])}
        nxt = None
        if not c.get("budget_exhausted"):
            for chk in c.get("playbook_checks", []):
                args = fill_args(chk["args"], c.get("known", {}))
                if args is None:
                    continue
                key = chk["tool"] + json.dumps(args, sort_keys=True, default=str)
                if key in done:
                    continue
                nxt = {"tool": chk["tool"], "args": args, "tests": chk.get("tests", []), "rationale": chk.get("rationale", "")}
                break
        confirmed = [h for h, (s, _) in updates.items() if s == "confirmed"] + [h["id"] for h in hyps if h["status"] == "confirmed"]
        stop = nxt is None
        return {"assessments": assess, "hypothesis_updates": [{"id": k, "status": s, "confidence": v} for k, (s, v) in updates.items()],
                "new_hypotheses": [], "decision": "stop" if stop else "continue",
                "stop_reason": "rule-based: no further discriminating check" if stop else "", "next_call": None if stop else nxt}

    def _default_diagnose(self, c: dict) -> dict:
        hyps = c["hypotheses"]
        best = max(hyps, key=lambda h: (len(h["supports"]), h["confidence"])) if hyps else None
        if not best or not best["supports"]:
            return {"verdict": "insufficient_evidence", "domain": c.get("domain", "other"), "severity": c.get("severity", "medium"),
                    "root_cause": {"summary": "No hypothesis is supported by retrieved evidence.", "component": c.get("known", {}).get("component", ""),
                                   "hypothesis_id": best["id"] if best else "", "self_confidence": 0.2},
                    "causal_chain": [], "timeline": [], "affected_components": [], "contradictions_addressed": [],
                    "missing_evidence": ["no direct evidence retrieved for any hypothesis"], "hypothesis_status": []}
        benign = any(k in (best.get("playbook_id") or "") for k in ("benign", "no_config_change", "unrelated"))
        steps = []
        ordered = sorted(best["supports"], key=lambda e: (e.get("event_ts") is None, e.get("event_ts") or ""))
        for i, ev in enumerate(ordered[:4], 1):
            steps.append({"step": i, "statement": f"{ev['tool']}: {ev['text'][:180]}", "evidence_ids": [ev["id"]]})
        tl = [{"ts": e["event_ts"], "event": e["text"][:120], "evidence_ids": [e["id"]]} for e in best["supports"] if e.get("event_ts")]
        contra = [{"evidence_id": e, "resolution": "contradicting item concerns a different component"} for e in best.get("contradicted_by", [])]
        return {"verdict": "false_alarm" if benign else "real_incident", "domain": best.get("failure_class") or c.get("domain", "other"),
                "severity": "low" if benign else c.get("severity", "medium"), "severity_reasons": ["rule-based"],
                "root_cause": {"summary": best["statement"], "component": c.get("known", {}).get("component", ""),
                               "hypothesis_id": best["id"], "self_confidence": 0.6},
                "causal_chain": steps, "timeline": tl, "affected_components": c.get("affected", []),
                "contradictions_addressed": contra, "missing_evidence": [],
                "hypothesis_status": [{"id": h["id"], "status": h["status"], "evidence_ids": []} for h in hyps]}

    def _default_recommend(self, c: dict) -> dict:
        """Rule-based draft from context only: one step on the diagnosed component, citing the diagnosis evidence."""
        cited = list(c.get("cited") or [])[:3]
        comp = (c.get("root_cause") or {}).get("component", "")
        classes = (c.get("guide") or {}).get("action_classes") or ["other"]
        if c.get("mode") != "remediation" or not cited or not comp:
            return {"kind": "investigate_further", "summary": "Evidence does not name an exact target.", "steps": [],
                    "missing_evidence": ["exact target of the change"], "evidence_ids": cited}
        return {"kind": "remediation", "summary": f"Address the diagnosed root cause at {comp}.",
                "steps": [{"n": 1, "action_class": classes[0] if classes[0] in ("revert_commit", "restore_config", "restore_permission", "rerun_pipeline",
                                                                                 "backfill_data", "adjust_quota", "fix_query", "fix_schema_mapping",
                                                                                 "rotate_credential", "scale_resource", "escalate_vendor") else "other",
                           "title": f"Fix {comp}", "description": "Human-reviewed change to the diagnosed component.",
                           "target": {"kind": "other", "ref": comp}, "proposed_change": f"(text for a human) review and correct {comp}",
                           "addresses_chain_step": 1, "expected_effect": "The failing symptom stops.", "requires_role": "on-call engineer",
                           "evidence_ids": cited}],
                "risks": [{"id": "r1", "description": "The change may affect other consumers of the component.", "likelihood": "medium",
                           "severity": "medium", "mitigation": "Review lineage consumers before acting.", "evidence_ids": cited}],
                "impact": {"change_blast_radius": comp, "user_visible_effect": "Restores the affected output.", "urgency": "medium",
                           "cost_of_inaction": "The symptom persists."},
                "validation": {"pre_checks": [{"id": "c1", "kind": "manual", "description": "Confirm the component state.", "query": None,
                                               "success_criterion": "State matches the diagnosis."}],
                               "post_checks": [{"id": "c2", "kind": "metric", "description": "Alert metric returns to baseline.", "query": None,
                                                "success_criterion": "Metric within baseline for one window."}],
                               "observation_window_minutes": 30, "success_criteria": ["alert metric back within baseline"]},
                "rollback": {"trigger_conditions": ["metric worsens after the change"], "steps": ["Restore the previous version from history."],
                             "estimated_minutes": 15, "data_side_effects": "", "evidence_ids": cited},
                "alternatives": [{"description": "Do nothing", "why_not": "The symptom persists."}],
                "preconditions": ["Approval by the on-call engineer"], "missing_evidence": [], "evidence_ids": cited}
