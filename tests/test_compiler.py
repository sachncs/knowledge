"""Tests for compiling a Markdown source into an OKF v0.3 bundle and keeping it current.

Every build uses :class:`VerbatimExtractor` and a fixed clock, so the tests are
offline and deterministic.
"""

from __future__ import annotations

import datetime as dt
from pathlib import Path

import pytest

from knowledge.compiler import (
    BuildResult,
    Compiler,
    Conflict,
    Outline,
    Regenerated,
    Retired,
    Unchanged,
)
from knowledge.curate import Curator
from knowledge.extract import VerbatimExtractor
from knowledge.okf import (
    OKF_VERSION,
    Bundle,
    Concept,
    Document,
    Linter,
    Severity,
    Status,
    TrustTier,
)
from knowledge.sources import Fetcher, Source

FIRST = dt.datetime(2026, 11, 1, tzinfo=dt.UTC)
SECOND = dt.datetime(2026, 11, 20, tzinfo=dt.UTC)
LINT_AT = dt.datetime(2026, 12, 1, tzinfo=dt.UTC)
SOURCE_URL = "https://example.com/guide/style.md"

GUIDE = """\
# Style Guide

## Naming

### Variables

Use lower case words for variables. See [functions](#functions) for verbs.

#### Pros

Names are easy to read in every module.

#### Cons

Names can get long in deeply nested code.

<a id="functions"></a>
### Functions

Functions start with a verb. Read the [reference](docs/ref.html) for details.

## Layout

### Indentation

Indent every block with four spaces. Never mix tabs and spaces in one file.
Continuation lines align with the opening bracket of the call they belong to.

### Index

Keep an alphabetical index of modules at the top of each package.

### Log

Record every layout change in the package changelog.
"""

CONCEPT_IDS = [
    "naming/variables",
    "naming/functions",
    "layout/indentation",
    "layout/index-2",
    "layout/log-2",
]


def compile_guide(tmp_path: Path, text: str = GUIDE, at: dt.datetime = FIRST) -> BuildResult:
    """Writes the source to tmp_path and builds the bundle at ``tmp_path/bundle``.

    Args:
        tmp_path: The test directory.
        text: Markdown source text.
        at: The compiler clock.

    Returns:
        The build result.
    """
    path = tmp_path / "guide.md"
    path.write_text(text, encoding="utf-8")
    source = Source.open(Fetcher().read_file(str(path)))
    compiler = Compiler(VerbatimExtractor(), clock=lambda: at, source_url=SOURCE_URL)
    return compiler.build(source, tmp_path / "bundle")


def kinds(result: BuildResult) -> dict[str, str]:
    """Maps each concept id to the name of its change class."""
    return {change.concept_id: type(change).__name__ for change in result.changes}


def snapshot(root: Path) -> dict[str, bytes]:
    """Reads every file under a directory, keyed by relative path."""
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob("*") if p.is_file()}


def concept(root: Path, concept_id: str) -> Concept:
    """Loads one concept from a freshly opened bundle."""
    found = Bundle(root).concept(concept_id)
    assert found is not None, concept_id
    return found


def source_of(text: str, tmp_path: Path) -> Source:
    """Opens Markdown text written to ``tmp_path/source.md`` as a source."""
    path = tmp_path / "source.md"
    path.write_text(text, encoding="utf-8")
    return Source.open(Fetcher().read_file(str(path)))


# -- outline ---------------------------------------------------------------


def test_outline_merges_deeper_headings_into_their_concept(tmp_path: Path) -> None:
    planned, directories = Outline().plan(source_of(GUIDE, tmp_path))

    assert [item.concept_id for item in planned] == CONCEPT_IDS
    variables = planned[0].section
    assert "## Pros" in variables.text
    assert "## Cons" in variables.text
    assert "Names can get long" in variables.text
    assert directories == {"naming": "Naming", "layout": "Layout"}


def test_outline_depth_one_merges_rules_into_groups(tmp_path: Path) -> None:
    planned, directories = Outline(depth=1).plan(source_of(GUIDE, tmp_path))

    assert [item.concept_id for item in planned] == ["naming", "layout"]
    assert directories == {}
    naming = planned[0].section.text
    assert "## Variables" in naming
    assert "### Pros" in naming
    assert "## Functions" in naming


def test_outline_rejects_depth_below_one() -> None:
    with pytest.raises(ValueError):
        Outline(depth=0)


def test_outline_suffixes_duplicate_ids(tmp_path: Path) -> None:
    text = "# Doc\n\n## Rules\n\n### Tabs\n\nOne.\n\n### Spaces\n\nTwo.\n\n### Tabs\n\nThree.\n"

    planned, _ = Outline().plan(source_of(text, tmp_path))

    assert [item.concept_id for item in planned] == ["rules/tabs", "rules/spaces", "rules/tabs-2"]


