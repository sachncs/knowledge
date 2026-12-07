"""Conformance tests for bundle structure (SPEC.md §3) and concept documents (§4).

Consumer and validator clauses are tested through :class:`Bundle` and the
linter. Producer clauses are tested on :class:`Document`, the writer every
producer in this package goes through.
"""

from __future__ import annotations

import os
import re
from pathlib import Path

import pytest

from knowledge.okf import (
    Asset,
    Bundle,
    Concept,
    Document,
    FrontmatterState,
    NotAConcept,
    Severity,
)
from tests.conformance.conftest import BundleFactory, codes, lint

ROOT_INDEX = """
---
okf_version: "0.3"
---
# Bundle
"""

# A YAML tag is a "!" that starts a node: after line start, whitespace, or a
# flow/sequence indicator. A "!" inside a plain word ("Hello!") is not a tag.
TAG = re.compile(r"(?:^|[\s\[{,:-])!")


def concept_ids(bundle: Bundle) -> set[str]:
    """Returns the ids of every concept the bundle reports."""
    return {item.concept_id for item in bundle.concepts}


def file_kinds(bundle: Bundle) -> dict[str, type]:
    """Maps each member file's bundle-relative path to its class."""
    return {item.rel: type(item) for item in bundle.files}


def errors(report_findings: list, path: str | None = None) -> list[str]:
    """Error codes, optionally for one path."""
    return [
        f.code
        for f in report_findings
        if f.severity is Severity.ERROR and (path is None or f.path == path)
    ]


def frontmatter_lines(text: str) -> list[str]:
    """Returns the lines between the opening and closing ``---``."""
    lines = text.splitlines()
    assert lines[0] == "---"
    end = lines.index("---", 1)
    return lines[1:end]


# --- §3.1 Reserved filenames ----------------------------------------------


@pytest.mark.clause("OKF-3.1-reserved-not-concept")
def test_root_index_with_type_is_not_a_concept(make_bundle: BundleFactory) -> None:
    """§3.1: "Consumers MUST NOT treat them as concepts, whatever frontmatter they contain"."""
    bundle = make_bundle(
        {
            "index.md": """
                ---
                okf_version: "0.3"
                type: Metric
                ---
                # Bundle
                """,
        }
    )
    assert concept_ids(bundle) == set()
    assert not any(item.is_concept for item in bundle.files)


@pytest.mark.clause("OKF-3.1-reserved-not-concept")
def test_log_with_type_is_not_a_concept(make_bundle: BundleFactory) -> None:
    """§3.1: reserved filenames ``log.md`` is never a concept, even with a ``type``."""
    bundle = make_bundle(
        {
            "index.md": ROOT_INDEX,
            "log.md": """
                ---
                type: Playbook
                ---
                ## 2026-05-22
                """,
        }
    )
    assert "log" not in concept_ids(bundle)


@pytest.mark.clause("OKF-3.1-reserved-not-concept")
def test_nested_reserved_files_with_type_are_not_concepts(make_bundle: BundleFactory) -> None:
    """§3.1: reserved filenames "have a defined meaning at all levels of the hierarchy"."""
    bundle = make_bundle(
        {
            "index.md": ROOT_INDEX,
            "sales/index.md": """
                ---
                type: Metric
                ---
                # Sales
                """,
            "sales/q1/log.md": """
                ---
                type: Metric
                ---
                ## 2026-05-22
                """,
            "sales/revenue.md": """
                ---
                type: Metric
                ---
                Revenue.
                """,
        }
    )
    assert concept_ids(bundle) == {"sales/revenue"}


# --- §3.2 Concepts, assets, and other files -------------------------------


@pytest.mark.clause("OKF-3.2-concept-needs-type")
def test_md_with_non_empty_type_is_a_concept(make_bundle: BundleFactory) -> None:
    """§3.2 rule 1: a non-reserved ``.md`` file whose frontmatter has a non-empty ``type``."""
    bundle = make_bundle(
        {
            "index.md": ROOT_INDEX,
            "orders.md": "---\ntype: BigQuery Table\n---\nOrders.\n",
        }
    )
    assert concept_ids(bundle) == {"orders"}
    assert isinstance(bundle.concept("orders"), Concept)


