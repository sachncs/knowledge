"""Tests that a build killed at any moment leaves a bundle the next build repairs.

The end-to-end check kills real ``knowledge build`` processes with SIGKILL
(scripts/fault_inject.py; its full run is recorded in
eval/results/crash.json). The unit tests pin the mechanisms it relies on:
atomic writes, idempotent log entries, removal of leftover temporary files,
and treating a damaged cache entry as a miss.
"""

from __future__ import annotations

import datetime as dt
import os
import sys
from pathlib import Path

import pytest

from knowledge.extract import CachedExtractor, VerbatimExtractor
from knowledge.okf.files import LogFile, remove_leftovers, write_atomic
from knowledge.sources import Section

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from fault_inject import run_trials  # noqa: E402

DAY = dt.date(2026, 12, 1)


@pytest.mark.skipif(os.name != "posix", reason="kills with SIGKILL")
def test_builds_killed_at_random_moments_recover_exactly() -> None:
    report = run_trials(trials=5, seed=3)
    assert report["killed"] >= 3, report
    problems = [problem for row in report["rows"] for problem in row["problems"]]
    assert not problems, problems


def test_write_atomic_replaces_and_leaves_nothing_behind(tmp_path: Path) -> None:
    target = tmp_path / "concept.md"
    target.write_text("old", encoding="utf-8")
    write_atomic(target, "new\n")
    assert target.read_text(encoding="utf-8") == "new\n"
    assert [path.name for path in tmp_path.iterdir()] == ["concept.md"]


def test_leftover_temporary_files_are_removed(tmp_path: Path) -> None:
    (tmp_path / "sub").mkdir()
    leftover = tmp_path / "sub" / ".concept.md.4242.1234.tmp"
    leftover.write_text("half", encoding="utf-8")
    keep = tmp_path / ".hidden.tmp"  # not ours: no pid and thread id
    keep.write_text("x", encoding="utf-8")
    assert remove_leftovers(tmp_path) == [leftover]
    assert not leftover.exists() and keep.exists()


def test_log_entries_written_twice_are_kept_once() -> None:
    entries = ["* **Creation**: added [a](a.md)", "* **Update**: regenerated [b](b.md)"]
    once = LogFile.with_entries(None, DAY, entries)
    assert LogFile.with_entries(once, DAY, entries) == once
    more = LogFile.with_entries(once, DAY, [*entries, "* **Creation**: added [c](c.md)"])
    assert more.count("[a](a.md)") == 1 and "[c](c.md)" in more
    later = LogFile.with_entries(once, DAY + dt.timedelta(days=1), entries)
    assert later.count("[a](a.md)") == 2  # a later day logs the same change again


def test_a_damaged_cache_entry_is_a_miss(tmp_path: Path) -> None:
    cache = CachedExtractor(VerbatimExtractor(), tmp_path)
    section = Section(["Guide", "Use"], 2, "Run it.")
    first = cache.extract(section, "Guide")
    path = next(tmp_path.glob("*.json"))
    path.write_text('{"title": "Use", "trunc', encoding="utf-8")
    again = cache.extract(section, "Guide")
    assert again == first and cache.misses == 2 and cache.hits == 0
    assert cache.extract(section, "Guide") == first and cache.hits == 1
