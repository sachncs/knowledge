"""Direct checks of knowledge/okf/files.py that mutation testing showed were missing.

Each test lints a small bundle and pins the finding a file kind reports: its
code, its clause, the line, and the field or value that the message names.
"""

from __future__ import annotations

import textwrap
from pathlib import Path

import pytest

from knowledge.okf import Bundle, Linter
from knowledge.okf.findings import Finding

from .conftest import NOW

INDEX = '---\nokf_version: "0.3"\n---\n'


def write_bundle(root: Path, files: dict[str, str]) -> Bundle:
    """Writes files (relative path -> dedented text) under root and opens the bundle."""
    for relative, text in files.items():
        target = root / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(textwrap.dedent(text).lstrip("\n"), encoding="utf-8")
    return Bundle(root)


def findings_for(root: Path, files: dict[str, str], path: str) -> list[Finding]:
    """Lints a bundle at NOW and returns the findings for one file."""
    report = Linter(write_bundle(root, files), NOW).run()
    return [f for f in report.findings if f.path == path]


def concept_findings(root: Path, frontmatter: str, body: str = "") -> list[Finding]:
    """Lints a bundle with one concept ``c.md`` and returns its findings."""
    text = "---\ntype: Note\n" + textwrap.dedent(frontmatter).strip("\n") + "\n---\n" + body
    return findings_for(root, {"index.md": INDEX, "c.md": text}, "c.md")


def with_code(findings: list[Finding], code: str) -> list[Finding]:
    """The findings that carry one code."""
    return [f for f in findings if f.code == code]


def single(findings: list[Finding], code: str) -> Finding:
    """The one finding with a code; fails when there is not exactly one."""
    matching = with_code(findings, code)
    assert len(matching) == 1, findings
    return matching[0]


def assert_finding(finding: Finding, clause: str, *fragments: str) -> None:
    """Asserts a finding's clause and that its message names each fragment."""
    assert finding.clause == clause
    assert isinstance(finding.message, str)
    assert "section" in finding.message
    for fragment in fragments:
        assert fragment in finding.message


# --- MarkdownFile ------------------------------------------------------------


def test_save_reports_no_write_for_unchanged_document(tmp_path: Path) -> None:
    bundle = write_bundle(tmp_path, {"index.md": INDEX, "c.md": "---\ntype: Note\n---\nBody\n"})
    item = bundle.concept("c")
    assert item is not None
    assert item.save() is False


@pytest.mark.clause("OKF-4-no-duplicate-keys")
def test_duplicate_key_error_names_key_at_its_line(tmp_path: Path) -> None:
    text = "---\ntype: Note\ntitle: A\ntitle: B\n---\n"
    found = single(findings_for(tmp_path, {"index.md": INDEX, "c.md": text}, "c.md"), "E007")
    assert_finding(found, "OKF-4-no-duplicate-keys", "title")
    assert found.line == 4


@pytest.mark.clause("OKF-4-yaml-1.2-mapping")
def test_unparseable_frontmatter_error_has_message(tmp_path: Path) -> None:
    text = "---\ntype: [unclosed\n---\n"
    found = single(findings_for(tmp_path, {"index.md": INDEX, "c.md": text}, "c.md"), "E002")
    assert_finding(found, "OKF-4-yaml-1.2-mapping", "YAML mapping")


# --- NotAConcept, IndexFile --------------------------------------------------


@pytest.mark.clause("OKF-3.2-warn-non-concept-md")
@pytest.mark.parametrize(
    ("text", "fragment"),
    [("# Notes\n", "no frontmatter"), ("---\ntitle: Notes\n---\n", "no non-empty type")],
)
def test_non_concept_markdown_warning_says_why(tmp_path: Path, text: str, fragment: str) -> None:
    files = {"index.md": INDEX, "notes.md": text}
    found = single(findings_for(tmp_path, files, "notes.md"), "W120")
    assert_finding(found, "OKF-3.2-warn-non-concept-md", fragment)


@pytest.mark.clause("OKF-8-subdir-index-no-frontmatter")
def test_subdirectory_index_with_frontmatter_error(tmp_path: Path) -> None:
    files = {"index.md": INDEX, "sub/index.md": "---\ntitle: Sub\n---\n"}
    found = single(findings_for(tmp_path, files, "sub/index.md"), "E004")
    assert_finding(found, "OKF-8-subdir-index-no-frontmatter", "index.md")


