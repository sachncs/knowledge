"""Compares knowledge's linter with the upstream ``validate.py``, finding by finding.

The linter reuses upstream finding codes (``E0xx``, ``W1xx``, ``I2xx``) for
checks that upstream also makes, so on the same bundle the two tools should
report the same multiset of ``(path, code)`` pairs. Codes that start with
``K`` are checks only knowledge makes and are left out. Line numbers and
messages are not compared.

The corpus is the four upstream example bundles, unchanged, plus a mutation
corpus: one upstream bundle copied to a temporary directory with exactly one
mutation applied. Each mutation targets one check and names the
``(path, code)`` pair it expects from knowledge's linter.

Two tests run per mutation. ``test_mutation_gives_expected_finding`` always
runs and checks only knowledge: the expected pair is absent before the
mutation and present after it, so a mutation that stops triggering its check
fails rather than passing vacuously. ``test_mutated_bundle_matches_upstream``
compares the full multiset with upstream.

Where the tools disagree, SPEC.md decides. A case where knowledge is wrong is
marked ``xfail`` with a ``BUG:`` reason; a case where upstream is wrong is
marked ``xfail`` with an ``UPSTREAM:`` reason. Those marks go only on the
upstream comparison.
"""

from __future__ import annotations

import datetime as dt
import json
import shutil
import subprocess
import sys
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

import pytest

from knowledge.okf import Bundle, Linter

REPO = Path(__file__).resolve().parents[2]
UPSTREAM = REPO / "tests" / "fixtures" / "upstream"
VALIDATE = UPSTREAM / "validate.py"
BUNDLES = UPSTREAM / "bundles"
NOW = dt.datetime(2026, 12, 1, tzinfo=dt.UTC)
NOW_TEXT = "2026-12-01T00:00:00Z"
PYTHON = REPO / ".venv" / "bin" / "python"

ACME = "acme_retail"
GROSS_MARGIN = "metrics/gross-margin.md"
LEGACY = "metrics/gross-margin-legacy.md"
REVENUE = "metrics/revenue.md"
COMPUTATION = "computations/gross-margin-period.md"


def upstream_pairs(root: Path) -> Counter[tuple[str, str]]:
    """Runs upstream ``validate.py --json`` and counts its (path, code) pairs.

    Args:
        root: The bundle root.

    Returns:
        The multiset of findings as (path, code) pairs.
    """
    python = PYTHON if PYTHON.exists() else Path(sys.executable)
    completed = subprocess.run(
        [str(python), "-I", str(VALIDATE), str(root), "--json", "--now", NOW_TEXT],
        capture_output=True,
        text=True,
        check=False,
    )
    assert completed.returncode in (0, 1), completed.stderr
    report = json.loads(completed.stdout)
    return Counter((item["path"], item["code"]) for item in report["findings"])


def our_pairs(root: Path) -> Counter[tuple[str, str]]:
    """Runs knowledge's linter and counts its (path, code) pairs, without K codes.

    Args:
        root: The bundle root.

    Returns:
        The multiset of findings as (path, code) pairs.
    """
    report = Linter(Bundle(root), NOW).run()
    return Counter(
        (item.path, item.code) for item in report.findings if not item.code.startswith("K")
    )


# -- editing helpers ----------------------------------------------------------


def replace(root: Path, relative: str, old: str, new: str) -> None:
    """Replaces the single occurrence of ``old`` in a bundle file.

    Args:
        root: The bundle root.
        relative: Bundle-relative path of the file.
        old: Text that must occur exactly once.
        new: Replacement text.
    """
    path = root / relative
    text = path.read_text(encoding="utf-8")
    assert text.count(old) == 1, f"{old!r} occurs {text.count(old)} times in {relative}"
    path.write_text(text.replace(old, new), encoding="utf-8")


def append(root: Path, relative: str, extra: str) -> None:
    """Appends text to a bundle file.

    Args:
        root: The bundle root.
        relative: Bundle-relative path of the file.
        extra: Text to append.
    """
    path = root / relative
    path.write_text(path.read_text(encoding="utf-8") + extra, encoding="utf-8")


