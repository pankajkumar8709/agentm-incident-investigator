"""Offline replay: re-run the CURRENT verifier on the evidence and diagnose draft saved by an earlier evaluation run.

For every ``eval/results/<run_id>/agent_runs/<incident>/`` the saved evidence files, the saved diagnose draft
(``llm/*_diagnose.json`` response, last one) and the recorded triage/hypothesis/assessment trail are reloaded, the domain
reconciliation and ``verify()`` are executed with today's code, and verdict, domain, confidence and caps are compared with
what the run recorded in ``per_incident.jsonl``. No LLM, no network, nothing is written.

Scope: only deterministic stages are replayed (digest/shrink, signature hints, reconcile_domain, verify). Component and
semantic correctness (judge) cannot change offline and are not re-scored. An incident "flips to wrong" when its recorded
verdict AND domain matched the truth and the replayed ones no longer do (this includes every incident recorded as fully
correct); it "flips to right" in the opposite case. Exit status is 1 when any incident flips to wrong.
Approximations: ``budget_exhausted`` and ``can_retry`` are False, playbook key evidence is not passed, and the triage class
is read from the triage response (the run may have adjusted it afterwards).
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Optional

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from agent.config import load_config  # noqa: E402
from agent.digest import digest as make_digest  # noqa: E402
from agent.llm.outputs import DiagnoseOut  # noqa: E402
from agent.nodes import _domain_signals  # noqa: E402
from agent.origin import reconcile_domain  # noqa: E402
from agent.playbooks import PlaybookRegistry  # noqa: E402
from agent.run import family_of  # noqa: E402
from agent.safety.injection import sanitize_obj  # noqa: E402
from agent.schemas import Evidence, Hypothesis  # noqa: E402
from agent.timeutil import parse_ts  # noqa: E402
from agent.tools.registry import shrink  # noqa: E402
from agent.verifier import verify  # noqa: E402

_HINT_HEAD = "DERIVED FINDINGS (computed from retrieved tool data"


def _hints_from_prompt(p: Path) -> list[str]:
    """The trusted 'DERIVED FINDINGS' lines the diagnose prompt showed (run.hints is not persisted anywhere else)."""
    out: list[str] = []
    for m in _read_json(p).get("prompt") or []:
        text = str(m.get("content", "")) if isinstance(m, dict) else ""
        if _HINT_HEAD not in text:
            continue
        for ln in text.split(_HINT_HEAD, 1)[1].split("\n")[1:]:
            if ln.startswith("- "):
                out.append(ln[2:].strip())
            elif out and not ln.strip():
                break
    return out


def _read_json(p: Path) -> Any:
    return json.loads(p.read_text(encoding="utf-8"))


def _response(p: Path) -> Any:
    r = _read_json(p).get("response")
    return json.loads(r) if isinstance(r, str) else r


def _load_hyps(trace: Path) -> dict[str, Hypothesis]:
    hyps: dict[str, Hypothesis] = {}
    for line in trace.read_text(encoding="utf-8").splitlines():
        try:
            r = json.loads(line)
        except json.JSONDecodeError:
            continue
        if r.get("kind") == "event" and r.get("type") == "hypothesis_updated":
            p = r.get("payload") or {}
            if p.get("id"):
                hyps[p["id"]] = Hypothesis(id=p["id"], statement=p.get("statement", ""), status=p.get("status", "open"), confidence=float(p.get("confidence") or 0))
    return hyps


def _replay_one(run_dir: Path, cfg: dict, playbooks: PlaybookRegistry) -> Optional[dict]:
    diag_files = sorted((run_dir / "llm").glob("*_diagnose.json"))
    if not diag_files or not (run_dir / "diagnosis.json").exists() or not (run_dir / "trace.jsonl").exists():
        return None
    diagnosis = _read_json(run_dir / "diagnosis.json")
    draft = DiagnoseOut.model_validate(_response(diag_files[-1]))
    evidence = [Evidence(**e) for e in diagnosis["evidence"]]
    repl = cfg.get("safety", {}).get("injection_replacement", "[REDACTED: instruction-like text removed]")
    ev_meta: dict[str, dict] = {}
    for e in evidence:
        raw = _read_json(run_dir / e.raw_ref)
        data, _ = shrink(sanitize_obj(raw.get("data"), repl)[0], cfg["evidence"].get("data_max_chars", 6000))   # current truncation
        ev_meta[e.id] = {"ok": raw.get("ok", True), "family": family_of(e.source), "strength": None, "event_ts": None, "note": "",
                         "digest": make_digest(e.tool, data, e.summary, cfg["evidence"].get("digest_chars", 520))}
    for f in sorted((run_dir / "llm").glob("*.json")):          # assessments: strength and timestamps the planner attached
        resp = _response(f)
        for a in (resp.get("assessments") or []) if isinstance(resp, dict) else []:
            m = ev_meta.get(a.get("evidence_id"))
            if m is None:
                continue
            m["strength"] = a.get("strength") if a.get("strength") in ("direct", "circumstantial", "weak") else "circumstantial"
            ts = a.get("event_ts")
            if ts and parse_ts(ts) and str(ts).replace(" ", "T")[:16] in (run_dir / next(x.raw_ref for x in evidence if x.id == a["evidence_id"])).read_text(encoding="utf-8"):
                m["event_ts"] = ts
    triage_f = sorted((run_dir / "llm").glob("*_triage.json"))
    triage = _response(triage_f[0]) if triage_f else {}
    triage = triage if isinstance(triage, dict) else {}
    hints = _hints_from_prompt(diag_files[-1])
    classes = set(playbooks.classes())
    reclassified = ""
    if draft.verdict == "real_incident":
        cited_ids = {i for c in draft.causal_chain for i in c.evidence_ids}
        data_of = {e.id: _read_json(run_dir / e.raw_ref).get("data") for e in evidence}
        new_dom, why = reconcile_domain(draft.domain, [(e.tool, data_of[e.id]) for e in evidence if e.id in cited_ids], hints,
                                        [(e.tool, data_of[e.id]) for e in evidence])
        if why and new_dom != draft.domain and new_dom in classes:
            draft.domain, reclassified = new_dom, why
    run = SimpleNamespace(evidence=evidence, ev_meta=ev_meta, playbooks=playbooks, triage=triage, domain_reclassified=reclassified)
    signals = _domain_signals(run)
    alert_ts = next((_read_json(run_dir / e.raw_ref).get("data", {}).get("alert", {}).get("ts", "") for e in evidence if e.tool == "get_alert_context"), "")
    res = verify(draft, evidence, ev_meta, _load_hyps(run_dir / "trace.jsonl"), cfg, run_dir, alert_ts, triage, False, False, None, classes, signals)
    return {"verdict": res.verdict, "domain": res.domain, "confidence": res.confidence, "caps": list(res.breakdown.get("caps_applied", []))}


def replay_run(run_id: str, results_root: Optional[Path] = None) -> list[dict]:
    """One row per incident: recorded values, replayed values, truth and flip flags."""
    root = (results_root or Path(__file__).parent / "results") / run_id
    cfg = load_config()
    playbooks = PlaybookRegistry()
    rows = [json.loads(x) for x in (root / "per_incident.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
    out = []
    for r in rows:
        fid = r.get("fault_id", "")
        run_dir = root / "agent_runs" / f"eval_{fid}"
        truth = r.get("truth") or {}
        rec_caps = list((r.get("confidence_breakdown") or {}).get("caps_applied", []))
        item = {"fault_id": fid, "truth_verdict": truth.get("expected_verdict"), "truth_domain": truth.get("failure_class"),
                "before": {"verdict": r.get("verdict"), "domain": r.get("domain"), "confidence": r.get("confidence"), "caps": rec_caps},
                "recorded_correct": bool((r.get("scores") or {}).get("correct")), "after": None, "skipped": ""}
        try:
            item["after"] = _replay_one(run_dir, cfg, playbooks) if run_dir.exists() else None
        except Exception as e:  # a broken saved run must not hide the others
            item["skipped"] = f"{type(e).__name__}: {str(e)[:120]}"
        if item["after"] is None and not item["skipped"]:
            item["skipped"] = "no saved diagnose draft"
        a = item["after"]
        item["verdict_ok_after"] = bool(a) and a["verdict"] == item["truth_verdict"]
        item["domain_ok_after"] = bool(a) and a["domain"] == item["truth_domain"]
        item["verdict_ok_before"] = r.get("verdict") == item["truth_verdict"]
        item["domain_ok_before"] = r.get("domain") == item["truth_domain"]
        both_before = item["verdict_ok_before"] and item["domain_ok_before"]
        both_after = item["verdict_ok_after"] and item["domain_ok_after"]
        item["flip_to_wrong"] = bool(a) and both_before and not both_after
        item["flip_to_right"] = bool(a) and not both_before and both_after
        out.append(item)
    return out


def format_table(rows: list[dict]) -> str:
    def cap_names(caps: list[str]) -> set[str]:
        return {re.split(r"[<>=:-]", c, maxsplit=1)[0].strip() for c in caps}

    lines = [f"{'incident':<28} {'truth':<34} {'before (verdict/domain/conf)':<46} {'after (verdict/domain/conf)':<46} flip  caps added / removed"]
    for r in rows:
        b, a = r["before"], r["after"]
        if not a:
            lines.append(f"{r['fault_id']:<28} {str(r['truth_verdict']) + '/' + str(r['truth_domain']):<34} {'-':<46} {'skipped: ' + r['skipped']:<46}")
            continue
        flip = "WRONG" if r["flip_to_wrong"] else ("right" if r["flip_to_right"] else "")
        added = sorted(cap_names(a["caps"]) - cap_names(b["caps"]))
        removed = sorted(cap_names(b["caps"]) - cap_names(a["caps"]))
        lines.append(f"{r['fault_id']:<28} {str(r['truth_verdict']) + '/' + str(r['truth_domain']):<34} "
                     f"{str(b['verdict']) + '/' + str(b['domain']) + '/' + str(b['confidence']):<46} "
                     f"{a['verdict'] + '/' + a['domain'] + '/' + str(a['confidence']):<46} {flip:<5} +{added} -{removed}")
    done = [r for r in rows if r["after"]]
    lines.append(f"replayed {len(done)}/{len(rows)}; recorded fully correct {sum(r['recorded_correct'] for r in done)}; "
                 f"verdict ok {sum(r['verdict_ok_before'] for r in done)} -> {sum(r['verdict_ok_after'] for r in done)}; "
                 f"domain ok {sum(r['domain_ok_before'] for r in done)} -> {sum(r['domain_ok_after'] for r in done)}; "
                 f"flips to wrong {sum(r['flip_to_wrong'] for r in done)}; flips to right {sum(r['flip_to_right'] for r in done)}; "
                 f"mean confidence {_mean([r['before']['confidence'] for r in done]):.2f} -> {_mean([r['after']['confidence'] for r in done]):.2f}")
    return "\n".join(lines)


def _mean(xs: list) -> float:
    xs = [float(x) for x in xs if x is not None]
    return sum(xs) / len(xs) if xs else 0.0


def cmd_replay(a) -> int:
    rows = replay_run(a.run_id, Path(a.out).resolve())
    print(format_table(rows))
    return 1 if any(r["flip_to_wrong"] for r in rows) else 0
