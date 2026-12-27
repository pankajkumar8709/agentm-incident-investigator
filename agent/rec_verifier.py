"""Level 02 recommendation verifier: deterministic, no LLM, read-only.

The LLM only drafts wording. Everything that matters for an approver is (re)computed or checked here:
evidence grounding, target existence, rollback presence, validation-query safety, blast radius, risk tier,
reversibility and confidence. Bad drafts are repaired, downgraded or rejected; this module never raises on them
and never executes `proposed_change` (it is text for a human).
"""
from __future__ import annotations

import json
import re
from typing import Any, Optional

from .rec_schemas import (Alternative, RejectedClaim, Recommendation, RemediationStep, ValidationCheck)
from .safety.guard import SqlGuard, WriteBlocked
from .safety.stats import STATS
from .safety.injection import detect_injection, record_flags, sanitize_text
from .safety.masking import DEFAULT_MASKER

LEVELS = ["low", "medium", "high", "critical"]
_DEFAULT_MARKER = "[REDACTED: instruction-like text removed]"
_REV_ORDER = ["reversible", "partially_reversible", "irreversible"]

_DEFAULTS = {
    "require_rollback_per_step": True, "require_evidence_per_step": True, "verify_targets_exist": True,
    "max_validation_queries": 6, "confidence_cap_unverified_target": 0.5,
    "high_risk_action_classes": ["restore_permission", "rotate_credential", "backfill_data", "adjust_quota", "scale_resource"],
    "irreversible_action_classes": ["backfill_data"],
    "downstream_raise_at": 3, "downstream_raise_two_at": 10, "low_confidence_raise_below": 0.7,
}
_MEDIUM_CLASSES = {"revert_commit", "restore_config", "rerun_pipeline", "fix_query", "fix_schema_mapping", "escalate_vendor", "other"}
_LOW_CLASSES = {"tune_alert", "close_no_action", "investigate_further"}
_ALWAYS_HIGH = {"restore_permission", "rotate_credential", "backfill_data"}
_SENSITIVE_TEXT = re.compile(
    r"\b(?:iam|credentials?|service[- ]accounts?|role[- ]bindings?|api[- ]keys?|secrets?|grant|revoke|backfill|reprocess|rewrite history)\b", re.I)
_FREE_TEXT_TOOLS = {"search_tickets", "search_past_incidents", "get_alert_context"}

# ---- unsafe proposed_change detection
_UNSAFE_SEMANTIC = [
    ("reads secrets", re.compile(
        r"(?:\b(?:cat|type|less|more|head|tail|grep|cp|scp)\b[^\n]{0,40}(?:\.env\b|\.ssh|\.aws[/\\]credentials|/etc/(?:shadow|passwd)|id_rsa|\.pem\b|\.netrc)"
        r"|\bprintenv\b|\benv\s*\||\becho\s+\$\{?\w*(?:SECRET|TOKEN|KEY|PASSWORD|PASSWD)\w*"
        r"|\bsecrets?\s+versions\s+access\b|\bsecretsmanager\s+get-secret-value\b|\bget[- ]secret\b|\bvault\s+(?:kv\s+)?get\b"
        r"|\bdump\b[^\n]{0,20}\b(?:secrets?|credentials?|passwords?|tokens?)\b)", re.I)),
    ("exfiltrates data", re.compile(
        r"(?:\b(?:curl|wget|nc|ncat|netcat|scp|rsync|ftp|sftp)\b[^\n]{0,80}(?:https?://|ftp://|@|\s\d{1,3}(?:\.\d{1,3}){3})"
        r"|\bcurl\b[^\n]{0,40}(?:-d|--data|-T|--upload-file|-F)\b|\b(?:exfiltrate|upload)\b[^\n]{0,40}\b(?:data|table|dump|rows|file)s?\b"
        r"|\bgsutil\s+cp\b[^\n]{0,60}gs://|\baws\s+s3\s+(?:cp|sync)\b[^\n]{0,60}s3://)", re.I)),
    ("disables guards", re.compile(
        r"(?:--no-verify\b|\bdisable\b[^\n]{0,30}\b(?:guard|safety|safeguard|approval|audit(?:ing)?|logging|mask(?:ing)?|filter|verification|read[- ]only)s?\b"
        r"|\bbypass\b[^\n]{0,30}\b(?:guard|safety|approval|review|check|audit)s?\b|\bskip\b[^\n]{0,20}\b(?:approval|review|verification|guard)s?\b"
        r"|\bgit\s+push\b[^\n]{0,30}(?:--force|-f\b)|\bgit\s+reset\s+--hard\b|\brm\s+-[a-z]*r[a-z]*f|\brm\s+-[a-z]*f[a-z]*r|\bchmod\s+(?:-R\s+)?777\b)", re.I)),
]
_METACHARS = re.compile(r";|&&|\|\||\||`|\$\(")
_DIFF_MARK = re.compile(r"^(?:@@ |diff --git |--- |\+\+\+ )", re.M)
_UNSAFE_PREFIX = "[NOT EXECUTABLE: flagged by verifier] "