def test_outline_never_uses_reserved_names_as_ids(tmp_path: Path) -> None:
    text = "# Doc\n\n## Index\n\nAn index.\n\n## Log\n\nA log.\n\n## Other\n\nMore.\n"

    planned, _ = Outline(depth=1).plan(source_of(text, tmp_path))

    assert [item.concept_id for item in planned] == ["index-2", "log-2", "other"]


def test_outline_ids_ignore_section_numbers(tmp_path: Path) -> None:
    text = "# Doc\n\n## 2.1 Naming Rules\n\nUse words.\n"

    planned, _ = Outline(depth=1).plan(source_of(text, tmp_path))

    assert [item.concept_id for item in planned] == ["naming-rules"]
    assert planned[0].section.title == "Naming Rules"


# -- first build -----------------------------------------------------------


def test_build_writes_concepts_and_indexes(tmp_path: Path) -> None:
    result = compile_guide(tmp_path)
    root = tmp_path / "bundle"

    bundle = Bundle(root)
    assert sorted(c.concept_id for c in bundle.concepts) == sorted(CONCEPT_IDS)
    assert set(kinds(result).values()) == {"Added"}
    for directory in ("naming", "layout"):
        index = Document((root / directory / "index.md").read_text(encoding="utf-8"))
        assert not index.has_frontmatter
    root_index = bundle.root_index
    assert root_index is not None
    assert root_index.okf_version == OKF_VERSION
    assert root_index.document.get("title") == "Style Guide"
    assert "(naming/)" in root_index.document.body
    assert "(layout/)" in root_index.document.body


def test_build_writes_a_log_entry_per_created_concept(tmp_path: Path) -> None:
    result = compile_guide(tmp_path)

    assert "log.md" in result.files_written
    log = (tmp_path / "bundle" / "log.md").read_text(encoding="utf-8")
    assert "## 2026-11-01" in log
    for concept_id in CONCEPT_IDS:
        assert f"({concept_id}.md)" in log


def test_build_lints_clean(tmp_path: Path) -> None:
    compile_guide(tmp_path)

    report = Linter(Bundle(tmp_path / "bundle"), LINT_AT).run()

    serious = [f for f in report.findings if f.severity is not Severity.INFO]
    assert serious == []


def test_build_records_provenance_and_trust(tmp_path: Path) -> None:
    compile_guide(tmp_path)

    functions = concept(tmp_path / "bundle", "naming/functions")
    assert functions.generated_at == FIRST
    assert functions.trust_tier is TrustTier.MACHINE_CONFIRMED
    assert functions.sources[0]["resource"] == f"{SOURCE_URL}#functions"
    assert functions.status is Status.STABLE


def test_anchor_links_become_resolvable_concept_links(tmp_path: Path) -> None:
    compile_guide(tmp_path)
    root = tmp_path / "bundle"
    variables = concept(root, "naming/variables")

    targets = [link.target for link in variables.body.links]

    assert "functions.md" in targets
    assert not any(target.startswith("#") for target in targets)
    resolution = variables.bundle.resolve(variables.path, "functions.md", field=False)
    assert resolution.kind == "found"
    assert resolution.path == root / "naming" / "functions.md"


def test_relative_links_become_absolute_against_source_url(tmp_path: Path) -> None:
    compile_guide(tmp_path)

    functions = concept(tmp_path / "bundle", "naming/functions")

    assert [link.target for link in functions.body.links] == [
        "https://example.com/guide/docs/ref.html"
    ]


# -- updates ---------------------------------------------------------------


def test_second_build_is_a_noop(tmp_path: Path) -> None:
    compile_guide(tmp_path)
    before = snapshot(tmp_path / "bundle")

    result = compile_guide(tmp_path, at=SECOND)

    assert result.files_written == []
    assert result.is_noop
    assert set(kinds(result).values()) == {"Unchanged"}
    assert snapshot(tmp_path / "bundle") == before


def test_changed_section_regenerates_only_that_concept(tmp_path: Path) -> None:
    compile_guide(tmp_path)
    root = tmp_path / "bundle"
    before = snapshot(root)

    changed = GUIDE.replace("start with a verb", "start with a strong verb")
    result = compile_guide(tmp_path, changed, at=SECOND)

    assert [c.concept_id for c in result.changes if isinstance(c, Regenerated)] == [
        "naming/functions"
    ]
    assert {type(c) for c in result.changes if c.concept_id != "naming/functions"} == {Unchanged}
    functions = concept(root, "naming/functions")
    assert functions.generated_at == SECOND
    assert "strong verb" in functions.document.body
    after = snapshot(root)
    for concept_id in CONCEPT_IDS:
        if concept_id != "naming/functions":
            assert after[f"{concept_id}.md"] == before[f"{concept_id}.md"], concept_id
    assert after["layout/index.md"] == before["layout/index.md"]


