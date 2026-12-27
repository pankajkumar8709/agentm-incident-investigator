"""Compact, deterministic digests of tool results for LLM prompts (token efficiency).

A digest keeps what discriminates (error text, commit subjects/files/dates, changed diff lines, denied audit events,
states) and drops bulk rows. It is built from already masked and injection-sanitised data, never from raw platform text.
"""
from __future__ import annotations

import re
from typing import Any


def _s(v: Any, n: int) -> str:
    t = re.sub(r"\s+", " ", v if isinstance(v, str) else str(v)).strip()
    return t if len(t) <= n else t[: n - 1] + "~"


def changed_lines(diff: str, n: int = 8, width: int = 130) -> list[str]:
    out = [ln for ln in (diff or "").splitlines() if re.match(r"^[+-](?![+-]{2} )", ln) and ln[1:].strip()]
    return [_s(ln, width) for ln in out[:n]]


def _files(c: dict) -> str:
    fs = [re.sub(r"^[A-Z]\t", "", f).strip() for f in c.get("files", [])[:3]]
    return ",".join(fs)


def hidden_failures(d: Any) -> int:
    """Failing runs that state_counts reports but the (possibly truncated) task_runs list no longer contains."""
    counts = d.get("state_counts") if isinstance(d, dict) else None
    if not isinstance(counts, dict):
        return 0
    total = sum(int(v) for k, v in counts.items() if k in ("failed", "upstream_failed") and isinstance(v, (int, float)))
    shown = sum(1 for r in d.get("task_runs", []) if isinstance(r, dict) and r.get("state") in ("failed", "upstream_failed"))
    return max(0, total - shown)


def digest(tool: str, data: Any, summary: str, cap: int = 520) -> str:
    try:
        text = _digest(tool, data, summary)
    except Exception:
        text = summary
    return _s(text, cap)