@pytest.mark.clause("OKF-3.2-concept-needs-type")
@pytest.mark.parametrize(
    "frontmatter",
    [
        "title: Orders\n",
        "type:\n",
        "type: null\n",
        'type: ""\n',
        "type: []\n",
        "",
    ],
    ids=["absent", "empty-value", "null", "empty-string", "empty-list", "empty-block"],
)
def test_md_without_non_empty_type_is_not_a_concept(
    make_bundle: BundleFactory, frontmatter: str
) -> None:
    """§3.2 rule 2 and §11.2 rule 1: an absent, null, or empty ``type`` makes no concept."""
    bundle = make_bundle({"index.md": ROOT_INDEX, "orders.md": f"---\n{frontmatter}---\nBody.\n"})
    assert concept_ids(bundle) == set()
    assert file_kinds(bundle)["orders.md"] is NotAConcept


@pytest.mark.clause("OKF-3.2-concept-needs-type")
def test_md_without_frontmatter_is_not_a_concept(make_bundle: BundleFactory) -> None:
    """§3.2 rule 2: "A ``.md`` file that has no frontmatter ... is not a concept"."""
    bundle = make_bundle({"index.md": ROOT_INDEX, "README.md": "# Read me\n\ntype: Metric\n"})
    assert concept_ids(bundle) == set()


@pytest.mark.clause("OKF-3.2-warn-non-concept-md")
def test_validator_warns_about_md_without_frontmatter(make_bundle: BundleFactory) -> None:
    """§3.2 rule 2: "Validators SHOULD warn about it"; it "does not affect conformance"."""
    bundle = make_bundle({"index.md": ROOT_INDEX, "AGENTS.md": "# Agents\n"})
    report = lint(bundle)
    warnings = [
        f for f in report.findings if f.path == "AGENTS.md" and f.severity is Severity.WARNING
    ]
    assert [f.clause for f in warnings] == ["OKF-3.2-warn-non-concept-md"]
    assert report.is_conformant


@pytest.mark.clause("OKF-3.2-warn-non-concept-md")
def test_validator_warns_about_md_without_type(make_bundle: BundleFactory) -> None:
    """§3.2 rule 2: a ``.md`` file with frontmatter but "no ``type``" gets a warning."""
    bundle = make_bundle({"index.md": ROOT_INDEX, "SKILL.md": "---\nname: skill\n---\n# Skill\n"})
    report = lint(bundle)
    clauses = [f.clause for f in report.findings if f.path == "SKILL.md"]
    assert "OKF-3.2-warn-non-concept-md" in clauses
    assert report.is_conformant


@pytest.mark.clause("OKF-3.2-warn-non-concept-md")
def test_no_non_concept_warning_for_reserved_files_or_concepts(
    make_bundle: BundleFactory,
) -> None:
    """§3.2 rule 2 targets non-concept ``.md`` files only, not concepts or reserved files."""
    bundle = make_bundle(
        {
            "index.md": ROOT_INDEX,
            "log.md": "# Log\n\n## 2026-05-22\n\n- Added.\n",
            "sub/index.md": "# Sub\n",
            "sub/metric.md": "---\ntype: Metric\n---\nA metric.\n",
        }
    )
    report = lint(bundle)
    assert not [f for f in report.findings if f.clause == "OKF-3.2-warn-non-concept-md"]


@pytest.mark.clause("OKF-3.2-non-md-is-asset")
@pytest.mark.parametrize("name", ["diagram.png", "query.sql", "notes.markdown", "page.md.bak"])
def test_non_md_file_is_an_asset(make_bundle: BundleFactory, name: str) -> None:
    """§3.2 rule 3: "A file whose name does not end in ``.md`` is an asset"."""
    bundle = make_bundle({"index.md": ROOT_INDEX, name: "---\ntype: Metric\n---\nNot a concept.\n"})
    assert file_kinds(bundle)[name] is Asset
    assert concept_ids(bundle) == set()


@pytest.mark.clause("OKF-3.2-non-md-is-asset")
def test_asset_is_a_valid_link_target(make_bundle: BundleFactory) -> None:
    """§3.2 rule 3: "An asset MAY be the target of a link"; it is not a concept."""
    bundle = make_bundle(
        {
            "index.md": ROOT_INDEX,
            "chart.svg": "<svg/>",
            "metric.md": "---\ntype: Metric\n---\nSee [chart](chart.svg).\n",
        }
    )
    report = lint(bundle)
    assert errors(report.findings) == []
    assert codes(report, "chart.svg") == []
    assert concept_ids(bundle) == {"metric"}


@pytest.mark.clause("OKF-3.2-dot-paths-excluded")
def test_dot_files_are_not_part_of_the_bundle(make_bundle: BundleFactory) -> None:
    """§3.2 rule 4: "Files ... whose names start with ``.`` are not part of the bundle"."""
    bundle = make_bundle(
        {
            "index.md": ROOT_INDEX,
            ".hidden.md": "---\ntype: Metric\n---\nHidden.\n",
            ".DS_Store": "binary",
            "visible.md": "---\ntype: Metric\n---\nVisible.\n",
        }
    )
    assert set(file_kinds(bundle)) == {"index.md", "visible.md"}