# --- RootIndex ---------------------------------------------------------------


@pytest.mark.clause("OKF-4-yaml-1.2-mapping")
def test_root_index_with_unparseable_frontmatter_is_an_error(tmp_path: Path) -> None:
    files = {"index.md": "---\nokf_version: [unclosed\n---\n"}
    found = single(findings_for(tmp_path, files, "index.md"), "E002")
    assert found.clause == "OKF-4-yaml-1.2-mapping"


@pytest.mark.clause("OKF-8.1-declare-version")
@pytest.mark.parametrize("text", ["# Bundle\n", "---\ntitle: Bundle\n---\n"])
def test_root_index_without_version_warns(tmp_path: Path, text: str) -> None:
    found = single(findings_for(tmp_path, {"index.md": text}, "index.md"), "W125")
    assert_finding(found, "OKF-8.1-declare-version", "okf_version")


@pytest.mark.clause("OKF-4-quote-ambiguous-scalars")
def test_root_index_unquoted_version_warns_with_value(tmp_path: Path) -> None:
    files = {"index.md": "---\nokf_version: 0.3\n---\n"}
    found = single(findings_for(tmp_path, files, "index.md"), "W117")
    assert_finding(found, "OKF-4-quote-ambiguous-scalars", "found 0.3")


@pytest.mark.clause("OKF-6-resolve-both-forms")
def test_root_index_license_neither_spdx_nor_file_warns(tmp_path: Path) -> None:
    files = {"index.md": '---\nokf_version: "0.3"\nlicense: "see legal.txt"\n---\n'}
    found = single(findings_for(tmp_path, files, "index.md"), "W116")
    assert_finding(found, "OKF-6-resolve-both-forms", "'see legal.txt'")


# --- LogFile -----------------------------------------------------------------


@pytest.mark.clause("OKF-9-no-frontmatter")
def test_log_with_frontmatter_error_has_message(tmp_path: Path) -> None:
    files = {"index.md": INDEX, "log.md": "---\ntitle: Log\n---\n# Log\n"}
    found = single(findings_for(tmp_path, files, "log.md"), "E006")
    assert_finding(found, "OKF-9-no-frontmatter", "log.md")


@pytest.mark.clause("OKF-9-date-headings")
def test_log_bad_date_heading_names_heading(tmp_path: Path) -> None:
    files = {"index.md": INDEX, "log.md": "# Log\n\n## May 2026\n\n* x\n"}
    found = single(findings_for(tmp_path, files, "log.md"), "E005")
    assert_finding(found, "OKF-9-date-headings", "'May 2026'")


@pytest.mark.clause("OKF-9-date-headings")
def test_log_dates_out_of_order_warn_with_both_dates(tmp_path: Path) -> None:
    log = "# Log\n\n## 2026-05-01\n\n* a\n\n## 2026-05-20\n\n* b\n"
    found = single(findings_for(tmp_path, {"index.md": INDEX, "log.md": log}, "log.md"), "W118")
    assert_finding(found, "OKF-9-date-headings", "2026-05-20 follows 2026-05-01")


@pytest.mark.clause("OKF-9-date-headings")
def test_log_repeated_date_is_not_out_of_order(tmp_path: Path) -> None:
    log = "# Log\n\n## 2026-05-20\n\n* a\n\n## 2026-05-20\n\n* b\n"
    found = findings_for(tmp_path, {"index.md": INDEX, "log.md": log}, "log.md")
    assert with_code(found, "W118") == []


# --- Concept: strings, tags, lifecycle --------------------------------------


@pytest.mark.clause("OKF-4-quote-ambiguous-scalars")
def test_unquoted_string_key_warns_with_key_and_type(tmp_path: Path) -> None:
    found = single(concept_findings(tmp_path, "title: 2026"), "W117")
    assert_finding(found, "OKF-4-quote-ambiguous-scalars", "title", "int")


