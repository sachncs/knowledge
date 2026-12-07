"""Every in-scope clause in spec/clauses.yaml is proved by at least one test."""

from __future__ import annotations

import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
CITATION = re.compile(r"""mark\.clause\(\s*["'](OKF-[^"']+)["']""")


def register() -> dict[str, dict[str, str]]:
    data = yaml.safe_load((ROOT / "spec" / "clauses.yaml").read_text(encoding="utf-8"))
    return {entry["id"]: entry for entry in data["clauses"]}


def cited() -> set[str]:
    found: set[str] = set()
    for path in (ROOT / "tests").rglob("test_*.py"):
        found.update(CITATION.findall(path.read_text(encoding="utf-8")))
    return found


def test_register_ids_are_unique() -> None:
    data = yaml.safe_load((ROOT / "spec" / "clauses.yaml").read_text(encoding="utf-8"))
    ids = [entry["id"] for entry in data["clauses"]]
    assert len(ids) == len(set(ids))


def test_every_in_scope_clause_has_a_test() -> None:
    missing = sorted(
        cid for cid, entry in register().items() if entry["scope"] == "in" and cid not in cited()
    )
    assert not missing, f"clauses without a test: {missing}"


def test_every_citation_names_a_registered_clause() -> None:
    unknown = sorted(cited() - set(register()))
    assert not unknown, f"tests cite unknown clauses: {unknown}"


def test_out_of_scope_clauses_say_why() -> None:
    for cid, entry in register().items():
        if entry["scope"] == "out":
            assert entry.get("why"), cid