def prepend(root: Path, relative: str, extra: str) -> None:
    """Prepends text to a bundle file.

    Args:
        root: The bundle root.
        relative: Bundle-relative path of the file.
        extra: Text to put first.
    """
    path = root / relative
    path.write_text(extra + path.read_text(encoding="utf-8"), encoding="utf-8")


# -- mutators: one per check ------------------------------------------------------


def delete_okf_version(root: Path) -> None:
    """§8.1: the root index.md should declare okf_version."""
    replace(root, "index.md", 'okf_version: "0.3"\n', "")


def unquote_okf_version(root: Path) -> None:
    """§8.1: okf_version is a quoted string."""
    replace(root, "index.md", 'okf_version: "0.3"', "okf_version: 0.3")


def delete_root_index(root: Path) -> None:
    """§8.1: producers should put a root index.md in each bundle."""
    (root / "index.md").unlink()


def strip_root_index_frontmatter(root: Path) -> None:
    """§8.1: the root index.md carries okf_version in frontmatter."""
    path = root / "index.md"
    text = path.read_text(encoding="utf-8")
    path.write_text(text.split("---\n", 2)[2], encoding="utf-8")


def license_not_spdx(root: Path) -> None:
    """§8.1: license is an SPDX expression or a path to a file in the bundle."""
    replace(root, "index.md", "title: Acme Retail\n", "title: Acme Retail\nlicense: see legal\n")


def add_duplicate_key(root: Path) -> None:
    """§4: producers MUST NOT write duplicate keys."""
    replace(root, GROSS_MARGIN, "type: Metric\n", "type: Metric\ntitle: Again\n")


def break_yaml(root: Path) -> None:
    """§4: frontmatter MUST parse as YAML."""
    replace(root, GROSS_MARGIN, "title: Gross Margin\n", "title: [Gross Margin\n")


def frontmatter_is_a_list(root: Path) -> None:
    """§4: frontmatter MUST parse as a YAML mapping."""
    (root / "metrics" / "listed.md").write_text("---\n- one\n- two\n---\n\nBody.\n")


def unterminated_frontmatter(root: Path) -> None:
    """§4: the block ends at the next line that is exactly ---."""
    (root / "metrics" / "open.md").write_text("---\ntype: Metric\n\nNo closing line.\n")


def subdir_index_frontmatter(root: Path) -> None:
    """§8: an index file in a subdirectory has no frontmatter."""
    prepend(root, "metrics/index.md", "---\ntitle: Metrics\n---\n")


def log_frontmatter(root: Path) -> None:
    """§9: log.md has no frontmatter."""
    prepend(root, "log.md", "---\ntitle: History\n---\n")


def bad_log_date_heading(root: Path) -> None:
    """§9: date headings MUST use the YYYY-MM-DD form."""
    replace(root, "log.md", "## 2026-10-28\n", "## October 28, 2026\n")


def log_dates_out_of_order(root: Path) -> None:
    """§9: entries are grouped by date, newest date first."""
    replace(root, "log.md", "## 2026-10-23\n", "## 2026-11-23\n")


def unknown_status(root: Path) -> None:
    """§5.4: status is draft, stable, or deprecated."""
    replace(root, GROSS_MARGIN, "status: stable\n", "status: retired\n")


def superseded_without_deprecated(root: Path) -> None:
    """§5.4: superseded_by has a meaning only with status: deprecated."""
    replace(
        root,
        GROSS_MARGIN,
        "status: stable\n",
        "status: stable\nsuperseded_by: /metrics/revenue.md\n",
    )


def generated_without_by(root: Path) -> None:
    """§5.2: generated.by is REQUIRED in generated."""
    replace(
        root,
        GROSS_MARGIN,
        "generated: { by: reference_agent/gemini-2.5-pro, at: 2026-06-30T14:00:00Z }",
        "generated: { at: 2026-06-30T14:00:00Z }",
    )