def test_hand_edit_with_source_change_is_a_conflict(tmp_path: Path) -> None:
    compile_guide(tmp_path)
    path = tmp_path / "bundle" / "naming" / "functions.md"
    path.write_text(path.read_text(encoding="utf-8") + "\nA note from a reviewer.\n")
    edited = path.read_bytes()

    changed = GUIDE.replace("start with a verb", "start with a strong verb")
    result = compile_guide(tmp_path, changed, at=SECOND)

    assert kinds(result)["naming/functions"] == "Conflict"
    assert [c.concept_id for c in result.conflicts] == ["naming/functions"]
    assert path.read_bytes() == edited


def test_hand_edit_without_source_change_is_kept(tmp_path: Path) -> None:
    compile_guide(tmp_path)
    path = tmp_path / "bundle" / "naming" / "functions.md"
    path.write_text(path.read_text(encoding="utf-8") + "\nA note from a reviewer.\n")
    edited = path.read_bytes()

    result = compile_guide(tmp_path, at=SECOND)

    assert kinds(result)["naming/functions"] == "Unchanged"
    assert path.read_bytes() == edited


def test_hand_edited_description_counts_as_an_edit(tmp_path: Path) -> None:
    compile_guide(tmp_path)
    functions = concept(tmp_path / "bundle", "naming/functions")
    functions.document.set("description", "How to name functions, as agreed by the team.")
    functions.save()
    edited = functions.path.read_bytes()

    changed = GUIDE.replace("start with a verb", "start with a strong verb")
    result = compile_guide(tmp_path, changed, at=SECOND)

    assert kinds(result)["naming/functions"] == "Conflict"
    assert functions.path.read_bytes() == edited


def test_removed_section_is_retired_not_deleted(tmp_path: Path) -> None:
    compile_guide(tmp_path)
    removed = GUIDE.replace("### Log\n\nRecord every layout change in the package changelog.\n", "")

    result = compile_guide(tmp_path, removed, at=SECOND)

    retired = [c for c in result.changes if isinstance(c, Retired)]
    assert [c.concept_id for c in retired] == ["layout/log-2"]
    assert retired[0].superseded_by is None
    log = concept(tmp_path / "bundle", "layout/log-2")
    assert log.status is Status.DEPRECATED
    assert log.superseded_by is None
    assert "(deprecated)" in (tmp_path / "bundle" / "layout" / "index.md").read_text()


def test_retired_concept_stays_unchanged_on_later_builds(tmp_path: Path) -> None:
    compile_guide(tmp_path)
    removed = GUIDE.replace("### Log\n\nRecord every layout change in the package changelog.\n", "")
    compile_guide(tmp_path, removed, at=SECOND)
    before = snapshot(tmp_path / "bundle")

    result = compile_guide(tmp_path, removed, at=SECOND + dt.timedelta(days=1))

    assert kinds(result)["layout/log-2"] == "Unchanged"
    assert snapshot(tmp_path / "bundle") == before


def test_renamed_section_is_retired_with_superseded_by(tmp_path: Path) -> None:
    compile_guide(tmp_path)
    renamed = GUIDE.replace("### Indentation", "### Indenting Code")

    result = compile_guide(tmp_path, renamed, at=SECOND)

    assert kinds(result)["layout/indenting-code"] == "Added"
    retired = [c for c in result.changes if isinstance(c, Retired)]
    assert [(c.concept_id, c.superseded_by) for c in retired] == [
        ("layout/indentation", "/layout/indenting-code.md")
    ]
    root = tmp_path / "bundle"
    old = concept(root, "layout/indentation")
    assert old.status is Status.DEPRECATED
    assert old.bundle.current(old).concept_id == "layout/indenting-code"


def test_moved_section_is_retired_with_superseded_by(tmp_path: Path) -> None:
    paragraph = (
        "Indent every block with four spaces. Never mix tabs and spaces in one file. "
        "Continuation lines align with the opening bracket of the call they belong to. "
        "Blank lines separate top-level definitions, and one blank line separates methods. "
        "Long expressions break before binary operators so the operator starts the line. "
        "Comments sit at the same indentation as the code they describe.\n"
    )
    long_guide = GUIDE.replace(
        "Indent every block with four spaces. Never mix tabs and spaces in one file.\n"
        "Continuation lines align with the opening bracket of the call they belong to.\n",
        paragraph,
    )
    compile_guide(tmp_path, long_guide)
    block = f"### Indentation\n\n{paragraph}\n"
    moved = long_guide.replace(block, "").replace("## Naming\n\n", "## Naming\n\n" + block)

    result = compile_guide(tmp_path, moved, at=SECOND)

    assert kinds(result)["naming/indentation"] == "Added"
    retired = [c for c in result.changes if isinstance(c, Retired)]
    assert [(c.concept_id, c.superseded_by) for c in retired] == [
        ("layout/indentation", "/naming/indentation.md")
    ]
    old = concept(tmp_path / "bundle", "layout/indentation")
    assert old.status is Status.DEPRECATED
    assert old.bundle.current(old).concept_id == "naming/indentation"


