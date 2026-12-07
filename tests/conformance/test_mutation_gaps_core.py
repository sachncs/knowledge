"""Behaviour that mutation testing showed no other test pinned down.

Each test targets the core reader and writer (:mod:`knowledge.okf.document`,
:mod:`knowledge.okf.bundle`, :mod:`knowledge.okf.lint`,
:mod:`knowledge.okf.values`) and asserts an observable outcome: a finding,
a parsed value, a resolved file, or the exact text a producer writes.
"""

from __future__ import annotations

import datetime as dt
import json
import textwrap
import threading
from pathlib import Path

import pytest

from knowledge.okf import Bundle, Document, FrontmatterState, Linter, Severity
from knowledge.okf.bundle import Resolution
from knowledge.okf.files import BundleFile, Concept
from knowledge.okf.lint import JsonReporter
from knowledge.okf.values import Timestamp

NOW = dt.datetime(2026, 12, 1, tzinfo=dt.UTC)
BOM = "﻿"
ROOT_INDEX = '---\nokf_version: "0.3"\n---\n# Bundle\n'


def write_bundle(root: Path, files: dict[str, str]) -> Bundle:
    """Writes files (relative path -> dedented text) under root and opens it."""
    for relative, text in files.items():
        target = root / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(textwrap.dedent(text).lstrip("\n"), encoding="utf-8")
    return Bundle(root)


def concept_at(bundle: Bundle, concept_id: str) -> Concept:
    """Returns a concept that the test bundle is known to hold."""
    found = bundle.concept(concept_id)
    assert found is not None
    return found


# -- bundle: opening and membership (§3.2) ------------------------------------


def test_opening_a_missing_root_names_the_path(tmp_path: Path) -> None:
    missing = tmp_path / "no-such-bundle"
    with pytest.raises(NotADirectoryError, match="no-such-bundle"):
        Bundle(missing)


@pytest.mark.clause("OKF-3.2-no-symlink-escape")
def test_symlink_cycle_does_not_duplicate_members(tmp_path: Path) -> None:
    bundle = write_bundle(tmp_path, {"index.md": ROOT_INDEX, "a.md": "---\ntype: note\n---\n"})
    (tmp_path / "loop").symlink_to(tmp_path, target_is_directory=True)

    assert [path.name for path in bundle.member_paths()] == ["a.md", "index.md"]


# -- bundle: resolution (§6) --------------------------------------------------


@pytest.mark.clause("OKF-6-resolve-both-forms")
@pytest.mark.parametrize(
    "target",
    ["b.md?view=raw", "b.md?a=1?b=2", "b.md#part", "b.md#one#two", "b.md?q=1#frag"],
)
def test_query_and_fragment_are_ignored_when_resolving(tmp_path: Path, target: str) -> None:
    bundle = write_bundle(
        tmp_path,
        {
            "index.md": ROOT_INDEX,
            "a.md": "---\ntype: note\n---\n",
            "b.md": "---\ntype: note\n---\n",
        },
    )

    resolution = bundle.resolve(tmp_path / "a.md", target, field=False)

    assert resolution == Resolution("found", bundle.root / "b.md")


@pytest.mark.clause("OKF-6-resolve-both-forms")
def test_fragment_only_target_resolves_to_the_source_file(tmp_path: Path) -> None:
    bundle = write_bundle(tmp_path, {"index.md": ROOT_INDEX, "a.md": "---\ntype: note\n---\n"})
    source = bundle.root / "a.md"

    assert bundle.resolve(source, "#section", field=False) == Resolution("found", source)


@pytest.mark.clause("OKF-5.4-follow-superseded")
@pytest.mark.clause("OKF-6.2-v02-root-fallback")
def test_current_follows_superseded_by_through_the_v02_root_fallback(tmp_path: Path) -> None:
    bundle = write_bundle(
        tmp_path,
        {
            "index.md": '---\nokf_version: "0.2"\n---\n',
            "sub/old.md": "---\ntype: note\nstatus: deprecated\nsuperseded_by: new.md\n---\n",
            "new.md": "---\ntype: note\n---\n",
        },
    )

    assert bundle.current(concept_at(bundle, "sub/old")).concept_id == "new"


