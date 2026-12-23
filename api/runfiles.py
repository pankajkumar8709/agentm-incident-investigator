"""Readers for runs/<incident_id>/ artifacts plus the /safety/stats aggregation."""
from __future__ import annotations

import json
from pathlib import Path

from .errors import ApiError
from .settings import ID_RE


def run_dir(runs_dir: Path, incident_id: str) -> Path:
    if not ID_RE.match(incident_id):
        raise ApiError(422, "invalid_id", "Invalid incident id.")
    d = runs_dir / incident_id
    if not d.is_dir():
        raise ApiError(404, "incident_not_found", f"No incident {incident_id}.")
    return d


def read_json_file(p: Path, what: str, incident_id: str, in_progress: bool):
    if not p.exists():
        if in_progress:
            raise ApiError(409, "run_in_progress", f"{what} for {incident_id} is not ready yet.")
        raise ApiError(404, "artifact_not_found", f"{what} not found for {incident_id}.")
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except ValueError:
        raise ApiError(409 if in_progress else 500, "artifact_unreadable", f"{what} could not be read.")


def read_jsonl(p: Path) -> list[dict]:
    out = []
    if p.exists():
        for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
            try:
                out.append(json.loads(line))
            except ValueError:
                continue
    return out


def safety_stats(runs_dir: Path) -> dict:
    """Aggregate over all runs. Finished runs: usage.json counters. Unfinished: derived from audit.jsonl."""
    tot = {"tool_calls": 0, "writes_blocked": 0, "secrets_masked": 0, "injections_flagged": 0}
    if not runs_dir.is_dir():
        return tot
    for d in runs_dir.iterdir():
        if not d.is_dir() or d.name.startswith("."):
            continue
        u = d / "usage.json"
        try:
            usage = json.loads(u.read_text(encoding="utf-8")) if u.exists() else None
        except ValueError:
            usage = None
        if usage:
            tc = usage.get("tool_calls")
            tot["tool_calls"] += int(tc.get("total", 0) if isinstance(tc, dict) else tc or 0)
            tot["writes_blocked"] += int(usage.get("writes_blocked", 0) or 0)
            sm = usage.get("secrets_masked", 0)
            tot["secrets_masked"] += int(sum(sm.values()) if isinstance(sm, dict) else sm or 0)
            tot["injections_flagged"] += int(usage.get("injections_flagged", 0) or 0)
        else:
            for a in read_jsonl(d / "audit.jsonl"):
                if a.get("event") == "tool_call":
                    tot["tool_calls"] += 1
                if a.get("event") == "write_blocked":
                    tot["writes_blocked"] += 1
    return tot


SNIPPET_MAX = 4000


def read_evidence(evidence_dir: Path, evidence_id: str) -> dict:
    """Masked raw tool output for one evidence item. The agent stores it masked; masking is applied again defensively."""
    p = evidence_dir / f"{evidence_id}.json"
    if not p.is_file():
        raise ApiError(404, "evidence_not_found", f"No evidence {evidence_id}.")
    try:
        rec = json.loads(p.read_text(encoding="utf-8"))
    except ValueError:
        raise ApiError(500, "artifact_unreadable", "Evidence could not be read.")
    try:
        from agent.safety.masking import mask
        rec = mask(rec)
    except Exception:  # noqa: BLE001 - masking unavailable: serve the stored (already masked) record
        pass
    data = rec.get("data")
    text = json.dumps(data, ensure_ascii=False, indent=2, default=str) if data is not None else str(rec.get("summary", ""))
    return {"evidence_id": evidence_id, "tool": rec.get("tool"), "source": rec.get("source"),
            "retrieved_at": rec.get("retrieved_at"), "ok": rec.get("ok"), "args": rec.get("args"),
            "summary": rec.get("summary"), "snippet": text[:SNIPPET_MAX], "truncated": len(text) > SNIPPET_MAX}