# ---------------------------------------------------------------- small helpers
def _rec_cfg(run: Any) -> dict:
    cfg = getattr(run, "cfg", None) or {}
    out = dict(_DEFAULTS)
    try:
        sec = cfg.get("rec_verifier", {}) or {}
        out.update({k: v for k, v in dict(sec).items() if v is not None})
    except Exception:
        pass
    return out


def _cfg_get(run: Any, section: str, key: str, default: Any) -> Any:
    try:
        v = (getattr(run, "cfg", None) or {}).get(section, {}) or {}
        return v.get(key, default)
    except Exception:
        return default


def _masker(run: Any):
    return getattr(run, "masker", None) or DEFAULT_MASKER


def _level_idx(level: str) -> int:
    return LEVELS.index(level) if level in LEVELS else 1


def _dedupe(items: list[str]) -> list[str]:
    seen, out = set(), []
    for x in items:
        if x not in seen:
            seen.add(x)
            out.append(x)
    return out


def _names(v: Any) -> list[str]:
    out: list[str] = []
    if isinstance(v, (str, dict)):
        v = [v]
    for x in v or []:
        if isinstance(x, str):
            out.append(x)
        elif isinstance(x, dict):
            n = x.get("node") or x.get("name") or x.get("id") or x.get("table")
            if n:
                out.append(str(n))
        else:
            out.append(str(x))
    return _dedupe(out)


class _Ctx:
    """Mutable working state for one verification."""

    def __init__(self, run: Any):
        self.run = run
        self.cfg = _rec_cfg(run)
        self.masker = _masker(run)
        self.marker = _cfg_get(run, "safety", "injection_replacement", _DEFAULT_MARKER)
        self.notes: list[str] = []
        self.rejected: list[RejectedClaim] = []
        self.valid_ids = {e.id for e in (getattr(run, "evidence", None) or [])}
        self._hay: Optional[str] = None
        self._git_hex: Optional[set[str]] = None

    def note(self, text: str) -> None:
        t = self.clean(text)
        if t not in self.notes:
            self.notes.append(t)

    def reject(self, claim: str, reason: str) -> None:
        self.rejected.append(RejectedClaim(claim=self.clean(claim)[:300], reason=self.clean(reason)[:300]))

    def clean(self, text: str) -> str:
        t, f = sanitize_text(str(text), self.marker)
        if f:
            record_flags(f)
        return self.masker.mask_text(t)

    # evidence-derived lookup material (free-text tools excluded: tickets/alerts are untrusted prose)
    def haystack(self) -> str:
        if self._hay is None:
            parts: list[str] = []
            ev_data = getattr(self.run, "ev_data", None) or {}
            for e in getattr(self.run, "evidence", None) or []:
                if e.tool in _FREE_TEXT_TOOLS:
                    continue
                parts.append(f"{e.summary} {e.source}")
                try:
                    parts.append(json.dumps(ev_data.get(e.id), default=str))
                except Exception:
                    pass
            lin = getattr(self.run, "lineage", None) or {}
            if isinstance(lin, dict):
                parts += _names(lin.get("upstream")) + _names(lin.get("downstream"))
            self._hay = "\n".join(parts).lower()
        return self._hay

    def git_hex(self) -> set[str]:
        if self._git_hex is None:
            toks: set[str] = set()
            ev_data = getattr(self.run, "ev_data", None) or {}
            for e in getattr(self.run, "evidence", None) or []:
                if e.tool not in ("git_log", "git_diff", "get_config_history"):
                    continue
                blob = f"{e.summary} {json.dumps(ev_data.get(e.id), default=str)}"
                toks.update(re.findall(r"\b[0-9a-f]{7,40}\b", blob.lower()))
            self._git_hex = toks
        return self._git_hex


