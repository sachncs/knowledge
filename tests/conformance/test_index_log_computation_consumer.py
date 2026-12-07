"""Conformance tests for index and log files, attested computations, and consumer rules.

Covers SPEC.md §8 (index files), §9 (log files), §10.2 and §10.3 (attested
computation contract and locating the computation), §11.2 (consumer rules for
absent, empty, and unexpected values), §12 (unknown versions), and Appendix
B.1 (the legacy v0.1 ``timestamp``).
"""

from __future__ import annotations

import datetime as dt

import pytest

from knowledge.okf import (
    AttestedComputation,
    Concept,
    IndexFile,
    LogFile,
    Report,
    Severity,
    Status,
    TrustTier,
)
from tests.conformance.conftest import NOW, BundleFactory, codes, lint

ROOT_INDEX = """\
---
okf_version: "0.3"
---
# Bundle
"""

COMPUTATION_HEAD = """\
---
type: Attested Computation
title: Revenue
description: Revenue for a year.
runtime: bigquery
attester:
  resource: /attest.py
---
"""


def errors(report: Report, path: str | None = None) -> list[str]:
    """Codes of error findings, optionally for one path.

    Args:
        report: A lint report.
        path: Bundle-relative path to filter on.

    Returns:
        The error codes.
    """
    return [
        f.code
        for f in report.findings
        if f.severity is Severity.ERROR and (path is None or f.path == path)
    ]


def clauses(report: Report, path: str) -> list[str]:
    """Clause ids of all findings for one path.

    Args:
        report: A lint report.
        path: Bundle-relative path.

    Returns:
        The clause ids.
    """
    return [f.clause for f in report.findings if f.path == path]


def computation(
    make_bundle: BundleFactory, body: str, extra: dict[str, str] | None = None
) -> AttestedComputation:
    """Builds a bundle with one Attested Computation at ``comp.md``.

    Args:
        make_bundle: The bundle factory fixture.
        body: The Markdown body after the standard frontmatter.
        extra: More files to write.

    Returns:
        The loaded AttestedComputation.
    """
    files = {
        "index.md": ROOT_INDEX,
        "attest.py": "print('ok')\n",
        "comp.md": COMPUTATION_HEAD + body,
    }
    files.update(extra or {})
    bundle = make_bundle(files)
    item = bundle.concept("comp")
    assert isinstance(item, AttestedComputation)
    return item


def concept(
    make_bundle: BundleFactory,
    frontmatter: str,
    body: str = "# Body\n",
    root_index: str | None = ROOT_INDEX,
) -> Concept:
    """Builds a bundle with one concept at ``c.md``.

    Args:
        make_bundle: The bundle factory fixture.
        frontmatter: YAML lines inside the frontmatter block.
        body: The Markdown body.
        root_index: Root index.md text; None for a bundle that declares no
            version (where the pre-v0.3 fallbacks of §12.1 apply).

    Returns:
        The loaded concept.
    """
    files = {"c.md": f"---\n{frontmatter}---\n{body}"}
    if root_index is not None:
        files["index.md"] = root_index
    bundle = make_bundle(files)
    item = bundle.concept("c")
    assert item is not None
    return item


# -- §8 index files --------------------------------------------------------


@pytest.mark.clause("OKF-8-subdir-index-no-frontmatter")
def test_subdir_index_with_frontmatter_is_an_error(make_bundle: BundleFactory) -> None:
    """§8: "An index file in a subdirectory has no frontmatter." (§11.1 item 2)."""
    bundle = make_bundle(
        {"index.md": ROOT_INDEX, "tables/index.md": "---\ntitle: Tables\n---\n# Tables\n"}
    )
    report = lint(bundle)
    assert "OKF-8-subdir-index-no-frontmatter" in clauses(report, "tables/index.md")
    assert errors(report, "tables/index.md")
    assert not report.is_conformant


