"""Tests for human curation: verify, deprecate, purge, status, and v0.1 migration."""

from __future__ import annotations

import datetime as dt
import textwrap
from pathlib import Path

import pytest

from knowledge.curate import Curator, Migrator
from knowledge.exceptions import BundleError
from knowledge.okf import Bundle, Document, Linter, Severity, Status, TrustTier

GENERATED = dt.datetime(2026, 11, 1, tzinfo=dt.UTC)
NOW = dt.datetime(2026, 12, 1, tzinfo=dt.UTC)

ROOT_INDEX = '---\nokf_version: "0.3"\n---\n\n# Concepts\n'


def write(root: Path, files: dict[str, str]) -> None:
    """Writes dedented files under a bundle root.

    Args:
        root: The bundle root.
        files: Relative path to file text.
    """
    for relative, text in files.items():
        target = root / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(textwrap.dedent(text).lstrip("\n"), encoding="utf-8")


def concept_text(extra: str = "") -> str:
    """A generated concept with optional extra frontmatter lines."""
    return (
        "---\ntype: Rule\ntitle: Tabs\ndescription: Use spaces.\n"
        'generated: { by: knowledge/0.2.0, at: "2026-11-01T00:00:00Z" }\n'
        f"{extra}---\n\nUse spaces, not tabs.\n"
    )


@pytest.fixture
def bundle_root(tmp_path: Path) -> Path:
    """A bundle with a root index, two concepts, and a replacement chain."""
    write(
        tmp_path,
        {
            "index.md": ROOT_INDEX,
            "rules/tabs.md": concept_text(),
            "rules/spaces.md": concept_text(),
        },
    )
    return tmp_path


def reload(root: Path, concept_id: str) -> Document:
    """Reads one concept's document from disk."""
    return Document((root / f"{concept_id}.md").read_text(encoding="utf-8"))


# -- verify ----------------------------------------------------------------


def test_verify_appends_an_event(bundle_root: Path) -> None:
    Curator(bundle_root, now=NOW).verify("rules/tabs", "human:ana")

    events = reload(bundle_root, "rules/tabs").get("verified")
    assert [dict(event) for event in events] == [{"by": "human:ana", "at": "2026-12-01T00:00:00Z"}]


def test_verify_turns_a_bare_mapping_into_a_list(tmp_path: Path) -> None:
    extra = 'verified: { by: "process:nightly", at: "2026-11-02T00:00:00Z" }\n'
    write(tmp_path, {"index.md": ROOT_INDEX, "tabs.md": concept_text(extra)})

    Curator(tmp_path, now=NOW).verify("tabs", "human:ana")

    events = reload(tmp_path, "tabs").get("verified")
    assert [event["by"] for event in events] == ["process:nightly", "human:ana"]


def test_verify_keeps_earlier_events(bundle_root: Path) -> None:
    Curator(bundle_root, now=NOW).verify("rules/tabs", "process:nightly")
    Curator(bundle_root, now=NOW + dt.timedelta(days=1)).verify("rules/tabs", "human:ana")

    events = reload(bundle_root, "rules/tabs").get("verified")
    assert [event["by"] for event in events] == ["process:nightly", "human:ana"]


def test_verify_accepts_md_suffix_and_leading_slash(bundle_root: Path) -> None:
    concept = Curator(bundle_root, now=NOW).verify("/rules/tabs.md", "human:ana")

    assert concept.concept_id == "rules/tabs"


@pytest.mark.parametrize("actor", ["ana", "human ana", "", "human:"])
def test_verify_rejects_malformed_actors(bundle_root: Path, actor: str) -> None:
    before = (bundle_root / "rules" / "tabs.md").read_bytes()

    with pytest.raises(BundleError):
        Curator(bundle_root, now=NOW).verify("rules/tabs", actor)

    assert (bundle_root / "rules" / "tabs.md").read_bytes() == before


def test_verify_rejects_unknown_concepts(bundle_root: Path) -> None:
    with pytest.raises(BundleError):
        Curator(bundle_root, now=NOW).verify("rules/missing", "human:ana")


def test_human_verify_after_generation_is_human_reviewed(bundle_root: Path) -> None:
    concept = Curator(bundle_root, now=NOW).verify("rules/tabs", "human:ana")

    assert concept.trust_tier is TrustTier.HUMAN_REVIEWED
    assert reload(bundle_root, "rules/tabs").get("generated")["at"] == "2026-11-01T00:00:00Z"


