"""Shared helpers for ingestion tasks (batch discovery, offsets, record parsing)."""
import json
from datetime import datetime, timezone

PRINCIPAL = "sa-ingest@fedex-sim.iam"


class IngestError(Exception):
    pass


def _offsets_path(ctx):
    return ctx.env.paths.p("state", "ingest_offsets.json")


def pending_batches(ctx, kind):
    """Return unprocessed source batch files for `kind` (shipments | scans), oldest first."""
    done = set(ctx.read_json(_offsets_path(ctx), {}).get(kind, []))
    folder = ctx.env.paths.source_dir / kind
    files = sorted(folder.glob(f"{kind}_*.jsonl")) if folder.exists() else []
    return [f for f in files if f.name not in done]


def mark_done(ctx, kind, files):
    state = ctx.read_json(_offsets_path(ctx), {})
    state.setdefault(kind, []).extend(f.name for f in files)
    ctx.write_json(_offsets_path(ctx), state)


def read_records(path):
    with open(path, encoding="utf-8") as fh:
        for n, line in enumerate(fh, 1):
            line = line.strip()
            if not line:
                continue
            try:
                yield n, json.loads(line)
            except json.JSONDecodeError as e:
                raise IngestError(f"Malformed JSON in {path.name}:{n}: {e.msg}") from e


def now_iso(ctx):
    return ctx.env.now_iso()