def _digest(tool: str, d: Any, summary: str) -> str:
    if not isinstance(d, dict):
        return summary
    if tool == "get_pipeline_runs":
        bad = [r for r in d.get("task_runs", []) if r.get("state") not in ("success", "running", "skipped")]
        bad.sort(key=lambda r: str(r.get("started_at")), reverse=True)            # most recent first
        bad.sort(key=lambda r: r.get("state") != "failed")
        hidden = hidden_failures(d)
        note = f"; {hidden} failing run(s) not shown (list truncated, see stored evidence)" if hidden else ""
        if bad:
            return f"states={d.get('state_counts')}; " + " | ".join(
                f"{r.get('task_id')}={r.get('state')} start={r.get('started_at')} err={_s(r.get('error') or '', 150)}" for r in bad[:4]) + note
        return f"states={d.get('state_counts')}; " + (note.lstrip("; ") if hidden else "no failing task_runs")
    if tool == "query_logs":
        rows = d.get("rows", [])
        seen, parts = set(), []
        for r in sorted(rows, key=lambda x: x.get("ts", "")):
            core = re.sub(r"^\[[^\]]*\]\s*\{[^}]*\}\s*(?:ERROR|WARN\w*) - (?:Task failed with exception: )?", "", str(r.get("message", "")))
            k = (r.get("task_id"), _s(core, 45))
            if k in seen:
                continue
            seen.add(k)
            parts.append(f"{r.get('ts', '')[:19]} {r.get('level')} {r.get('component')}/{r.get('task_id')}: {_s(r.get('message', ''), 150)}")
            if len(parts) >= 3:
                break
        return f"{d.get('matched', 0)} lines {d.get('by_level')}; " + " | ".join(parts) if parts else summary
    if tool in ("git_log", "get_config_history"):
        cs = d.get("commits", [])
        return f"{len(cs)} commits: " + " | ".join(
            f"{c.get('sha', '')[:8]} {c.get('date', '')[:19]} {_s(c.get('author', ''), 18)}: {_s(c.get('subject', ''), 70)} [{_files(c)}]"
            for c in cs[:6])
    if tool == "git_diff":
        head = re.search(r"Subject: (.*)", d.get("diff", ""))
        files = re.findall(r"^diff --git a/(\S+)", d.get("diff", ""), re.M)
        return (f"commit {str(d.get('commit'))[:8]} {_s(head.group(1), 60) if head else ''} files={files[:3]}; changed: "
                + " || ".join(changed_lines(d.get("diff", ""))))
    if tool == "get_iam_events":
        ev = d.get("events", [])
        bad = [e for e in ev if str(e.get("status", "OK")).upper() != "OK"]
        pick = bad[:3] or [e for e in ev if re.search(r"iam|policy|role|binding|grant|revoke", str(e.get("method", "")), re.I)][:3]
        st = d.get("iam_state") if isinstance(d.get("iam_state"), dict) else {}
        extra = []
        for e in bad[:1]:   # who is denied, what they hold now, and which role would grant the denied method
            who = str(e.get("principal"))
            held = next((v.get("roles") for k, v in (st.get("service_accounts") or {}).items() if k == who and isinstance(v, dict)), None)
            granting = [r for r, perms in (st.get("roles") or {}).items() if isinstance(perms, list) and e.get("method") in perms]
            extra.append(f"first denied {str(e.get('ts', ''))[:19]}; {who} currently holds {held}; roles granting {e.get('method')}: {granting}")
        gaps = d.get("permission_gaps") or []
        lead = ("GAP: " + "; ".join(gaps) + "; ") if gaps else ""
        return f"{d.get('matched', 0)} events {d.get('status_counts')}; " + lead + " | ".join(
            f"{e.get('ts', '')[:19]} {e.get('principal')} {e.get('method')} {e.get('resource')} {e.get('status')}" for e in pick) + \
            ("; " + "; ".join(extra) if extra else "")
    if tool == "get_service_status":
        st = d.get("service_status") if isinstance(d.get("service_status"), dict) else {}
        svcs = st.get("services", st) if isinstance(st, dict) else {}
        if isinstance(svcs, dict) and svcs:
            parts = []
            for k, v in svcs.items():
                if isinstance(v, dict):
                    hist = [h for h in v.get("history", []) if str(h.get("status", "OK")).upper() != "OK"]
                    parts.append(f"{k}={v.get('status')}" + (f" since {str(v.get('since', ''))[:19]} {_s(v.get('message', ''), 60)}" if str(v.get("status", "OK")).upper() != "OK" else "")
                                 + (f" past non-OK {[(str(h.get('ts'))[:19], h.get('status')) for h in hist[:2]]}" if hist else ""))
            q = d.get("quotas") or []
            vals = [float(v) for r in q if isinstance(r, dict) for k, v in r.items()
                    if re.search(r"pct|percent|used", str(k), re.I) and isinstance(v, (int, float))]
            return "services: " + ", ".join(parts[:6]) + f"; {len(q)} usage samples" + (f", peak {max(vals):g}% of limit" if vals else "")
        return _s(summary, 300)
    if tool == "get_lineage":
        return f"{d.get('node')}: upstream={d.get('upstream', [])[:8]} downstream={d.get('downstream', [])[:8]}"
    if tool == "search_tickets":
        ts = d.get("tickets", [])
        return f"{len(ts)} tickets: " + " | ".join(f"{t.get('ts', '')[:10]} {_s(t.get('title', ''), 50)}: {_s(t.get('body', ''), 110)}" for t in ts[:3])
    if tool == "profile_column":
        defn = (d.get("definition") or {}).get("files") or []
        t0 = [x for x in (d.get("definition") or {}).get("tests", []) if x.get("kind")][:3]
        return _s(summary, 430) + (f"; test defined in {defn[0]}: " + ",".join(x["kind"] for x in t0) if defn else "; no test definition found in repos/code")
    if tool == "search_past_incidents":
        return _s(summary, 300)
    if tool == "schema_diff":
        fs = d.get("contract_violations", [])
        if not fs:
            return _s(summary, 300)
        return " | ".join(f"{f['file']} reads {f['table']} (aliases {f.get('alias_map')}) missing {f['missing_in_table']} "
                          f"renames? {f.get('probable_renames')}" for f in fs[:3])
    return _s(summary, 360)