def test_human_verify_before_generation_is_not_current(bundle_root: Path) -> None:
    earlier = GENERATED - dt.timedelta(days=1)

    concept = Curator(bundle_root, now=earlier).verify("rules/tabs", "human:ana")

    assert concept.trust_tier is TrustTier.UNVERIFIED


def test_process_verify_is_machine_confirmed(bundle_root: Path) -> None:
    concept = Curator(bundle_root, now=NOW).verify("rules/tabs", "process:nightly")

    assert concept.trust_tier is TrustTier.MACHINE_CONFIRMED


def test_verify_leaves_the_body_alone(bundle_root: Path) -> None:
    before = reload(bundle_root, "rules/tabs").body

    Curator(bundle_root, now=NOW).verify("rules/tabs", "human:ana")

    assert reload(bundle_root, "rules/tabs").body == before


# -- deprecate and purge ---------------------------------------------------


def test_deprecate_without_replacement(bundle_root: Path) -> None:
    Curator(bundle_root, now=NOW).deprecate("rules/tabs")

    document = reload(bundle_root, "rules/tabs")
    assert document.get("status") == "deprecated"
    assert document.get("superseded_by") is None
    assert (bundle_root / "rules" / "tabs.md").is_file()


def test_deprecate_with_replacement(bundle_root: Path) -> None:
    Curator(bundle_root, now=NOW).deprecate("rules/tabs", superseded_by="/rules/spaces.md")

    document = reload(bundle_root, "rules/tabs")
    assert document.get("status") == "deprecated"
    assert document.get("superseded_by") == "/rules/spaces.md"


def test_deprecate_rejects_a_missing_replacement(bundle_root: Path) -> None:
    before = (bundle_root / "rules" / "tabs.md").read_bytes()

    with pytest.raises(BundleError):
        Curator(bundle_root, now=NOW).deprecate("rules/tabs", superseded_by="/rules/gone.md")

    assert (bundle_root / "rules" / "tabs.md").read_bytes() == before


def test_purge_deletes_the_file(bundle_root: Path) -> None:
    path = Curator(bundle_root, now=NOW).purge("rules/tabs")

    assert path == bundle_root / "rules" / "tabs.md"
    assert not path.exists()
    assert Bundle(bundle_root).concept("rules/tabs") is None


# -- status ----------------------------------------------------------------


@pytest.fixture
def status_root(tmp_path: Path) -> Path:
    """A bundle whose concepts cover each freshness and lifecycle case."""
    write(
        tmp_path,
        {
            "index.md": ROOT_INDEX,
            "fresh.md": concept_text('stale_after: "2027-01-01T00:00:00Z"\n'),
            "stale.md": concept_text('stale_after: "2026-11-15T00:00:00Z"\n'),
            "broken.md": concept_text("stale_after: next spring\n"),
            "plain.md": concept_text(),
            "old.md": concept_text("status: deprecated\nsuperseded_by: /middle.md\n"),
            "middle.md": concept_text("status: deprecated\nsuperseded_by: /plain.md\n"),
            "draft.md": concept_text("status: draft\n"),
            "odd.md": concept_text("status: archived\n"),
        },
    )
    Curator(tmp_path, now=NOW).verify("fresh", "human:ana")
    Curator(tmp_path, now=NOW).verify("stale", "process:nightly")
    return tmp_path


def rows_by_id(root: Path, current_only: bool = False) -> dict[str, dict[str, object]]:
    """Status rows keyed by concept id."""
    rows = Curator(root, now=NOW).status(current_only=current_only)
    return {row.concept_id: row.as_dict() for row in rows}


def test_status_reports_tier(status_root: Path) -> None:
    rows = rows_by_id(status_root)

    assert rows["fresh"]["tier"] == "human-reviewed"
    assert rows["stale"]["tier"] == "machine-confirmed"
    assert rows["plain"]["tier"] == "unverified"


def test_status_reports_freshness_from_stale_after(status_root: Path) -> None:
    rows = rows_by_id(status_root)

    assert rows["fresh"]["freshness"] == "fresh"
    assert rows["stale"]["freshness"] == "stale"
    assert rows["broken"]["freshness"] == "malformed"
    assert rows["plain"]["freshness"] == "unknown"


def test_status_reports_lifecycle_and_current_id(status_root: Path) -> None:
    rows = rows_by_id(status_root)

    assert rows["plain"]["status"] == Status.STABLE.value
    assert rows["odd"]["status"] == "archived"
    assert rows["old"]["status"] == "deprecated"
    assert rows["old"]["current_id"] == "plain"
    assert rows["middle"]["current_id"] == "plain"
    assert rows["plain"]["current_id"] == "plain"
    assert rows["fresh"]["attestable"] is False