def bad_actor(root: Path) -> None:
    """§7: an actor is <producer>/<version> or <scheme>:<id>."""
    replace(root, GROSS_MARGIN, "by: reference_agent/gemini-2.5-pro", "by: gemini")


def verified_missing_at(root: Path) -> None:
    """§5.2: by and at are both REQUIRED in a verified event."""
    replace(
        root,
        GROSS_MARGIN,
        "- { by: human:jsmith@acme, at: 2026-07-01T09:00:00Z }",
        "- { by: human:jsmith@acme }",
    )


def date_only_verified_at(root: Path) -> None:
    """§5: producers SHOULD use the date-time form for verified[].at."""
    replace(root, GROSS_MARGIN, "at: 2026-07-01T09:00:00Z", "at: 2026-07-01")


def verification_older_than_generation(root: Path) -> None:
    """§5.3: only events at or after generated.at are current."""
    replace(root, GROSS_MARGIN, "at: 2026-07-01T09:00:00Z", "at: 2026-01-01T09:00:00Z")


def offsetless_timestamp(root: Path) -> None:
    """§5: a date-time has an offset; no other form is valid."""
    replace(root, GROSS_MARGIN, "at: 2026-06-30T14:00:00Z", "at: 2026-06-30T14:00:00")


def unparseable_stale_after(root: Path) -> None:
    """§5.5: an unparseable stale_after is never fresh and should show as malformed."""
    replace(root, GROSS_MARGIN, "stale_after: 2026-12-31T00:00:00Z", "stale_after: next spring")


def passed_stale_after(root: Path) -> None:
    """§5.5: a concept is stale when now >= stale_after."""
    replace(
        root, GROSS_MARGIN, "stale_after: 2026-12-31T00:00:00Z", "stale_after: 2026-11-01T00:00:00Z"
    )


def source_without_resource(root: Path) -> None:
    """§5.1: resource is REQUIRED in a sources entry."""
    replace(root, REVENUE, "    resource: /policies/revenue-recognition.md\n", "")


def duplicate_source_id(root: Path) -> None:
    """§5.1: a source id is a stable key, so it must be unique."""
    replace(root, GROSS_MARGIN, "  - id: revenue-policy\n", "  - id: margin-standard\n")


def usage_count_without_window(root: Path) -> None:
    """§5.1: usage_window gives the period of each usage_count."""
    replace(
        root,
        REVENUE,
        "    last_modified: 2026-06-15T00:00:00Z\n",
        "    last_modified: 2026-06-15T00:00:00Z\n    usage_count: 500\n",
    )


def malformed_usage_window(root: Path) -> None:
    """§5.1: usage_window is a { from, to } range."""
    replace(
        root,
        REVENUE,
        "stale_after: 2026-12-31T00:00:00Z\n",
        "stale_after: 2026-12-31T00:00:00Z\nusage_window: { from: 2026-06-01T00:00:00Z }\n",
    )


def scalar_tags_with_comma(root: Path) -> None:
    """§4.1 and §11.2: tags is a list; a scalar is one tag, never split at commas."""
    replace(root, GROSS_MARGIN, "tags: [finance, margin, headline-metric]", "tags: finance, margin")


def footnote_without_source(root: Path) -> None:
    """§5.1: a footnote label is the id of a sources entry."""
    append(root, GROSS_MARGIN, "\nAn unsourced claim.[^ghost]\n\n[^ghost]: Ghost source\n")


def broken_link(root: Path) -> None:
    """§6.1: a link whose target is not in the bundle is accepted but reported."""
    append(root, GROSS_MARGIN, "\nSee [the forecast](./forecast.md).\n")


def missing_resource_path(root: Path) -> None:
    """§6.2: resource is a path field that resolves as §6 tells."""
    replace(root, GROSS_MARGIN, "type: Metric\n", "type: Metric\nresource: /tables/missing.md\n")


def bare_path_in_v03_bundle(root: Path) -> None:
    """§6.2: in a 0.3 bundle a bare path resolves only from its own directory."""
    replace(
        root,
        LEGACY,
        "superseded_by: /metrics/gross-margin.md",
        "superseded_by: metrics/gross-margin.md",
    )