@pytest.mark.clause("OKF-8-subdir-index-no-frontmatter")
def test_subdir_index_without_frontmatter_is_clean(make_bundle: BundleFactory) -> None:
    """§8: a subdirectory index is a body of headed sections with link entries."""
    bundle = make_bundle(
        {
            "index.md": ROOT_INDEX,
            "a/b/index.md": "# Section\n\n* [Item](item.md) - an item\n",
            "a/b/item.md": "---\ntype: Note\ndescription: An item.\n---\n# Item\n",
        }
    )
    report = lint(bundle)
    assert errors(report, "a/b/index.md") == []
    assert isinstance(next(f for f in bundle.files if f.rel == "a/b/index.md"), IndexFile)


@pytest.mark.clause("OKF-8-subdir-index-no-frontmatter")
def test_root_index_may_have_frontmatter(make_bundle: BundleFactory) -> None:
    """§8: "A bundle-root `index.md` MAY have frontmatter (§8.1)."."""
    report = lint(make_bundle({"index.md": ROOT_INDEX}))
    assert errors(report, "index.md") == []


@pytest.mark.clause("OKF-8-subdir-index-no-frontmatter")
def test_subdir_index_with_empty_frontmatter_block_is_an_error(make_bundle: BundleFactory) -> None:
    """§8: an empty ``---``/``---`` block is still a frontmatter block."""
    bundle = make_bundle({"index.md": ROOT_INDEX, "x/index.md": "---\n---\n# X\n"})
    assert "OKF-8-subdir-index-no-frontmatter" in clauses(lint(bundle), "x/index.md")


# -- §9 log files ----------------------------------------------------------


@pytest.mark.clause("OKF-9-date-headings")
def test_log_with_iso_date_headings_is_clean(make_bundle: BundleFactory) -> None:
    """§9: "Date headings MUST use the ISO 8601 `YYYY-MM-DD` form." The example passes."""
    log = """\
    # Directory Update Log

    ## 2026-05-22
    * **Update**: Added a table.

    ## 2026-05-15
    * **Initialization**: Created the structure.
    """
    report = lint(make_bundle({"index.md": ROOT_INDEX, "log.md": log}))
    assert codes(report, "log.md") == []


@pytest.mark.clause("OKF-9-date-headings")
@pytest.mark.parametrize("heading", ["May 22, 2026", "2026/05/22", "22-05-2026", "2026-5-2"])
def test_log_date_heading_in_other_form_is_an_error(
    make_bundle: BundleFactory, heading: str
) -> None:
    """§9: "Date headings MUST use the ISO 8601 `YYYY-MM-DD` form."."""
    log = f"# Log\n\n## {heading}\n* **Update**: x\n"
    report = lint(make_bundle({"index.md": ROOT_INDEX, "log.md": log}))
    assert errors(report, "log.md")
    assert "OKF-9-date-headings" in clauses(report, "log.md")


@pytest.mark.clause("OKF-9-date-headings")
def test_log_date_heading_must_be_a_real_date(make_bundle: BundleFactory) -> None:
    """§9: an ISO 8601 date has a month 01-12 and a valid day; ``2026-13-45`` is not one."""
    log = "# Log\n\n## 2026-13-45\n* **Update**: x\n"
    report = lint(make_bundle({"index.md": ROOT_INDEX, "log.md": log}))
    assert errors(report, "log.md")


@pytest.mark.clause("OKF-9-date-headings")
def test_log_heading_like_line_in_code_fence_is_not_a_heading(make_bundle: BundleFactory) -> None:
    """§9 and §4.2: a ``## ...`` line inside a fenced code block is not a heading."""
    log = "# Log\n\n## 2026-05-22\n* **Update**: added:\n\n```\n## not a date\n```\n"
    report = lint(make_bundle({"index.md": ROOT_INDEX, "log.md": log}))
    assert errors(report, "log.md") == []


@pytest.mark.clause("OKF-9-no-frontmatter")
def test_log_with_frontmatter_is_an_error(make_bundle: BundleFactory) -> None:
    """§9: "`log.md` has no frontmatter." (§11.1 item 2)."""
    log = "---\ntitle: Log\n---\n# Log\n\n## 2026-05-22\n* x\n"
    report = lint(make_bundle({"index.md": ROOT_INDEX, "log.md": log}))
    assert "OKF-9-no-frontmatter" in clauses(report, "log.md")
    assert not report.is_conformant