def test_purge_removes_the_index_entry(tmp_path: Path) -> None:
    index = ROOT_INDEX + "\n* [Tabs](plain.md)\n* [Other](other.md)\n"
    write(tmp_path, {"index.md": index, "plain.md": concept_text(), "other.md": concept_text()})

    Curator(tmp_path, now=NOW).purge("plain")

    text = (tmp_path / "index.md").read_text(encoding="utf-8")
    assert "plain.md" not in text
    assert "* [Other](other.md)" in text
    assert "**Deletion**: plain.md" in (tmp_path / "log.md").read_text(encoding="utf-8")


def test_status_has_no_current_version_for_a_retired_concept(tmp_path: Path) -> None:
    write(tmp_path, {"index.md": ROOT_INDEX, "gone.md": concept_text("status: deprecated\n")})

    assert rows_by_id(tmp_path)["gone"]["current_id"] is None


def test_deprecate_logs_and_marks_the_index(tmp_path: Path) -> None:
    write(tmp_path, {"index.md": ROOT_INDEX + "\n* [Tabs](plain.md)\n", "plain.md": concept_text()})

    Curator(tmp_path, now=NOW).deprecate("plain")

    log = (tmp_path / "log.md").read_text(encoding="utf-8")
    assert f"## {NOW.date().isoformat()}" in log
    assert "**Deprecation**: [plain](plain.md)" in log
    assert "[Tabs (deprecated)](plain.md)" in (tmp_path / "index.md").read_text(encoding="utf-8")
    assert not [f for f in Linter(Bundle(tmp_path), NOW).run().findings if f.code.startswith("E")]


def test_status_rows_are_sorted(status_root: Path) -> None:
    ids = [row.concept_id for row in Curator(status_root, now=NOW).status()]

    assert ids == sorted(ids)


def test_status_current_only_skips_retired_and_unknown(status_root: Path) -> None:
    rows = rows_by_id(status_root, current_only=True)

    assert set(rows) == {"fresh", "stale", "broken", "plain", "draft"}


# -- migration -------------------------------------------------------------

V01_FILES = {
    "index.md": """
        ---
        type: bundle
        title: Legacy Notes
        ---

        # Concepts

        * [Tabs](rules/tabs.md) - Use spaces.
    """,
    "rules/index.md": """
        ---
        title: Rules
        ---

        # Rules

        * [Tabs](tabs.md) - Use spaces.
    """,
    "rules/tabs.md": """
        ---
        id: tabs
        title: Tabs
        description: Use spaces.
        type: concept
        tags: [style, whitespace]
        ---

        Use spaces, not tabs.
    """,
}


def test_migrator_upgrades_a_v01_bundle(tmp_path: Path) -> None:
    write(tmp_path, V01_FILES)
    concept_before = (tmp_path / "rules" / "tabs.md").read_bytes()

    changed = Migrator(tmp_path).run()

    assert sorted(changed) == ["index.md", "rules/index.md"]
    root = Document((tmp_path / "index.md").read_text(encoding="utf-8"))
    assert root.get("okf_version") == "0.3"
    assert root.get("type") == "bundle"
    assert root.get("title") == "Legacy Notes"
    assert 'okf_version: "0.3"' in (tmp_path / "index.md").read_text(encoding="utf-8")
    subdir = (tmp_path / "rules" / "index.md").read_text(encoding="utf-8")
    assert not Document(subdir).has_frontmatter
    assert subdir.startswith("# Rules")
    assert (tmp_path / "rules" / "tabs.md").read_bytes() == concept_before


def test_migrated_bundle_lints_without_errors(tmp_path: Path) -> None:
    write(tmp_path, V01_FILES)

    Migrator(tmp_path).run()

    report = Linter(Bundle(tmp_path), NOW).run()
    assert [f for f in report.findings if f.severity is Severity.ERROR] == []


def test_migrator_creates_a_missing_root_index(tmp_path: Path) -> None:
    write(tmp_path, {"tabs.md": V01_FILES["rules/tabs.md"]})

    changed = Migrator(tmp_path).run()

    assert changed == ["index.md"]
    assert Bundle(tmp_path).okf_version == "0.3"


def test_migrator_is_idempotent(tmp_path: Path) -> None:
    write(tmp_path, V01_FILES)
    Migrator(tmp_path).run()

    assert Migrator(tmp_path).run() == []
