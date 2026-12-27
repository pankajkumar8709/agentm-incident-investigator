"""CI guard for the "no hard-coding" review: agent code, prompts, config and the API must not contain identifiers that belong to
the chaos fault catalogue (fault ids, ticket ids, key ids, principals, commit shas, tables/columns the faults create or mutate).

The identifier list is derived at test time from the string literals of chaos/faults/*.py, so a new fault is covered automatically.
"""
from __future__ import annotations

import ast
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCANNED_DIRS = ("agent", "prompts", "config", "api")
SCANNED_SUFFIXES = {".py", ".yaml", ".yml", ".txt", ".md", ".json", ".jinja"}

# fault / dataset id shapes, always forbidden
ID_PATTERNS = [re.compile(p) for p in (r"\bhx_\d+", r"\bho_\d+", r"\bhy_\d+", r"\bdev_\d+", r"eval_hx")]

# Derived-identifier shapes (applied to the string literals of the fault definitions)
TICKET = re.compile(r"\b[A-Z]{2,6}-\d{1,5}\b")
KEY_ID = re.compile(r"\bk_[0-9a-f]{4,}\b")
PRINCIPAL = re.compile(r"\bsa[-_][a-z0-9][\w-]*\b")
SHA = re.compile(r"\b(?=[0-9a-f]*\d)(?=[0-9a-f]*[a-f])[0-9a-f]{7,40}\b")
DDL_TABLE = re.compile(r"(?i)\b(?:alter table|create (?:or replace )?table(?: if not exists)?)\s+(\w+\.\w+)")  # schema-qualified targets only
DDL_COLUMN = re.compile(r"(?i)\b(?:alter column|rename column|add column|drop column)\s+(\w+)(?:\s+to\s+(\w+))?")

# Allow-list (documented): tokens that look like identifiers but are public standards or generic platform vocabulary,
# not something a scored fault introduces. Keep this list short; every entry needs a reason.
ALLOW = {
    "ISO-8601": "date/time standard, matches the ticket shape",
    "UTC-5": "time-zone offset, matches the ticket shape",
}


def _fault_literals() -> tuple[set[str], list[str]]:
    """(fault ids, every string literal) of chaos/faults/*.py, parsed with ast (no import, no side effects)."""
    ids: set[str] = set()
    lits: list[str] = []
    for f in sorted((ROOT / "chaos" / "faults").glob("*.py")):
        for n in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
            if isinstance(n, ast.Call) and getattr(n.func, "id", None) == "Fault" and n.args and isinstance(n.args[0], ast.Constant):
                ids.add(str(n.args[0].value))
            elif isinstance(n, ast.Constant) and isinstance(n.value, str):
                lits.append(n.value)
    return ids, lits


def derived_identifiers() -> dict[str, set[str]]:
    ids, lits = _fault_literals()
    out: dict[str, set[str]] = {"fault ids": ids, "ticket ids": set(), "key ids": set(), "principals": set(), "commit shas": set(),
                                "tables": set(), "columns": set()}
    for s in lits:
        out["ticket ids"] |= set(TICKET.findall(s))
        out["key ids"] |= set(KEY_ID.findall(s))
        out["principals"] |= set(PRINCIPAL.findall(s))
        out["commit shas"] |= set(SHA.findall(s))
        out["tables"] |= set(DDL_TABLE.findall(s))
        for m in DDL_COLUMN.finditer(s):
            out["columns"] |= {g for g in m.groups() if g}
    return {k: {v for v in vs if v not in ALLOW and len(v) >= 4} for k, vs in out.items()}


def _files() -> list[Path]:
    return [p for d in SCANNED_DIRS if (ROOT / d).is_dir() for p in sorted((ROOT / d).rglob("*"))
            if p.is_file() and p.suffix in SCANNED_SUFFIXES and "__pycache__" not in p.parts]


def _scan(patterns: list[tuple[str, re.Pattern]]) -> list[str]:
    hits = []
    for p in _files():
        for no, line in enumerate(p.read_text(encoding="utf-8", errors="ignore").splitlines(), 1):
            for label, pat in patterns:
                m = pat.search(line)
                if m:
                    hits.append(f"{p.relative_to(ROOT).as_posix()}:{no}: {label} {m.group(0)!r}")
    return hits


def test_scanner_sees_files_and_the_fault_catalogue():
    assert len(_files()) > 50
    ident = derived_identifiers()
    assert len(ident["fault ids"]) >= 20 and ident["ticket ids"] and ident["tables"] and ident["columns"], ident


def test_no_fault_or_dataset_ids_in_agent_prompts_config_api():
    hits = _scan([("fault id", p) for p in ID_PATTERNS])
    assert not hits, "fault/dataset ids found:\n" + "\n".join(hits)


def test_no_identifiers_derived_from_the_fault_definitions():
    pats = [(f"{kind[:-1]}", re.compile(r"(?<![\w.])" + re.escape(v) + r"(?!\w)", re.I)) for kind, vs in derived_identifiers().items() for v in sorted(vs)]
    hits = _scan(pats)
    assert not hits, "identifiers taken from the chaos fault definitions found in shipped code:\n" + "\n".join(hits)


@pytest.mark.parametrize("text,expect", [("see hx_07 for details", True), ("dev_3 case", True), ("eval_hx_b", True), ("hxx_07 index", False)])
def test_id_patterns_catch_what_they_should(text, expect):
    assert any(p.search(text) for p in ID_PATTERNS) is expect


def test_allow_list_entries_are_documented():
    assert ALLOW and all(reason.strip() for reason in ALLOW.values())