@pytest.mark.clause("OKF-11.2-single-item-list")
def test_scalar_tags_with_comma_hint_single_tag(tmp_path: Path) -> None:
    found = single(concept_findings(tmp_path, "tags: a, b"), "W110")
    assert_finding(found, "OKF-11.2-single-item-list", "YAML list", "single tag 'a, b'")


@pytest.mark.clause("OKF-11.2-single-item-list")
def test_scalar_tag_without_comma_has_no_hint(tmp_path: Path) -> None:
    found = single(concept_findings(tmp_path, "tags: alpha"), "W110")
    assert_finding(found, "OKF-11.2-single-item-list", "YAML list")
    assert "single tag" not in found.message
    assert "None" not in found.message


@pytest.mark.clause("OKF-11.2-single-item-list")
def test_mapping_tags_warn(tmp_path: Path) -> None:
    found = single(concept_findings(tmp_path, "tags:\n  a: 1"), "W110")
    assert_finding(found, "OKF-11.2-single-item-list", "list of strings")


@pytest.mark.clause("OKF-5.4-absent-status-stable")
def test_unknown_status_warns_with_value(tmp_path: Path) -> None:
    found = single(concept_findings(tmp_path, "status: retired"), "W105")
    assert_finding(found, "OKF-5.4-absent-status-stable", "'retired'")


@pytest.mark.clause("OKF-5.4-superseded-only-deprecated")
def test_superseded_by_without_deprecated_warns(tmp_path: Path) -> None:
    found = single(concept_findings(tmp_path, "superseded_by: c.md"), "W123")
    assert_finding(found, "OKF-5.4-superseded-only-deprecated", "superseded_by")


# --- Concept: generated, verified --------------------------------------------


@pytest.mark.clause("OKF-5.2-generated-by-required")
def test_generated_without_by_warns(tmp_path: Path) -> None:
    found = single(concept_findings(tmp_path, "generated:\n  at: 2026-05-01"), "W102")
    assert_finding(found, "OKF-5.2-generated-by-required", "by")


@pytest.mark.clause("OKF-5-datetime-for-trust")
def test_date_only_generated_at_warns(tmp_path: Path) -> None:
    frontmatter = "generated:\n  by: tool/1\n  at: 2026-05-01"
    found = single(concept_findings(tmp_path, frontmatter), "W122")
    assert_finding(found, "OKF-5-datetime-for-trust", "generated.at")


@pytest.mark.clause("OKF-5.2-verified-needs-by-and-at")
def test_incomplete_verified_event_names_its_index(tmp_path: Path) -> None:
    frontmatter = 'verified:\n  - by: human:a\n    at: "2026-05-01T00:00:00Z"\n  - by: human:b'
    found = single(concept_findings(tmp_path, frontmatter), "W104")
    assert_finding(found, "OKF-5.2-verified-needs-by-and-at", "verified[1]")


@pytest.mark.clause("OKF-7-actor-forms")
def test_events_after_an_incomplete_one_are_still_checked(tmp_path: Path) -> None:
    frontmatter = 'verified:\n  - by: human:a\n  - by: nobody\n    at: "2026-05-01T00:00:00Z"'
    found = single(concept_findings(tmp_path, frontmatter), "W103")
    assert "verified[1].by" in found.message


@pytest.mark.clause("OKF-5-datetime-for-trust")
def test_events_after_an_unparseable_one_are_still_checked(tmp_path: Path) -> None:
    frontmatter = "verified:\n  - by: human:a\n    at: soon\n  - by: human:b\n    at: 2026-05-01"
    found = single(concept_findings(tmp_path, frontmatter), "W122")
    assert_finding(found, "OKF-5-datetime-for-trust", "verified[1].at")


@pytest.mark.clause("OKF-5.3-current-events-only")
def test_all_verifications_older_than_generation_is_noted(tmp_path: Path) -> None:
    frontmatter = (
        'generated:\n  by: tool/1\n  at: "2026-06-01T00:00:00Z"\n'
        'verified:\n  - by: human:a\n    at: "2026-05-01T00:00:00Z"'
    )
    found = single(concept_findings(tmp_path, frontmatter), "I204")
    assert_finding(found, "OKF-5.3-current-events-only", "older than generated.at")


# --- Concept: sources and usage windows --------------------------------------


