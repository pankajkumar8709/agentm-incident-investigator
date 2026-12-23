"""Calibration math (ECE, bins) and the calibration proposal for the agent's confidence weights/caps."""
from __future__ import annotations

import json
import math
import statistics
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]


def bins(pairs: list[tuple[float, bool]], n_bins: int = 10) -> list[dict]:
    """pairs = (confidence, correct). `bin` is the upper edge of the bin (0.1 ... 1.0); only non-empty bins are listed."""
    out = []
    for i in range(n_bins):
        lo, hi = i / n_bins, (i + 1) / n_bins
        sel = [(c, k) for c, k in pairs if (lo <= c < hi) or (i == n_bins - 1 and c == 1.0)]
        if sel:
            out.append({"bin": round(hi, 2), "acc": round(sum(k for _, k in sel) / len(sel), 4), "n": len(sel),
                        "conf": round(sum(c for c, _ in sel) / len(sel), 4)})
    return out


def ece(pairs: list[tuple[float, bool]], n_bins: int = 10) -> float:
    if not pairs:
        return 0.0
    total = len(pairs)
    return round(sum(b["n"] / total * abs(b["acc"] - b["conf"]) for b in bins(pairs, n_bins)), 4)


def conf_stats(pairs: list[tuple[float, bool]]) -> dict:
    def st(xs):
        return {"n": len(xs), "mean": round(statistics.fmean(xs), 4) if xs else None,
                "median": round(statistics.median(xs), 4) if xs else None}
    return {"correct": st([c for c, k in pairs if k]), "incorrect": st([c for c, k in pairs if not k])}


def _sigmoid(z: float) -> float:
    return 1 / (1 + math.exp(-max(-30, min(30, z))))


def fit_platt(pairs: list[tuple[float, bool]], iters: int = 3000, lr: float = 0.5) -> dict:
    """Logistic fit P(correct) = sigmoid(a*conf + b), with a small L2 pull towards the identity-ish map."""
    if len(pairs) < 4 or len({k for _, k in pairs}) < 2:
        return {"a": 1.0, "b": 0.0, "fitted": False}
    a, b = 1.0, 0.0
    n = len(pairs)
    for _ in range(iters):
        ga = gb = 0.0
        for c, k in pairs:
            e = _sigmoid(a * c + b) - (1 if k else 0)
            ga += e * c
            gb += e
        a -= lr * (ga / n + 0.01 * (a - 1.0))
        b -= lr * (gb / n)
    return {"a": round(a, 4), "b": round(b, 4), "fitted": True}


def apply_platt(c: float, m: dict) -> float:
    return _sigmoid(m["a"] * c + m["b"])


def _current_cfg() -> dict:
    return yaml.safe_load((ROOT / "config" / "agent.yaml").read_text(encoding="utf-8")).get("verifier", {})


def propose(rows: list[dict]) -> dict:
    """Build the proposal from per_incident rows. Never edits config/agent.yaml."""
    pairs = [(r["scores"]["confidence"], bool(r["scores"]["correct"])) for r in rows if r.get("scores")]
    cfg = _current_cfg()
    weights, caps = dict(cfg.get("weights", {})), dict(cfg.get("caps", {}))
    prop: dict = {"n": len(pairs), "ece_before": ece(pairs), "bins": bins(pairs), "confidence_stats": conf_stats(pairs),
                  "current": {"weights": weights, "caps": caps, "abstain_below": cfg.get("abstain_below")}, "notes": []}
    if not pairs:
        prop["notes"].append("no scored incidents")
        return prop
    acc = sum(k for _, k in pairs) / len(pairs)
    mean_c = statistics.fmean(c for c, _ in pairs)
    gap = mean_c - acc
    prop["accuracy"], prop["mean_confidence"], prop["overconfidence_gap"] = round(acc, 4), round(mean_c, 4), round(gap, 4)
    platt = fit_platt(pairs)
    prop["platt"] = platt
    if platt["fitted"]:
        prop["ece_after_platt"] = ece([(apply_platt(c, platt), k) for c, k in pairs])
    # caps: overconfident -> scale every cap down by the gap (floor 0.2); underconfident -> raise (ceiling 0.95)
    factor = 1.0 - max(-0.15, min(0.3, gap))
    prop["suggested_caps"] = {k: round(max(0.2, min(0.95, v * factor)), 3) for k, v in caps.items()}
    prop["cap_scale_factor"] = round(factor, 3)
    # weights: shrunken correlation of each breakdown component with correctness
    keys = list(weights)
    feats: dict[str, list[tuple[float, bool]]] = {k: [] for k in keys}
    for r in rows:
        bd = (r.get("confidence_breakdown") or {})
        comp = bd.get("components") if isinstance(bd.get("components"), dict) else bd
        for k in keys:
            v = comp.get(k)
            if isinstance(v, dict):
                v = v.get("value", v.get("score"))
            if isinstance(v, (int, float)):
                feats[k].append((float(v), bool(r["scores"]["correct"])))
    sug = {}
    for k in keys:
        f = feats[k]
        if len(f) >= 6 and len({x for _, x in f}) == 2:
            pos = [v for v, ok in f if ok]
            neg = [v for v, ok in f if not ok]
            sep = statistics.fmean(pos) - statistics.fmean(neg)  # >0 = informative
        else:
            sep = None
        sug[k] = sep
    if all(v is None for v in sug.values()):
        prop["suggested_weights"] = weights
        prop["notes"].append("breakdown components unavailable or too few mixed outcomes; weights unchanged")
    else:
        raw = {k: max(0.02, weights[k] * (1 + 0.5 * (sug[k] if sug[k] is not None else 0))) for k in keys}
        s = sum(raw.values())
        prop["suggested_weights"] = {k: round(v / s, 3) for k, v in raw.items()}
        prop["component_separation"] = {k: (round(v, 3) if v is not None else None) for k, v in sug.items()}
    # abstain threshold: highest-accuracy cut that keeps >= 70% of cases answered
    best = cfg.get("abstain_below")
    ranked = sorted(pairs)
    for t in [i / 20 for i in range(2, 14)]:
        kept = [(c, k) for c, k in ranked if c >= t]
        dropped = [(c, k) for c, k in ranked if c < t]
        if len(kept) >= 0.7 * len(ranked) and dropped and sum(k for _, k in dropped) / len(dropped) < 0.3:
            best = t
    prop["suggested_abstain_below"] = best
    if gap > 0.1:
        prop["notes"].append(f"overconfident by {gap:.2f}: lower caps by x{factor:.2f} or apply platt map to the final confidence")
    elif gap < -0.1:
        prop["notes"].append(f"underconfident by {-gap:.2f}: caps could be raised")
    else:
        prop["notes"].append("mean confidence is within 0.10 of accuracy")
    prop["notes"].append("proposal only; apply to config/agent.yaml verifier.weights/caps manually")
    return prop


def calibrate_cmd(results_dir: Path, run: str | None = None) -> Path:
    results_dir = Path(results_dir)
    rows = []
    dirs = [results_dir / run] if run else sorted(d for d in results_dir.iterdir() if d.is_dir() and (d / "per_incident.jsonl").exists())
    seen = {}
    for d in dirs:
        f = d / "per_incident.jsonl"
        if f.exists():
            for line in f.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    r = json.loads(line)
                    if r.get("scores"):
                        seen[(r["fault_id"], r.get("llm"))] = r  # later runs override earlier
    rows = list(seen.values())
    out = results_dir / "calibration_proposal.json"
    out.write_text(json.dumps(propose(rows), indent=2), encoding="utf-8")
    return out