@pytest.mark.clause("OKF-3.2-dot-paths-excluded")
def test_dot_directories_are_not_part_of_the_bundle(make_bundle: BundleFactory) -> None:
    """§3.2 rule 4: files in directories whose names start with ``.`` are excluded."""
    bundle = make_bundle(
        {
            "index.md": ROOT_INDEX,
            ".git/HEAD": "ref: refs/heads/main\n",
            ".github/notes.md": "---\ntype: Metric\n---\nCI.\n",
            "sales/.drafts/revenue.md": "---\ntype: Metric\n---\nDraft.\n",
            "sales/revenue.md": "---\ntype: Metric\n---\nRevenue.\n",
        }
    )
    assert set(file_kinds(bundle)) == {"index.md", "sales/revenue.md"}
    assert concept_ids(bundle) == {"sales/revenue"}


@pytest.mark.clause("OKF-3.2-dot-paths-excluded")
def test_dot_paths_produce_no_findings(make_bundle: BundleFactory) -> None:
    """§3.2 rule 4: excluded files are not checked, so broken ones cannot fail the bundle."""
    bundle = make_bundle(
        {
            "index.md": ROOT_INDEX,
            ".broken.md": "---\ntype: [unclosed\n---\n",
            ".cache/dup.md": "---\ntype: A\ntype: B\n---\n",
        }
    )
    report = lint(bundle)
    assert not [f for f in report.findings if f.path.startswith(".") and f.path != "."]
    assert report.is_conformant


@pytest.mark.clause("OKF-3.2-no-symlink-escape")
def test_symlinked_file_outside_root_is_not_read(tmp_path: Path) -> None:
    """§3.2 rule 5: "It does not follow symbolic links that go out of the bundle root"."""
    outside = tmp_path / "outside.md"
    outside.write_text("---\ntype: Metric\n---\nSecret.\n", encoding="utf-8")
    root = tmp_path / "bundle"
    root.mkdir()
    (root / "index.md").write_text('---\nokf_version: "0.3"\n---\n', encoding="utf-8")
    os.symlink(outside, root / "escape.md")
    bundle = Bundle(root)
    assert "escape.md" not in file_kinds(bundle)
    assert concept_ids(bundle) == set()


@pytest.mark.clause("OKF-3.2-no-symlink-escape")
def test_symlinked_directory_outside_root_is_not_followed(tmp_path: Path) -> None:
    """§3.2 rule 5: a directory link out of the root does not add files to the bundle."""
    outside = tmp_path / "elsewhere"
    outside.mkdir()
    (outside / "metric.md").write_text("---\ntype: Metric\n---\nX.\n", encoding="utf-8")
    root = tmp_path / "bundle"
    root.mkdir()
    (root / "index.md").write_text('---\nokf_version: "0.3"\n---\n', encoding="utf-8")
    os.symlink(outside, root / "linked", target_is_directory=True)
    bundle = Bundle(root)
    assert set(file_kinds(bundle)) == {"index.md"}


@pytest.mark.clause("OKF-3.2-no-symlink-escape")
def test_path_through_escaping_symlink_is_not_found(tmp_path: Path) -> None:
    """§3.2 rule 5: "A consumer reads only the files under the bundle root"."""
    outside = tmp_path / "secret.csv"
    outside.write_text("a,b\n", encoding="utf-8")
    root = tmp_path / "bundle"
    root.mkdir()
    (root / "index.md").write_text('---\nokf_version: "0.3"\n---\n', encoding="utf-8")
    os.symlink(outside, root / "data.csv")
    concept = root / "metric.md"
    concept.write_text("---\ntype: Metric\n---\n", encoding="utf-8")
    resolution = Bundle(root).resolve(concept, "data.csv", field=True)
    assert resolution.path is None


@pytest.mark.clause("OKF-3.2-no-symlink-escape")
def test_root_fallback_does_not_follow_escaping_symlink(tmp_path: Path) -> None:
    """§3.2 rule 5: the v0.2 root fallback (§6.2) must not follow a link out of the root."""
    outside = tmp_path / "secret.csv"
    outside.write_text("a,b\n", encoding="utf-8")
    root = tmp_path / "bundle"
    (root / "sales").mkdir(parents=True)
    os.symlink(outside, root / "data.csv")
    concept = root / "sales" / "metric.md"
    concept.write_text("---\ntype: Metric\n---\n", encoding="utf-8")
    # No okf_version is declared, so the v0.2 root fallback applies.
    resolution = Bundle(root).resolve(concept, "data.csv", field=True)
    assert resolution.path is None or Bundle(root).contains(resolution.path.resolve())