@pytest.mark.clause("OKF-5.4-follow-superseded")
def test_current_stops_when_superseded_by_names_a_non_concept(tmp_path: Path) -> None:
    bundle = write_bundle(
        tmp_path,
        {
            "index.md": ROOT_INDEX,
            "old.md": "---\ntype: note\nstatus: deprecated\nsuperseded_by: diagram.txt\n---\n",
            "diagram.txt": "not a concept\n",
        },
    )

    assert bundle.current(concept_at(bundle, "old")).concept_id == "old"


@pytest.mark.clause("OKF-5.4-follow-superseded")
def test_current_terminates_on_a_cycle_that_skips_the_start(tmp_path: Path) -> None:
    def deprecated(successor: str) -> str:
        return f"---\ntype: note\nstatus: deprecated\nsuperseded_by: {successor}\n---\n"

    bundle = write_bundle(
        tmp_path,
        {
            "index.md": ROOT_INDEX,
            "a.md": deprecated("b.md"),
            "b.md": deprecated("c.md"),
            "c.md": deprecated("b.md"),
        },
    )
    start = concept_at(bundle, "a")
    result: list[str] = []
    worker = threading.Thread(
        target=lambda: result.append(bundle.current(start).concept_id), daemon=True
    )

    worker.start()
    worker.join(timeout=5)

    assert result == ["c"]


# -- document: reading (§4) ---------------------------------------------------


@pytest.mark.clause("OKF-4-starts-with-delimiter")
def test_leading_byte_order_mark_is_ignored() -> None:
    document = Document(BOM + "---\ntype: concept\n---\nBody\n")

    assert document.is_readable
    assert document.get("type") == "concept"


@pytest.mark.clause("OKF-4-starts-with-delimiter")
def test_closing_delimiter_with_trailing_spaces_does_not_close_frontmatter() -> None:
    document = Document("---\ntype: concept\n---  \nBody\n")

    assert document.state is FrontmatterState.UNTERMINATED
    assert document.body == ""


@pytest.mark.clause("OKF-4-no-duplicate-keys")
def test_duplicate_key_finding_points_at_the_repeat_and_names_it(tmp_path: Path) -> None:
    bundle = write_bundle(
        tmp_path,
        {"index.md": ROOT_INDEX, "a.md": "---\ntype: note\ntitle: A\ntitle: B\n---\n"},
    )

    report = Linter(bundle, NOW).run()

    [finding] = [f for f in report.findings if f.code == "E007"]
    assert finding.line == 4
    assert '"title"' in finding.message


@pytest.mark.clause("OKF-4-yaml-1.2-mapping")
def test_invalid_yaml_problem_is_the_parser_headline() -> None:
    document = Document("---\na: b: c\n---\n")

    assert document.state is FrontmatterState.INVALID
    assert "mapping values are not allowed" in document.problem


@pytest.mark.clause("OKF-4-yaml-1.2-mapping")
def test_non_mapping_frontmatter_problem_says_so() -> None:
    document = Document("---\n- a\n- b\n---\n")

    assert document.state is FrontmatterState.NOT_MAPPING
    assert "mapping" in document.problem


def test_get_returns_the_default_for_an_absent_key() -> None:
    document = Document("---\ntype: concept\n---\n")

    assert document.get("title", "untitled") == "untitled"


def test_line_of_an_absent_key_is_the_first_line() -> None:
    document = Document("---\ntype: concept\n---\n")

    assert document.line_of("title") == 1


@pytest.mark.clause("OKF-6.1-accept-broken-links")
def test_broken_link_finding_uses_the_file_line(tmp_path: Path) -> None:
    concept = "---\ntype: note\n---\n# Title\n\nSee [x](missing.md).\n"
    bundle = write_bundle(tmp_path, {"index.md": ROOT_INDEX, "a.md": concept})

    report = Linter(bundle, NOW).run()

    assert [f.line for f in report.findings if f.code == "W115"] == [6]