@pytest.mark.clause("OKF-9-no-frontmatter")
def test_log_at_any_level_without_frontmatter_is_clean(make_bundle: BundleFactory) -> None:
    """§9: "A `log.md` file MAY be at any level of the hierarchy."."""
    bundle = make_bundle({"index.md": ROOT_INDEX, "a/b/log.md": "# Log\n\n## 2026-05-22\n* x\n"})
    report = lint(bundle)
    assert errors(report, "a/b/log.md") == []
    assert isinstance(next(f for f in bundle.files if f.rel == "a/b/log.md"), LogFile)


@pytest.mark.clause("OKF-9-no-frontmatter")
def test_subdir_log_with_typed_frontmatter_is_an_error_not_a_concept(
    make_bundle: BundleFactory,
) -> None:
    """§9 and §3.1: frontmatter in log.md is an error even with a ``type``; it is no concept."""
    bundle = make_bundle(
        {"index.md": ROOT_INDEX, "d/log.md": "---\ntype: Note\n---\n# Log\n\n## 2026-01-01\n"}
    )
    assert "OKF-9-no-frontmatter" in clauses(lint(bundle), "d/log.md")
    assert bundle.concepts == []


# -- §10.2 contract fields -------------------------------------------------


@pytest.mark.clause("OKF-10.2-runtime-required")
@pytest.mark.parametrize("runtime_line", ["", "runtime:\n", 'runtime: ""\n'])
def test_attested_computation_without_runtime_is_flagged(
    make_bundle: BundleFactory, runtime_line: str
) -> None:
    """§10.2: "`runtime`: REQUIRED for this type." Null or empty is absent (§11.2)."""
    text = (
        f"---\ntype: Attested Computation\n{runtime_line}---\n"
        "# Computation\n\n```sql\nSELECT 1\n```\n"
    )
    bundle = make_bundle({"index.md": ROOT_INDEX, "comp.md": text})
    item = bundle.concept("comp")
    assert isinstance(item, AttestedComputation)
    assert item.runtime is None
    assert "OKF-10.2-runtime-required" in clauses(lint(bundle), "comp.md")


@pytest.mark.clause("OKF-10.2-runtime-required")
def test_attested_computation_with_runtime_is_not_flagged(make_bundle: BundleFactory) -> None:
    """§10.2: any runtime value satisfies the requirement.

    The absent W111 is linter policy (mirrors upstream validate.py); the check
    serves OKF-10.2-runtime-required.
    """
    item = computation(make_bundle, "# Computation\n\n```sql\nSELECT 1\n```\n")
    assert item.runtime == "bigquery"
    assert "W111" not in codes(lint(item.bundle), "comp.md")


@pytest.mark.clause("OKF-10.2-runtime-required")
def test_missing_runtime_on_other_type_is_not_flagged(make_bundle: BundleFactory) -> None:
    """§10.2: runtime is required only "for this type" (Attested Computation)."""
    item = concept(make_bundle, "type: Metric\n")
    assert "OKF-10.2-runtime-required" not in clauses(lint(item.bundle), "c.md")


@pytest.mark.clause("OKF-10.2-no-attested-without-runtime-attester")
def test_full_contract_is_attestable(make_bundle: BundleFactory) -> None:
    """§10.2: runtime, attester, and a located computation allow attestation."""
    item = computation(make_bundle, "# Computation\n\n```sql\nSELECT 1\n```\n")
    assert item.is_attestable


@pytest.mark.clause("OKF-10.2-no-attested-without-runtime-attester")
def test_no_runtime_is_not_attestable(make_bundle: BundleFactory) -> None:
    """§10.2: "MUST NOT show a value as attested when the concept has no `runtime`"."""
    text = (
        "---\ntype: Attested Computation\nattester: { resource: /attest.py }\n---\n"
        "# Computation\n\n```sql\nSELECT 1\n```\n"
    )
    bundle = make_bundle({"index.md": ROOT_INDEX, "attest.py": "", "comp.md": text})
    assert not bundle.concept("comp").is_attestable