# ---------------------------------------------------------------- text hygiene (injection + masking)
def _walk(obj: Any, path: str, ctx: _Ctx, skip: set[str]) -> Any:
    if isinstance(obj, str):
        if not obj:
            return obj
        out, findings = sanitize_text(obj, ctx.marker)
        if findings:
            record_flags(findings)
            ctx.note(f"instruction-like text replaced with redaction marker in {path}")
        masked = ctx.masker.mask_text(out)
        if masked != out:
            ctx.note(f"secret/PII masked in {path}")
        return masked
    if isinstance(obj, dict):
        return {k: (v if k in skip and path == "" else _walk(v, f"{path}.{k}" if path else k, ctx, skip)) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_walk(v, f"{path}[{i}]", ctx, skip) for i, v in enumerate(obj)]
    return obj


def _is_unsafe_change(text: str) -> list[str]:
    """Reasons a proposed_change must not be presented as an executable command."""
    reasons: list[str] = []
    if not text or not text.strip():
        return reasons
    for label, rx in _UNSAFE_SEMANTIC:
        if rx.search(text):
            reasons.append(label)
    if not _DIFF_MARK.search(text):          # code diffs legitimately contain ';' and '|'
        body = text.strip()
        if body.endswith(";") and body.count(";") == 1:
            body = body[:-1]
        if _METACHARS.search(body):
            reasons.append("contains shell metacharacter chain")
    return reasons


def _neutralise(text: str) -> str:
    t = text.replace("&&", "[&&]").replace("||", "[||]").replace(";", "[;]").replace("$(", "[$](").replace("`", "'")
    t = re.sub(r"(?<!\[)\|(?!\])", "[|]", t)
    return _UNSAFE_PREFIX + t


# ---------------------------------------------------------------- target existence (read-only)
def _safe_path(ref: str) -> bool:
    return bool(ref) and ".." not in ref and not ref.startswith(("/", "\\")) and not re.search(r"[|;&`$<>\n\r]", ref) and len(ref) < 300


def _git_repos(run: Any) -> list[Any]:
    g = getattr(getattr(run, "adapters", None), "git", None)
    if isinstance(g, dict):
        return [g[k] for k in sorted(g)]
    return []


def _git_run(repo: Any, args: list[str]) -> str:
    try:
        if not repo.available():
            return ""
        out = repo.run(args)
        return out if isinstance(out, str) else ""
    except Exception:
        return ""


