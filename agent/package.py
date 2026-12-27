"""Level 02 approval package: build, render, persist and record human decisions.

Read-only: nothing here applies a change. `proposed_change` is rendered as text. Writes go only inside the run directory.
"""
from __future__ import annotations

import json
import os
import re
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Optional

from .rec_schemas import (ApprovalPackage, Decision, Recommendation, apply_decision, content_hash, effective_state, iso)
from .safety.masking import Masker
from .schemas import Diagnosis

PACKAGE_JSON = "approval_package.json"
PACKAGE_MD = "approval_package.md"
DECISIONS_JSONL = "decisions.jsonl"
BANNER = "Agent stopped at the human approval gate. Changes applied: 0."
_HIGH = ("high", "critical")
_LOCK = threading.Lock()


def _cfg_get(cfg: Any, dotted: str, default: Any) -> Any:
    cur = cfg
    for part in dotted.split("."):
        if not isinstance(cur, dict) or part not in cur:
            return default
        cur = cur[part]
    return default if cur is None else cur


def _collect_ids(*groups: Any) -> list[str]:
    seen: dict[str, None] = {}
    for g in groups:
        for i in g or []:
            if i and i not in seen:
                seen[i] = None
    return list(seen)


def _breakdown_summary(b: dict) -> str:
    parts = [f"{k}={v}" for k, v in (b or {}).items() if k != "weights" and not isinstance(v, (dict, list))]
    return ", ".join(parts)


def _next_number(run_dir: Path, incident_id: str) -> tuple[int, Optional[str]]:
    p = run_dir / PACKAGE_JSON
    if p.is_file():
        try:
            prev = json.loads(p.read_text(encoding="utf-8")).get("package_id", "")
            m = re.search(r"_(\d+)$", prev)
            return (int(m.group(1)) + 1 if m else 2), prev or None
        except (OSError, ValueError):
            pass
    return 1, None


def build_package(diag: Diagnosis, rec: Recommendation, run_dir: Path, cfg: Any) -> ApprovalPackage:
    """Assemble a PENDING_APPROVAL package. Content is masked before hashing so the hash survives persistence."""
    run_dir = Path(run_dir)
    incident_id = diag.incident_id or rec.incident_id
    n, prev = _next_number(run_dir, incident_id) if run_dir.is_dir() else (1, None)
    now = datetime.now(timezone.utc).replace(microsecond=0)
    hours = float(_cfg_get(cfg, "approval.expiry_hours", 24))
    role = _cfg_get(cfg, "approval.required_approver_role", "on-call engineer")
    if rec.risk_tier in _HIGH:
        role = _cfg_get(cfg, "approval.high_risk_approver_role", role)
    rc = diag.root_cause
    summary = {
        "verdict": diag.verdict, "domain": diag.classification.domain, "severity": diag.classification.severity,
        "root_cause": {"summary": rc.summary, "component": rc.component, "confidence": rc.confidence,
                       "breakdown_summary": _breakdown_summary(rc.confidence_breakdown)},
        "causal_chain": [c.model_dump() for c in diag.causal_chain],
        "timeline": [t.model_dump() for t in diag.timeline],
        "affected_components": list(diag.affected_components),
        "missing_evidence": list(diag.missing_evidence),
    }
    cited = _collect_ids(
        *(c.evidence_ids for c in diag.causal_chain), *(t.evidence_ids for t in diag.timeline),
        *(h.evidence_ids for h in diag.hypotheses), rec.evidence_ids,
        *(s.evidence_ids for s in rec.steps), *(r.evidence_ids for r in rec.risks),
        rec.impact.computed_from, rec.rollback.evidence_ids)
    by_id = {e.id: e for e in diag.evidence}
    index: list[dict[str, Any]] = []
    for eid in cited:
        e = by_id.get(eid)
        if e is not None:
            index.append({"id": e.id, "tool": e.tool, "source": e.source, "retrieved_at": e.retrieved_at,
                          "summary": e.summary, "raw_ref": e.raw_ref})
        elif eid != "lineage":
            index.append({"id": eid, "tool": "", "source": "", "retrieved_at": "",
                          "summary": "cited but not present in the diagnosis evidence", "raw_ref": ""})
    pkg = ApprovalPackage(
        package_id=f"pkg_{incident_id}_{n}", incident_id=incident_id, created_at=iso(now),
        expires_at=iso(now + timedelta(hours=hours)), state="PENDING_APPROVAL", required_approver_role=str(role),
        diagnosis_summary=summary, recommendation=rec.model_copy(update={"incident_id": incident_id}),
        evidence_index=index, supersedes=prev)
    pkg = ApprovalPackage.model_validate(Masker(count=False).mask(pkg.model_dump()))
    return pkg.model_copy(update={"content_sha256": content_hash(pkg)})