@pytest.mark.clause("OKF-10.2-no-attested-without-runtime-attester")
@pytest.mark.parametrize("attester", ["", "attester:\n", "attester: { resource: '' }\n"])
def test_no_attester_is_not_attestable(make_bundle: BundleFactory, attester: str) -> None:
    """§10.2: "MUST NOT show a value as attested when the concept has ... no `attester`"."""
    text = (
        f"---\ntype: Attested Computation\nruntime: bigquery\n{attester}---\n"
        "# Computation\n\n```sql\nSELECT 1\n```\n"
    )
    bundle = make_bundle({"index.md": ROOT_INDEX, "comp.md": text})
    item = bundle.concept("comp")
    assert isinstance(item, AttestedComputation)
    assert not item.is_attestable


@pytest.mark.clause("OKF-10.2-no-attested-without-runtime-attester")
def test_plain_concept_with_runtime_and_attester_is_not_attestable(
    make_bundle: BundleFactory,
) -> None:
    """§10.1: only a ``type: Attested Computation`` concept is a sanctioned computation."""
    item = concept(
        make_bundle,
        "type: Metric\nruntime: bigquery\nattester: { resource: /x.py }\n",
        "# Computation\n\n```sql\nSELECT 1\n```\n",
    )
    assert not item.is_attestable


# -- §10.3 locating the computation ----------------------------------------


@pytest.mark.clause("OKF-10.3-locate-computation")
def test_inline_computation_is_first_fence_in_section(make_bundle: BundleFactory) -> None:
    """§10.3 step 2: the first fenced code block in the ``Computation`` section."""
    body = (
        "# Intro\n\n```text\nnot this\n```\n\n"
        "# Computation\n\n```sql\nSELECT 1\n```\n\n```sql\nSELECT 2\n```\n"
    )
    item = computation(make_bundle, body)
    assert item.computation == "SELECT 1\n"


@pytest.mark.clause("OKF-10.3-locate-computation")
@pytest.mark.parametrize("level", [1, 2, 3, 6])
def test_computation_heading_at_any_atx_level(make_bundle: BundleFactory, level: int) -> None:
    """§10.3 step 2: the ``Computation`` heading may be "at any ATX heading level"."""
    hashes = "#" * level
    item = computation(make_bundle, f"{hashes} Computation\n\n```sql\nSELECT {level}\n```\n")
    assert item.computation == f"SELECT {level}\n"
    assert item.is_attestable


@pytest.mark.clause("OKF-10.3-locate-computation")
def test_section_ends_at_same_or_higher_heading(make_bundle: BundleFactory) -> None:
    """§10.3 step 2: "The section ends at the next heading of the same or a higher level"."""
    body = "## Computation\n\nProse only.\n\n# Notes\n\n```sql\nSELECT 9\n```\n"
    item = computation(make_bundle, body)
    assert item.computation is None
    assert not item.is_attestable
    body = "## Computation\n\nProse only.\n\n## Other\n\n```sql\nSELECT 9\n```\n"
    assert computation(make_bundle, body).computation is None


@pytest.mark.clause("OKF-10.3-locate-computation")
def test_section_includes_deeper_subheadings(make_bundle: BundleFactory) -> None:
    """§10.3 step 2: a lower-level subheading does not end the section."""
    body = "## Computation\n\nProse.\n\n### Query\n\n```sql\nSELECT 3\n```\n"
    assert computation(make_bundle, body).computation == "SELECT 3\n"


