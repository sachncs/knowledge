"""Golden findings: the full report a user sees, not just the finding codes.

The differential tests check finding codes against upstream. These tests pin
everything else a user reads: the line, severity, clause, and message of each
finding, and the exact text, JSON, and SARIF renderings. Mutation testing
showed that without them a wrong line number or clause id went unnoticed.

To accept an intended change, regenerate the snapshot and review its diff::

    UPDATE_GOLDEN=1 pytest tests/golden
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import pytest

from knowledge.okf import REPORTERS, Bundle, Linter
from tests.differential.test_against_upstream import BUNDLES, MUTATIONS, NOW, mutated_copy

SNAPSHOT = Path(__file__).with_name("findings.json")
UPDATING = os.environ.get("UPDATE_GOLDEN") == "1"


def report_of(root: Path) -> dict[str, Any]:
    """Every finding and every rendering of a bundle's lint report.

    Args:
        root: The bundle root.

    Returns:
        JSON-ready data that does not depend on where the bundle lives.
    """
    report = Linter(Bundle(root), NOW).run()
    renderings = {
        name: reporter().render(report).replace(str(root.resolve()), "<root>")
        for name, reporter in sorted(REPORTERS.items())
    }
    return {
        "findings": [finding.as_dict() for finding in report.findings],
        "exit": [report.exit_code(strict=False), report.exit_code(strict=True)],
        "renderings": renderings,
    }


def cases() -> list[tuple[str, Any]]:
    """Every upstream bundle as is, and every differential mutation."""
    plain = [(f"bundle:{path.name}", path) for path in sorted(BUNDLES.iterdir()) if path.is_dir()]
    mutated = [(f"mutation:{m.apply.__name__}", m) for m in MUTATIONS]
    return plain + mutated


@pytest.fixture(scope="module")
def snapshot() -> dict[str, Any]:
    """The committed snapshot, rewritten first when UPDATE_GOLDEN=1."""
    if UPDATING:
        return {}
    return dict(json.loads(SNAPSHOT.read_text(encoding="utf-8")))


@pytest.fixture(scope="module")
def collected() -> dict[str, Any]:
    """Collects reports during an update and writes them at module teardown."""
    reports: dict[str, Any] = {}
    yield reports
    if UPDATING:
        SNAPSHOT.write_text(json.dumps(reports, indent=1, sort_keys=True) + "\n", "utf-8")


@pytest.mark.parametrize(("name", "case"), cases(), ids=[name for name, _ in cases()])
def test_report_matches_snapshot(
    name: str,
    case: Any,
    tmp_path: Path,
    snapshot: dict[str, Any],
    collected: dict[str, Any],
) -> None:
    root = case if isinstance(case, Path) else mutated_copy(case, tmp_path)
    actual = report_of(root)
    collected[name] = actual
    if not UPDATING:
        assert actual == snapshot[name]


def test_snapshot_has_no_stale_cases(snapshot: dict[str, Any]) -> None:
    if UPDATING:
        pytest.skip("updating the snapshot")
    assert sorted(snapshot) == sorted(name for name, _ in cases())
