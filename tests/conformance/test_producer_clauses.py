"""Conformance tests for the producer clauses that the compiler and curator meet.

Each test compiles a small Markdown source with :class:`VerbatimExtractor` and a
fixed clock (or curates the result) and checks the files on disk.
"""

from __future__ import annotations

import datetime as dt
from pathlib import Path

import pytest

from knowledge.compiler import (
    BuildResult,
    Change,
    Compiler,
    Conflict,
    Regenerated,
    Retired,
    Unchanged,
)
from knowledge.curate import Curator
from knowledge.extract import VerbatimExtractor
from knowledge.okf import OKF_VERSION, Bundle, Concept, Status, TrustTier
from knowledge.sources import Fetcher, Source
from tests.conformance.conftest import codes, lint

FIRST = dt.datetime(2026, 11, 1, tzinfo=dt.UTC)
SECOND = dt.datetime(2026, 11, 20, tzinfo=dt.UTC)

SOURCE = """\
# Metrics Handbook

## Revenue

### Gross Revenue

Gross revenue is the total of all invoices in a period. It excludes refunds.

### Index

The revenue index compares this year with the base year.

## Costs

### Log

The cost log lists every vendor payment with its approval.

### Overheads

Overheads are costs that no single product causes.
"""

COMPUTATION = """\
---
type: Attested Computation
title: Revenue total
description: Sums invoices for a year.
runtime: bigquery
parameters:
  - { name: year, type: integer, required: true }
attester:
  resource: https://attest.example.com/revenue
---

# Computation

```sql
SELECT SUM(amount) FROM invoices WHERE year = @year
```
"""


def compile_source(root: Path, text: str = SOURCE, at: dt.datetime = FIRST) -> BuildResult:
    """Builds the bundle at ``root/bundle`` from text written to ``root/source.md``.

    Args:
        root: The test directory.
        text: Markdown source text.
        at: The compiler clock.

    Returns:
        The build result.
    """
    path = root / "source.md"
    path.write_text(text, encoding="utf-8")
    source = Source.open(Fetcher().read_file(str(path)))
    compiler = Compiler(
        VerbatimExtractor(), clock=lambda: at, source_url="https://example.com/metrics.md"
    )
    return compiler.build(source, root / "bundle")


def concept(root: Path, concept_id: str) -> Concept:
    """Loads one concept from the compiled bundle."""
    found = Bundle(root / "bundle").concept(concept_id)
    assert found is not None, concept_id
    return found


def change_of(result: BuildResult, concept_id: str) -> type[Change]:
    """The change class the build chose for one concept."""
    return next(type(c) for c in result.changes if c.concept_id == concept_id)


@pytest.mark.clause("OKF-10.3-agent-no-edit-computation")
def test_build_and_update_never_modify_an_attested_computation(tmp_path: Path) -> None:
    bundle = tmp_path / "bundle"
    for relative in ("computations/revenue.md", "revenue/gross-revenue.md"):
        path = bundle / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(COMPUTATION, encoding="utf-8")

    first = compile_source(tmp_path)
    changed = SOURCE.replace("It excludes refunds.", "It excludes refunds and credits.")
    second = compile_source(tmp_path, changed, at=SECOND)

    for relative in ("computations/revenue.md", "revenue/gross-revenue.md"):
        assert (bundle / relative).read_text(encoding="utf-8") == COMPUTATION, relative
        assert relative not in first.files_written + second.files_written
    assert change_of(first, "revenue/gross-revenue") is Conflict
    assert change_of(second, "revenue/gross-revenue") is Conflict
    assert not any(c.concept_id == "computations/revenue" for c in second.changes)


@pytest.mark.clause("OKF-3.1-reserved-not-produced")
def test_compiler_never_writes_a_concept_named_index_or_log(tmp_path: Path) -> None:
    result = compile_source(tmp_path)
    bundle = Bundle(tmp_path / "bundle")

    ids = sorted(c.concept_id for c in bundle.concepts)
    assert "revenue/index-2" in ids
    assert "costs/log-2" in ids
    for concept_id in ids:
        assert concept_id.rsplit("/", 1)[-1] not in ("index", "log")
    for written in result.files_written:
        if written.rsplit("/", 1)[-1] in ("index.md", "log.md"):
            assert bundle.concept(written.removesuffix(".md")) is None
    assert codes(lint(bundle)) == []


@pytest.mark.clause("OKF-5.2-trivial-edit-keeps-generated-at")
def test_whitespace_only_source_change_keeps_generated_at(tmp_path: Path) -> None:
    compile_source(tmp_path)
    before = (tmp_path / "bundle" / "revenue" / "gross-revenue.md").read_bytes()
    reflowed = SOURCE.replace(
        "Gross revenue is the total of all invoices in a period. It excludes refunds.",
        "Gross revenue  is the total of all invoices\nin a period.   It excludes refunds.",
    )

    result = compile_source(tmp_path, reflowed, at=SECOND)

    assert change_of(result, "revenue/gross-revenue") is Unchanged
    assert concept(tmp_path, "revenue/gross-revenue").generated_at == FIRST
    assert (tmp_path / "bundle" / "revenue" / "gross-revenue.md").read_bytes() == before


