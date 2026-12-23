import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from dataplatform import Platform  # noqa: E402
from chaos import core  # noqa: E402


@pytest.fixture(scope="session")
def plat(tmp_path_factory):
    p = Platform(tmp_path_factory.mktemp("pd"))
    p.reset(seed=7)
    yield p
    p.stop_api()


@pytest.fixture(scope="session", autouse=True)
def sealed_dir(tmp_path_factory):
    d = tmp_path_factory.mktemp("sealed")
    core.SEALED, core.UNDO = d, d / "_undo"
    return d