# --- §4 Frontmatter syntax -------------------------------------------------


@pytest.mark.clause("OKF-4-starts-with-delimiter")
def test_new_document_starts_with_delimiter_line() -> None:
    """§4: "The file MUST start with a line that is exactly ``---``"."""
    text = Document.new({"type": "Metric", "title": "Revenue"}, "Body.\n").render()
    assert text.splitlines()[0] == "---"
    assert text.startswith("---\n")
    assert frontmatter_lines(text)


@pytest.mark.clause("OKF-4-starts-with-delimiter")
def test_adding_frontmatter_to_plain_markdown_starts_with_delimiter() -> None:
    """§4: a producer that turns a plain file into a concept writes ``---`` first."""
    document = Document("# Notes\n\nSome text.\n")
    document.set("type", "Reference")
    text = document.render()
    assert text.startswith("---\n")
    assert Document(text).get("type") == "Reference"
    assert text.endswith("# Notes\n\nSome text.\n")


@pytest.mark.clause("OKF-4-starts-with-delimiter")
def test_edited_document_keeps_delimiter_first() -> None:
    """§4: modifying an existing concept keeps ``---`` as the exact first line."""
    document = Document("---\ntype: Metric\n---\nBody.\n")
    document.set("status", "deprecated")
    document.body = "New body.\n"
    assert document.render().splitlines()[0] == "---"


@pytest.mark.clause("OKF-4-starts-with-delimiter")
@pytest.mark.parametrize(
    "text",
    ["\n---\ntype: Metric\n---\n", "--- \ntype: Metric\n---\n", "----\ntype: Metric\n----\n"],
    ids=["leading-blank-line", "trailing-space", "four-dashes"],
)
def test_file_not_starting_with_exact_delimiter_has_no_frontmatter(
    tmp_path: Path, text: str
) -> None:
    """§4: only a first line that is *exactly* ``---`` opens frontmatter."""
    (tmp_path / "metric.md").write_text(text, encoding="utf-8")
    assert not Document(text).has_frontmatter
    assert concept_ids(Bundle(tmp_path)) == set()


@pytest.mark.clause("OKF-4-yaml-1.2-mapping")
@pytest.mark.parametrize(
    "frontmatter",
    ["- type\n- Metric\n", "just a string\n", "type: [unclosed\n", "type: Metric\n  bad: indent\n"],
    ids=["sequence", "scalar", "unclosed-flow", "bad-indent"],
)
def test_frontmatter_that_is_not_a_mapping_is_an_error(
    make_bundle: BundleFactory, frontmatter: str
) -> None:
    """§4 and §11.1 rule 1: frontmatter "MUST parse as a YAML 1.2 mapping"."""
    bundle = make_bundle({"index.md": ROOT_INDEX, "bad.md": f"---\n{frontmatter}---\nBody.\n"})
    report = lint(bundle)
    assert not report.is_conformant
    assert "OKF-4-yaml-1.2-mapping" in [
        f.clause for f in report.findings if f.path == "bad.md" and f.severity is Severity.ERROR
    ]


@pytest.mark.clause("OKF-4-yaml-1.2-mapping")
@pytest.mark.parametrize("word", ["yes", "no", "on", "off", "y", "n", "Yes", "NO"])
def test_yaml_1_1_booleans_are_strings_in_core_schema(word: str) -> None:
    """§4: the YAML 1.2 core schema reads ``yes``/``on``/``y`` as strings, not booleans."""
    document = Document(f"---\ntype: {word}\nx-flag: {word}\n---\n")
    assert document.state is FrontmatterState.OK
    assert document.get("type") == word
    assert document.get("x-flag") == word


@pytest.mark.clause("OKF-4-yaml-1.2-mapping")
def test_core_schema_scalars() -> None:
    """§4: core schema ``true``, ``null``, ``0o17`` octal, and ``010`` as decimal."""
    document = Document("---\ntype: Metric\na: true\nb: null\nc: 0o17\nd: 010\n---\n")
    assert document.get("a") is True
    assert document.get("b") is None
    assert document.get("c") == 15
    assert document.get("d") == 10


@pytest.mark.clause("OKF-4-yaml-1.2-mapping")
def test_core_schema_has_no_timestamp_type() -> None:
    """§4: "parse as a YAML 1.2 mapping with the core schema"; core has no timestamp tag."""
    document = Document("---\ntype: Metric\ntitle: 2026-05-22\n---\n")
    assert document.get("title") == "2026-05-22"


