import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from dataplatform import Platform  # noqa: E402
from dataplatform.config import STEP_SECONDS  # noqa: E402


@pytest.fixture(scope="module")
def plat(tmp_path_factory):
    p = Platform(tmp_path_factory.mktemp("pd"))
    p.reset(seed=11)
    yield p
    p.stop_api()


def cycles(p, n):
    return [p.run_cycle(advance_seconds=STEP_SECONDS) for _ in range(n)]
