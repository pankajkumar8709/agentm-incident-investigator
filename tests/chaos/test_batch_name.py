"""Regression: re-injecting a batch fault with the same seed on the same platform must produce a batch ingestion picks up.

Ingestion skips file names listed in state/ingest_offsets.json; clearing a fault deletes the file but keeps the ledger.
Before the fix, the same seed drew the same name, so the second injection was silently ignored and no alert fired
(seen as tests/chaos/test_fresh.py::test_fresh_lifecycle[hx_02] failing after test_chaos.py had injected hx_02)."""
import json
import random
from types import SimpleNamespace

from chaos.faults._util import batch_name


class _Paths:
    def __init__(self, root):
        self.root = root
        self.source_dir = root / "source"

    def p(self, *parts):
        return self.root.joinpath(*parts)


def _ctx(tmp_path):
    return SimpleNamespace(env=SimpleNamespace(paths=_Paths(tmp_path)))


def test_same_seed_twice_gives_a_new_name_once_the_first_was_ingested(tmp_path):
    ctx = _ctx(tmp_path)
    first = batch_name(ctx, "scans", random.Random("chaos:x:1"))
    (tmp_path / "state").mkdir()
    (tmp_path / "state" / "ingest_offsets.json").write_text(json.dumps({"scans": [first.split("\\")[-1].split("/")[-1]]}))
    second = batch_name(ctx, "scans", random.Random("chaos:x:1"))      # same seed, file already deleted by clear
    assert second != first


def test_name_on_disk_is_not_reused(tmp_path):
    ctx = _ctx(tmp_path)
    first = batch_name(ctx, "scans", random.Random("s"))
    (tmp_path / "source" / "scans").mkdir(parents=True)
    open(first, "w").close()
    assert batch_name(ctx, "scans", random.Random("s")) != first


def test_deterministic_when_nothing_collides(tmp_path):
    ctx = _ctx(tmp_path)
    assert batch_name(ctx, "shipments", random.Random("a")) == batch_name(ctx, "shipments", random.Random("a"))
    assert batch_name(ctx, "shipments", random.Random("a")).endswith(".jsonl")