@pytest.mark.clause("OKF-4-yaml-1.2-mapping")
def test_unknown_type_value_parses_as_concept_with_yes_type(make_bundle: BundleFactory) -> None:
    """§4: ``type: yes`` is the string "yes" under YAML 1.2, so the file is a concept."""
    bundle = make_bundle({"index.md": ROOT_INDEX, "thing.md": "---\ntype: yes\n---\n"})
    assert concept_ids(bundle) == {"thing"}
    assert bundle.concept("thing").type == "yes"


@pytest.mark.clause("OKF-4-no-duplicate-keys")
def test_setting_an_existing_key_does_not_duplicate_it() -> None:
    """§4: "Producers MUST NOT write duplicate keys"."""
    document = Document("---\ntype: Metric\nstatus: draft\ntitle: Revenue\n---\n")
    document.set("status", "deprecated")
    document.set("status", "superseded")
    text = document.render()
    keys = [line.split(":", 1)[0] for line in frontmatter_lines(text) if line[:1].isalpha()]
    assert keys.count("status") == 1
    assert Document(text).state is FrontmatterState.OK
    assert Document(text).get("status") == "superseded"


@pytest.mark.clause("OKF-4-no-duplicate-keys")
def test_new_document_has_unique_keys() -> None:
    """§4: a new document written from values has no duplicate keys, even nested."""
    text = Document.new(
        {
            "type": "Metric",
            "sources": [{"id": "s1", "resource": "https://example.com"}],
            "tags": ["a", "b"],
        },
        "",
    ).render()
    assert Document(text).state is FrontmatterState.OK


@pytest.mark.clause("OKF-4-no-duplicate-keys")
@pytest.mark.parametrize(
    "frontmatter",
    ["type: Metric\ntitle: A\ntitle: B\n", "type: Metric\nsources:\n  - id: a\n    id: b\n"],
    ids=["top-level", "nested"],
)
def test_validator_reports_duplicate_keys(make_bundle: BundleFactory, frontmatter: str) -> None:
    """§4: "Consumers MAY reject frontmatter that has duplicate keys"; a validator flags it."""
    bundle = make_bundle({"index.md": ROOT_INDEX, "dup.md": f"---\n{frontmatter}---\n"})
    report = lint(bundle)
    clauses = [f.clause for f in report.findings if f.path == "dup.md"]
    assert "OKF-4-no-duplicate-keys" in clauses


@pytest.mark.clause("OKF-4-quote-ambiguous-scalars")
@pytest.mark.parametrize(
    "value",
    ["0.3", "1", "-2", "1e3", "0x1F", "true", "false", "yes", "no", "on", "off", "null", "~"],
)
def test_new_document_quotes_ambiguous_strings(value: str) -> None:
    """§4: "Producers SHOULD quote values that look like numbers or booleans"."""
    text = Document.new({"type": "Metric", "x-acme-code": value}, "").render()
    line = next(line for line in frontmatter_lines(text) if line.startswith("x-acme-code:"))
    written = line.split(":", 1)[1].strip()
    assert written[0] in "\"'" and written[-1] == written[0]
    assert Document(text).get("x-acme-code") == value


@pytest.mark.clause("OKF-4-quote-ambiguous-scalars")
def test_okf_version_is_written_quoted() -> None:
    """§4: the spec's own example, ``okf_version: "0.3"``."""
    text = Document.new({"okf_version": "0.3"}, "# Bundle\n").render()
    assert re.search(r"""^okf_version: (["'])0\.3\1$""", text, re.MULTILINE)
    assert Document(text).get("okf_version") == "0.3"


@pytest.mark.clause("OKF-4-quote-ambiguous-scalars")
def test_set_quotes_ambiguous_strings_inside_lists_and_mappings() -> None:
    """§4: nested values that look like numbers or booleans are quoted too."""
    document = Document("---\ntype: Metric\n---\n")
    document.set("tags", ["2024", "true", "finance"])
    document.set("x-acme-meta", {"year": "2026", "flag": "no"})
    reread = Document(document.render())
    assert reread.get("tags") == ["2024", "true", "finance"]
    assert dict(reread.get("x-acme-meta")) == {"year": "2026", "flag": "no"}


@pytest.mark.clause("OKF-4-quote-ambiguous-scalars")
def test_validator_warns_when_okf_version_is_a_number(make_bundle: BundleFactory) -> None:
    """§4/§8.1: an unquoted ``okf_version: 0.3`` parses as a float.

    The warning (W117) is linter policy (mirrors upstream validate.py); the
    check serves OKF-4-quote-ambiguous-scalars and does not affect conformance.
    """
    bundle = make_bundle({"index.md": "---\nokf_version: 0.3\n---\n# Bundle\n"})
    report = lint(bundle)
    assert "OKF-4-quote-ambiguous-scalars" in [
        f.clause for f in report.findings if f.path == "index.md"
    ]
    assert report.is_conformant