# ---------------------------------------------------------------- rendering
def _cell(s: Any) -> str:
    return str(s if s is not None else "").replace("|", "/").replace("\r", " ").replace("\n", " ").strip()


def _line(s: Any) -> str:
    return " ".join(str(s if s is not None else "").split())


def _fence(text: str, label: str) -> list[str]:
    longest = max([len(m) for m in re.findall(r"`+", text)] + [2])
    f = "`" * (longest + 1)
    return [f"{f}text {label}", text.rstrip("\n") or "(empty)", f]


def _bullets(items: list[str], empty: str) -> list[str]:
    return [f"- {_line(i)}" for i in items] or [f"- {empty}"]


def render_package_md(pkg: ApprovalPackage) -> str:
    rec, ds = pkg.recommendation, pkg.diagnosis_summary
    state = effective_state(pkg)
    rc = ds.get("root_cause", {}) or {}
    abstain = rec.kind != "remediation"
    L: list[str] = [f"# Approval package {pkg.package_id}", ""]
    L += ["## Decision needed", ""]
    if abstain:
        what = ("No change is proposed (kind: " + rec.kind + "). The decision is whether to accept this "
                + ("read-only follow-up plan" if rec.kind == "investigate_further" else "closure of a false alarm") + ".")
    else:
        what = f"Approve {len(rec.steps)} proposed step(s): {_line(rec.summary) or 'see below'}."
    L += [f"{what} Incident `{pkg.incident_id}`. Risk tier: **{rec.risk_tier}**. "
          f"Required approver role: **{pkg.required_approver_role}**. Expires at {pkg.expires_at} (current state: {state}).", "",
          f"**{BANNER}**", ""]

    L += ["## Diagnosis", "",
          f"- Verdict: `{ds.get('verdict', '')}`", f"- Domain / severity: `{ds.get('domain', '')}` / `{ds.get('severity', '')}`",
          f"- Root cause: {_line(rc.get('summary')) or '_none established_'}",
          f"- Component: `{rc.get('component') or 'unknown'}`", f"- Confidence: {float(rc.get('confidence') or 0):.2f}"
          + (f" ({_line(rc.get('breakdown_summary'))})" if rc.get("breakdown_summary") else ""),
          f"- Affected components: {', '.join(ds.get('affected_components') or []) or 'n/a'}", "", "Causal chain:", ""]
    L += [f"{c.get('step')}. {_line(c.get('statement'))} (evidence: {', '.join(c.get('evidence_ids') or [])})"
          for c in ds.get("causal_chain") or []] or ["_no verified causal chain_"]
    L += ["", "Timeline:", ""]
    L += [f"- `{t.get('ts')}` {_line(t.get('event'))} ({', '.join(t.get('evidence_ids') or [])})"
          for t in ds.get("timeline") or []] or ["_no verified timeline_"]

    L += ["", "## Evidence supporting the proposal", "", "| id | tool | source | retrieved_at | summary | raw_ref |",
          "|---|---|---|---|---|---|"]
    L += [f"| {_cell(e.get('id'))} | {_cell(e.get('tool'))} | {_cell(e.get('source'))} | {_cell(e.get('retrieved_at'))} | "
          f"{_cell(str(e.get('summary', ''))[:300])} | {_cell(e.get('raw_ref'))} |" for e in pkg.evidence_index]
    if not pkg.evidence_index:
        L.append("| _none cited_ | | | | | |")

    L += ["", "## Proposed steps", ""]
    if abstain:
        L += ["**No change is proposed.** " + (_line(rec.summary) or ""), ""]
        if rec.kind == "investigate_further":
            L += ["Next read-only steps:", ""] + (
                [f"{s.n}. {_line(s.title)}: {_line(s.description)}" for s in rec.steps] or ["- see missing evidence below"])
        else:
            L += ["Proposed closure: the alert is assessed as a false alarm. Any alert tuning below is advice, not an applied change.", ""]
            L += [f"{s.n}. {_line(s.title)}: {_line(s.description)}" for s in rec.steps]
        if rec.preconditions:
            L += ["", "Preconditions:", ""] + _bullets(rec.preconditions, "none")
    else:
        for s in rec.steps:
            L += [f"### Step {s.n}: {_line(s.title)}", "", f"- Action class: `{s.action_class}`",
                  f"- Target: `{s.target.kind}` `{_line(s.target.ref)}` (existence verified: {'yes' if s.target.exists_verified else 'no'})",
                  f"- Required role: {_line(s.requires_role) or 'n/a'}", f"- Description: {_line(s.description)}",
                  f"- Expected effect: {_line(s.expected_effect)}",
                  f"- Addresses causal step: {s.addresses_chain_step if s.addresses_chain_step is not None else 'n/a'}",
                  f"- Evidence: {', '.join(s.evidence_ids) or 'none'}", "", "Proposed change (text for a human, NOT EXECUTED by AgentM):", ""]
            L += _fence(s.proposed_change, "NOT EXECUTED") + [""]
        if not rec.steps:
            L.append("_no steps_")
        if rec.preconditions:
            L += ["Preconditions:", ""] + _bullets(rec.preconditions, "none")

    im = rec.impact
    L += ["", "## Impact and blast radius", "", f"- Affected components: {', '.join(im.affected_components) or 'n/a'}",
          f"- Upstream: {', '.join(im.upstream) or 'n/a'}", f"- Downstream: {', '.join(im.downstream) or 'n/a'}",
          f"- Blast radius of the change: {_line(im.change_blast_radius) or 'n/a'}",
          f"- User-visible effect: {_line(im.user_visible_effect) or 'n/a'}", f"- Urgency: {im.urgency}",
          f"- Cost of inaction: {_line(im.cost_of_inaction) or 'n/a'}", f"- Computed from: {', '.join(im.computed_from) or 'n/a'}"]

    L += ["", "## Risks", "", f"Overall risk tier: **{rec.risk_tier}**. Reversibility: **{rec.reversibility}**.", "",
          "| id | description | likelihood | severity | mitigation |", "|---|---|---|---|---|"]
    L += [f"| {_cell(r.id)} | {_cell(r.description)} | {r.likelihood} | {r.severity} | {_cell(r.mitigation)} |" for r in rec.risks]
    if not rec.risks:
        L.append("| _none listed_ | | | | |")

    v = rec.validation

    def checks(title: str, cs: list) -> list[str]:
        out = [f"{title}:", ""]
        for c in cs:
            out.append(f"- `{c.id}` ({c.kind}): {_line(c.description)}; success: {_line(c.success_criterion)}")
            if c.query:
                out += ["", *_fence(c.query, "read-only query, NOT EXECUTED by AgentM"), ""]
        return out + ([] if cs else ["- none", ""])

    L += ["", "## Validation plan", ""] + checks("Pre-checks", v.pre_checks) + checks("Post-checks", v.post_checks)
    L += ["Success criteria:", ""] + _bullets(v.success_criteria, "none") + ["", f"Observation window: {v.observation_window_minutes} minutes"]

    rb = rec.rollback
    L += ["", "## Rollback plan", "", f"- Reversibility: {rb.reversibility}",
          f"- Estimated time: {rb.estimated_minutes if rb.estimated_minutes is not None else 'unknown'} minutes",
          f"- Data side effects: {_line(rb.data_side_effects) or 'none stated'}", "", "Trigger conditions:", ""]
    L += _bullets(rb.trigger_conditions, "none") + ["", "Steps:", ""]
    L += [f"{i}. {_line(x)}" for i, x in enumerate(rb.steps, 1)] or ["- none"]

    L += ["", "## Alternatives considered", ""]
    L += [f"- {_line(a.description)}. Not chosen because: {_line(a.why_not)}" for a in rec.alternatives] or ["- none listed"]

    L += ["", "## What happens if declined or ignored", ""]
    if abstain:
        L.append("Nothing changes. The incident stays as diagnosed and the open questions below remain unanswered.")
    else:
        L.append("Nothing is changed by AgentM. The incident stays open and the underlying fault persists. "
                 f"Cost of inaction: {_line(im.cost_of_inaction) or 'not stated'}. "
                 f"After {pkg.expires_at} the package expires and can no longer be approved (fail closed).")

    me = _collect_ids(ds.get("missing_evidence"), rec.missing_evidence)
    L += ["", "## Missing evidence", ""] + _bullets(me, "none identified")

    L += ["", "## Approval record", "", f"- State: **{state}**", f"- Package: `{pkg.package_id}`" + (f" (supersedes `{pkg.supersedes}`)" if pkg.supersedes else ""),
          f"- Created: {pkg.created_at}; expires: {pkg.expires_at}", f"- Content SHA-256: `{pkg.content_sha256}`",
          f"- Applied changes: {pkg.applied_changes}", "", "Decision log:", ""]
    L += [f"- {d.ts} **{d.decision}** by {_line(d.reviewer)}: {_line(d.comment) or '(no comment)'}" for d in pkg.decisions] or ["- no decision yet"]
    L += ["", "How to decide: `POST /incidents/" + pkg.incident_id + "/decision` with "
          '`{"decision": "approve" | "reject" | "send_back", "reviewer": "<name>", "comment": "<text>"}`. '
          "A comment is required to reject or send back. Deciding only records the decision; AgentM never applies the change.", ""]
    return "\n".join(L)