@pytest.mark.clause("OKF-9-date-headings")
def test_log_heading_finding_uses_the_file_line(tmp_path: Path) -> None:
    bundle = write_bundle(
        tmp_path, {"index.md": ROOT_INDEX, "log.md": "# Log\n\n## Monday\n\n- did a thing\n"}
    )

    report = Linter(bundle, NOW).run()

    assert [f.line for f in report.findings if f.code == "E005"] == [3]


# -- document: writing (§4 minimal re-serialization) --------------------------


@pytest.mark.clause("OKF-4-minimal-reserialization")
def test_untouched_crlf_document_renders_byte_identical() -> None:
    text = "---\r\ntype: concept\r\n---\r\nBody\r\n"
    document = Document(text)

    assert not document.is_dirty
    assert document.render() == text


@pytest.mark.clause("OKF-4-minimal-reserialization")
def test_appending_a_source_keeps_the_existing_entry_verbatim() -> None:
    original = textwrap.dedent(
        """\
        ---
        type: concept
        sources:
          - resource: https://a.example
            title: 'Team wiki'  # internal
            x-labels: [a, b]
        ---
        Body
        """
    )
    document = Document(original)

    document.set("sources", [*document.get("sources"), {"resource": "https://b.example"}])

    assert document.render() == original.replace(
        "    x-labels: [a, b]\n", "    x-labels: [a, b]\n  - resource: https://b.example\n"
    )


@pytest.mark.clause("OKF-4-minimal-reserialization")
def test_leading_comment_stays_above_the_first_key() -> None:
    document = Document("---\n# header\ntype: concept\ntitle: A\nstatus: draft\n---\nB\n")

    document.set("status", "stable")

    assert document.render() == "---\n# header\ntype: concept\ntitle: A\nstatus: stable\n---\nB\n"


@pytest.mark.clause("OKF-4-minimal-reserialization")
def test_body_edit_keeps_a_comment_only_frontmatter_block() -> None:
    document = Document("---\n# only a comment\n---\nOld\n")

    document.body = "New\n"

    assert document.render() == "---\n# only a comment\n---\nNew\n"


def test_setting_a_key_on_a_comment_only_block_writes_it() -> None:
    document = Document("---\n# only a comment\n---\nBody\n")

    document.set("type", "concept")

    assert Document(document.render()).get("type") == "concept"


@pytest.mark.clause("OKF-4-minimal-reserialization")
def test_body_edit_keeps_frontmatter_of_a_cr_only_document() -> None:
    document = Document("---\rtype: concept\r---\rOld\r")

    document.body = "New\r"

    assert Document(document.render()).get("type") == "concept"


@pytest.mark.clause("OKF-4-minimal-reserialization")
def test_key_edit_keeps_untouched_keys_of_a_cr_only_document() -> None:
    document = Document("---\rtitle: A\rtype: concept\r---\rBody\r")

    document.set("type", "note")

    reread = Document(document.render())
    assert (reread.get("title"), reread.get("type")) == ("A", "note")


def test_removing_a_key_drops_it_and_removing_an_absent_key_is_a_no_op() -> None:
    document = Document("---\ntype: concept\ntitle: A\n---\nB\n")

    document.remove("title")
    document.remove("never-there")

    assert document.render() == "---\ntype: concept\n---\nB\n"


def test_a_new_document_is_readable() -> None:
    document = Document.new({"type": "concept"}, "Body\n")

    assert document.is_readable
    assert Document(document.render()).get("type") == "concept"


@pytest.mark.clause("OKF-4-quote-ambiguous-scalars")
def test_new_document_uses_block_layout_and_keeps_long_values_on_one_line() -> None:
    description = "A long description that " + "keeps going " * 10 + "to the end."
    document = Document.new(
        {
            "type": "concept",
            "description": description,
            "generated": {"by": "tool/1.0", "at": "2026-06-30T14:00:00Z"},
            "tags": ["yes", "billing"],
        },
        "Body\n",
    )

    assert document.render() == (
        "---\n"
        "type: concept\n"
        f"description: {description}\n"
        "generated:\n"
        "  by: tool/1.0\n"
        '  at: "2026-06-30T14:00:00Z"\n'
        "tags:\n"
        '  - "yes"\n'
        "  - billing\n"
        "---\n"
        "Body\n"
    )


