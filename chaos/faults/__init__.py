"""Fault registry: one module per fault family. Add a module with a FAULTS list and register it here."""
from . import cloud, config_code, fresh, pipeline, schema_sql, special

FAULTS = [f for m in (pipeline, schema_sql, cloud, config_code, special) for f in m.FAULTS] + list(fresh.FAULTS)  # fresh holdout hx_* appended last
from . import fresh2  # noqa: E402  (hy_* holdout, appended after all existing faults)
FAULTS += list(fresh2.FAULTS)
BY_ID = {f.fault_id: f for f in FAULTS}
assert len(BY_ID) == len(FAULTS), "duplicate fault ids"

for _f in FAULTS:
    if _f.split == 'holdout':
        _f.title = f'Incident scenario {_f.fault_id.upper()}'