def bare_path_root_fallback_in_v02(root: Path) -> None:
    """§6.2: a 0.2 bundle may resolve a bare path field from the bundle root."""
    replace(root, "index.md", 'okf_version: "0.3"', 'okf_version: "0.2"')
    bare_path_in_v03_bundle(root)


def computation_missing_runtime(root: Path) -> None:
    """§10.2: runtime is REQUIRED for an Attested Computation."""
    replace(root, COMPUTATION, "runtime: bigquery\n", "")


def two_fences_in_computation(root: Path) -> None:
    """§10.3: producers SHOULD put exactly one fenced block in the Computation section."""
    replace(
        root,
        COMPUTATION,
        "# Notes on the COGS composition\n",
        "```sql\nSELECT 1\n```\n\n# Notes on the COGS composition\n",
    )


def computation_field_and_fence(root: Path) -> None:
    """§10.3: with a computation field, do not also put a fenced block in the body."""
    replace(
        root,
        COMPUTATION,
        "runtime: bigquery\n",
        "runtime: bigquery\ncomputation: /attesters/sql_equality.py\n",
    )


def no_computation_section(root: Path) -> None:
    """§10.3: without a fenced block in a Computation section the computation is missing."""
    replace(root, COMPUTATION, "# Computation\n", "# Query\n")


def parameter_missing_type(root: Path) -> None:
    """§10.2: name and type are REQUIRED in a parameters entry."""
    replace(
        root,
        COMPUTATION,
        "- { name: period_end, type: date, required: true }",
        "- { name: period_end, required: true }",
    )


def executor_without_receipt(root: Path) -> None:
    """§10.2: executor.receipt is a list of the fields that a run returns."""
    replace(root, COMPUTATION, "  receipt: [job_id, executed_sql, result]\n", "")


def missing_attester(root: Path) -> None:
    """§10.2: without an attester no value is shown as attested."""
    replace(root, COMPUTATION, "attester:\n  resource: /attesters/sql_equality.py\n", "")


def unknown_key_without_prefix(root: Path) -> None:
    """§4.1: producers SHOULD name their own keys x-<producer>-<name>."""
    replace(root, GROSS_MARGIN, "type: Metric\n", "type: Metric\nowner: finance\n")


def markdown_without_frontmatter(root: Path) -> None:
    """§3.2: a .md file without frontmatter is not a concept; validators SHOULD warn."""
    (root / "README.md").write_text("# Acme Retail\n\nRead me first.\n")


def markdown_without_type(root: Path) -> None:
    """§3.2: a .md file without type is not a concept; validators SHOULD warn."""
    (root / "metrics" / "notes.md").write_text("---\ntitle: Notes\n---\n\nScratch.\n")


def numeric_title(root: Path) -> None:
    """§4: producers SHOULD quote values that look like numbers."""
    replace(root, GROSS_MARGIN, "title: Gross Margin\n", "title: 42\n")


def dot_path_ignored(root: Path) -> None:
    """§3.2: files and directories whose names start with . are not part of the bundle."""
    hidden = root / ".drafts"
    hidden.mkdir()
    (hidden / "broken.md").write_text("---\ntitle: [\n---\n")


def yes_as_status(root: Path) -> None:
    """§4: YAML 1.2 core schema reads ``yes`` as a string, not a boolean."""
    replace(root, GROSS_MARGIN, "status: stable\n", "status: yes\n")


def octal_title(root: Path) -> None:
    """§4: YAML 1.2 core schema reads ``0o17`` as an integer."""
    replace(root, GROSS_MARGIN, "title: Gross Margin\n", "title: 0o17\n")


def underscored_number_title(root: Path) -> None:
    """§4: YAML 1.2 core schema reads ``1_000`` as a string, not an integer."""
    replace(root, GROSS_MARGIN, "title: Gross Margin\n", "title: 1_000\n")


