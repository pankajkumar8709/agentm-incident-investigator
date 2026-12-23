"""LLM judge (Groq, temperature 0, disk-cached). Falls back to None so callers use the key-term overlap."""
from __future__ import annotations

import hashlib
import json
import os
import re
import time
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
PROMPT_FILE = Path(__file__).parent / "prompts" / "judge.txt"
CACHE_DIR = Path(__file__).parent / "results" / ".judge_cache"


def prompt_hash() -> str:
    return hashlib.sha256(PROMPT_FILE.read_bytes()).hexdigest()[:16]


def build_prompt(diag: dict, truth: dict) -> str:
    rc = diag.get("root_cause", {})
    vals = {
        "truth_component": truth.get("root_cause_component", ""), "truth_summary": truth.get("root_cause_summary", ""),
        "truth_chain": " -> ".join(truth.get("causal_chain", [])),
        "cand_component": rc.get("component", ""), "cand_summary": rc.get("summary", ""),
        "cand_chain": " -> ".join(c.get("statement", "") for c in diag.get("causal_chain", [])),
    }
    text = PROMPT_FILE.read_text(encoding="utf-8")
    for k, v in vals.items():  # plain replace: the prompt contains JSON braces
        text = text.replace("{" + k + "}", str(v)[:3000])
    return text


def _model() -> str:
    cfg = yaml.safe_load((ROOT / "config" / "agent.yaml").read_text(encoding="utf-8"))
    return cfg["llm"]["models"]["large"]


def judge(diag: dict, truth: dict, cache_dir: Path | None = None, retries: int = 5) -> dict | None:
    """Returns {"match","score","reason","model","cached"} or None if no key / provider failure."""
    prompt = build_prompt(diag, truth)
    model = _model()
    key = hashlib.sha256(f"{model}|{prompt}".encode()).hexdigest()
    cdir = Path(cache_dir or CACHE_DIR)
    cf = cdir / f"{key}.json"
    if cf.exists():
        d = json.loads(cf.read_text(encoding="utf-8"))
        d["cached"] = True
        return d
    try:
        from dotenv import load_dotenv
        load_dotenv(ROOT / ".env")
        if not os.environ.get("GROQ_API_KEY"):
            return None
        from groq import Groq
        client = Groq(api_key=os.environ["GROQ_API_KEY"], timeout=90)
    except Exception:
        return None
    for attempt in range(retries):
        try:
            r = client.chat.completions.create(
                model=model, temperature=0, seed=42, max_completion_tokens=1500, reasoning_effort="low",
                response_format={"type": "json_object"}, messages=[{"role": "user", "content": prompt}])
            txt = r.choices[0].message.content or ""
            m = re.search(r"\{.*\}", txt, re.S)
            obj = json.loads(m.group(0))
            out = {"match": bool(obj["match"]), "score": float(obj.get("score", 1.0 if obj["match"] else 0.0)),
                   "reason": str(obj.get("reason", ""))[:300], "model": model, "prompt_hash": prompt_hash(), "cached": False}
            cdir.mkdir(parents=True, exist_ok=True)
            cf.write_text(json.dumps(out), encoding="utf-8")
            return out
        except Exception as e:  # rate limit / transient
            wait = 5 * (attempt + 1)
            m = re.search(r"try again in ([\d.]+)s", str(e))
            if m:
                wait = float(m.group(1)) + 1
            time.sleep(min(wait, 60))
    return None
