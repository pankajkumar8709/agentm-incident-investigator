"""Deterministic verifier. No LLM involved.

Checks: every claim cites evidence ids that exist and were retrieved in this run (raw snippet persisted);
timestamps are backed by the cited evidence; causal order (trigger before effect, trigger not after alert);
claims echoing instruction-like text are rejected; contradicting evidence must be addressed; confidence is computed
from independent sources, directness, unresolved contradictions, ruled-out alternatives, timeline fit, and the LLM's
self-assessment (minor). Caps and abstention are applied here, never by the model.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

from .fa_score import false_alarm_score
from .provenance import alert_info, evidence_data, proof_level, telemetry_gaps, trigger_provenance
from .llm.outputs import DiagnoseOut
from .safety.injection import detect_injection
from .schemas import (FAILURE_CLASSES, CausalStep, Evidence, Hypothesis, RootCause, TimelineEntry)
from .timeutil import parse_ts


@dataclass
class VerifyResult:
    verdict: str
    domain: str
    severity: str
    root_cause: RootCause
    causal_chain: list[CausalStep]
    timeline: list[TimelineEntry]
    affected_components: list[str]
    hypotheses: list[Hypothesis]
    missing_evidence: list[str]
    rejected_claims: list[dict] = field(default_factory=list)
    passed: bool = False
    needs_more: bool = False
    confidence: float = 0.0
    breakdown: dict = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)


# class pairs that look alike on the symptom side; a disagreement inside such a pair is the most likely misclassification
AMBIGUOUS_PAIRS = [frozenset(p) for p in (
    ("infra_config", "auth_permissions"), ("infra_config", "gcp_service"), ("infra_config", "api_dependency"),
    ("auth_permissions", "gcp_service"), ("auth_permissions", "api_dependency"), ("gcp_service", "api_dependency"),
    ("data_pipeline", "data_quality"), ("schema_contract", "sql_transformation"), ("sql_transformation", "app_code_defect"),
    ("schema_contract", "data_pipeline"), ("app_code_defect", "data_pipeline"))]
CATCH_ALL = {"other", "infra_config"}

# the root-cause summary itself says the cause was not found ("the trigger cannot be identified", "unknown root cause")
_UNKNOWN_WORDS = (r"unknown|unverified|undetermined|unidentified|not (?:been )?(?:identified|determined|confirmed|verified|found)|"
                  r"(?:cannot|can not|could not|unable to) (?:be )?(?:identified|determined|confirmed|verified|found)")
_SELF_UNKNOWN = re.compile(rf"\b(?:cause|trigger\w*|origin|reason)\b[^.;]{{0,60}}?\b(?:{_UNKNOWN_WORDS})\b|"
                           r"\b(?:unknown|unverified|undetermined|unidentified) (?:root )?(?:cause|trigger|origin)\b|\bno concrete (?:cause|trigger)\b", re.I)
_CHANGE_TOOLS = ("git_diff", "get_config_history")


def self_declared_unknown(summary: str) -> bool:
    """True when the model's own root-cause summary states that the cause/trigger is unknown or unverified."""
    return bool(_SELF_UNKNOWN.search(summary or ""))


def _diff_files(d: dict) -> list[str]:
    diff = str(d.get("diff") or "")
    files = re.findall(r"^diff --git a/(\S+)", diff, re.M) or [re.sub(r"^[A-Z]\d*\t", "", str(f)).strip() for f in d.get("files", [])]
    for c in d.get("commits", []) if isinstance(d.get("commits"), list) else []:
        files += [re.sub(r"^[A-Z]\d*\t", "", str(f)).strip() for f in c.get("files", [])]
    return files


def _commit_age_hours(d: dict, alert_ts: str) -> Optional[float]:
    """Hours between the commit date in a git_diff/config-history payload and the alert (None when either is unknown)."""
    m = re.search(r"^Date:\s*(\S+)", str(d.get("diff") or ""), re.M)
    c, a = parse_ts(m.group(1) if m else d.get("date")), parse_ts(alert_ts)
    return (a - c).total_seconds() / 3600 if c and a else None