def stackoverflow_broken_link(root: Path) -> None:
    """§6.1: broken links in a bundle with block-style frontmatter."""
    append(root, "tables/badges.md", "\nSee [the archive](../archive/badges.md).\n")


def ga4_unterminated_frontmatter(root: Path) -> None:
    """§4: a frontmatter block without its closing line does not parse."""
    path = root / "tables" / "events_.md"
    text = path.read_text(encoding="utf-8")
    head, _, tail = text.partition("\n---\n")
    assert tail, "fixture has no closing delimiter"
    path.write_text(head + "\n" + tail, encoding="utf-8")


# -- corpus ---------------------------------------------------------------------


@dataclass(frozen=True)
class Mutation:
    """One mutation of one upstream bundle.

    Attributes:
        apply: Edits a copy of the bundle in place.
        expect: The (path, code) pair the mutation should cause, or None
            when the mutation should cause no finding.
        bundle: Name of the upstream bundle to copy.
        marks: Pytest marks for known disagreements with upstream; applied
            only to the upstream comparison.
    """

    apply: Callable[[Path], None]
    expect: tuple[str, str] | None
    bundle: str = ACME
    marks: tuple[pytest.MarkDecorator, ...] = field(default=())


def upstream_yaml_11(detail: str) -> pytest.MarkDecorator:
    """Marks a known upstream disagreement caused by YAML 1.1 parsing.

    Args:
        detail: What upstream reads differently from the YAML 1.2 core schema.

    Returns:
        A strict xfail mark with an ``UPSTREAM:`` reason.
    """
    return pytest.mark.xfail(
        strict=True,
        reason=f"UPSTREAM: validate.py parses YAML 1.1 (PyYAML); {detail}; "
        "§4 requires the YAML 1.2 core schema",
    )


MUTATIONS = [
    Mutation(delete_okf_version, ("index.md", "W125")),
    Mutation(unquote_okf_version, ("index.md", "W117")),
    Mutation(delete_root_index, (".", "W125")),
    Mutation(strip_root_index_frontmatter, ("index.md", "W125")),
    Mutation(license_not_spdx, ("index.md", "W116")),
    Mutation(add_duplicate_key, (GROSS_MARGIN, "E007")),
    Mutation(break_yaml, (GROSS_MARGIN, "E002")),
    Mutation(frontmatter_is_a_list, ("metrics/listed.md", "E002")),
    Mutation(unterminated_frontmatter, ("metrics/open.md", "E002")),
    Mutation(subdir_index_frontmatter, ("metrics/index.md", "E004")),
    Mutation(log_frontmatter, ("log.md", "E006")),
    Mutation(bad_log_date_heading, ("log.md", "E005")),
    Mutation(log_dates_out_of_order, ("log.md", "W118")),
    Mutation(unknown_status, (GROSS_MARGIN, "W105")),
    Mutation(superseded_without_deprecated, (GROSS_MARGIN, "W123")),
    Mutation(generated_without_by, (GROSS_MARGIN, "W102")),
    Mutation(bad_actor, (GROSS_MARGIN, "W103")),
    Mutation(verified_missing_at, (GROSS_MARGIN, "W104")),
    Mutation(date_only_verified_at, (GROSS_MARGIN, "W122")),
    Mutation(verification_older_than_generation, (GROSS_MARGIN, "I204")),
    Mutation(offsetless_timestamp, (GROSS_MARGIN, "W101")),
    Mutation(unparseable_stale_after, (GROSS_MARGIN, "W101")),
    Mutation(passed_stale_after, (GROSS_MARGIN, "I201")),
    Mutation(source_without_resource, (REVENUE, "W106")),
    Mutation(duplicate_source_id, (GROSS_MARGIN, "W107")),
    Mutation(usage_count_without_window, (REVENUE, "W109")),
    Mutation(malformed_usage_window, (REVENUE, "W101")),
    Mutation(scalar_tags_with_comma, (GROSS_MARGIN, "W110")),
    Mutation(footnote_without_source, (GROSS_MARGIN, "W108")),
    Mutation(broken_link, (GROSS_MARGIN, "W115")),
    Mutation(missing_resource_path, (GROSS_MARGIN, "W116")),
    Mutation(bare_path_in_v03_bundle, (LEGACY, "W116")),
    Mutation(bare_path_root_fallback_in_v02, (LEGACY, "W119")),
    Mutation(computation_missing_runtime, (COMPUTATION, "W111")),
    Mutation(two_fences_in_computation, (COMPUTATION, "W126")),
    Mutation(computation_field_and_fence, (COMPUTATION, "W112")),
    Mutation(no_computation_section, (COMPUTATION, "W112")),
    Mutation(parameter_missing_type, (COMPUTATION, "W113")),
    Mutation(executor_without_receipt, (COMPUTATION, "W114")),
    Mutation(missing_attester, (COMPUTATION, "I205")),
    Mutation(unknown_key_without_prefix, (GROSS_MARGIN, "I203")),
    Mutation(markdown_without_frontmatter, ("README.md", "W120")),
    Mutation(markdown_without_type, ("metrics/notes.md", "W120")),
    Mutation(numeric_title, (GROSS_MARGIN, "W117")),
    Mutation(dot_path_ignored, None),
    Mutation(
        yes_as_status,
        (GROSS_MARGIN, "W105"),
        marks=(upstream_yaml_11("it reads `yes` as a boolean and adds W117"),),
    ),
    Mutation(
        octal_title,
        (GROSS_MARGIN, "W117"),
        marks=(upstream_yaml_11("it reads `0o17` as a string and misses W117"),),
    ),
    Mutation(
        underscored_number_title,
        None,
        marks=(upstream_yaml_11("it reads `1_000` as the integer 1000 and adds W117"),),
    ),
    Mutation(stackoverflow_broken_link, ("tables/badges.md", "W115"), bundle="stackoverflow"),
    Mutation(ga4_unterminated_frontmatter, ("tables/events_.md", "E002"), bundle="ga4"),
]


