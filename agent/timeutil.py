from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Optional


def parse_ts(s) -> Optional[datetime]:
    if s is None or s == "":
        return None
    if isinstance(s, datetime):
        return s if s.tzinfo else s.replace(tzinfo=timezone.utc)
    if isinstance(s, (int, float)):
        try:
            return datetime.fromtimestamp(float(s), tz=timezone.utc)
        except (OverflowError, OSError, ValueError):
            return None
    try:
        t = str(s).strip().replace("Z", "+00:00").replace(" ", "T", 1) if "T" not in str(s) else str(s).strip().replace("Z", "+00:00")
        d = datetime.fromisoformat(t)
    except ValueError:
        return None
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def iso(d: Optional[datetime]) -> str:
    if d is None:
        return ""
    return d.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.") + f"{d.microsecond // 1000:03d}Z"


def now_iso() -> str:
    return iso(datetime.now(timezone.utc))


def shift(ts: str, **kw) -> str:
    d = parse_ts(ts)
    return iso(d + timedelta(**kw)) if d else ""