# ---------------------------------------------------------------- persistence
def _atomic_write(path: Path, text: str) -> None:
    tmp = path.with_name(path.name + f".{os.getpid()}.{threading.get_ident()}.tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def save_package(pkg: ApprovalPackage, run_dir: Path, masker: Any = None) -> ApprovalPackage:
    """Write approval_package.json and .md (masked). Returns the package as saved."""
    run_dir = Path(run_dir)
    run_dir.mkdir(parents=True, exist_ok=True)
    m = masker or Masker(count=False)
    saved = ApprovalPackage.model_validate(m.mask(pkg.model_dump()))
    if content_hash(saved) != saved.content_sha256 and content_hash(pkg) == pkg.content_sha256:
        saved = saved.model_copy(update={"content_sha256": content_hash(saved)})   # masking changed immutable content
    _atomic_write(run_dir / PACKAGE_JSON, saved.model_dump_json(indent=2))
    _atomic_write(run_dir / PACKAGE_MD, m.mask_text(render_package_md(saved)))
    return saved


def load_package(run_dir: Path) -> ApprovalPackage:
    p = Path(run_dir) / PACKAGE_JSON
    return ApprovalPackage.model_validate_json(p.read_text(encoding="utf-8"))   # FileNotFoundError if absent


def record_decision(run_dir: Path, decision: Decision, masker: Any = None, now: Optional[datetime] = None) -> ApprovalPackage:
    """Apply a human decision (rec_schemas.apply_decision), append decisions.jsonl and rewrite the package files."""
    run_dir = Path(run_dir)
    m = masker or Masker(count=False)
    decision = decision.model_copy(update={"reviewer": m.mask_text(decision.reviewer), "comment": m.mask_text(decision.comment)})
    with _LOCK:
        pkg = load_package(run_dir)
        new = apply_decision(pkg, decision, now)          # raises InvalidTransition
        rec = new.decisions[-1]
        with open(run_dir / DECISIONS_JSONL, "a", encoding="utf-8") as f:
            f.write(json.dumps({**rec.model_dump(), "package_id": new.package_id, "state": new.state,
                                "content_sha256": new.content_sha256}, ensure_ascii=False) + "\n")
        return save_package(new, run_dir, m)