@pytest.mark.clause("OKF-10.3-locate-computation")
def test_computation_file_takes_precedence(make_bundle: BundleFactory) -> None:
    """§10.3 step 1: "If `computation` is present, the computation is the file"."""
    head = COMPUTATION_HEAD.replace("runtime:", "computation: /lib/rev.sql\nruntime:")
    files = {
        "index.md": ROOT_INDEX,
        "attest.py": "",
        "lib/rev.sql": "SELECT revenue\n",
        "comp.md": head + "# Computation\n\n```sql\nSELECT inline\n```\n",
    }
    item = make_bundle(files).concept("comp")
    assert item.computation == "SELECT revenue\n"
    assert item.is_attestable


@pytest.mark.clause("OKF-10.3-locate-computation")
def test_missing_computation_file_is_not_attestable(make_bundle: BundleFactory) -> None:
    """§10.3 step 3: "the file does not exist" means missing, even with an inline fence."""
    head = COMPUTATION_HEAD.replace("runtime:", "computation: /lib/gone.sql\nruntime:")
    files = {
        "index.md": ROOT_INDEX,
        "attest.py": "",
        "comp.md": head + "# Computation\n\n```sql\nSELECT inline\n```\n",
    }
    item = make_bundle(files).concept("comp")
    assert item.computation is None
    assert not item.is_attestable


@pytest.mark.clause("OKF-10.3-locate-computation")
@pytest.mark.parametrize(
    "body",
    [
        "# Definition\n\nNo computation section.\n",
        "# Computation\n\nProse without a fence.\n",
        "# Computation\n\n    SELECT 1  -- indented code, not fenced\n",
        "```sql\nSELECT 1\n```\n\n# Computation\n\nAfter the fence.\n",
    ],
)
def test_no_fence_in_section_is_not_attestable(make_bundle: BundleFactory, body: str) -> None:
    """§10.3 step 3: no fenced block in the section means "not attestable".

    The finding (W112) is linter policy (mirrors upstream validate.py); the
    check serves OKF-10.3-locate-computation.
    """
    item = computation(make_bundle, body)
    assert item.computation is None
    assert not item.is_attestable
    assert "OKF-10.3-locate-computation" in clauses(lint(item.bundle), "comp.md")


# -- §11.2 consumer rules --------------------------------------------------


@pytest.mark.clause("OKF-11.2-empty-is-absent")
@pytest.mark.parametrize("value", ["null", '""', "[]", "~"])
def test_empty_status_is_stable(make_bundle: BundleFactory, value: str) -> None:
    """§11.2 rule 1 and §5.4: empty status is absent, and absent status is ``stable``."""
    item = concept(make_bundle, f"type: Note\nstatus: {value}\n")
    assert item.status is Status.STABLE
    assert item.is_current


@pytest.mark.clause("OKF-11.2-empty-is-absent")
def test_empty_list_status_is_not_flagged(make_bundle: BundleFactory) -> None:
    """§11.2 rule 1: ``status: []`` is the same as no status key.

    The zero-finding assertion is linter policy (mirrors upstream validate.py):
    an absent status draws no finding, so an empty one draws none either.
    """
    item = concept(make_bundle, "type: Note\nstatus: []\n")
    assert codes(lint(item.bundle), "c.md") == []


@pytest.mark.clause("OKF-11.2-empty-is-absent")
@pytest.mark.parametrize("value", ["null", '""', "[]"])
def test_empty_tags_and_verified_are_absent(make_bundle: BundleFactory, value: str) -> None:
    """§11.2 rule 1: empty ``tags``/``verified`` mean no tags and an unverified concept.

    The zero-finding assertion is linter policy (mirrors upstream validate.py):
    empty values are treated like absent keys, which draw no finding.
    """
    item = concept(make_bundle, f"type: Note\ntags: {value}\nverified: {value}\n")
    assert item.tags == []
    assert item.verifications == []
    assert item.trust_tier is TrustTier.UNVERIFIED
    assert codes(lint(item.bundle), "c.md") == []