@pytest.mark.clause("OKF-5.1-source-needs-resource")
def test_source_without_resource_names_its_index(tmp_path: Path) -> None:
    frontmatter = "sources:\n  - resource: https://a.example\n  - title: B"
    found = single(concept_findings(tmp_path, frontmatter), "W106")
    assert_finding(found, "OKF-5.1-source-needs-resource", "sources[1]")


@pytest.mark.clause("OKF-5.1-source-id-when-cited")
def test_repeated_source_id_warns(tmp_path: Path) -> None:
    frontmatter = (
        "sources:\n  - id: s\n    resource: https://a.example\n"
        "  - id: s\n    resource: https://b.example"
    )
    found = single(concept_findings(tmp_path, frontmatter), "W107")
    assert_finding(found, "OKF-5.1-source-id-when-cited", "sources[1].id 's'")


@pytest.mark.clause("OKF-7-actor-forms")
def test_source_author_is_checked_as_actor(tmp_path: Path) -> None:
    frontmatter = "sources:\n  - resource: https://a.example\n    author: nobody"
    found = single(concept_findings(tmp_path, frontmatter), "W103")
    assert "sources[0].author" in found.message


@pytest.mark.clause("OKF-5-accept-timestamp-forms")
def test_source_usage_window_shape_is_checked(tmp_path: Path) -> None:
    frontmatter = "sources:\n  - resource: https://a.example\n    usage_window: last week"
    found = single(concept_findings(tmp_path, frontmatter), "W101")
    assert_finding(found, "OKF-5-accept-timestamp-forms", "sources[0].usage_window")


@pytest.mark.clause("OKF-5-accept-timestamp-forms")
def test_valid_source_usage_window_with_count_is_clean(tmp_path: Path) -> None:
    frontmatter = (
        "sources:\n  - resource: https://a.example\n    usage_count: 3\n"
        "    usage_window:\n      from: 2026-05-01\n      to: 2026-05-31"
    )
    found = concept_findings(tmp_path, frontmatter)
    assert with_code(found, "W101") == []
    assert with_code(found, "W109") == []


@pytest.mark.clause("OKF-5.1-source-needs-resource")
def test_usage_count_without_window_warns(tmp_path: Path) -> None:
    frontmatter = "sources:\n  - resource: https://a.example\n    usage_count: 3"
    found = single(concept_findings(tmp_path, frontmatter), "W109")
    assert_finding(found, "OKF-5.1-source-needs-resource", "sources[0].usage_count")


@pytest.mark.clause("OKF-6-resolve-both-forms")
def test_source_resource_path_must_resolve(tmp_path: Path) -> None:
    frontmatter = "sources:\n  - resource: missing.md"
    found = single(concept_findings(tmp_path, frontmatter), "W116")
    assert "sources[0].resource" in found.message


@pytest.mark.clause("OKF-5-accept-timestamp-forms")
@pytest.mark.parametrize("window", ["from: 2026-05-01", "to: 2026-05-31"])
def test_usage_window_needs_both_ends(tmp_path: Path, window: str) -> None:
    found = concept_findings(tmp_path, f"usage_window:\n  {window}")
    shape = [f for f in with_code(found, "W101") if f.clause == "OKF-5-accept-timestamp-forms"]
    assert len(shape) == 1
    assert_finding(shape[0], "OKF-5-accept-timestamp-forms", "usage_window", "from, to")


# --- Concept: stale_after ----------------------------------------------------


@pytest.mark.clause("OKF-5.5-unparseable-not-fresh")
def test_unparseable_stale_after_warns_with_value(tmp_path: Path) -> None:
    found = single(concept_findings(tmp_path, "stale_after: someday"), "W101")
    assert_finding(found, "OKF-5.5-unparseable-not-fresh", "found 'someday'")


@pytest.mark.clause("OKF-5.5-stale-comparison")
def test_passed_stale_after_noted_with_value(tmp_path: Path) -> None:
    found = single(concept_findings(tmp_path, 'stale_after: "2026-01-01"'), "I201")
    assert_finding(found, "OKF-5.5-stale-comparison", "stale_after 2026-01-01")


# --- Concept: body -----------------------------------------------------------


