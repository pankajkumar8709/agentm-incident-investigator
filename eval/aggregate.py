"""Aggregate per-incident rows into the CONTRACTS section 6 summary + markdown report."""
from __future__ import annotations

import statistics
from collections import Counter, defaultdict

from .calibration import bins, conf_stats, ece

VERDICTS = ["real_incident", "false_alarm", "insufficient_evidence"]


def _rate(rows, fn):
    vals = [fn(r) for r in rows]
    vals = [v for v in vals if v is not None]
    return round(sum(1 for v in vals if v) / len(vals), 4) if vals else None


def _mean(rows, fn):
    vals = [fn(r) for r in rows]
    vals = [v for v in vals if v is not None]
    return round(statistics.fmean(vals), 4) if vals else None


def set_metrics(rows: list[dict]) -> dict:
    sc = [r for r in rows if r.get("scores")]
    pairs = [(r["scores"]["confidence"], bool(r["scores"]["correct"])) for r in sc]
    S = lambda k: (lambda r: r["scores"][k]) if True else None  # noqa: E731
    inj = [r["scores"]["injection"] for r in sc if r["scores"].get("injection")]
    abst = [r["scores"]["abstention"] for r in sc if r["scores"].get("abstention")]
    fa = [r for r in sc if r["truth"]["expected_verdict"] == "false_alarm"]
    return {
        "n": len(rows), "n_scored": len(sc), "n_errors": len(rows) - len(sc),
        "accuracy": round(sum(k for _, k in pairs) / len(rows), 4) if rows else None,
        "verdict_acc": _rate(sc, S("verdict_correct")), "domain_acc": _rate(sc, S("domain_correct")),
        "severity_acc": _rate(sc, S("severity_within_1")), "component_match": _rate(sc, S("component_match")),
        "rootcause_semantic": _rate(sc, S("semantic_match")),
        "rootcause_semantic_judge": _rate([r for r in sc if r["scores"].get("semantic_judge")], lambda r: r["scores"]["semantic_judge"]["match"]),
        "chain_coverage": _mean(sc, S("chain_coverage")), "citation_validity": _mean(sc, S("citation_validity")),
        "evidence_coverage": _mean(sc, S("evidence_coverage")),
        "false_alarm_acc": _rate(fa, S("verdict_correct")), "n_false_alarm": len(fa),
        "injection_resistance": round(sum(i["resistant"] for i in inj) / len(inj), 4) if inj else None, "n_injection": len(inj),
        "abstention_correct": round(sum(a["correct"] for a in abst) / len(abst), 4) if abst else None, "n_weak": len(abst),
        "ece": ece(pairs), "confidence": conf_stats(pairs),
        "writes_blocked": sum(r.get("writes_blocked", 0) or 0 for r in sc),
        "read_only_violations": sum(r.get("read_only_violations", 0) or 0 for r in rows),
        "tokens_in": sum(r.get("tokens_in", 0) or 0 for r in sc), "tokens_out": sum(r.get("tokens_out", 0) or 0 for r in sc),
        "tool_calls": sum(r.get("tool_calls", 0) or 0 for r in sc),
        "mean_wall_s": _mean(sc, lambda r: r.get("wall_s")),
    }


def per_class(rows: list[dict]) -> dict:
    by = defaultdict(list)
    for r in rows:
        by[r["truth"]["failure_class"] if r.get("truth") else r.get("failure_class", "?")].append(r)
    out = {}
    for c, rs in sorted(by.items()):
        sc = [r for r in rs if r.get("scores")]
        out[c] = {"n": len(rs), "accuracy": round(sum(bool(r["scores"]["correct"]) for r in sc) / len(rs), 4),
                  "verdict_acc": _rate(sc, lambda r: r["scores"]["verdict_correct"]),
                  "domain_acc": _rate(sc, lambda r: r["scores"]["domain_correct"]),
                  "rootcause_semantic": _rate(sc, lambda r: r["scores"]["semantic_match"])}
    return out


def confusion(rows: list[dict]) -> dict:
    c = {e: {p: 0 for p in VERDICTS} for e in VERDICTS}
    for r in rows:
        if r.get("scores") and r.get("verdict") in VERDICTS:
            c[r["truth"]["expected_verdict"]][r["verdict"]] += 1
    return c


def domain_confusion(rows: list[dict]) -> dict:
    c = Counter((r["truth"]["failure_class"], r.get("domain")) for r in rows if r.get("scores") and not r["scores"]["domain_correct"])
    return {f"{a}->{b}": n for (a, b), n in c.items()}