def test_unmanaged_file_at_planned_path_is_not_overwritten(tmp_path: Path) -> None:
    path = tmp_path / "bundle" / "naming" / "variables.md"
    path.parent.mkdir(parents=True)
    path.write_text("---\ntype: Rule\ntitle: Variables\n---\n\nOur own rule.\n")
    written = path.read_bytes()

    result = compile_guide(tmp_path)

    assert kinds(result)["naming/variables"] == "Conflict"
    assert "naming/variables.md" not in result.files_written
    assert path.read_bytes() == written


def test_human_verification_is_history_after_regeneration(tmp_path: Path) -> None:
    compile_guide(tmp_path)
    root = tmp_path / "bundle"
    Curator(root, now=FIRST + dt.timedelta(days=2)).verify("naming/functions", "human:ana")
    assert concept(root, "naming/functions").trust_tier is TrustTier.HUMAN_REVIEWED

    changed = GUIDE.replace("start with a verb", "start with a strong verb")
    result = compile_guide(tmp_path, changed, at=SECOND)

    assert kinds(result)["naming/functions"] == "Regenerated"
    functions = concept(root, "naming/functions")
    by = [str(event.by) for event in functions.verifications]
    assert "human:ana" in by
    assert functions.trust_tier is TrustTier.MACHINE_CONFIRMED


def test_extension_keys_survive_regeneration(tmp_path: Path) -> None:
    compile_guide(tmp_path)
    root = tmp_path / "bundle"
    functions = concept(root, "naming/functions")
    functions.document.set("x-team", "platform")
    functions.save()

    changed = GUIDE.replace("start with a verb", "start with a strong verb")
    result = compile_guide(tmp_path, changed, at=SECOND)

    assert kinds(result)["naming/functions"] == "Regenerated"
    assert concept(root, "naming/functions").document.get("x-team") == "platform"


def test_root_index_frontmatter_written_by_a_person_is_kept(tmp_path: Path) -> None:
    compile_guide(tmp_path)
    root = tmp_path / "bundle"
    index = Bundle(root).root_index
    assert index is not None
    index.document.set("title", "Platform Style Guide")
    index.document.set("x-team", "platform")
    index.save()

    changed = GUIDE.replace("start with a verb", "start with a strong verb")
    compile_guide(tmp_path, changed, at=SECOND)

    kept = Bundle(root).root_index
    assert kept is not None
    assert kept.document.get("title") == "Platform Style Guide"
    assert kept.document.get("x-team") == "platform"
    assert kept.okf_version == OKF_VERSION


def test_existing_root_index_without_version_gains_it(tmp_path: Path) -> None:
    root = tmp_path / "bundle"
    root.mkdir()
    (root / "index.md").write_text("---\ntitle: Team Notes\n---\n\n# Notes\n")

    compile_guide(tmp_path)

    index = Bundle(root).root_index
    assert index is not None
    assert index.document.get("title") == "Team Notes"
    assert index.okf_version == OKF_VERSION


def test_conflict_is_described_as_not_overwritten() -> None:
    assert "not overwritten" in Conflict("a/b").describe()


def test_deprecation_by_a_person_survives_rebuild(tmp_path: Path) -> None:
    compile_guide(tmp_path)
    root = tmp_path / "bundle"
    Curator(root, now=SECOND).deprecate("naming/functions")

    compile_guide(tmp_path, at=SECOND + dt.timedelta(days=1))

    assert concept(root, "naming/functions").status is Status.DEPRECATED


def test_local_source_resource_resolves_from_nested_concepts(tmp_path: Path) -> None:
    path = tmp_path / "guide.md"
    path.write_text(GUIDE, encoding="utf-8")
    root = tmp_path / "bundle"
    Compiler(VerbatimExtractor(), clock=lambda: FIRST).build(
        Source.open(Fetcher().read_file(str(path))), root
    )

    nested = concept(root, "naming/functions")
    resource = nested.sources[0]["resource"].split("#", 1)[0]

    assert (nested.path.parent / resource).resolve() == path.resolve()
    assert not Linter(Bundle(root), LINT_AT).run().findings