@pytest.mark.clause("OKF-4.2-footnote-attribution")
def test_unattributed_footnote_reported_once(tmp_path: Path) -> None:
    body = "One[^x].\n\nTwo[^x].\n\n[^x]: Note.\n"
    found = with_code(concept_findings(tmp_path, "title: T", body), "W108")
    assert len(found) == 1
    assert_finding(found[0], "OKF-4.2-footnote-attribution", "[^x]")


@pytest.mark.clause("OKF-6.1-accept-broken-links")
def test_anchor_link_is_not_resolved_and_later_links_are(tmp_path: Path) -> None:
    body = "[top](#top) and [gone](gone.md)\n"
    found = with_code(concept_findings(tmp_path, "title: T", body), "W115")
    assert [f.message.count("'gone.md'") for f in found] == [1]


@pytest.mark.clause("OKF-6.1-accept-broken-links")
def test_body_links_get_no_v02_root_fallback(tmp_path: Path) -> None:
    files = {
        "index.md": '---\nokf_version: "0.2"\n---\n',
        "b.md": "---\ntype: Note\n---\n",
        "sub/a.md": "---\ntype: Note\n---\n[b](b.md)\n",
    }
    found = single(findings_for(tmp_path, files, "sub/a.md"), "W115")
    assert "'b.md'" in found.message


# --- Concept: shared field checks --------------------------------------------


@pytest.mark.clause("OKF-6.1-accept-broken-links")
def test_broken_body_link_cites_link_clause(tmp_path: Path) -> None:
    found = single(concept_findings(tmp_path, "title: T", "[gone](gone.md)\n"), "W115")
    assert_finding(found, "OKF-6.1-accept-broken-links", "'gone.md'")


@pytest.mark.clause("OKF-7-actor-forms")
def test_malformed_actor_cites_actor_clause(tmp_path: Path) -> None:
    frontmatter = "generated:\n  by: nobody\n  at: 2026-05-01T00:00:00Z"
    found = single(concept_findings(tmp_path, frontmatter), "W103")
    assert_finding(found, "OKF-7-actor-forms", "generated.by", "'nobody'")


@pytest.mark.clause("OKF-5-reject-offsetless-datetime")
def test_offsetless_datetime_cites_timestamp_clause(tmp_path: Path) -> None:
    frontmatter = 'generated:\n  by: tool/1\n  at: "2026-05-01T10:00:00"'
    found = single(concept_findings(tmp_path, frontmatter), "W101")
    assert_finding(found, "OKF-5-reject-offsetless-datetime", "generated.at")


@pytest.mark.clause("OKF-6-resolve-both-forms")
def test_missing_resource_cites_resolve_clause(tmp_path: Path) -> None:
    found = single(concept_findings(tmp_path, "resource: missing.md"), "W116")
    assert_finding(found, "OKF-6-resolve-both-forms", "resource 'missing.md'")


@pytest.mark.clause("OKF-6.2-v02-root-fallback")
def test_root_fallback_resource_cites_fallback_clause(tmp_path: Path) -> None:
    files = {
        "index.md": '---\nokf_version: "0.2"\n---\n',
        "b.md": "---\ntype: Note\n---\n",
        "sub/a.md": "---\ntype: Note\nresource: b.md\n---\n",
    }
    found = single(findings_for(tmp_path, files, "sub/a.md"), "W119")
    assert_finding(found, "OKF-6.2-v02-root-fallback", "/b.md")


@pytest.mark.clause("OKF-6-percent-encoding")
def test_space_in_path_cites_percent_encoding_clause(tmp_path: Path) -> None:
    files = {
        "index.md": INDEX,
        "my file.md": "x\n",
        "c.md": "---\ntype: Note\nresource: my file.md\n---\n",
    }
    found = single(findings_for(tmp_path, files, "c.md"), "K301")
    assert_finding(found, "OKF-6-percent-encoding", "%20")


# --- AttestedComputation -----------------------------------------------------

FENCE = "## Computation\n\n```sql\nselect 1\n```\n"


def computation_findings(root: Path, frontmatter: str, body: str = FENCE) -> list[Finding]:
    """Lints a bundle with one Attested Computation ``c.md`` and returns its findings."""
    text = (
        "---\ntype: Attested Computation\n"
        + textwrap.dedent(frontmatter).strip("\n")
        + "\n---\n"
        + body
    )
    return findings_for(root, {"index.md": INDEX, "c.md": text}, "c.md")