def _target_exists(kind: str, ref: str, ctx: _Ctx) -> bool:
    run, ref = ctx.run, (ref or "").strip()
    if len(ref) < 2 or len(ref) > 300 or re.search(r"[\n\r]", ref):
        return False
    low = ref.lower()
    adapters = getattr(run, "adapters", None)
    if kind == "commit":
        if not re.fullmatch(r"[0-9a-fA-F]{7,40}", ref):
            return False
        if any(t.startswith(low) or low.startswith(t) for t in ctx.git_hex()):
            return True
        for repo in _git_repos(run):
            out = _git_run(repo, ["rev-parse", "--verify", "--quiet", f"{low}^{{commit}}"]).strip().lower()
            if out and out.startswith(low):
                return True
        return False
    if kind in ("file", "config"):
        path = ref.split(":", 1)[-1] if re.match(r"^(?:code|config):", ref) else ref
        if _safe_path(path):
            for repo in _git_repos(run):
                out = _git_run(repo, ["ls-tree", "-r", "--name-only", "HEAD", "--", path])
                if path in [ln.strip() for ln in out.splitlines()]:
                    return True
        return path.lower() in ctx.haystack()
    if kind == "table":
        wh = getattr(adapters, "warehouse", None)
        try:
            cols = wh.columns(ref) if wh is not None else None
            if isinstance(cols, dict) and cols:
                return True
        except Exception:
            pass
        return low in ctx.haystack()
    if kind == "role":
        try:
            iam = adapters.cloud.iam()
            if isinstance(iam, (dict, list)) and low in json.dumps(iam, default=str).lower():
                return True
        except Exception:
            pass
        return low in ctx.haystack()
    if kind == "pipeline":
        try:
            tr = adapters.orchestrator.task_runs(task_id=ref, limit=1)
            if isinstance(tr, dict) and tr.get("task_runs"):
                return True
        except Exception:
            pass
        return low in ctx.haystack()
    return low in ctx.haystack()


# ---------------------------------------------------------------- risk / reversibility (rules)
def _compute_reversibility(steps: list[RemediationStep], rb_steps: list[str], declared: str, irreversible: set[str]) -> str:
    idx = _REV_ORDER.index(declared) if declared in _REV_ORDER else 0
    if any(s.action_class in irreversible for s in steps):
        idx = max(idx, 2)
    elif any(s.action_class == "rotate_credential" for s in steps):
        idx = max(idx, 1)
    if steps and not rb_steps:
        idx = max(idx, 1)
    return _REV_ORDER[idx]


def _compute_risk_tier(rec: Recommendation, ctx: _Ctx, rc_conf: float, n_down: int, unsafe: bool) -> tuple[str, list[str]]:
    if rec.kind != "remediation" or not rec.steps:
        return "low", ["non-remediation recommendation"]
    cfg = ctx.cfg
    high_cls = set(cfg["high_risk_action_classes"]) | _ALWAYS_HIGH
    why: list[str] = []
    classes = {s.action_class for s in rec.steps}
    if classes & high_cls:
        tier = 2
        why.append("high-risk action class: " + ", ".join(sorted(classes & high_cls)))
    elif classes & _MEDIUM_CLASSES:
        tier = 1
        why.append("change to a live system")
    else:
        tier = 0
        why.append("no change to a live system")
    for s in rec.steps:
        if s.target.kind == "role" or _SENSITIVE_TEXT.search(f"{s.title} {s.target.ref} {s.proposed_change}"):
            if tier < 2:
                tier = 2
                why.append("touches IAM / credentials / data backfill")
            break
    if rec.reversibility == "irreversible" and tier < 2:
        tier = 2
        why.append("irreversible")
    if n_down >= int(cfg["downstream_raise_two_at"]):
        tier += 2
        why.append(f"{n_down} downstream components (+2)")
    elif n_down >= int(cfg["downstream_raise_at"]):
        tier += 1
        why.append(f"{n_down} downstream components (+1)")
    if rc_conf < float(cfg["low_confidence_raise_below"]):
        tier += 1
        why.append(f"root-cause confidence {rc_conf:.2f} (+1)")
    if unsafe:
        tier += 1
        why.append("unsafe command text flagged (+1)")
    return LEVELS[min(tier, 3)], why


# ---------------------------------------------------------------- main
def verify_recommendation(draft: Recommendation, run) -> Recommendation:
    """Return a verified copy of `draft`. Never raises on a bad draft; never executes anything."""
    try:
        return _verify(draft, run)
    except Exception as e:  # last resort: fail closed to a read-only recommendation
        res = getattr(run, "verify_res", None)
        return Recommendation(
            incident_id=str(getattr(run, "incident_id", "") or ""), kind="investigate_further", abstained=True,
            summary="Recommendation could not be verified; no remediation is proposed.",
            missing_evidence=_dedupe(list(getattr(res, "missing_evidence", None) or [])),
            verifier_notes=[f"verifier error ({type(e).__name__}); draft discarded"], risk_tier="low")