@pytest.mark.clause("OKF-5.2-trivial-edit-keeps-generated-at")
def test_content_change_moves_generated_at(tmp_path: Path) -> None:
    compile_source(tmp_path)
    changed = SOURCE.replace("It excludes refunds.", "It excludes refunds and credits.")

    result = compile_source(tmp_path, changed, at=SECOND)

    assert change_of(result, "revenue/gross-revenue") is Regenerated
    assert concept(tmp_path, "revenue/gross-revenue").generated_at == SECOND


@pytest.mark.clause("OKF-5.3-keep-history")
def test_regeneration_keeps_earlier_verifications_as_history(tmp_path: Path) -> None:
    compile_source(tmp_path)
    Curator(tmp_path / "bundle", now=FIRST + dt.timedelta(days=1)).verify(
        "revenue/gross-revenue", "human:ana"
    )
    changed = SOURCE.replace("It excludes refunds.", "It excludes refunds and credits.")

    compile_source(tmp_path, changed, at=SECOND)

    regenerated = concept(tmp_path, "revenue/gross-revenue")
    events = [(str(e.by), e.at) for e in regenerated.verifications]
    assert ("human:ana", FIRST + dt.timedelta(days=1)) in events
    assert ("process:knowledge-quotecheck", FIRST) in events
    assert ("process:knowledge-quotecheck", SECOND) in events
    assert regenerated.trust_tier is TrustTier.MACHINE_CONFIRMED


@pytest.mark.clause("OKF-5.3-keep-history")
def test_curator_verify_keeps_earlier_events(tmp_path: Path) -> None:
    compile_source(tmp_path)

    verified = Curator(tmp_path / "bundle", now=SECOND).verify("costs/overheads", "human:ana")

    assert [str(e.by) for e in verified.verifications] == [
        "process:knowledge-quotecheck",
        "human:ana",
    ]
    assert verified.trust_tier is TrustTier.HUMAN_REVIEWED


@pytest.mark.clause("OKF-5.4-retire-not-delete")
def test_removed_section_keeps_its_file_as_deprecated(tmp_path: Path) -> None:
    compile_source(tmp_path)
    removed = SOURCE.replace(
        "### Overheads\n\nOverheads are costs that no single product causes.\n", ""
    )

    result = compile_source(tmp_path, removed, at=SECOND)

    assert change_of(result, "costs/overheads") is Retired
    retired = concept(tmp_path, "costs/overheads")
    assert retired.path.is_file()
    assert retired.status is Status.DEPRECATED
    assert "Overheads are costs" in retired.document.body


@pytest.mark.clause("OKF-5.4-retire-not-delete")
def test_curator_deprecate_keeps_the_file_and_links_the_replacement(tmp_path: Path) -> None:
    compile_source(tmp_path)

    Curator(tmp_path / "bundle", now=SECOND).deprecate(
        "revenue/index-2", superseded_by="/revenue/gross-revenue.md"
    )

    old = concept(tmp_path, "revenue/index-2")
    assert old.status is Status.DEPRECATED
    assert old.superseded_by == "/revenue/gross-revenue.md"
    assert old.bundle.current(old).concept_id == "revenue/gross-revenue"


@pytest.mark.clause("OKF-5.5-no-invented-stale-after")
def test_compiled_concepts_have_no_stale_after(tmp_path: Path) -> None:
    compile_source(tmp_path)
    changed = SOURCE.replace("It excludes refunds.", "It excludes refunds and credits.")
    compile_source(tmp_path, changed, at=SECOND)

    concepts = Bundle(tmp_path / "bundle").concepts
    assert concepts
    for item in concepts:
        assert "stale_after" not in item.document.frontmatter, item.concept_id
        assert item.freshness(SECOND) == "unknown"


@pytest.mark.clause("OKF-8-entry-description")
def test_index_entries_carry_concept_descriptions(tmp_path: Path) -> None:
    compile_source(tmp_path)
    bundle = Bundle(tmp_path / "bundle")

    for item in bundle.concepts:
        directory, name = item.concept_id.rsplit("/", 1)
        index = (bundle.root / directory / "index.md").read_text(encoding="utf-8")
        assert item.description
        assert f"]({name}.md) - {item.description}" in index


@pytest.mark.clause("OKF-8.1-declare-version")
def test_build_writes_root_index_with_okf_version(tmp_path: Path) -> None:
    compile_source(tmp_path)
    bundle = Bundle(tmp_path / "bundle")

    assert bundle.root_index is not None
    assert bundle.okf_version == OKF_VERSION
    assert 'okf_version: "0.3"' in bundle.root_index.path.read_text(encoding="utf-8")
    assert "W125" not in codes(lint(bundle))


@pytest.mark.clause("OKF-8.1-keep-root-frontmatter")
def test_rebuild_keeps_root_index_frontmatter(tmp_path: Path) -> None:
    root = tmp_path / "bundle"
    root.mkdir()
    (root / "index.md").write_text(
        '---\nokf_version: "0.3"\ntitle: Finance Metrics\nlicense: CC-BY-4.0\n'
        "x-team: finance\n---\n\n# Old body\n",
        encoding="utf-8",
    )

    compile_source(tmp_path)
    changed = SOURCE.replace("It excludes refunds.", "It excludes refunds and credits.")
    compile_source(tmp_path, changed, at=SECOND)

    index = Bundle(root).root_index
    assert index is not None
    assert dict(index.document.frontmatter) == {
        "okf_version": "0.3",
        "title": "Finance Metrics",
        "license": "CC-BY-4.0",
        "x-team": "finance",
    }
    assert "# Old body" not in index.document.body