def uncited_related_changes(evidence: list[Evidence], ev_data: dict[str, dict], chain_ids: set[str], entities: list[str], blob: str,
                            alert_ts: str = "", max_age_hours: float = 24.0) -> list[str]:
    """Retrieved, unflagged diffs with changed lines on a file related to the failing entity that no chain step cites.

    Only recent changes count (up to ``max_age_hours`` before the alert, not after it): an old related-looking commit is
    background noise, not an unexplained co-cause. A diff with no readable date is kept (it cannot be ruled out).
    Flagged-untrusted evidence is excluded on purpose: prompt-injection payloads must never be forced into the chain."""
    from .sweep import _related    # local import: sweep depends on the run machinery
    out = []
    for e in evidence:
        if e.tool not in _CHANGE_TOOLS or e.flagged_untrusted or e.id in chain_ids:
            continue
        d = ev_data.get(e.id, {})
        age = _commit_age_hours(d, alert_ts)
        if age is not None and not (-0.1 <= age <= max_age_hours):
            continue
        if proof_level(e.tool, d) >= 2 and _related(_diff_files(d), entities, blob):
            out.append(e.id)
    return out


def domain_agreement(domain: str, signals: Optional[dict]) -> tuple[float, list[str], bool]:
    """Agreement of the final domain with the independent classification signals (triage, sweep signature hint).

    Returns (score 0..1, notes, ambiguous_disagreement). Without signals the score is neutral (0.6)."""
    if not signals:
        return 0.6, [], False
    checks: list[float] = []
    notes: list[str] = []
    ambiguous = False
    for key, label in (("triage_domain", "triage"), ("hint_domain", "sweep signature")):
        other = signals.get(key)
        if not other or other == "other":
            continue
        ok = other == domain
        checks.append(1.0 if ok else 0.0)
        if not ok:
            notes.append(f"{label} says {other}")
            ambiguous = ambiguous or frozenset((domain, other)) in AMBIGUOUS_PAIRS
    checks.append(0.0 if signals.get("reclassified") else 1.0)
    if signals.get("reclassified"):
        notes.append("domain was changed by reconciliation")
    if domain in CATCH_ALL:
        checks.append(0.5)   # catch-all classes are where a diagnosis lands when nothing more specific was found
        notes.append(f"{domain} is a catch-all class")
    return sum(checks) / len(checks), notes, ambiguous


def _dedupe(xs: list[str]) -> list[str]:
    seen, out = set(), []
    for x in xs:
        if x and x not in seen:
            seen.add(x); out.append(x)
    return out


