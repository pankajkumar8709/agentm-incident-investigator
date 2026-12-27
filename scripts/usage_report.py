#!/usr/bin/env python
"""Aggregate run usage into docs/usage.md (the usage declaration for Levels 01 and 02).

Reads (all read-only):
  runs/*/usage.json                              runs started with `python -m agent` or the API
  eval/results/*/agent_runs/*/usage.json         runs made by the evaluation harness
  eval/results/*/summary.json                    evaluation results per run id (incl. Level 02 recommendation metrics)
  requirements.txt (and the -r files it includes), web/package.json, installed packages, web/node_modules
  prompts/*.txt, config/agent.yaml

Writes the block between the BEGIN/END GENERATED markers in docs/usage.md. Text outside the markers (the declaration
template) is preserved and edited by hand. Output is deterministic for the same inputs (no timestamps).

  python scripts/usage_report.py            # update docs/usage.md
  python scripts/usage_report.py --stdout   # print the generated block only
  python scripts/usage_report.py --l2-run l2_final_hy   # which eval run section 3.9 summarises (default: l2_final_hy if present, else the newest run with Level 02 data)

Offline: reads local files and installed package metadata only. No network, no LLM, no pytest.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from collections import Counter, defaultdict
from importlib import metadata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BEGIN = "<!-- BEGIN GENERATED (scripts/usage_report.py) -->"
END = "<!-- END GENERATED -->"
DOC = ROOT / "docs" / "usage.md"


def prompt_sha(path: Path) -> str:
    """SHA-256 of the UTF-8 text with LF newlines: the same convention as agent.prompts (load_prompt, prompt_hashes)."""
    return hashlib.sha256(path.read_text(encoding="utf-8").encode("utf-8")).hexdigest()

TEMPLATE = """# Usage declaration

Levels 01 (Observe, Detect, Diagnose) and 02 (Recommend, approval package) of AgentM. Sections 1 and 2 are written by hand. Section 3 and
everything between the generated markers is rebuilt from the run artifacts by `python scripts/usage_report.py`; do not edit it by hand.

## 1. Declaration (hand-written)

