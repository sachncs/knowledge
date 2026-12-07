"""Tests for the :class:`knowledge.Knowledge` SDK on temporary bundles.

No test calls a model: builds use ``offline=True`` or a fake extractor.
"""

from __future__ import annotations

import datetime as dt
from pathlib import Path

import pytest

from knowledge.compiler import Added, Regenerated, Unchanged
from knowledge.exceptions import BundleError, KnowledgeError
from knowledge.extract import Draft, Extractor
from knowledge.okf import Bundle
from knowledge.sdk import Knowledge
from knowledge.sources import Section

NOW = dt.datetime(2026, 12, 1, tzinfo=dt.UTC)
LATER = dt.datetime(2026, 12, 2, tzinfo=dt.UTC)

GUIDE = """\
# Style Guide

Intro paragraph about the guide.

## Naming

Use snake_case for functions.

## Imports

Import modules, not names.
"""


class FakeExtractor(Extractor):
    """Returns a fixed draft and records the sections it saw."""

    def __init__(self) -> None:
        """Starts with no calls."""
        self.titles: list[str] = []

    @property
    def actor(self) -> str:
        """A tool actor distinct from the built-in extractors."""
        return "fake-extractor/1.0"

    def extract(self, section: Section, document: str) -> Draft:
        """Returns a marker body for the section."""
        self.titles.append(section.title)
        return Draft(f"Fake {section.title}.", "Fake", ["fake"], f"FAKE BODY {section.title}\n")


@pytest.fixture
def guide(tmp_path: Path) -> Path:
    """A Markdown source with two concept sections."""
    path = tmp_path / "guide.md"
    path.write_text(GUIDE, encoding="utf-8")
    return path


@pytest.fixture
def bundle(guide: Path) -> Path:
    """A bundle compiled offline from ``guide`` at NOW."""
    root = guide.parent / "bundle"
    Knowledge(offline=True).build(str(guide), root, license="CC0-1.0", now=NOW)
    return root


def test_build_offline(guide: Path) -> None:
    """build writes one concept per section and a root index declaring 0.3."""
    root = guide.parent / "bundle"
    result = Knowledge(offline=True).build(str(guide), root, title="Guide", now=NOW)
    assert result.count(Added) == 2
    assert not result.conflicts
    assert "index.md" in result.files_written
    assert result.summary().startswith("2 added")
    opened = Bundle(root)
    assert opened.okf_version == "0.3"
    assert sorted(c.concept_id for c in opened.concepts) == ["imports", "naming"]
    naming = opened.concept("naming")
    assert naming is not None
    assert "Use snake_case for functions." in naming.document.body
    assert naming.document.get("generated")["at"] == "2026-12-01T00:00:00Z"


def test_build_twice_is_noop(guide: Path, bundle: Path) -> None:
    """A second build from the same source writes nothing."""
    result = Knowledge(offline=True).build(str(guide), bundle, now=LATER)
    assert result.is_noop
    assert result.count(Unchanged) == 2


def test_update_is_build(guide: Path, bundle: Path) -> None:
    """update regenerates a concept whose section changed."""
    guide.write_text(GUIDE.replace("snake_case", "lower_case"), encoding="utf-8")
    result = Knowledge(offline=True).update(str(guide), bundle, now=LATER)
    assert result.count(Regenerated) == 1
    assert "lower_case" in (bundle / "naming.md").read_text(encoding="utf-8")


def test_check_clean_bundle(guide: Path, bundle: Path) -> None:
    """check returns no changes for an up-to-date bundle."""
    assert Knowledge(offline=True).check(str(guide), bundle) == []


def test_check_lists_pending_and_writes_nothing(guide: Path, bundle: Path) -> None:
    """check reports pending changes after the source changes, without writing."""
    guide.write_text(GUIDE + "\n## Testing\n\nWrite tests.\n", encoding="utf-8")
    before = {p: p.read_bytes() for p in bundle.rglob("*") if p.is_file()}
    pending = Knowledge(offline=True).check(str(guide), bundle)
    assert [(c.verb, c.concept_id) for c in pending] == [("added", "testing")]
    assert {p: p.read_bytes() for p in bundle.rglob("*") if p.is_file()} == before