@pytest.mark.clause("OKF-11.2-empty-is-absent")
@pytest.mark.parametrize("value", ["null", '""', "[]"])
def test_empty_stale_after_is_unknown_not_malformed(make_bundle: BundleFactory, value: str) -> None:
    """§5.5: "An empty or null `stale_after` is the same as an absent key (§11.2)."

    Freshness is ``unknown``, not ``malformed``. The zero-finding assertion is
    linter policy (mirrors upstream validate.py).
    """
    item = concept(make_bundle, f"type: Note\nstale_after: {value}\n")
    assert item.freshness(NOW) == "unknown"
    assert codes(lint(item.bundle), "c.md") == []


@pytest.mark.clause("OKF-11.2-single-item-list")
@pytest.mark.parametrize("value", ["a, b", '"a, b"'])
def test_scalar_tags_is_one_tag_not_split(make_bundle: BundleFactory, value: str) -> None:
    """§11.2 rule 2: "A scalar `tags` value is one tag. Consumers MUST NOT split it at commas."."""
    item = concept(make_bundle, f"type: Note\ntags: {value}\n")
    assert item.tags == ["a, b"]


@pytest.mark.clause("OKF-11.2-single-item-list")
def test_single_tag_scalar_is_one_item_list(make_bundle: BundleFactory) -> None:
    """§11.2 rule 2: one item is accepted as a list with one item."""
    item = concept(make_bundle, "type: Note\ntags: finance\n")
    assert item.tags == ["finance"]
    assert errors(lint(item.bundle)) == []


@pytest.mark.clause("OKF-11.2-single-item-list")
def test_bare_sources_mapping_is_one_source(make_bundle: BundleFactory) -> None:
    """§11.2 rule 2: ``sources`` written as one mapping is a list with one entry."""
    item = concept(
        make_bundle, "type: Note\nsources: { id: s1, resource: https://example.com/a }\n"
    )
    assert item.sources == [{"id": "s1", "resource": "https://example.com/a"}]


@pytest.mark.clause("OKF-11.2-single-item-list")
def test_bare_verified_mapping_is_one_event(make_bundle: BundleFactory) -> None:
    """§5.2 and §11.2 rule 2: "Consumers MUST treat a bare mapping as a list with one item"."""
    item = concept(
        make_bundle, 'type: Note\nverified: { by: "human:ana", at: "2026-06-25T09:00:00Z" }\n'
    )
    assert len(item.verifications) == 1
    assert item.trust_tier is TrustTier.HUMAN_REVIEWED


@pytest.mark.clause("OKF-11.2-single-item-list")
def test_bare_parameters_mapping_is_one_parameter(make_bundle: BundleFactory) -> None:
    """§11.2 rule 2: ``parameters`` as one ``{ name, type }`` mapping is accepted.

    The absent W113 (a parameters entry without name or type) is linter policy
    (mirrors upstream validate.py); it shows the mapping was read as one entry.
    """
    head = COMPUTATION_HEAD.replace(
        "runtime:", "parameters: { name: year, type: integer }\nruntime:"
    )
    files = {
        "index.md": ROOT_INDEX,
        "attest.py": "",
        "comp.md": head + "# Computation\n\n```sql\nSELECT @year\n```\n",
    }
    report = lint(make_bundle(files))
    assert "W113" not in codes(report, "comp.md")
    assert errors(report) == []


@pytest.mark.clause("OKF-11.2-keep-unknown-vocabulary")
def test_unknown_status_value_is_kept_and_only_warned(make_bundle: BundleFactory) -> None:
    """§11.2 rule 4 and §5.4: an unknown status keeps its value, is not stable, may warn."""
    item = concept(make_bundle, "type: Note\nstatus: archived\n")
    report = lint(item.bundle)
    assert item.document.get("status") == "archived"
    assert item.status is not Status.STABLE
    assert not item.is_current
    assert errors(report) == []


@pytest.mark.clause("OKF-11.2-keep-unknown-vocabulary")
def test_unknown_runtime_value_is_kept(make_bundle: BundleFactory) -> None:
    """§11.2 rule 4: ``runtime`` values outside the examples are kept as written."""
    head = COMPUTATION_HEAD.replace("runtime: bigquery", "runtime: snowflake-sql")
    files = {
        "index.md": ROOT_INDEX,
        "attest.py": "",
        "comp.md": head + "# Computation\n\n```sql\nSELECT 1\n```\n",
    }
    bundle = make_bundle(files)
    item = bundle.concept("comp")
    assert item.runtime == "snowflake-sql"
    assert item.is_attestable
    assert errors(lint(bundle)) == []