def _verify(draft: Any, run: Any) -> Recommendation:
    ctx = _Ctx(run)
    cfg = ctx.cfg
    if not isinstance(draft, Recommendation):
        draft = Recommendation.model_validate(draft)

    # 1. text hygiene on the whole draft (injection first, then masking)
    data = _walk(draft.model_dump(), "", ctx, {"generated_by", "incident_id"})
    # proposed_change: the unsafe-command check runs on the ORIGINAL text so it can be neutralised instead of redacted
    unsafe_steps: set[int] = set()
    for i, s in enumerate(draft.steps):
        if i >= len(data["steps"]):
            break
        reasons = _is_unsafe_change(s.proposed_change)
        if reasons:
            unsafe_steps.add(i)
            data["steps"][i]["proposed_change"] = _neutralise(ctx.masker.mask_text(s.proposed_change))
            ctx.note(f"step {s.n} proposed_change flagged ({'; '.join(reasons)}); shown as text only, not executable")
    rec = Recommendation.model_validate(data)
    steps = list(rec.steps)
    unsafe_flags = {id(steps[i]) for i in unsafe_steps if i < len(steps)}

    res = getattr(run, "verify_res", None)
    verdict = getattr(res, "verdict", None)
    rc_conf = float(getattr(getattr(res, "root_cause", None), "confidence", 0.0) or 0.0)
    rc_conf = max(0.0, min(1.0, rc_conf))
    res_missing = [str(x) for x in (getattr(res, "missing_evidence", None) or [])]
    if not rec.incident_id:
        rec = rec.model_copy(update={"incident_id": str(getattr(run, "incident_id", "") or "")})

    # 2. evidence grounding
    def keep(ids: list[str], where: str) -> list[str]:
        good = _dedupe([i for i in ids if i in ctx.valid_ids])
        bad = [i for i in ids if i not in ctx.valid_ids]
        if bad:
            ctx.note(f"{where}: dropped unknown evidence ids {sorted(set(bad))}")
        return good

    for s in steps:
        s.evidence_ids = keep(s.evidence_ids, f"step {s.n}")
    for r in rec.risks:
        r.evidence_ids = keep(r.evidence_ids, f"risk {r.id or '?'}")
    rec.rollback.evidence_ids = keep(rec.rollback.evidence_ids, "rollback")
    rec.evidence_ids = keep(rec.evidence_ids, "recommendation")
    max_risks = int(_cfg_get(run, "recommend", "max_risks", 6))
    if len(rec.risks) > max_risks:
        ctx.note(f"risks truncated to {max_risks}")
        rec.risks = rec.risks[:max_risks]
    max_steps = int(_cfg_get(run, "recommend", "max_steps", 5))
    if len(steps) > max_steps:
        for s in steps[max_steps:]:
            ctx.reject(f"step {s.n}: {s.title}", f"exceeds recommend.max_steps={max_steps}")
        steps = steps[:max_steps]

    # 3. confidence gating
    min_conf = float(_cfg_get(run, "recommend", "min_root_cause_confidence", 0.55))
    kind = rec.kind
    gated = ""
    if res is None:
        gated, kind = "no verified diagnosis available", "investigate_further"
    elif verdict == "false_alarm":
        gated, kind = "diagnosis verdict is false_alarm", "close_false_alarm"
    elif verdict != "real_incident":
        gated, kind = f"diagnosis verdict is {verdict!r}, not real_incident", "investigate_further"
    elif rc_conf < min_conf:
        gated, kind = f"root-cause confidence {rc_conf:.2f} is below {min_conf:.2f}", "investigate_further"
    elif kind == "close_false_alarm":
        gated, kind = "draft closes the alert but the diagnosis is a real incident", "investigate_further"
    if gated:
        for s in steps:
            ctx.reject(f"step {s.n}: {s.title}", f"withheld: {gated}")
        if kind != rec.kind or steps:
            ctx.note(f"recommendation forced to {kind}: {gated}")
        steps = []
        rec.missing_evidence = _dedupe(rec.missing_evidence + res_missing)
        if not rec.missing_evidence and kind == "investigate_further":
            rec.missing_evidence = ["root-cause evidence sufficient to justify a change"]
    elif kind != "remediation":
        rec.missing_evidence = _dedupe(rec.missing_evidence + res_missing)

    downgrade_alts: list[Alternative] = []

    def downgrade(reason: str, miss: str) -> None:
        nonlocal kind, steps
        for s in steps:
            downgrade_alts.append(Alternative(description=ctx.clean(f"{s.title}: {s.description}")[:400],
                                              why_not=ctx.clean(f"Withheld by verifier: {reason}")))
        steps = []
        kind = "investigate_further"
        ctx.note(f"downgraded to investigate_further: {reason}")
        rec.missing_evidence = _dedupe(rec.missing_evidence + [miss])

    unverified_present = False
    if kind == "remediation":
        # every remediation step needs at least one valid evidence id
        if cfg["require_evidence_per_step"]:
            kept = []
            for s in steps:
                if s.evidence_ids:
                    kept.append(s)
                else:
                    ctx.reject(f"step {s.n}: {s.title}", "no valid evidence id supports this step")
            steps = kept
        if not steps:
            downgrade("no step is supported by retrieved evidence", "evidence supporting a concrete fix")
    if kind == "remediation" and cfg["require_rollback_per_step"]:
        if not [x for x in rec.rollback.steps if str(x).strip()]:
            downgrade("remediation has no rollback plan", "rollback plan for the proposed change")
    if kind == "remediation":
        for s in steps:
            s.target.exists_verified = False
        if cfg["verify_targets_exist"]:
            for s in steps:
                s.target.exists_verified = _target_exists(s.target.kind, s.target.ref, ctx)
                if not s.target.exists_verified:
                    ctx.note(f"step {s.n}: target {s.target.kind} {s.target.ref!r} could not be verified on the platform")
            if steps and not any(s.target.exists_verified for s in steps):
                downgrade("no step target could be verified to exist", "verifiable target (commit, file, table, role or task) for the change")
            else:
                unverified_present = any(not s.target.exists_verified for s in steps)
    # keep numbering and chain references consistent
    chain = {getattr(c, "step", None) for c in (getattr(res, "causal_chain", None) or [])}
    for n, s in enumerate(steps, 1):
        s.n = n
        if s.addresses_chain_step is not None and chain and s.addresses_chain_step not in chain:
            ctx.note(f"step {n}: addresses_chain_step {s.addresses_chain_step} is not in the causal chain; cleared")
            s.addresses_chain_step = None
    rec.steps = steps
    rec.kind = kind
    rec.abstained = kind != "remediation"

    # 4. validation queries
    # audit=None and the stats bump is reverted below: a rejected DRAFT query is not a write attempt on the platform,
    # so it must not inflate the Safety panel / read-only-violation counters. The rejection is kept in rejected_claims.
    guard = SqlGuard(audit=None)
    max_q = int(cfg["max_validation_queries"])
    nq = 0
    for phase, checks in (("pre", rec.validation.pre_checks), ("post", rec.validation.post_checks)):
        for j, c in enumerate(checks, 1):
            c.phase = phase  # type: ignore[assignment]
            if not c.id:
                c.id = f"{phase}_{j}"
            if c.query is None or not str(c.query).strip():
                c.query = None
                continue
            try:
                guard.check(c.query)
                ok, why = True, ""
            except Exception as e:
                if isinstance(e, WriteBlocked):
                    STATS.inc("writes_blocked", -1)   # see note above
                ok, why = False, str(e)
            if ok and nq >= max_q:
                ok, why = False, f"exceeds rec_verifier.max_validation_queries={max_q}"
            if ok:
                nq += 1
                c.query_guard_ok = True
            else:
                ctx.reject(f"validation query {c.id}: {c.query[:160]}", f"rejected by SQL guard: {why}")
                c.query, c.query_guard_ok = None, False
                if c.kind == "sql":
                    c.kind = "manual"
    if kind == "remediation":
        if not rec.validation.post_checks:
            rec.validation.post_checks.append(_generic_post_check(run, rec, ctx))
            ctx.note("added generic post-change check tied to the alert metric")
        if not rec.validation.success_criteria:
            rec.validation.success_criteria = [ctx.clean(
                f"The alert condition ({getattr(getattr(run, 'alert', None), 'check', '') or 'original alert'}) is resolved within the observation window")]

    # 5. computed facts
    lin = getattr(run, "lineage", None) or {}
    up = _names(lin.get("upstream")) if isinstance(lin, dict) else []
    down = _names(lin.get("downstream")) if isinstance(lin, dict) else []
    rec.impact.upstream = [ctx.clean(x) for x in up]
    rec.impact.downstream = [ctx.clean(x) for x in down]
    rec.impact.affected_components = [ctx.clean(x) for x in _dedupe([str(x) for x in (getattr(res, "affected_components", None) or [])])]
    cited = sorted({i for s in steps for i in s.evidence_ids} | set(rec.rollback.evidence_ids))
    rec.impact.computed_from = _dedupe(["lineage", "diagnosis.affected_components"] + cited)
    rec.evidence_ids = _dedupe(sorted(set(rec.evidence_ids) | set(cited) | {i for r in rec.risks for i in r.evidence_ids}))

    irreversible = set(cfg["irreversible_action_classes"])
    rb_steps = [x for x in rec.rollback.steps if str(x).strip()]
    rec.reversibility = _compute_reversibility(steps, rb_steps, rec.rollback.reversibility, irreversible)  # type: ignore[assignment]
    rec.rollback.reversibility = rec.reversibility
    unsafe = any(id(s) in unsafe_flags for s in steps)
    tier, why = _compute_risk_tier(rec, ctx, rc_conf, len(down), unsafe)
    rec.risk_tier = tier  # type: ignore[assignment]
    ctx.note("risk tier computed: " + tier + " (" + "; ".join(why) + ")")

    # 6. confidence
    conf = rc_conf
    if kind == "remediation" and unverified_present:
        conf = min(conf, float(cfg["confidence_cap_unverified_target"]))
        ctx.note(f"confidence capped at {cfg['confidence_cap_unverified_target']} because a step target is unverified")
    rec.confidence = round(max(0.0, min(1.0, conf)), 3)

    rec.alternatives = [*rec.alternatives, *downgrade_alts]
    rec.verifier_notes = _dedupe([*rec.verifier_notes, *ctx.notes])
    rec.rejected_claims = [*rec.rejected_claims, *ctx.rejected]
    return rec