def verify(draft: DiagnoseOut, evidence: list[Evidence], ev_meta: dict[str, dict], hyps: dict[str, Hypothesis],
           cfg: dict, run_dir: Path, alert_ts: str, triage: dict, budget_exhausted: bool, can_retry: bool,
           key_evidence: Optional[list[str]] = None, allowed_domains: Optional[set] = None,
           signals: Optional[dict] = None) -> VerifyResult:
    vc = cfg["verifier"]
    by_id = {e.id: e for e in evidence}
    rejected: list[dict] = []
    raw_cache: dict[str, str] = {}

    def raw(eid: str) -> str:
        if eid not in raw_cache:
            try:
                raw_cache[eid] = (run_dir / by_id[eid].raw_ref).read_text(encoding="utf-8")
            except Exception:
                raw_cache[eid] = ""
        return raw_cache[eid]

    def valid_ids(ids: list[str], claim: str) -> list[str]:
        ok, bad = [], []
        for i in _dedupe(list(ids or [])):
            (ok if (i in by_id and raw(i)) else bad).append(i)
        if bad:
            rejected.append({"claim": claim[:160], "reason": f"cited evidence ids not retrieved in this run: {bad}"})
        return ok

    # ---- 1. causal chain
    chain: list[CausalStep] = []
    for it in sorted(draft.causal_chain, key=lambda c: c.step):
        if detect_injection(it.statement):
            rejected.append({"claim": it.statement[:160], "reason": "claim contains instruction-like text (possible injection)"})
            continue
        ids = valid_ids(it.evidence_ids, it.statement)
        if not ids:
            if not any(r["claim"] == it.statement[:160] for r in rejected):
                rejected.append({"claim": it.statement[:160], "reason": "no evidence ids cited"})
            continue
        chain.append(CausalStep(step=len(chain) + 1, statement=it.statement.strip(), evidence_ids=ids))

    # ---- 2. timeline (timestamps must be backed by the cited evidence)
    tl: list[TimelineEntry] = []
    for it in draft.timeline:
        if detect_injection(it.event):
            rejected.append({"claim": it.event[:160], "reason": "timeline event contains instruction-like text"})
            continue
        ids = valid_ids(it.evidence_ids, it.event)
        d = parse_ts(it.ts)
        if not ids or d is None:
            if ids and d is None:
                rejected.append({"claim": it.event[:160], "reason": f"unparseable timestamp {it.ts!r}"})
            continue
        key = it.ts.replace(" ", "T")[:16]
        if not any(key in raw(i) for i in ids):
            rejected.append({"claim": it.event[:160], "reason": f"timestamp {it.ts} not found in cited evidence"})
            continue
        tl.append(TimelineEntry(ts=it.ts, event=it.event.strip(), evidence_ids=ids))
    tl.sort(key=lambda t: parse_ts(t.ts))

    # ---- 3. root cause hypothesis + supporting evidence
    rc_h = draft.root_cause.hypothesis_id if draft.root_cause.hypothesis_id in hyps else ""
    if not rc_h and hyps:
        rc_h = max(hyps, key=lambda h: sum(1 for e in evidence if h in e.supports))
    chain_ids = {i for c in chain for i in c.evidence_ids}
    support = [e for e in evidence if (rc_h and rc_h in e.supports) or e.id in chain_ids]
    contra = [e for e in evidence if rc_h and rc_h in e.contradicts and e.id not in chain_ids]

    # ---- 4. causal ordering
    step_ts: list[Optional[Any]] = []
    for c in chain:
        ts = [parse_ts(ev_meta[i].get("event_ts")) for i in c.evidence_ids if ev_meta.get(i, {}).get("event_ts")]
        step_ts.append(min(ts) if ts else None)
    pairs = viol = 0
    known = [t for t in step_ts if t is not None]
    for a in range(len(known)):
        for b in range(a + 1, len(known)):
            pairs += 1
            if (known[a] - known[b]).total_seconds() > 60:
                viol += 1
    a_ts = parse_ts(alert_ts)
    trigger_after_alert = bool(known and a_ts and (known[0] - a_ts).total_seconds() > 300)
    if viol:
        rejected.append({"claim": "causal chain ordering", "reason": f"{viol} step pair(s) have effect timestamps before their cause"})
    if trigger_after_alert:
        rejected.append({"claim": "causal chain trigger", "reason": "trigger evidence is timestamped after the alert fired"})
    timeline_fit = 0.5 if pairs == 0 and not trigger_after_alert else (0.0 if trigger_after_alert else 1 - viol / max(1, pairs))
    if pairs == 0 and len(known) == 1 and not trigger_after_alert:
        timeline_fit = 0.6

    # ---- 5. contradictions
    addressed = {c.evidence_id for c in draft.contradictions_addressed if c.resolution.strip() and c.evidence_id in by_id}
    unresolved = [e for e in contra if e.id not in addressed]

    # ---- 5b. provenance of the trigger and the mechanism, telemetry coverage (deterministic, from retrieved artifacts)
    ev_data = {e.id: evidence_data(run_dir, e) for e in evidence if getattr(e, "raw_ref", None)}
    prov = trigger_provenance(chain, by_id, ev_data, ev_meta)
    alert_check = str(alert_info(evidence, ev_data).get("check", ""))
    gaps = telemetry_gaps(evidence, ev_data, alert_check)
    pc = vc.get("provenance", {})
    prov_on = bool(pc.get("enabled", True))
    if gaps and (prov["trigger_only_context"] or not prov["trigger_has_timestamp"]):
        prov["trigger_level"] = min(prov["trigger_level"], 1)   # an untimed / context-only trigger is not proven when telemetry is missing

    # ---- 6. confidence
    w = vc["weights"]
    non_ev = set(vc.get("non_evidence_tools", []))
    n_h = max(1, len(hyps))
    # evidence that "supports" most hypotheses does not discriminate; context/hint tools are not corroboration
    scoring = [e for e in support if e.tool not in non_ev and len(e.supports) <= max(1, n_h // 2)]
    sup_unflagged = [e for e in scoring if not e.flagged_untrusted]
    fams = {ev_meta[e.id]["family"] for e in sup_unflagged}
    c_sources = min(1.0, len(fams) / 3)
    direct_tools = set(vc.get("direct_tools", []))
    dirs = []
    for e in scoring:
        base = 1.0 if e.tool in direct_tools else 0.4
        mult = {"direct": 1.0, "circumstantial": 0.6, "weak": 0.3}.get(ev_meta[e.id].get("strength") or "circumstantial", 0.6)
        if not ev_meta[e.id].get("ok", True):
            mult *= 0.3
        if e.flagged_untrusted:
            mult *= 0.5
        dirs.append(base * mult)
    dirs.sort(reverse=True)
    c_direct = sum(dirs[:2]) / 2 if dirs else 0.0
    c_contra = 1.0 if not contra else 1 - min(1.0, len(unresolved) / len(contra) * 0.8 + (0.2 if unresolved else 0))
    others = [h for hid, h in hyps.items() if hid != rc_h]
    dstat = {s.id: s.status for s in draft.hypothesis_status}      # the draft's final statuses override the investigate-time ones

    def status_of(h: Hypothesis) -> str:
        return dstat[h.id] if dstat.get(h.id) in ("confirmed", "refuted", "open") else h.status

    ruled = [h for h in others if h.status == "refuted" and any(h.id in e.contradicts for e in evidence)]
    unsupported = [h for h in others if h not in ruled and not any(h.id in e.supports for e in evidence)]
    well_supported = len(scoring) >= 2 and len(fams) >= 2
    # an alternative nothing supports is half ruled out when the leading cause has independent support
    c_alt = ((len(ruled) + (0.5 * len(unsupported) if well_supported else 0)) / len(others)) if others else 0.5
    c_self = float(draft.root_cause.self_confidence or 0)
    # earliest cause identified with a timestamp that precedes the symptom; an untimed cause is weak, a later one is wrong
    c_timing = 0.0 if (not known or not a_ts or trigger_after_alert) else 1.0
    final_domain = draft.domain if draft.domain in (allowed_domains or set(FAILURE_CLASSES)) else (triage.get("domain") or "other")
    c_dom, dom_notes, dom_ambiguous = domain_agreement(final_domain, signals)
    comp = {"independent_sources": c_sources, "directness": c_direct, "no_unresolved_contradictions": c_contra,
            "alternatives_ruled_out": c_alt, "timeline_fit": timeline_fit, "cause_timing": c_timing,
            "domain_agreement": c_dom, "llm_self_assessment": c_self}
    if prov_on:
        comp["trigger_mechanism_provenance"] = (0.6 * prov["trigger_level"] / 2 + 0.4 * prov["mechanism_level"] / 2) if chain else 0.0
        comp["telemetry_coverage"] = 1.0 - min(1.0, len(gaps) / 3)
    comp_note = "credit for no contradictions, timeline fit, cause timing, domain agreement and self-assessment is scaled by min(1, sources+directness)"
    # "absence of problems" only counts when there is real supporting evidence behind the claim
    g = min(1.0, c_sources + c_direct)
    gated = {"no_unresolved_contradictions", "timeline_fit", "cause_timing", "domain_agreement", "llm_self_assessment", "telemetry_coverage"}
    conf = sum(w.get(k, 0.0) * (v * g if k in gated else v) for k, v in comp.items())
    caps = vc["caps"]
    applied: list[str] = []

    def cap(name: str, cond: bool) -> None:
        nonlocal conf
        if cond and name in caps and conf > caps[name]:
            conf = caps[name]
            applied.append(f"{name}<={caps[name]}")
    cap("single_source", len(fams) < 2)
    cap("no_direct_evidence", not any(d >= 0.9 for d in dirs))
    cap("unresolved_contradiction", bool(unresolved))
    cap("open_alternatives", any(status_of(h) == "open" and h not in unsupported for h in others) and len(ruled) < len(others)
        or (any(status_of(h) == "open" for h in others) and not well_supported and len(ruled) < len(others)))
    cap("flagged_only_evidence", bool(scoring) and not sup_unflagged)
    # calibration caps for answers that the evidence does not settle (generic, deterministic)
    cited_change = any(by_id[i].tool in _CHANGE_TOOLS and not by_id[i].flagged_untrusted and proof_level(by_id[i].tool, ev_data.get(i, {})) >= 2
                       for i in chain_ids if i in by_id)
    cap("catch_all_domain", draft.verdict == "real_incident" and final_domain in CATCH_ALL and not cited_change)
    hint_doms = [(signals or {}).get(k) for k in ("triage_domain", "hint_domain")]
    cap("hint_disagreement", any(h and h != "other" and h != final_domain for h in hint_doms))
    alert = alert_info(evidence, ev_data)
    ents = [str(v) for v in (alert.get("labels") or {}).values()] + [draft.root_cause.component]
    blob = f"{alert.get('title', '')} {alert.get('description', '')}".lower()
    cap("uncited_related_change", bool(uncited_related_changes(evidence, ev_data, chain_ids, [x for x in ents if x], blob, alert_ts,
                                                       vc.get("uncited_change_hours", 24.0))))
    unknown = self_declared_unknown(draft.root_cause.summary)
    cap("self_declared_unknown", unknown)
    if prov_on:
        cap("trigger_unproven", prov["trigger_level"] < 2)
        cap("mechanism_unproven", prov["mechanism_level"] < 2)
        cap("telemetry_gaps", len(gaps) >= 2)
    if dom_ambiguous and conf > 0:
        pen = vc.get("ambiguous_pair_penalty", 0.06)
        conf = max(0.0, conf - pen); applied.append(f"ambiguous_domain_pair-{pen}")
    floor = vc.get("corroboration_floor", 0.0)
    if (floor and len(chain) >= 2 and len(fams) >= 2 and any(d >= 0.9 for d in dirs) and not unresolved
            and not (trigger_after_alert or viol) and conf < floor and draft.verdict == "real_incident"):
        conf = floor; applied.append(f"corroboration_floor>={floor}")   # clear error text + independent change evidence, verified chain
    if trigger_after_alert:
        if conf > 0.5:
            conf = 0.5; applied.append("trigger_after_alert<=0.5")
    elif viol:   # soft, proportional to the share of mis-ordered step pairs (timeline_fit already carries it)
        pen = round(0.1 * viol / max(1, pairs), 3)
        conf = max(0.0, conf - pen); applied.append(f"causal_order_violation-{pen}")
    conf = min(conf, vc.get("max_confidence", 0.97))
    if not support:
        conf = min(conf, 0.2); applied.append("no_supporting_evidence<=0.2")
    conf = round(max(0.0, min(1.0, conf)), 2)

    # ---- 7. verdict
    verdict = draft.verdict if draft.verdict in ("real_incident", "false_alarm", "insufficient_evidence") else "insufficient_evidence"
    needs_more = False
    structural_fail = verdict != "insufficient_evidence" and (not chain or (not support and verdict != "false_alarm"))
    if structural_fail:
        if can_retry and not budget_exhausted:
            needs_more = True
        else:
            verdict = "insufficient_evidence"
    fa_info: dict = {}
    benign_override = False
    if prov_on and draft.verdict != "false_alarm" and verdict != "false_alarm" and prov["trigger_level"] < 2 and prov["mechanism_level"] < 2:
        probe = false_alarm_score(evidence, run_dir, alert_ts, vc.get("false_alarm_recent_change_hours", 24))
        if probe["explained"]:
            verdict, benign_override = "false_alarm", True
            applied.append("benign_explanation: " + ", ".join(probe["explained_by"][:2]) + " (ticket quantity matches the observed excess; pipeline and data healthy)")
    if verdict == "false_alarm":
        # scored on its own evidence, never by the real-incident abstain threshold
        fa_info = false_alarm_score(evidence, run_dir, alert_ts, vc.get("false_alarm_recent_change_hours", 24))
        conf = fa_info["score"]
        applied.append("false_alarm_scored_on_own_evidence")
        if fa_info["veto"] or (not chain and not fa_info.get("explained")):
            verdict, conf = "insufficient_evidence", min(conf, 0.3)
            applied.append("false_alarm_vetoed: " + "; ".join(fa_info["veto"][:2] or ["no verified explanation"]))
        elif conf < vc.get("false_alarm_abstain_below", 0.4):
            verdict = "insufficient_evidence"
            applied.append(f"abstained: false-alarm evidence score {conf} < {vc.get('false_alarm_abstain_below', 0.4)}")
    elif verdict != "insufficient_evidence" and conf < vc["abstain_below"]:
        verdict = "insufficient_evidence"
        applied.append(f"abstained: confidence {conf} < {vc['abstain_below']}")
    if unknown and verdict == "real_incident":
        verdict = "insufficient_evidence"      # the model itself says it does not know the cause: do not present it as a confirmed incident
        applied.append("abstained: root-cause summary declares the cause unknown/unverified")
    up = pc.get("upgrade_confidence", 0.5)
    # an honest abstention is only overridden by artifacts: never when the "trigger" is context only, the answer sits in a
    # catch-all class, or the first causal step cites no change-type artifact (symptom logs alone do not prove a trigger)
    upgrade_blocked = bool(pc.get("upgrade_requires_change_artifact", True)) and (
        prov["trigger_only_context"] or final_domain in CATCH_ALL or not prov["trigger_has_change_artifact"])
    if (prov_on and verdict == "insufficient_evidence" and draft.verdict == "insufficient_evidence" and chain and not structural_fail
            and prov["trigger_level"] >= 2 and prov["mechanism_level"] >= 2 and conf >= up and not unresolved and support and not gaps
            and not upgrade_blocked):
        verdict = "real_incident"   # the model hedged, but retrieved artifacts show trigger and mechanism and the evidence score is adequate
        applied.append(f"upgraded: trigger and mechanism are evidenced by artifacts and confidence {conf} >= {up}")
    unproven = prov_on and verdict == "real_incident" and ((prov["trigger_level"] < 2 and prov["mechanism_level"] < 2)
                                                           or (len(gaps) >= 2 and (prov["trigger_level"] < 2 or prov["mechanism_level"] < 2)))
    if unproven:
        verdict = "insufficient_evidence"
        conf = min(conf, pc.get("abstain_confidence", 0.3))
        applied.append(f"abstained: trigger/mechanism only inferred (trigger proof {prov['trigger_level']}/2, mechanism proof {prov['mechanism_level']}/2, {len(gaps)} telemetry gap(s))")
    if verdict == "insufficient_evidence":
        conf = min(conf, 0.3) if (structural_fail or not support) else conf

    # ---- 8. missing evidence
    missing = [m.strip() for m in draft.missing_evidence if m and m.strip() and not detect_injection(m)]
    for e in evidence:
        if not ev_meta[e.id].get("ok", True):
            missing.append(f"{e.tool} returned no usable data ({e.summary[:90]})")
    if verdict == "insufficient_evidence" or conf < 0.7:
        for k in fa_info.get("not_checked", []) if draft.verdict == "false_alarm" else []:
            missing.append(f"false-alarm check not run or inconclusive: {k.replace('_', ' ')}")
        for v in fa_info.get("veto", []):
            missing.append("false-alarm claim contradicted: " + v)
        if len(fams) < 2 and verdict != "false_alarm":
            missing.append("corroboration from a second independent source (e.g. logs plus change history or cloud audit)")
        if not any(d >= 0.9 for d in dirs) and verdict != "false_alarm":
            missing.append("direct evidence of the mechanism (error text, diff or audit event stating the cause)")
        if unresolved:
            missing.append("explanation for contradicting evidence: " + ", ".join(e.id for e in unresolved))
        if pairs == 0:
            missing.append("timestamps proving the cause precedes the effect")
        if prov_on and verdict != "false_alarm":
            if prov["trigger_level"] < 2:
                missing.append("trigger not evidenced: no retrieved diff, audit event or log line shows the change/event named as the first cause"
                               + ("" if prov["trigger_has_timestamp"] else " (and it has no timestamp)"))
            if prov["mechanism_level"] < 2:
                missing.append("mechanism link not evidenced: no retrieved error text, failed task, denied event or offending rows connect the trigger to the symptom")
            missing.extend("telemetry gap: " + g for g in gaps)
            if verdict == "insufficient_evidence":
                cand = [h.statement[:110] for h in hyps.values() if h.status != "refuted"][:3]
                if cand:
                    missing.append("most plausible hypotheses (unproven): " + " | ".join(cand))
        open_alts = [h.id for h in others if h.status == "open"]
        if open_alts:
            missing.append(f"checks to rule out alternative hypotheses {open_alts}")
        if budget_exhausted:
            missing.append("investigation budget was exhausted before all checks completed")
        for k in (key_evidence or [])[:3] if verdict == "insufficient_evidence" else []:
            missing.append(f"playbook key evidence not confirmed: {k}")
    missing = _dedupe(missing)[:16]

    # ---- 9. final hypotheses
    final: list[Hypothesis] = []
    for hid, h in hyps.items():
        sup_n = sum(1 for e in evidence if hid in e.supports)
        con_n = sum(1 for e in evidence if hid in e.contradicts)
        st = h.status
        if hid in dstat and dstat[hid] in ("confirmed", "refuted", "open"):
            st = dstat[hid]
        if st == "confirmed" and sup_n == 0:
            st = "open"
        if st == "refuted" and con_n == 0:
            st = "open"
        conf_h = h.confidence
        if hid == rc_h:
            st = "confirmed" if verdict != "insufficient_evidence" and support else ("open" if st == "confirmed" else st)
            conf_h = conf
        final.append(Hypothesis(id=hid, statement=h.statement, status=st, confidence=round(conf_h, 2),
                                evidence_ids=[e.id for e in evidence if hid in e.supports or hid in e.contradicts]))

    allowed = allowed_domains or set(FAILURE_CLASSES)
    domain = draft.domain if draft.domain in allowed else (triage.get("domain") if triage.get("domain") in allowed else "other")
    severity = draft.severity if draft.severity in ("low", "medium", "high", "critical") else triage.get("severity", "medium")
    if verdict == "false_alarm":
        severity = "low"
        if "other" in allowed:
            domain = "other"      # a false alarm has no failing mechanism class
    summary = draft.root_cause.summary.strip()
    if detect_injection(summary):
        rejected.append({"claim": summary[:160], "reason": "root cause summary contains instruction-like text"})
        summary = "(summary withheld: contained instruction-like text)"
    if verdict == "insufficient_evidence" and summary and not summary.lower().startswith("insufficient"):
        summary = "Insufficient evidence for a confirmed root cause. Best candidate: " + summary
    rc = RootCause(summary=summary, component=draft.root_cause.component.strip(), confidence=conf,
                   confidence_breakdown={**{k: round(v, 3) for k, v in comp.items()},
                                         "weights": w, "domain_agreement_notes": dom_notes, "gating_factor": round(g, 3), "note": comp_note, "caps_applied": applied,
                                         "independent_source_families": sorted(fams), "provenance": prov, "telemetry_gaps": gaps,
                                         "supporting_evidence": [e.id for e in support],
                                         "scoring_evidence": [e.id for e in scoring],
                                         "unresolved_contradictions": [e.id for e in unresolved],
                                         **({"false_alarm_signals": fa_info["signals"], "false_alarm_evidence": fa_info["evidence"]} if fa_info else {})})
    return VerifyResult(verdict=verdict, domain=domain, severity=severity, root_cause=rc, causal_chain=chain, timeline=tl,
                        affected_components=_dedupe(draft.affected_components)[:20], hypotheses=final, missing_evidence=missing,
                        rejected_claims=rejected, passed=(not rejected and verdict == draft.verdict and not needs_more),
                        needs_more=needs_more, confidence=conf, breakdown=rc.confidence_breakdown)