@pytest.mark.clause("OKF-11.2-keep-unknown-vocabulary")
def test_unknown_values_survive_lint_unchanged(make_bundle: BundleFactory) -> None:
    """§11.2 rule 4: the consumer keeps the value; linting does not rewrite the file."""
    text = "---\ntype: Note\nstatus: retired\nx-team: data\n---\n# Body\n"
    bundle = make_bundle({"index.md": ROOT_INDEX, "c.md": text})
    lint(bundle)
    assert (bundle.root / "c.md").read_text(encoding="utf-8") == text
    assert bundle.concept("c").document.render() == text


@pytest.mark.clause("OKF-11.2-no-reject-bundle")
def test_bundle_with_tolerated_defects_has_no_errors(make_bundle: BundleFactory) -> None:
    """§11.2: no rejection for unknown types, unknown keys, broken links, no index.md."""
    bundle = make_bundle(
        {
            "a.md": (
                "---\ntype: Quasar Widget\nfoo: 1\nx-bar: { nested: [1, 2] }\n---\n"
                "See [gone](missing.md) and [also gone](/nowhere/x.md).\n"
            ),
            "sub/b.md": "---\ntype: Metric\n---\n[back](../a.md)\n",
        }
    )
    report = lint(bundle)
    assert errors(report) == []
    assert report.is_conformant
    assert {c.concept_id for c in bundle.concepts} == {"a", "sub/b"}


@pytest.mark.clause("OKF-11.2-no-reject-bundle")
def test_concept_with_only_type_is_accepted(make_bundle: BundleFactory) -> None:
    """§11.2: "Missing optional frontmatter fields" do not reject the bundle."""
    item = concept(make_bundle, "type: Note\n")
    report = lint(item.bundle)
    assert report.is_conformant
    assert item.trust_tier is TrustTier.UNVERIFIED
    assert item.freshness(NOW) == "unknown"


@pytest.mark.clause("OKF-11.2-no-reject-bundle")
def test_unknown_nested_keys_are_not_errors(make_bundle: BundleFactory) -> None:
    """§11.2: unknown keys at any level, for example inside ``generated``, are kept."""
    item = concept(
        make_bundle,
        'type: Note\ngenerated: { by: tool/1, at: "2026-01-01T00:00:00Z", model_temp: 0.2 }\n'
        "sources:\n  - { resource: https://example.com, weight: 3 }\n",
    )
    assert errors(lint(item.bundle)) == []
    assert item.generated_at == dt.datetime(2026, 1, 1, tzinfo=dt.UTC)


# -- §12 versioning --------------------------------------------------------


@pytest.mark.clause("OKF-12-best-effort-unknown-version")
@pytest.mark.parametrize("version", ['"9.9"', '"1.0"', '"next"'])
def test_unknown_version_is_consumed_best_effort(make_bundle: BundleFactory, version: str) -> None:
    """§12: a consumer "SHOULD try best-effort consumption. It SHOULD NOT refuse the bundle."."""
    bundle = make_bundle(
        {
            "index.md": f"---\nokf_version: {version}\n---\n# Bundle\n",
            "c.md": "---\ntype: Note\ntags: [a]\nstatus: draft\n---\n# C\n",
        }
    )
    report = lint(bundle)
    assert errors(report) == []
    assert bundle.okf_version == version.strip('"')
    item = bundle.concept("c")
    assert item is not None
    assert item.tags == ["a"]
    assert item.status is Status.DRAFT


