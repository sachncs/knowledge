"""Helpers for conformance tests.

Every test in this package cites the spec clause it proves with
``@pytest.mark.clause("OKF-...")``. ``test_clause_coverage.py`` fails when an
in-scope clause in ``spec/clauses.yaml`` has no citing test.
"""

from __future__ import annotations

import datetime as dt
import textwrap
from collections.abc import Callable
from pathlib import Path

import pytest

from knowledge.okf import Bundle, Linter, Report

NOW = dt.datetime(2026, 12, 1, tzinfo=dt.UTC)


def pytest_configure(config: pytest.Config) -> None:
    config.addinivalue_line("markers", "clause(id): the spec/clauses.yaml id a test proves")


BundleFactory = Callable[[dict[str, str]], Bundle]


@pytest.fixture
def make_bundle(tmp_path: Path) -> BundleFactory:
    """Writes files (relative path -> dedented text) and opens the bundle."""

    def build(files: dict[str, str]) -> Bundle:
        for relative, text in files.items():
            target = tmp_path / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(textwrap.dedent(text).lstrip("\n"), encoding="utf-8")
        return Bundle(tmp_path)

    return build


def lint(bundle: Bundle) -> Report:
    """Lints a bundle at the fixed test instant NOW."""
    return Linter(bundle, NOW).run()


def codes(report: Report, path: str | None = None) -> list[str]:
    """Finding codes, optionally for one bundle-relative path."""
    return [f.code for f in report.findings if path is None or f.path == path]
