import json
import sys
from dataclasses import replace
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient  # noqa: E402

from api.app import create_app  # noqa: E402
from api.settings import Settings  # noqa: E402
from tests.agent.fixtures import builder  # noqa: E402


def tree_hash(root: Path) -> dict:
    """Content hash of every file (for the never-mutates-platform proofs)."""
    import hashlib
    out = {}
    for p in sorted(root.rglob("*")):
        if p.is_file():
            out[str(p.relative_to(root))] = hashlib.sha256(p.read_bytes()).hexdigest()
    return out


@pytest.fixture()
def fx_platform(tmp_path):
    """Fixture platform in the live format (no clock/orchestrator db: topology must answer 503)."""
    root = tmp_path / "platform"
    alert = builder.build(root, "schema")
    return root, alert


@pytest.fixture(scope="session")
def real_platform(tmp_path_factory):
    """A platform produced by the real dataplatform (healthy bootstrap + one cycle), plus one injected alert."""
    from dataplatform import Platform
    root = tmp_path_factory.mktemp("realplat") / "platform_data"
    p = Platform(root, 7)
    p.ensure_initialized()
    p.run_cycle(advance_seconds=900)
    p.stop_api()
    return root


def make_settings(platform: Path, tmp_path: Path, **kw) -> Settings:
    base = Settings(platform_dir=platform, runs_dir=tmp_path / "runs", eval_results=tmp_path / "eval" / "latest.json",
                    max_concurrent=2, agent_llm="fake", cors_origins=("http://localhost:5173",),
                    heartbeat_s=1.0, poll_s=0.02)
    return replace(base, **kw)


@pytest.fixture()
def client_factory(tmp_path):
    clients = []

    def _make(platform: Path, investigate=None, **kw):
        app = create_app(make_settings(platform, tmp_path, **kw), investigate=investigate)
        c = TestClient(app)
        clients.append(c)
        return c
    yield _make
    for c in clients:
        c.close()


def sse_events(resp) -> list[dict]:
    out = []
    for line in resp.iter_lines():
        if line.startswith("data:"):
            out.append(json.loads(line[5:].strip()))
    return out