@pytest.mark.clause("OKF-4-no-custom-tags")
def test_rendered_plain_values_carry_no_tags() -> None:
    """§4: "Producers SHOULD NOT use custom YAML tags"."""
    text = Document.new(
        {
            "type": "Metric",
            "title": "Revenue!",
            "tags": ["a", "0.3", "yes"],
            "x-acme-count": 3,
            "x-acme-flag": True,
            "x-acme-empty": None,
            "x-acme-meta": {"nested": ["x", {"deep": "2026-05-22"}]},
        },
        "Body.\n",
    ).render()
    block = "\n".join(frontmatter_lines(text))
    assert "!!" not in block
    assert not TAG.search(block)


@pytest.mark.clause("OKF-4-no-custom-tags")
def test_string_starting_with_bang_is_quoted_not_tagged() -> None:
    """§4: a string such as ``!important`` must not be emitted as a YAML tag."""
    text = Document.new({"type": "Metric", "x-acme-note": "!important"}, "").render()
    block = "\n".join(frontmatter_lines(text))
    assert not TAG.search(block.replace('"!important"', "").replace("'!important'", ""))
    assert Document(text).get("x-acme-note") == "!important"


@pytest.mark.clause("OKF-4-no-custom-tags")
def test_set_on_existing_document_adds_no_tags() -> None:
    """§4: editing a file does not introduce tags for the values written."""
    document = Document("---\ntype: Metric\n---\nBody.\n")
    document.set("status", "deprecated")
    document.set("x-acme-owner", {"team": "finance", "since": "2026"})
    block = "\n".join(frontmatter_lines(document.render()))
    assert "!!" not in block
    assert not TAG.search(block)


ORIGINAL = """\
---
# Owned by the finance team.
type: Metric
title:   'Revenue'
tags: [finance,  kpi]   # flow style on purpose
description: "Net revenue"
x-acme-owner: {team: finance}
generated:
  by: agent:ingest
  at: 2026-05-22T10:00:00Z
---
# Definition

Revenue is income.
"""


@pytest.mark.clause("OKF-4-minimal-reserialization")
def test_unmodified_document_renders_byte_identical() -> None:
    """§4: a producer SHOULD NOT re-serialize values that it did not change."""
    assert Document(ORIGINAL).render() == ORIGINAL


@pytest.mark.clause("OKF-4-minimal-reserialization")
def test_setting_one_key_leaves_other_lines_untouched() -> None:
    """§4: "This keeps diffs small": only the changed key's lines differ."""
    document = Document(ORIGINAL)
    document.set("description", "Gross revenue")
    before = ORIGINAL.splitlines()
    after = document.render().splitlines()
    changed = [line for line in after if line not in before]
    assert len(changed) == 1
    assert changed[0].startswith("description:")
    assert [line for line in before if line not in after] == ['description: "Net revenue"']


@pytest.mark.clause("OKF-4-minimal-reserialization")
def test_adding_a_key_keeps_existing_lines_verbatim() -> None:
    """§4: adding a key does not rewrite comments, quoting, spacing, or flow style."""
    document = Document(ORIGINAL)
    document.set("status", "deprecated")
    after = document.render()
    for line in ORIGINAL.splitlines():
        assert line in after.splitlines()
    assert after.endswith("# Definition\n\nRevenue is income.\n")


@pytest.mark.clause("OKF-4-minimal-reserialization")
def test_setting_an_equal_value_changes_nothing() -> None:
    """§4: writing back a value that did not change leaves the file byte-identical."""
    document = Document(ORIGINAL)
    document.set("type", "Metric")
    document.set("title", "Revenue")
    assert document.render() == ORIGINAL


@pytest.mark.clause("OKF-4-minimal-reserialization")
def test_body_edit_keeps_frontmatter_verbatim() -> None:
    """§4: changing only the body does not re-serialize the frontmatter."""
    document = Document(ORIGINAL)
    document.body = "# Definition\n\nRevenue is net income.\n"
    head = ORIGINAL.split("---\n# Definition", 1)[0]
    assert document.render().startswith(head + "---\n")


# --- §4.1 Frontmatter --------------------------------------------------------