def test_lint_conformant(bundle: Path) -> None:
    """lint on a freshly built bundle finds no errors or warnings."""
    report = Knowledge.lint(bundle, now=NOW)
    assert report.is_conformant
    assert report.exit_code(strict=True) == 0
    assert report.files_checked == 4


@pytest.mark.clause("OKF-4-yaml-1.2-mapping")
def test_lint_error(tmp_path: Path) -> None:
    """lint reports an error for frontmatter that is not a mapping."""
    (tmp_path / "a.md").write_text("---\n- a\n---\nx\n", encoding="utf-8")
    report = Knowledge.lint(tmp_path)
    assert not report.is_conformant
    assert "E002" in [f.code for f in report.findings]


def test_status(bundle: Path) -> None:
    """status returns one row per concept, sorted by id."""
    rows = Knowledge.status(bundle)
    assert [row.concept_id for row in rows] == ["imports", "naming"]
    assert all(row.status == "stable" for row in rows)
    assert all(row.current_id == row.concept_id for row in rows)


@pytest.mark.clause("OKF-5.3-tier-order")
def test_verify_human(bundle: Path) -> None:
    """verify by a human gives the human-reviewed tier."""
    concept = Knowledge.verify(bundle, "naming", by="human:ana")
    assert concept.trust_tier.label == "human-reviewed"
    rows = {row.concept_id: row for row in Knowledge.status(bundle)}
    assert rows["naming"].tier == "human-reviewed"
    assert rows["imports"].tier != "human-reviewed"


@pytest.mark.clause("OKF-7-actor-forms")
def test_verify_bad_actor_raises(bundle: Path) -> None:
    """verify rejects an actor that is not a section 7 form."""
    with pytest.raises(BundleError):
        Knowledge.verify(bundle, "naming", by="ana")


def test_verify_unknown_concept_raises(bundle: Path) -> None:
    """verify raises for a concept that is not in the bundle."""
    with pytest.raises(BundleError):
        Knowledge.verify(bundle, "nope", by="human:ana")


@pytest.mark.clause("OKF-5.4-follow-superseded")
def test_deprecate_superseded_by(bundle: Path) -> None:
    """deprecate keeps the file and status follows superseded_by."""
    concept = Knowledge.deprecate(bundle, "imports", superseded_by="naming.md")
    assert concept.document.get("status") == "deprecated"
    assert (bundle / "imports.md").exists()
    rows = {row.concept_id: row for row in Knowledge.status(bundle)}
    assert rows["imports"].current_id == "naming"
    current = Knowledge.status(bundle, current_only=True)
    assert [row.concept_id for row in current] == ["naming"]


def test_deprecate_missing_target_raises(bundle: Path) -> None:
    """deprecate refuses a replacement that is not in the bundle."""
    with pytest.raises(KnowledgeError):
        Knowledge.deprecate(bundle, "imports", superseded_by="gone.md")


def test_migrate(tmp_path: Path) -> None:
    """migrate adds okf_version to the root index and is idempotent."""
    (tmp_path / "index.md").write_text("---\ntitle: Old\n---\n# Concepts\n", encoding="utf-8")
    (tmp_path / "x.md").write_text("---\ntype: concept\n---\nhi\n", encoding="utf-8")
    assert Knowledge.migrate(tmp_path) == ["index.md"]
    assert Bundle(tmp_path).okf_version == "0.3"
    assert Knowledge.migrate(tmp_path) == []


def test_custom_extractor_is_used(guide: Path) -> None:
    """Knowledge(extractor=...) uses that extractor instead of a model or verbatim copy."""
    fake = FakeExtractor()
    root = guide.parent / "bundle"
    result = Knowledge(extractor=fake).build(str(guide), root, now=NOW)
    assert result.count(Added) == 2
    assert sorted(fake.titles) == ["Imports", "Naming"]
    naming = Bundle(root).concept("naming")
    assert naming is not None
    assert "FAKE BODY Naming" in naming.document.body
    assert naming.type == "Fake"
    assert naming.document.get("generated")["by"] == "fake-extractor/1.0"


def test_custom_extractor_overrides_offline(guide: Path) -> None:
    """An explicit extractor wins over offline=True."""
    fake = FakeExtractor()
    root = guide.parent / "bundle"
    Knowledge(offline=True, extractor=fake).build(str(guide), root, now=NOW)
    assert len(fake.titles) == 2
    assert "FAKE BODY" in (root / "naming.md").read_text(encoding="utf-8")