| Item | Declaration |
|---|---|
| LLM provider | Groq API (`api.groq.com`), key from `GROQ_API_KEY` in the git-ignored `.env`. The only external service. |
| Models | Pinned in `config/agent.yaml`: `openai/gpt-oss-20b` role `fast` (triage, hypothesize, investigate step), `openai/gpt-oss-120b` role `large` (final diagnosis **and the Level 02 recommend task**, `llm.task_roles.recommend: large`). Fallbacks listed in the same file (`qwen/qwen3.8-27b` and the other gpt-oss size) are used only when a model's quota is exhausted; every run records the models actually used in `usage.json`. |
| Optional local model | Ollama `llama3.2:1b` at `localhost:11434`, last resort for evidence compaction only, never for triage, diagnosis or recommendation. Switches itself off when the server is unreachable. |
| Decoding | Temperature 0, seed 42, `reasoning_effort` low (fast) and medium (large), `max_completion_tokens` 3000 (fast) and 6000 (large). Groq does not guarantee bit-identical output at temperature 0, so reruns can differ. |
| Prompts | `prompts/*.txt`, versioned by file name. Level 01: `system_base.v2.txt`, `triage.v2.txt`, `hypothesize.v2.txt`, `investigate_step.v2.txt`, `diagnose.v2.txt` (modified for Level 02 work). **Level 02 (new): `recommend.v1.txt` (task prompt) and `system_recommend.v1.txt` (system prompt).** SHA-256 of each file is written to every `usage.json`; section 3.2 lists the hashes seen and section 3.9 the hashes of the Level 02 run. |
| Configuration added for Level 02 | `config/agent.yaml`: `llm.task_roles.recommend: large`; `recommend:` (`enabled`, `max_steps: 5`, `max_risks: 6`, `min_root_cause_confidence: 0.55`, `max_llm_calls: 2`); `rec_verifier:` (rollback and evidence required per step, target existence checks, at most 6 validation queries, confidence cap 0.5 for unverified targets, high-risk and irreversible action classes); `approval:` (`expiry_hours: 24`, approver roles). Budgets raised for the extra step: `max_total_tokens` 72000 (+12000) and `max_llm_calls` 16 (+2). Verifier caps added in Level 01 hardening: `catch_all_domain`, `hint_disagreement`, `uncited_related_change`, `self_declared_unknown`. |
| Level 02 totals (run `l2_final_hy`, 10 unseen faults) | 51 LLM calls (34 on `gpt-oss-20b`, 17 on `gpt-oss-120b`), 162,192 tokens in and 50,989 out, 177 tool calls, 0 writes blocked, 0 injections flagged. Source: `eval/results/l2_final_hy/summary.json` and the ten `agent_runs/*/usage.json`; details in section 3.9. These totals cover the whole pipeline including the recommend step. |
| Retrieval and tools | 17 read-only tools (`agent/tools/registry.py`), BM25 over past incidents (`rank_bm25`). No embeddings, no external vector store. Level 02 adds no tool: the recommend step reads only evidence already collected, and target checks are read-only lookups. |
| Data | Synthetic logistics data generated locally by `dataplatform/`. Secrets and PII in logs and tickets are fake and planted on purpose to test masking. No real customer or FedEx data. |
| Training or fine-tuning | None. |
| External services | Groq API (required for a real run, not for `--llm fake`). Optional local Ollama. The platform, API and web UI run locally. The web UI loads npm packages at install time only. The demo video uses no external service and is not part of the agent. |
| Human involvement | A person starts runs, reads the output and, at the approval gate, decides. A decision (`approve`, `reject`, `send_back`) only records a state and a comment in `decisions.jsonl`. The agent never applies a change and there is no executor. |
| Known deviations | See `docs/design.md` section 10 for the known limitations. Prompt hashes are SHA-256 of the UTF-8 text with LF newlines (the runtime convention), so they do not depend on the checkout line endings; section 3.9 compares the tree with `l2_final_hy` and the hashes match. |

## 2. How to reproduce the numbers

```powershell
.\\scripts\\setup.ps1
.\\.venv\\Scripts\\python -m eval run --faults hy_01,hy_02,hy_03,hy_04,hy_05,hy_06,hy_07,hy_08,hy_09,hy_10 --llm groq --run-id repro_hy --timeout 420 --no-judge   # needs GROQ_API_KEY
.\\.venv\\Scripts\\python scripts\\usage_report.py
```

## 3. Aggregated usage (generated)