# -- tests ----------------------------------------------------------------------


@pytest.mark.clause("OKF-11.2-no-reject-bundle")
@pytest.mark.parametrize("name", sorted(path.name for path in BUNDLES.iterdir() if path.is_dir()))
def test_unchanged_upstream_bundle(name: str) -> None:
    """§11.2: consumers MUST NOT reject a bundle; both tools agree on the examples."""
    root = BUNDLES / name
    ours = our_pairs(root)
    assert ours == upstream_pairs(root)
    assert not any(code.startswith("E") for _, code in ours)


def mutated_copy(mutation: Mutation, tmp_path: Path) -> Path:
    """Copies the mutation's upstream bundle and applies the mutation.

    Args:
        mutation: The mutation to apply.
        tmp_path: A temporary directory for the copy.

    Returns:
        The root of the mutated copy.
    """
    root = tmp_path / mutation.bundle
    shutil.copytree(BUNDLES / mutation.bundle, root)
    mutation.apply(root)
    return root


@pytest.mark.parametrize("mutation", [pytest.param(m, id=m.apply.__name__) for m in MUTATIONS])
def test_mutation_gives_expected_finding(mutation: Mutation, tmp_path: Path) -> None:
    """Knowledge reports the mutation's expected (path, code) pair, and only after it.

    Runs for every mutation, including those where upstream disagrees. The
    spec section each mutation exercises is in its mutator's docstring.
    """
    before = our_pairs(BUNDLES / mutation.bundle)
    after = our_pairs(mutated_copy(mutation, tmp_path))
    if mutation.expect is None:
        assert after == before
    else:
        assert mutation.expect not in before
        assert mutation.expect in after


@pytest.mark.parametrize(
    "mutation",
    [pytest.param(m, id=m.apply.__name__, marks=m.marks) for m in MUTATIONS],
)
def test_mutated_bundle_matches_upstream(mutation: Mutation, tmp_path: Path) -> None:
    """Both tools report the same (path, code) multiset after one mutation."""
    root = mutated_copy(mutation, tmp_path)
    assert our_pairs(root) == upstream_pairs(root)