@pytest.mark.clause("OKF-4.1-accept-unknown-type")
@pytest.mark.parametrize("type_name", ["Zorblax Widget", "attested computation", "yes", "日本語"])
def test_unknown_type_is_a_concept_without_errors(
    make_bundle: BundleFactory, type_name: str
) -> None:
    """§4.1: "Consumers MUST accept unknown types"; §11.2 MUST NOT reject for them."""
    bundle = make_bundle({"index.md": ROOT_INDEX, "thing.md": f"---\ntype: {type_name}\n---\n"})
    concept = bundle.concept("thing")
    assert concept is not None
    assert concept.type == type_name
    report = lint(bundle)
    assert report.is_conformant


@pytest.mark.clause("OKF-4.1-accept-unknown-type")
def test_unknown_type_is_not_flagged(make_bundle: BundleFactory) -> None:
    """§4.1: an unknown type is "a generic concept".

    The spec requires only acceptance (see the test above). The zero-warning
    assertion is linter policy (mirrors upstream validate.py): the linter has
    no check that fires on a type it does not know.
    """
    bundle = make_bundle({"index.md": ROOT_INDEX, "thing.md": "---\ntype: Quantum Gizmo\n---\n"})
    report = lint(bundle)
    assert not [
        f for f in report.findings if f.path == "thing.md" and f.severity is not Severity.INFO
    ]


@pytest.mark.clause("OKF-4.1-type-only-is-conformant")
@pytest.mark.parametrize(
    "text",
    ["---\ntype: Metric\n---\n", "---\ntype: Metric\n---\n# Revenue\n\nIncome.\n"],
    ids=["no-body", "with-body"],
)
def test_type_only_concept_is_fully_conformant(make_bundle: BundleFactory, text: str) -> None:
    """§4.1: "A concept that has only ``type`` is fully conformant (§11)".

    ``is_conformant`` is the spec requirement. The zero-warning assertion is
    linter policy (mirrors upstream validate.py): no optional field draws a
    warning by being absent.
    """
    bundle = make_bundle({"index.md": ROOT_INDEX, "revenue.md": text})
    report = lint(bundle)
    assert report.is_conformant
    assert concept_ids(bundle) == {"revenue"}
    assert not [
        f for f in report.findings if f.path == "revenue.md" and f.severity is not Severity.INFO
    ]


@pytest.mark.clause("OKF-4.1-type-only-is-conformant")
def test_type_only_concept_has_derived_defaults(make_bundle: BundleFactory) -> None:
    """§4.1: absent optional fields are fine; "consumers MAY make a title from the filename"."""
    bundle = make_bundle({"index.md": ROOT_INDEX, "net-revenue.md": "---\ntype: Metric\n---\n"})
    concept = bundle.concept("net-revenue")
    assert concept is not None
    assert concept.title
    assert concept.tags == []
    assert concept.description == ""


@pytest.mark.clause("OKF-4.1-accept-unknown-keys")
def test_unknown_top_level_keys_are_accepted(make_bundle: BundleFactory) -> None:
    """§4.1: "Consumers MUST NOT reject documents that contain unknown keys"."""
    bundle = make_bundle(
        {
            "index.md": ROOT_INDEX,
            "metric.md": "---\ntype: Metric\nowner: finance\nx-acme-owner: finance\n---\n",
        }
    )
    report = lint(bundle)
    assert report.is_conformant
    assert errors(report.findings, "metric.md") == []
    assert concept_ids(bundle) == {"metric"}


@pytest.mark.clause("OKF-4.1-accept-unknown-keys")
def test_unknown_keys_inside_defined_mappings_are_accepted(make_bundle: BundleFactory) -> None:
    """§4.1: keys may be added "at any level, also inside mappings that this spec defines"."""
    bundle = make_bundle(
        {
            "index.md": ROOT_INDEX,
            "metric.md": """
                ---
                type: Metric
                sources:
                  - id: s1
                    resource: https://example.com/report
                    x-acme-page: 12
                generated:
                  by: agent:ingest
                  at: 2026-05-22T10:00:00Z
                  x-acme-model: gpt
                verified:
                  - by: human:ana
                    at: 2026-05-23T10:00:00Z
                    x-acme-ticket: FIN-1
                ---
                Revenue.
                """,
        }
    )
    report = lint(bundle)
    assert report.is_conformant
    assert errors(report.findings, "metric.md") == []


@pytest.mark.clause("OKF-4.1-accept-unknown-keys")
def test_unknown_keys_in_root_index_are_accepted(make_bundle: BundleFactory) -> None:
    """§4.1 and §11.2: unknown keys in bundle metadata do not make it non-conformant."""
    bundle = make_bundle(
        {"index.md": '---\nokf_version: "0.3"\nx-acme-team: data\nmood: happy\n---\n# B\n'}
    )
    assert lint(bundle).is_conformant