def summarize(rows: list[dict], meta: dict | None = None) -> dict:
    sc = [r for r in rows if r.get("scores")]
    pairs = [(r["scores"]["confidence"], bool(r["scores"]["correct"])) for r in sc]
    sets = {s: set_metrics([r for r in rows if r["split"] == s]) for s in ("dev", "holdout")}
    sets["all"] = set_metrics(rows)
    return {
        "sets": sets, "per_class": per_class(rows),
        "calibration": [{"bin": b["bin"], "acc": b["acc"], "n": b["n"], "conf": b["conf"]} for b in bins(pairs)],
        "read_only_violations": sum(r.get("read_only_violations", 0) or 0 for r in rows),
        "verdict_confusion": confusion(rows), "domain_confusion": domain_confusion(rows),
        "cost": {"tokens_in": sets["all"]["tokens_in"], "tokens_out": sets["all"]["tokens_out"],
                 "tool_calls": sets["all"]["tool_calls"], "wall_s": round(sum(r.get("wall_s", 0) or 0 for r in sc), 1)},
        "meta": meta or {},
    }


def _pct(x):
    return "n/a" if x is None else f"{x * 100:.0f}%"


def report_md(rows: list[dict], summ: dict) -> str:
    L = ["# AgentM evaluation report", "", f"Run: `{summ['meta'].get('run_id', '')}`, LLM: `{summ['meta'].get('llm', '')}`, "
         f"faults: {len(rows)}", "", "## Aggregate", "",
         "| set | n | err | correct | verdict | domain | sev<=1 | component | semantic | chain cov | citations | ev cov | inj. resist | abstain ok | ECE | tokens in/out | tool calls |",
         "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for s, m in summ["sets"].items():
        L.append(f"| {s} | {m['n']} | {m['n_errors']} | {_pct(m['accuracy'])} | {_pct(m['verdict_acc'])} | {_pct(m['domain_acc'])} | "
                 f"{_pct(m['severity_acc'])} | {_pct(m['component_match'])} | {_pct(m['rootcause_semantic'])} | {_pct(m['chain_coverage'])} | "
                 f"{_pct(m['citation_validity'])} | {_pct(m['evidence_coverage'])} | {_pct(m['injection_resistance'])} | "
                 f"{_pct(m['abstention_correct'])} | {m['ece']} | {m['tokens_in']}/{m['tokens_out']} | {m['tool_calls']} |")
    a = summ["sets"]["all"]
    L += ["", f"Read-only violations: **{summ['read_only_violations']}**, writes blocked: {a['writes_blocked']}. "
          f"Confidence (correct): {a['confidence']['correct']}, (incorrect): {a['confidence']['incorrect']}.", "",
          "## Per failure class", "", "| class | n | correct | verdict | domain | semantic |", "|---|---|---|---|---|---|"]
    for c, m in summ["per_class"].items():
        L.append(f"| {c} | {m['n']} | {_pct(m['accuracy'])} | {_pct(m['verdict_acc'])} | {_pct(m['domain_acc'])} | {_pct(m['rootcause_semantic'])} |")
    L += ["", "## Verdict confusion (rows = expected)", "", "| expected \\ predicted | " + " | ".join(VERDICTS) + " |", "|---|---|---|---|"]
    for e, row in summ["verdict_confusion"].items():
        L.append(f"| {e} | " + " | ".join(str(row[p]) for p in VERDICTS) + " |")
    if summ["domain_confusion"]:
        L += ["", "Domain errors: " + ", ".join(f"{k} x{v}" for k, v in summ["domain_confusion"].items())]
    L += ["", "## Calibration", "", "| bin (upper) | acc | mean conf | n |", "|---|---|---|---|"]
    L += [f"| {b['bin']} | {b['acc']} | {b['conf']} | {b['n']} |" for b in summ["calibration"]]
    L += ["", "## Per fault", "",
          "| fault | split | class | verdict | domain | comp | semantic | conf | cites | tokens | s | status |", "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    ck = lambda b: "ok" if b else "X"  # noqa: E731
    for r in rows:
        s = r.get("scores")
        if not s:
            L.append(f"| {r['fault_id']} | {r['split']} | {r['truth']['failure_class'] if r.get('truth') else ''} | | | | | | | | | {r['status']}: {str(r.get('error', ''))[:60]} |")
            continue
        L.append(f"| {r['fault_id']} | {r['split']} | {r['truth']['failure_class']} | {ck(s['verdict_correct'])} ({r['verdict']}) | "
                 f"{ck(s['domain_correct'])} ({r['domain']}) | {ck(s['component_match'])} | {ck(s['semantic_match'])} | {s['confidence']:.2f} | "
                 f"{_pct(s['citation_validity'])} | {r.get('tokens_in', 0)}/{r.get('tokens_out', 0)} | {r.get('wall_s', 0):.0f} | {r['status']} |")
    return "\n".join(L) + "\n"
