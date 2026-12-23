"""Public Python API: run_investigation(alert, platform_dir, emit=callback) -> Diagnosis."""
from __future__ import annotations

import json
import re
import traceback
from pathlib import Path
from typing import Any, Callable, Optional, Union

from .config import Config, load_config, load_env, platform_dir as resolve_platform_dir
from .graph import build_graph
from .llm.base import BaseLLM
from .playbooks import PlaybookRegistry
from .run import Run
from .safety.masking import Masker
from .schemas import AgentEvent, Alert, Diagnosis


def load_alert(platform: Path, alert_id: str) -> Alert:
    p = platform / "alerts" / "alerts.jsonl"
    if not p.exists():
        raise FileNotFoundError(f"alerts file not found: {p}")
    with open(p, "r", encoding="utf-8") as f:
        for line in f:
            if line.strip():
                d = json.loads(line)
                if d.get("alert_id") == alert_id:
                    return Alert(**d)
    raise KeyError(f"alert {alert_id} not found in {p}")


def make_llm(cfg: Config, masker: Masker, out_root: Path, provider: Optional[str] = None) -> BaseLLM:
    prov = provider or cfg["llm"]["provider"]
    if prov == "fake":
        from .llm.fake import FakeLLM
        return FakeLLM(cfg, masker)
    from .llm.groq_client import GroqLLM
    return GroqLLM(cfg, masker, out_root / ".cache")


def _incident_id(out_root: Path, alert_id: str) -> str:
    base = "inc_" + re.sub(r"[^A-Za-z0-9_-]", "", alert_id.replace("alr_", ""))
    cand, n = base, 1
    while (out_root / cand).exists():
        n += 1
        cand = f"{base}_r{n}"
    return cand


def run_investigation(alert: Union[Alert, dict, str], platform_dir: Optional[Union[str, Path]] = None,
                      emit: Optional[Callable[[AgentEvent], None]] = None, out_dir: Union[str, Path] = "runs",
                      llm: Optional[BaseLLM] = None, config: Optional[Config] = None, overrides: Optional[dict] = None,
                      incident_id: Optional[str] = None, playbooks: Optional[PlaybookRegistry] = None,
                      raise_errors: bool = False) -> Diagnosis:
    """Investigate one alert (Alert, dict, or alert_id looked up in PLATFORM_DATA_DIR/alerts/alerts.jsonl).

    Strictly read-only against platform_dir. Writes only under out_dir/<incident_id>/ (and out_dir/.cache)."""
    load_env()
    cfg = config or load_config(overrides)
    plat = resolve_platform_dir(cfg, platform_dir)
    out_root = Path(out_dir).resolve()
    out_root.mkdir(parents=True, exist_ok=True)
    if isinstance(alert, str):
        alert = load_alert(plat, alert)
    elif isinstance(alert, dict):
        alert = Alert(**alert)
    masker = Masker()
    llm = llm or make_llm(cfg, masker, out_root)
    llm.masker = masker
    pbs = playbooks or PlaybookRegistry(cfg.get_path("playbooks.extra_dirs", []))
    iid = incident_id or _incident_id(out_root, alert.alert_id)
    run = Run(alert, plat, out_root, cfg, llm, emit, iid, pbs, masker)
    run.verify_res = None
    run.event("run_started", None, {"alert_id": alert.alert_id, "models": cfg["llm"]["models"], "provider": llm.provider,
                                    "seed": cfg["llm"]["seed"], "budgets": cfg["budgets"]})
    try:
        build_graph(run).invoke({})
    except Exception as e:  # never leave the consumer without a terminal event
        tb = traceback.format_exc()
        run.event("run_failed", None, {"error": f"{type(e).__name__}: {str(e)[:300]}"})
        run.trace({"kind": "exception", "traceback": tb[-3000:]})
        if raise_errors:
            raise
        diag = Diagnosis(incident_id=iid, alert_id=alert.alert_id, verdict="insufficient_evidence",
                         missing_evidence=[f"investigation aborted: {type(e).__name__}"], evidence=run.evidence)
        (run.run_dir / "diagnosis.json").write_text(masker.mask_text(diag.model_dump_json(indent=2)), encoding="utf-8")
        return diag
    return run.diagnosis