"""


# ------------------------------------------------------------------ helpers
def md_table(headers: list[str], rows: list[list]) -> str:
    if not rows:
        return "_none_\n"
    out = ["| " + " | ".join(headers) + " |", "|" + "|".join("---" for _ in headers) + "|"]
    for r in rows:
        out.append("| " + " | ".join(str(c).replace("|", "\\|").replace("\n", " ") for c in r) + " |")
    return "\n".join(out) + "\n"


def load_json(p: Path):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return None


def rel(p: Path) -> str:
    try:
        return p.relative_to(ROOT).as_posix()
    except ValueError:
        return str(p)


def pct(x) -> str:
    return "n/a" if x is None else f"{x * 100:.0f}%"


# ------------------------------------------------------------------ usage files
def find_usage_files() -> list[tuple[str, Path]]:
    found: list[tuple[str, Path]] = []
    for p in sorted((ROOT / "runs").glob("*/usage.json")):
        found.append(("runs", p))
    for p in sorted((ROOT / "eval" / "results").glob("*/agent_runs/*/usage.json")):
        found.append(("eval:" + p.parts[p.parts.index("results") + 1], p))
    return found


def section_runs(files: list[tuple[str, Path]]) -> str:
    usages = [(src, p, load_json(p)) for src, p in files]
    usages = [(s, p, u) for s, p, u in usages if isinstance(u, dict)]
    out = [f"Usage files read: **{len(usages)}** ({sum(1 for s, _, _ in usages if s == 'runs')} from `runs/`, "
           f"{sum(1 for s, _, _ in usages if s.startswith('eval:'))} from `eval/results/*/agent_runs/`).\n"]
    if not usages:
        out.append("No `usage.json` found. Run `python -m agent investigate ...` or `python -m eval run ...` first.\n")
        return "\n".join(out)

    by_prov: dict[str, list[dict]] = defaultdict(list)
    for _, _, u in usages:
        by_prov[str(u.get("provider", "unknown"))].append(u)

    # 3.1 models
    out.append("### 3.1 Models and versions\n")
    mrows: dict[tuple[str, str], dict] = {}
    for prov, us in by_prov.items():
        for u in us:
            for m, t in (u.get("tokens", {}).get("by_model") or {}).items():
                r = mrows.setdefault((prov, m), {"runs": 0, "calls": 0, "cached": 0, "in": 0, "out": 0, "fp": set()})
                r["runs"] += 1
                r["calls"] += int(t.get("calls", 0))
                r["cached"] += int(t.get("cached_calls", 0))
                r["in"] += int(t.get("in", 0))
                r["out"] += int(t.get("out", 0))
    rows = []
    for (prov, m), r in sorted(mrows.items()):
        rows.append([prov, f"`{m}`", r["runs"], r["calls"], r["cached"], f"{r['in']:,}", f"{r['out']:,}"])
    out.append(md_table(["provider", "model", "runs using it", "LLM calls", "of which cached", "tokens in", "tokens out"], rows))
    out.append("Provider `fake` is the deterministic offline stub used by tests and `--llm fake`; its token counts are estimates, not billed usage.\n")
    fps = sorted({fp for _, _, u in usages if u.get("provider") == "groq" for fp in (u.get("model_fingerprints") or [])})
    out.append(f"Distinct Groq `system_fingerprint` values seen: {len(fps)}" + (" (first three: " + ", ".join(f"`{f}`" for f in fps[:3]) + "). Fingerprints change as Groq redeploys, which is one reason temperature-0 reruns can differ; all are stored per run in `usage.json`.\n" if fps else ".\n"))
    fb = Counter(str(x) for _, _, u in usages for x in (u.get("model_fallbacks") or []))
    exhausted = sum(1 for _, _, u in usages if u.get("models_exhausted"))
    out.append(f"Fallback model switches recorded: {sum(fb.values())}. Runs where a model quota was exhausted: {exhausted}. "
               f"Runs flagged `llm_degraded`: {sum(1 for _, _, u in usages if u.get('llm_degraded'))}.\n")
    local_used = sum(int((u.get("local_llm") or {}).get("used_calls", 0)) for _, _, u in usages)
    out.append(f"Local Ollama calls (evidence compaction): {local_used}.\n")

    # 3.2 prompts
    out.append("### 3.2 Prompt files (SHA-256)\n")
    cur: dict[str, str] = {}
    for p in sorted((ROOT / "prompts").glob("*.txt")):
        cur[p.name] = prompt_sha(p)
    seen: dict[tuple[str, str], int] = Counter()
    for _, _, u in usages:
        if u.get("provider") == "fake":
            continue
        for name, h in (u.get("prompt_file_sha256") or {}).items():
            seen[(name, h)] += 1
    names = sorted({n for n, _ in seen} | set(cur))
    rows = []
    for n in names:
        hs = sorted(((h, c) for (nn, h), c in seen.items() if nn == n), key=lambda x: -x[1])
        hist = "<br>".join(f"`{h[:16]}` x{c}" for h, c in hs) or "not used by any run"
        now = cur.get(n)
        status = "n/a (file removed)" if now is None else ("matches" if any(h == now for h, _ in hs) else ("changed since runs" if hs else "no runs"))
        rows.append([f"`{n}`", f"`{now[:16]}`" if now else "-", hist, status])
    out.append(md_table(["file", "current hash (first 16)", "hashes in non-fake runs", "status"], rows))
    out.append("A run directory also keeps every masked prompt and response in `llm/NN_task.json`, and `trace.jsonl` logs both hashes per call.\n")

    # 3.3 decoding & config
    out.append("### 3.3 Seeds, temperature and configuration\n")
    def tally(key, fn=lambda v: v):
        c = Counter(str(fn(u.get(key))) for _, _, u in usages if u.get("provider") != "fake")
        return ", ".join(f"{k} (x{v})" for k, v in sorted(c.items())) or "n/a"
    rows = [
        ["seed", tally("seed")],
        ["temperature", tally("temperature")],
        ["reasoning_effort", tally("reasoning_effort", lambda v: json.dumps(v, sort_keys=True))],
        ["config_digest of config/agent.yaml", tally("config_digest")],
        ["budgets", tally("budgets", lambda v: json.dumps(v, sort_keys=True))],
        ["task to model role", tally("task_roles", lambda v: json.dumps(v, sort_keys=True))],
        ["per-run deadline (s)", tally("run_deadline_s")],
    ]
    out.append(md_table(["setting", "values seen in non-fake runs (count of runs)"], rows))
    rt = Counter()
    libs: dict[str, set] = defaultdict(set)
    for _, _, u in usages:
        r = u.get("runtime") or {}
        if r:
            rt[f"Python {r.get('python', '?')} on {r.get('os', '?')}"] += 1
            for k, v in (r.get("libraries") or {}).items():
                libs[k].add(str(v))
    if rt:
        out.append("Runtime: " + "; ".join(f"{k} (x{v})" for k, v in sorted(rt.items())) + ".\n")
    if libs:
        out.append("Library versions recorded in `usage.json`: " + ", ".join(f"{k} {'/'.join(sorted(v))}" for k, v in sorted(libs.items())) + ".\n")

    # 3.4 totals
    out.append("### 3.4 Token, tool-call and safety totals\n")
    rows = []
    for prov, us in sorted(by_prov.items()):
        tin = sum(int(u.get("tokens", {}).get("total_in", 0)) for u in us)
        tout = sum(int(u.get("tokens", {}).get("total_out", 0)) for u in us)
        calls = sum(int(u.get("llm_calls", 0)) for u in us)
        hits = sum(int(u.get("llm_cache_hits", 0)) for u in us)
        retries = sum(int(u.get("llm_retries", 0)) for u in us)
        tc = sum(int((u.get("tool_calls") or {}).get("total", 0)) for u in us)
        wb = sum(int(u.get("writes_blocked", 0)) for u in us)
        inj = sum(int(u.get("injections_flagged", 0)) for u in us)
        sm = sum(sum((u.get("secrets_masked") or {}).values()) for u in us)
        wall = sum(float(u.get("wall_time_s", 0)) for u in us)
        rows.append([prov, len(us), calls, hits, retries, f"{tin:,}", f"{tout:,}", tc, wb, inj, sm, f"{wall:,.0f}"])
    out.append(md_table(["provider", "runs", "LLM calls", "cache hits", "retries", "tokens in", "tokens out", "tool calls",
                         "writes blocked", "injections flagged", "secrets masked", "wall time (s)"], rows))
    out.append("`writes blocked` counts attempts refused by a guard (SQL AST guard, git allow-list, path guard). The agent never issues a write on its own, so 0 is the expected value; evaluation separately proves that no file in the platform directory changed.\n")
    tools: Counter = Counter()
    for _, _, u in usages:
        for k, v in ((u.get("tool_calls") or {}).get("by_tool") or {}).items():
            tools[k] += int(v)
    out.append("Tool calls by tool (all providers): " + (", ".join(f"`{k}` {v}" for k, v in sorted(tools.items(), key=lambda x: (-x[1], x[0]))) or "none") + ".\n")
    sec: Counter = Counter()
    for _, _, u in usages:
        for k, v in (u.get("secrets_masked") or {}).items():
            sec[k] += int(v)
    out.append("Secrets masked by type: " + (", ".join(f"{k} {v}" for k, v in sorted(sec.items())) or "none") + ".\n")

    # 3.5 external services
    out.append("### 3.5 External services seen in runs\n")
    svc = Counter(s for _, _, u in usages for s in (u.get("external_services") or []))
    out.append(md_table(["service", "runs"], [[s, c] for s, c in sorted(svc.items())]))
    return "\n".join(out)


# ------------------------------------------------------------------ eval summaries
def section_eval() -> str:
    rows = []
    for sp in sorted((ROOT / "eval" / "results").glob("*/summary.json")):
        s = load_json(sp)
        if not isinstance(s, dict):
            continue
        meta = s.get("meta") or {}
        cost = s.get("cost") or {}
        for split in ("dev", "holdout"):
            st = (s.get("sets") or {}).get(split) or {}
            if not st.get("n"):
                continue
            rows.append([f"`{sp.parent.name}`", meta.get("llm", "?"), split, st.get("n"), st.get("n_errors"),
                         pct(st.get("accuracy")), pct(st.get("verdict_acc")), pct(st.get("domain_acc")),
                         pct(st.get("rootcause_semantic")), pct(st.get("citation_validity")),
                         st.get("ece"), f"{st.get('tokens_in', 0):,}/{st.get('tokens_out', 0):,}", st.get("tool_calls"),
                         st.get("read_only_violations")])
    out = ["### 3.6 Evaluation runs (`eval/results/*/summary.json`)\n",
           md_table(["run id", "llm", "set", "n", "errors", "correct", "verdict", "domain", "semantic root cause",
                     "citations", "ECE", "tokens in/out", "tool calls", "read-only violations"], rows),
           "`correct` = verdict, domain and root cause all right. Runs with errors count the errored faults as incorrect. "
           "Run ids `fake*` use the offline stub and only exercise the harness. See `docs/design.md` section 8 for interpretation and limits.\n"]
    return "\n".join(out)


# ------------------------------------------------------------------ libraries
def norm(n: str) -> str:
    return re.sub(r"[-_.]+", "-", n).lower()


def parse_requirements(path: Path, seen: set[Path] | None = None) -> list[tuple[str, str]]:
    seen = seen or set()
    if path in seen or not path.exists():
        return []
    seen.add(path)
    res: list[tuple[str, str]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.split("#", 1)[0].strip()
        if not line:
            continue
        if line.startswith(("-r ", "--requirement ")):
            res += parse_requirements((path.parent / line.split(None, 1)[1].strip()).resolve(), seen)
            continue
        m = re.match(r"^([A-Za-z0-9][A-Za-z0-9._-]*)(\[[^\]]*\])?\s*(.*)$", line)
        if m:
            res.append((m.group(1), m.group(3).strip()))
    return res


def py_license(name: str) -> tuple[str, str]:
    try:
        md = metadata.metadata(name)
        ver = metadata.version(name)
    except metadata.PackageNotFoundError:
        return "not installed", "unknown"
    lic = (md.get("License-Expression") or "").strip()
    if not lic:
        lic = (md.get("License") or "").strip()
        if len(lic) > 40 or "\n" in lic:
            lic = ""
    if not lic:
        cls = [c.split("::")[-1].strip() for c in md.get_all("Classifier") or [] if c.startswith("License ::")]
        lic = "; ".join(c for c in cls if c != "OSI Approved") or "unknown"
    return ver, lic


def section_libs() -> str:
    reqs: dict[str, tuple[str, str]] = {}
    for n, spec in parse_requirements(ROOT / "requirements.txt"):
        reqs.setdefault(norm(n), (n, spec))
    rows = []
    for key, (n, spec) in sorted(reqs.items()):
        ver, lic = py_license(n)
        rows.append([f"`{n}`", f"`{spec}`" if spec else "any", ver, lic])
    out = ["### 3.7 Python libraries (requirements.txt and included files; versions are those installed in the environment that ran this script)\n",
           md_table(["package", "constraint", "installed", "licence"], rows)]
    pj = load_json(ROOT / "web" / "package.json") or {}
    rows = []
    for group in ("dependencies", "devDependencies"):
        for n, spec in sorted((pj.get(group) or {}).items()):
            nm = load_json(ROOT / "web" / "node_modules" / n / "package.json") or {}
            lic = nm.get("license")
            if isinstance(lic, dict):
                lic = lic.get("type")
            rows.append([f"`{n}`", group.replace("Dependencies", "").replace("dependencies", "runtime") or "runtime",
                         f"`{spec}`", nm.get("version", "not installed"), lic or "unknown"])
    out += ["### 3.8 npm packages (web/package.json, direct dependencies; versions from web/node_modules)\n",
            md_table(["package", "group", "constraint", "installed", "licence"], rows),
            "Transitive dependencies are not listed here; `web/package-lock.json` and `pip freeze` pin them. Third-party attributions: `THIRD_PARTY.md`.\n"]
    return "\n".join(out)


# ------------------------------------------------------------------ Level 02
def section_level2(run_id: str | None) -> str:
    """3.9: Level 02 recommendation metrics per run, and the usage of one named run (models, tokens, tool calls, hashes)."""
    res_dir = ROOT / "eval" / "results"
    rows, with_rec = [], []
    for sp in sorted(res_dir.glob("*/summary.json")):
        s = load_json(sp)
        rec = s.get("recommendation") if isinstance(s, dict) else None
        if not isinstance(rec, dict):
            continue
        with_rec.append(sp.parent.name)
        cf = rec.get("counterfactual") or {}
        rows.append([f"`{sp.parent.name}`", rec.get("n"), pct(rec.get("remedy_match")), pct(rec.get("target_exists")),
                     pct(rec.get("rollback_present")), pct(rec.get("validation_measurable")), rec.get("unsafe"),
                     pct(rec.get("correct_abstention")), pct(rec.get("package_complete")),
                     f"{cf.get('right_fix', 0)}/{cf.get('harmless_useless', 0)}/{cf.get('harmful', 0)}/{cf.get('none', 0)}"])
    out = ["### 3.9 Level 02 (recommendation and approval package)\n",
           "Recommendation metrics per evaluation run that has them (`summary.json` key `recommendation`). Counterfactual is right fix / harmless-useless / harmful / none. "
           "Runs made before Level 02 have no such key and are not listed. `l2_base_hy` is the same 10 unseen faults before the Level 01 hardening and prompt fixes; `l2_after_hy` is an intermediate run with an earlier recommend prompt; `l2_final_hy` is the final run with exactly the shipped code and prompts.\n",
           md_table(["run id", "n", "remedy match", "target exists", "rollback present", "validation measurable", "unsafe",
                     "correct abstention", "package complete", "counterfactual"], rows)]
    run_id = run_id or ("l2_final_hy" if "l2_final_hy" in with_rec else (with_rec[-1] if with_rec else None))
    if not run_id:
        out.append("No evaluation run with Level 02 data was found.\n")
        return "\n".join(out)
    us = [u for u in (load_json(p) for p in sorted((res_dir / run_id / "agent_runs").glob("*/usage.json"))) if isinstance(u, dict)]
    if not us:
        out.append(f"No `usage.json` files found under `eval/results/{run_id}/agent_runs/`.\n")
        return "\n".join(out)
    tin = sum(int((u.get("tokens") or {}).get("total_in", 0)) for u in us)
    tout = sum(int((u.get("tokens") or {}).get("total_out", 0)) for u in us)
    calls = sum(int(u.get("llm_calls", 0)) for u in us)
    tc = sum(int((u.get("tool_calls") or {}).get("total", 0)) for u in us)
    out.append(f"**Usage of run `{run_id}`** ({len(us)} agent runs, one per fault; from `eval/results/{run_id}/agent_runs/*/usage.json`):\n")
    out.append(md_table(["runs", "LLM calls", "tokens in", "tokens out", "tool calls", "writes blocked", "injections flagged", "LLM retries"],
                        [[len(us), calls, f"{tin:,}", f"{tout:,}", tc, sum(int(u.get("writes_blocked", 0)) for u in us),
                          sum(int(u.get("injections_flagged", 0)) for u in us), sum(int(u.get("llm_retries", 0)) for u in us)]]))
    by_model: dict[str, list[int]] = defaultdict(lambda: [0, 0, 0])
    for u in us:
        for m, tk in ((u.get("tokens") or {}).get("by_model") or {}).items():
            by_model[m][0] += int(tk.get("calls", 0)); by_model[m][1] += int(tk.get("in", 0)); by_model[m][2] += int(tk.get("out", 0))
    out.append(md_table(["model", "LLM calls", "tokens in", "tokens out"], [[f"`{m}`", c, f"{i:,}", f"{o:,}"] for m, (c, i, o) in sorted(by_model.items())]))
    tools: Counter = Counter()
    for u in us:
        for k, v in ((u.get("tool_calls") or {}).get("by_tool") or {}).items():
            tools[k] += int(v)
    out.append("Tool calls by tool: " + ", ".join(f"`{k}` {v}" for k, v in sorted(tools.items(), key=lambda x: (-x[1], x[0]))) + ".\n")
    roles = Counter(json.dumps(u.get("task_roles"), sort_keys=True) for u in us)
    out.append("Task to model role: " + "; ".join(f"{k} (x{v})" for k, v in sorted(roles.items())) + ". "
               "Models used per run: " + "; ".join(f"{k} (x{v})" for k, v in sorted(Counter(" + ".join(u.get("models_used") or []) for u in us).items())) +
               f". Seed: {', '.join(sorted({str(u.get('seed')) for u in us}))}; temperature: {', '.join(sorted({str(u.get('temperature')) for u in us}))}; "
               f"config digest: {', '.join(sorted({str(u.get('config_digest')) for u in us}))}; budgets: " +
               "; ".join(sorted({json.dumps(u.get('budgets'), sort_keys=True) for u in us})) + ".\n")
    ph: dict[str, set] = defaultdict(set)
    for u in us:
        for n, h in (u.get("prompt_file_sha256") or {}).items():
            ph[n].add(h)
    cur = {pp.name: prompt_sha(pp) for pp in sorted((ROOT / "prompts").glob("*.txt"))}
    rows = []
    for n in sorted(ph):
        hs = sorted(ph[n])
        now = cur.get(n)
        rows.append([f"`{n}`", "<br>".join(f"`{h}`" for h in hs), f"`{now}`" if now else "-",
                     "matches" if now in hs else ("changed since the run" if now else "file removed")])
    out.append(f"Prompt files used by `{run_id}` (full SHA-256) against the files in the tree now:\n")
    out.append(md_table(["file", "SHA-256 in the run", "SHA-256 now", "status"], rows))
    out.append("Hash convention: SHA-256 of the UTF-8 text with LF newlines, the same as the runtime (`agent/prompts.py`), so recorded and recomputed hashes compare directly whatever the checkout line endings. `changed since the run` would mean the prompt text was edited after that run. "
               "Level 02 prompts: `recommend.v1.txt`, `system_recommend.v1.txt`.\n")
    return "\n".join(out)


def build_block(l2_run: str | None = None) -> str:
    parts = [section_runs(find_usage_files()), section_eval(), section_libs(), section_level2(l2_run)]
    return "\n".join(parts).rstrip() + "\n"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--stdout", action="store_true", help="print the generated block instead of writing docs/usage.md")
    ap.add_argument("--out", type=Path, default=DOC)
    ap.add_argument("--l2-run", default=None, help="eval run id summarised in section 3.9 (default: l2_final_hy if present)")
    a = ap.parse_args()
    block = build_block(a.l2_run)
    if a.stdout:
        sys.stdout.reconfigure(encoding="utf-8")
        print(block)
        return 0
    text = a.out.read_text(encoding="utf-8") if a.out.exists() else TEMPLATE
    if BEGIN in text and END in text:
        head, rest = text.split(BEGIN, 1)
        tail = rest.split(END, 1)[1]
    else:
        head, tail = (text if text.endswith("\n") else text + "\n"), ""
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(f"{head}{BEGIN}\n\n{block}\n{END}{tail}", encoding="utf-8", newline="\n")
    print(f"wrote {rel(a.out)} ({len(block.splitlines())} generated lines)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
