"""AgentM incident-investigation agent (Level 01: observe, detect, diagnose). Strictly read-only."""
__version__ = "0.1.0"

import os as _os
import sys as _sys

# UTF-8 end to end on Windows: child processes (git, python) inherit these, and our own console streams are switched.
_os.environ.setdefault("PYTHONUTF8", "1")
_os.environ.setdefault("PYTHONIOENCODING", "utf-8")
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")   # type: ignore[union-attr]
    except Exception:  # not a TextIOWrapper (pytest capture, redirected pipes): nothing to do
        pass


def run_investigation(*args, **kwargs):
    from .runner import run_investigation as _run
    return _run(*args, **kwargs)
