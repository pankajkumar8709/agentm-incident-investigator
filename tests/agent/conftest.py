import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from agent.safety.stats import STATS  # noqa: E402
from tests.agent.fixtures import builder  # noqa: E402


@pytest.fixture()
def make_platform(tmp_path):
    def _make(scenario="schema"):
        root = tmp_path / f"platform_{scenario}"
        alert = builder.build(root, scenario)
        return root, alert
    return _make


@pytest.fixture(autouse=True)
def _reset_stats():
    STATS.reset()
    yield