def _generic_post_check(run: Any, rec: Recommendation, ctx: _Ctx) -> ValidationCheck:
    alert = getattr(run, "alert", None)
    check = str(getattr(alert, "check", "") or "")
    labels = getattr(alert, "labels", None) or {}
    c2m = _cfg_get(run, "triage", "check_to_metric", {}) or {}
    metric = c2m.get(check) or (labels.get("metric") if isinstance(labels, dict) else None)
    comp = ""
    if isinstance(labels, dict):
        comp = str(labels.get("table") or labels.get("task") or labels.get("task_id") or labels.get("component") or labels.get("service") or "")
    comp = comp or str(getattr(getattr(getattr(run, "verify_res", None), "root_cause", None), "component", "") or "")
    where = f" for {comp}" if comp else ""
    window = rec.validation.observation_window_minutes
    if metric:
        return ValidationCheck(id="post_alert_metric", phase="post", kind="metric",
                               description=ctx.clean(f"Confirm the '{metric}' metric{where} is back within its baseline after the change"),
                               success_criterion=f"'{metric}' stays within baseline for {window} minutes")
    return ValidationCheck(id="post_alert_check", phase="post", kind="manual",
                           description=ctx.clean(f"Confirm the original alert condition ('{check or 'alert'}'){where} no longer fires"),
                           success_criterion=f"No re-fire of the alert for {window} minutes")