@pytest.mark.clause("OKF-10.2-runtime-required")
def test_computation_without_runtime_warns(tmp_path: Path) -> None:
    found = single(computation_findings(tmp_path, "title: C"), "W111")
    assert_finding(found, "OKF-10.2-runtime-required", "runtime")


@pytest.mark.clause("OKF-6-resolve-both-forms")
def test_computation_field_must_resolve(tmp_path: Path) -> None:
    found = single(computation_findings(tmp_path, "runtime: sql\ncomputation: q.sql", ""), "W116")
    assert "computation 'q.sql'" in found.message


@pytest.mark.clause("OKF-10.3-locate-computation")
def test_computation_field_and_fence_warns(tmp_path: Path) -> None:
    files = {"index.md": INDEX, "q.sql": "select 1\n"}
    text = "---\ntype: Attested Computation\nruntime: sql\ncomputation: q.sql\n---\n" + FENCE
    found = single(findings_for(tmp_path, {**files, "c.md": text}, "c.md"), "W112")
    assert_finding(found, "OKF-10.3-locate-computation", "computation field")


@pytest.mark.clause("OKF-10.3-locate-computation")
def test_no_computation_warns(tmp_path: Path) -> None:
    found = single(computation_findings(tmp_path, "runtime: sql", ""), "W112")
    assert_finding(found, "OKF-10.3-locate-computation", "not attestable")


@pytest.mark.clause("OKF-10.3-locate-computation")
def test_two_fences_warn_with_count(tmp_path: Path) -> None:
    body = FENCE + "\n```sql\nselect 2\n```\n"
    found = single(computation_findings(tmp_path, "runtime: sql", body), "W126")
    assert_finding(found, "OKF-10.3-locate-computation", "first of 2")


@pytest.mark.clause("OKF-10.2-runtime-required")
@pytest.mark.parametrize("entry", ["name: n", "type: int"])
def test_parameter_needs_name_and_type(tmp_path: Path, entry: str) -> None:
    frontmatter = f"runtime: sql\nparameters:\n  - {entry}"
    found = single(computation_findings(tmp_path, frontmatter), "W113")
    assert_finding(found, "OKF-10.2-runtime-required", "parameters[0]")


@pytest.mark.clause("OKF-10.2-runtime-required")
@pytest.mark.parametrize("executor", ["executor: runner", "executor:\n  receipt: [rows]"])
def test_executor_without_resource_warns_and_attester_is_still_checked(
    tmp_path: Path, executor: str
) -> None:
    frontmatter = f"runtime: sql\n{executor}\nattester:\n  resource: missing.md"
    found = computation_findings(tmp_path, frontmatter)
    shape = single(found, "W114")
    assert shape.severity.value == "warning"
    assert_finding(shape, "OKF-10.2-runtime-required", "executor is a mapping")
    assert "attester.resource" in single(found, "W116").message


@pytest.mark.clause("OKF-10.2-runtime-required")
def test_executor_without_receipt_warns_and_resource_is_checked(tmp_path: Path) -> None:
    frontmatter = "runtime: sql\nexecutor:\n  resource: gone.md\nattester:\n  resource: missing.md"
    found = computation_findings(tmp_path, frontmatter)
    assert_finding(single(found, "W114"), "OKF-10.2-runtime-required", "executor.receipt")
    resources = sorted(f.message.split(" ")[0] for f in with_code(found, "W116"))
    assert resources == ["attester.resource", "executor.resource"]


@pytest.mark.clause("OKF-10.2-no-attested-without-runtime-attester")
def test_computation_without_attester_is_noted(tmp_path: Path) -> None:
    found = single(computation_findings(tmp_path, "runtime: sql"), "I205")
    assert_finding(found, "OKF-10.2-no-attested-without-runtime-attester", "attester")


@pytest.mark.clause("OKF-10.2-runtime-required")
def test_attester_is_checked_without_an_executor(tmp_path: Path) -> None:
    frontmatter = "runtime: sql\nattester:\n  resource: missing.md"
    found = single(computation_findings(tmp_path, frontmatter), "W116")
    assert "attester.resource 'missing.md'" in found.message
