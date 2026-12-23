"""AgentM HTTP API (FastAPI + SSE). Read-only against the platform; see api/README in docs/ASSUMPTIONS_api.md."""


def create_app(*args, **kwargs):
    from .app import create_app as _c
    return _c(*args, **kwargs)