@pytest.mark.clause("OKF-12-best-effort-unknown-version")
def test_unknown_version_still_checks_files(make_bundle: BundleFactory) -> None:
    """§12: a consumer "SHOULD try best-effort consumption" of an unknown version.

    The spec requirement is no exception and no refusal: every file is read
    and the concept is usable. Checking the files against the v0.3 rules (so
    the bad log heading is still reported) is an implementation choice; the
    spec does not say which rules a best-effort read applies.
    """
    bundle = make_bundle(
        {
            "index.md": '---\nokf_version: "9.9"\n---\n# Bundle\n',
            "c.md": "---\ntype: Note\n---\n# C\n",
            "log.md": "# Log\n\n## yesterday\n",
        }
    )
    report = lint(bundle)
    assert report.files_checked == 3
    assert bundle.concept("c") is not None
    assert errors(report, "index.md") == []
    assert errors(report, "c.md") == []
    assert "OKF-9-date-headings" in clauses(report, "log.md")


# -- Appendix B.1 legacy timestamp -----------------------------------------


@pytest.mark.clause("OKF-B-legacy-timestamp")
@pytest.mark.parametrize("value", ['"2026-03-01T12:00:00Z"', "2026-03-01T12:00:00Z"])
def test_legacy_timestamp_is_generated_at(make_bundle: BundleFactory, value: str) -> None:
    """Appendix B.1: "Consumers MAY use a legacy `timestamp` when `generated` is absent."."""
    item = concept(make_bundle, f"type: Note\ntimestamp: {value}\n", root_index=None)
    assert item.generated_at == dt.datetime(2026, 3, 1, 12, tzinfo=dt.UTC)
    assert errors(lint(item.bundle)) == []


@pytest.mark.clause("OKF-B-legacy-timestamp")
def test_legacy_timestamp_with_null_generated(make_bundle: BundleFactory) -> None:
    """Appendix B.1 and §11.2 rule 1: ``generated: null`` is absent, so timestamp applies."""
    item = concept(
        make_bundle, 'type: Note\ngenerated:\ntimestamp: "2026-03-01"\n', root_index=None
    )
    assert item.generated_at == dt.datetime(2026, 3, 1, tzinfo=dt.UTC)
    assert errors(lint(item.bundle)) == []


@pytest.mark.clause("OKF-B-legacy-timestamp")
def test_legacy_timestamp_is_ignored_in_v03_bundles(make_bundle: BundleFactory) -> None:
    """§12.1 scopes the Appendix B fallbacks to bundles that declare 0.2,
    earlier, or no version.

    The spec does not forbid the fallback for v0.3 bundles; not applying it
    there is an implementation choice. The spec requirement checked here is
    best-effort reading: the legacy key does not make the concept unreadable
    or the bundle non-conformant.
    """
    item = concept(make_bundle, 'type: Note\ntimestamp: "2026-03-01T00:00:00Z"\n')
    assert item.generated_at is None
    report = lint(item.bundle)
    assert errors(report) == []
    assert report.is_conformant


@pytest.mark.clause("OKF-B-legacy-timestamp")
def test_generated_wins_over_legacy_timestamp(make_bundle: BundleFactory) -> None:
    """Appendix B.1: the fallback applies only "when `generated` is absent"."""
    item = concept(
        make_bundle,
        'type: Note\ngenerated: { by: tool/1, at: "2026-05-01T00:00:00Z" }\n'
        'timestamp: "2020-01-01T00:00:00Z"\n',
        root_index=None,
    )
    assert item.generated_at == dt.datetime(2026, 5, 1, tzinfo=dt.UTC)
    assert errors(lint(item.bundle)) == []


@pytest.mark.clause("OKF-B-legacy-timestamp")
def test_legacy_timestamp_gates_current_verifications(make_bundle: BundleFactory) -> None:
    """Appendix B.1 with §5.3: an event older than the legacy timestamp is not current."""
    item = concept(
        make_bundle,
        'type: Note\ntimestamp: "2026-03-01T00:00:00Z"\n'
        'verified: { by: "human:ana", at: "2026-02-01T00:00:00Z" }\n',
        root_index=None,
    )
    assert item.trust_tier is TrustTier.UNVERIFIED
    assert errors(lint(item.bundle)) == []