PRODUCER_TEXT = """\
---
type: Metric
owner: finance
x-acme-owner:
  team: finance
  pager: "+1-555"
generated:
  by: agent:ingest
  at: 2026-05-22T10:00:00Z
  x-acme-model: gpt
---
Body.
"""


@pytest.mark.clause("OKF-4.1-preserve-unknown-keys")
def test_setting_a_known_key_keeps_unknown_keys() -> None:
    """§4.1: a producer that modifies a file "MUST keep the keys that it does not know"."""
    document = Document(PRODUCER_TEXT)
    document.set("status", "deprecated")
    reread = Document(document.render())
    assert reread.get("owner") == "finance"
    assert dict(reread.get("x-acme-owner")) == {"team": "finance", "pager": "+1-555"}
    assert reread.get("generated")["x-acme-model"] == "gpt"
    assert reread.get("status") == "deprecated"


@pytest.mark.clause("OKF-4.1-preserve-unknown-keys")
def test_removing_a_known_key_keeps_unknown_keys() -> None:
    """§4.1: removing one known key does not drop unknown keys."""
    document = Document(PRODUCER_TEXT)
    document.remove("generated")
    reread = Document(document.render())
    assert reread.get("owner") == "finance"
    assert reread.get("x-acme-owner")["pager"] == "+1-555"


@pytest.mark.clause("OKF-4.1-preserve-unknown-keys")
def test_updating_a_defined_mapping_keeps_its_unknown_nested_keys() -> None:
    """§4.1: unknown keys inside a defined mapping (``generated``) survive an update."""
    document = Document(PRODUCER_TEXT)
    generated = dict(document.get("generated"))
    generated["by"] = "agent:refresh"
    document.set("generated", generated)
    reread = Document(document.render()).get("generated")
    assert reread["by"] == "agent:refresh"
    assert reread["x-acme-model"] == "gpt"


@pytest.mark.clause("OKF-4.1-preserve-unknown-keys")
def test_saving_a_concept_keeps_unknown_keys(make_bundle: BundleFactory) -> None:
    """§4.1: writing a modified concept back to disk keeps keys the producer does not know."""
    bundle = make_bundle({"index.md": ROOT_INDEX, "metric.md": PRODUCER_TEXT})
    concept = bundle.concept("metric")
    assert concept is not None
    concept.document.set("title", "Revenue")
    assert concept.save()
    reread = Document(concept.path.read_text(encoding="utf-8"))
    assert reread.get("owner") == "finance"
    assert reread.get("x-acme-owner")["team"] == "finance"
    assert reread.get("generated")["x-acme-model"] == "gpt"


@pytest.mark.clause("OKF-4.1-extension-prefix")
def test_unprefixed_extension_key_is_noted(make_bundle: BundleFactory) -> None:
    """§4.1: "Producers SHOULD name their own keys ``x-<producer>-<name>``"."""
    bundle = make_bundle(
        {"index.md": ROOT_INDEX, "metric.md": "---\ntype: Metric\nowner: finance\n---\n"}
    )
    report = lint(bundle)
    noted = [
        f
        for f in report.findings
        if f.path == "metric.md" and f.clause == "OKF-4.1-extension-prefix"
    ]
    assert len(noted) == 1
    assert "owner" in noted[0].message
    # A SHOULD for producers: consumers still accept the key (§4.1, §11.2).
    assert noted[0].severity is not Severity.ERROR
    assert report.is_conformant


@pytest.mark.clause("OKF-4.1-extension-prefix")
def test_prefixed_and_defined_keys_are_not_noted(make_bundle: BundleFactory) -> None:
    """§4.1: ``x-acme-owner`` and keys the spec defines follow the naming rule."""
    bundle = make_bundle(
        {
            "index.md": ROOT_INDEX,
            "metric.md": """
                ---
                type: Metric
                title: Revenue
                description: Net revenue.
                tags: [finance]
                status: active
                x-acme-owner: finance
                ---
                """,
        }
    )
    report = lint(bundle)
    assert "OKF-4.1-extension-prefix" not in [f.clause for f in report.findings]


@pytest.mark.clause("OKF-4.1-extension-prefix")
def test_producer_extension_key_round_trips() -> None:
    """§4.1: a producer's ``x-<producer>-<name>`` key is written and read back unchanged."""
    text = Document.new({"type": "Metric", "x-acme-owner": "finance"}, "").render()
    assert re.search(r"^x-acme-owner: finance$", text, re.MULTILINE)
    assert Document(text).get("x-acme-owner") == "finance"