# -- values (§5) --------------------------------------------------------------


@pytest.mark.clause("OKF-5-accept-timestamp-forms")
def test_native_aware_datetime_parses_to_itself() -> None:
    moment = dt.datetime(2026, 6, 30, 14, 0, tzinfo=dt.UTC)

    assert Timestamp.parse(moment) == moment


@pytest.mark.clause("OKF-5-datetime-for-trust")
def test_native_datetime_is_not_date_only_but_native_date_is() -> None:
    assert not Timestamp.is_date_only(dt.datetime(2026, 6, 30, 14, 0, tzinfo=dt.UTC))
    assert Timestamp.is_date_only(dt.date(2026, 6, 30))


# -- lint ---------------------------------------------------------------------


@pytest.mark.clause("OKF-5.5-stale-comparison")
def test_linter_uses_the_instant_it_is_given(tmp_path: Path) -> None:
    bundle = write_bundle(
        tmp_path,
        {"index.md": ROOT_INDEX, "a.md": '---\ntype: note\nstale_after: "2020-01-01"\n---\n'},
    )

    report = Linter(bundle, dt.datetime(2019, 6, 1, tzinfo=dt.UTC)).run()

    assert "I201" not in [f.code for f in report.findings]


@pytest.mark.clause("OKF-5.5-stale-comparison")
def test_linter_defaults_to_the_current_time(tmp_path: Path) -> None:
    bundle = write_bundle(
        tmp_path,
        {"index.md": ROOT_INDEX, "a.md": '---\ntype: note\nstale_after: "2020-01-01"\n---\n'},
    )

    report = Linter(bundle).run()

    assert "I201" in [f.code for f in report.findings]


def test_report_counts_and_names_its_bundle(tmp_path: Path) -> None:
    bundle = write_bundle(tmp_path, {"a.md": "---\ntype: note\n---\n", "b.md": "no frontmatter\n"})

    report = Linter(bundle, NOW).run()
    rendered = json.loads(JsonReporter().render(report))

    warnings = [f for f in report.findings if f.severity is Severity.WARNING]
    assert len(warnings) >= 2
    assert report.count(Severity.WARNING) == len(warnings)
    assert rendered["warnings"] == len(warnings)
    assert rendered["bundle"] == str(bundle.root)


@pytest.mark.clause("OKF-8.1-declare-version")
def test_missing_root_index_is_a_bundle_level_warning(tmp_path: Path) -> None:
    bundle = write_bundle(tmp_path, {"a.md": "---\ntype: note\n---\n"})

    [finding] = [f for f in Linter(bundle, NOW).run().findings if f.code == "W125"]

    assert (finding.path, finding.line, finding.severity) == (".", None, Severity.WARNING)
    assert finding.clause == "OKF-8.1-declare-version"
    assert "okf_version" in finding.message


@pytest.mark.clause("OKF-6-percent-encoding")
def test_paths_differing_only_by_case_are_reported(tmp_path: Path) -> None:
    # Most macOS and Windows file systems cannot hold both names, so the
    # member list is supplied directly.
    bundle = write_bundle(tmp_path, {"index.md": ROOT_INDEX})
    bundle.__dict__["files"] = [
        BundleFile(bundle, bundle.root / name) for name in ("Notes.md", "notes.md", "NOTES.md")
    ]

    collisions = [f for f in Linter(bundle, NOW).check_bundle() if f.code == "K302"]

    assert [(f.path, f.line, f.clause) for f in collisions] == [
        (".", None, "OKF-6-percent-encoding"),
        (".", None, "OKF-6-percent-encoding"),
    ]
    assert "'notes.md'" in collisions[0].message and "'Notes.md'" in collisions[0].message
    assert "'NOTES.md'" in collisions[1].message and "'notes.md'" in collisions[1].message
