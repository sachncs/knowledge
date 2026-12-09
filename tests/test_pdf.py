"""Tests for knowledge.pdf: sections from PDF outlines and typography.

Fixture PDFs live in tests/fixtures/pdf and are made by
scripts/make_pdf_fixtures.py; each isolates one behaviour. The rule-level
tests use synthetic lines and boxes, so they need no PDF at all.
"""

from __future__ import annotations

import datetime as dt
import shutil
from pathlib import Path
from types import SimpleNamespace

import pytest

pytest.importorskip("pypdf")
pytest.importorskip("pdfminer")

from knowledge import pdf  # noqa: E402
from knowledge.compiler import Compiler  # noqa: E402
from knowledge.exceptions import FetchError  # noqa: E402
from knowledge.extract import Claim, Draft, QuoteCheck, VerbatimExtractor  # noqa: E402
from knowledge.okf import Bundle, Linter, TrustTier  # noqa: E402
from knowledge.pdf import (  # noqa: E402
    Layout,
    Line,
    PdfSource,
    drop_stacks,
    level_by_numbers,
    looks_like_heading,
    reading_order,
    run_in_title,
    strip_margins,
    title_like,
)
from knowledge.sources import Fetched, Fetcher, Section, Source, rendered_text  # noqa: E402

FIXTURES = Path(__file__).parent / "fixtures" / "pdf"
AT = dt.datetime(2026, 12, 1, tzinfo=dt.UTC)


def sections(name: str) -> list[Section]:
    """Reads a fixture PDF into sections."""
    return Source.open(Fetcher().fetch(str(FIXTURES / name))).sections()


def paths(found: list[Section]) -> list[tuple[str, ...]]:
    return [section.path for section in found]


def line(
    text: str,
    *,
    page: int = 1,
    box: int = 1,
    top: float = 0.5,
    size: float = 10.0,
    bold: bool = False,
    lead: str = "",
) -> Line:
    """A synthetic line, in body style unless told otherwise."""
    return Line(page, box, top, text, size, bold, False, lead=lead)


# Fetching and dispatch


def test_fetcher_keeps_pdf_bytes_and_open_returns_pdf_source() -> None:
    fetched = Fetcher().fetch(str(FIXTURES / "outline.pdf"))
    assert fetched.content_type == "application/pdf"
    assert fetched.data is not None and fetched.data.startswith(b"%PDF-")
    assert fetched.text == ""
    source = Source.open(fetched)
    assert isinstance(source, PdfSource)
    assert source.title == "Field Guide"


def test_pdf_digest_is_over_the_bytes() -> None:
    raw = (FIXTURES / "outline.pdf").read_bytes()
    one = PdfSource(Fetched("a.pdf", "", "application/pdf", data=raw))
    two = PdfSource(Fetched("b.pdf", "", "application/pdf", data=raw + b"\n"))
    assert one.digest != two.digest


def test_pdf_magic_is_detected_without_the_extension(tmp_path: Path) -> None:
    target = tmp_path / "report"
    shutil.copy(FIXTURES / "outline.pdf", target)
    assert Fetcher().read_file(str(target)).content_type == "application/pdf"


# Headings


def test_outline_gives_the_heading_tree_and_text() -> None:
    found = sections("outline.pdf")
    assert paths(found) == [
        ("Field Guide",),
        ("Field Guide", "Install"),
        ("Field Guide", "Use"),
        ("Field Guide", "Use", "Options"),
    ]
    install = found[1]
    assert "run the installer as an administrator" in install.text
    assert "Restart the computer" in install.text


def test_typography_without_outline_gives_the_same_tree() -> None:
    assert paths(sections("plain.pdf")) == paths(sections("outline.pdf"))


def test_section_numbers_set_levels_when_styles_are_identical() -> None:
    # h2 and h3 are set in the same bold body font; only 1 vs 1.1 tells them apart.
    found = sections("numbered.pdf")
    assert [len(section.path) for section in found] == [1, 2, 3, 2, 3]
    assert found[2].path[-1] == "1.1 Audience"


def test_run_in_headings_are_split_from_their_paragraph() -> None:
    found = sections("run-in.pdf")
    assert [section.path[-1] for section in found] == ["Study Notes", "Setup", "Results"]
    assert found[1].text == "We measured the response time of three servers over a week."
    assert "(a) a subfigure label" in found[2].text
    assert "Theorem 1." in found[2].text


# Text


def test_words_hyphenated_across_lines_are_rejoined() -> None:
    section = sections("hyphenated.pdf")[0]
    assert "notwithstanding" in section.text and "comprehensive" in section.text
    draft = Draft("d", "Reference", [], "b", [Claim("s", "considerations notwithstanding")])
    assert QuoteCheck.run(draft, section).passed


def test_two_columns_read_left_column_first() -> None:
    found = sections("two-columns.pdf")
    assert [section.path[-1] for section in found[1:]] == [f"{n} Part {n}" for n in range(1, 7)]
    for number, section in enumerate(found[1:], 1):
        expected = [f"Sentence {number}.{i} of part {number}." for i in range(1, 9)]
        assert [part for part in section.text.split("\n\n") if part] == expected


def test_running_headers_and_page_numbers_are_removed() -> None:
    found = sections("running-header.pdf")
    assert all("ACME Manual" not in section.text for section in found)
    chapter = found[2]
    assert chapter.path[-1] == "Chapter 2"
    assert chapter.text == "Content of chapter 2."
    assert chapter.pages == (3, 3)
    assert chapter.anchor == "page=3"


# Failures are FetchError


@pytest.mark.parametrize(
    ("name", "message"),
    [("encrypted.pdf", "encrypted"), ("no-text.pdf", "no text layer")],
)
def test_unreadable_pdfs_raise_fetch_error(name: str, message: str) -> None:
    with pytest.raises(FetchError, match=message):
        sections(name)


@pytest.mark.parametrize(
    "data",
    [
        (FIXTURES / "outline.pdf").read_bytes()[:700],
        b"%PDF-1.7\n" + b"\x00garbage" * 50,
        b"%PDF-",
    ],
    ids=["truncated", "garbage", "header-only"],
)
def test_damaged_pdfs_raise_fetch_error(data: bytes) -> None:
    with pytest.raises(FetchError):
        PdfSource(Fetched("bad.pdf", "", "application/pdf", data=data)).sections()


def test_page_limit_raises_fetch_error(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(pdf, "MAX_PAGES", 2)
    with pytest.raises(FetchError, match="over the 2 limit"):
        sections("running-header.pdf")


def test_missing_extra_is_a_fetch_error(monkeypatch: pytest.MonkeyPatch) -> None:
    import builtins

    real = builtins.__import__

    def blocked(name: str, *args: object, **kwargs: object) -> object:
        if name == "pypdf":
            raise ImportError(name)
        return real(name, *args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(builtins, "__import__", blocked)
    with pytest.raises(FetchError, match=r"knowledge\[pdf\]"):
        pdf.require()


# Compiling


def test_pdf_bundle_points_each_concept_at_its_page(tmp_path: Path) -> None:
    source_pdf = tmp_path / "manual.pdf"
    shutil.copy(FIXTURES / "running-header.pdf", source_pdf)
    root = tmp_path / "bundle"
    Compiler(VerbatimExtractor(), clock=lambda: AT).build(
        Source.open(Fetcher().fetch(str(source_pdf))), root
    )
    concept = Bundle(root).concept("chapter-3")
    assert concept is not None
    resource = concept.sources[0]["resource"]
    assert resource.endswith("manual.pdf#page=4")
    assert (concept.path.parent / resource.split("#")[0]).resolve() == source_pdf.resolve()
    assert concept.trust_tier is TrustTier.MACHINE_CONFIRMED
    assert not Linter(Bundle(root), AT).run().findings


# Rules on synthetic input


def box(x0: float, y0: float, x1: float, y1: float, name: str) -> SimpleNamespace:
    return SimpleNamespace(x0=x0, y0=y0, x1=x1, y1=y1, name=name)


def test_reading_order_columns_then_rows_with_page_number_in_gutter() -> None:
    boxes = [
        box(300, 600, 500, 700, "right-top"),
        box(50, 750, 500, 790, "title"),
        box(50, 400, 250, 500, "left-bottom"),
        box(270, 10, 290, 30, "page-number"),
        box(50, 600, 250, 700, "left-top"),
        box(300, 400, 500, 500, "right-bottom"),
    ]
    order = [item.name for item in reading_order(boxes, 0, 842)]
    assert order == [
        "title",
        "left-top",
        "left-bottom",
        "right-top",
        "right-bottom",
        "page-number",
    ]


def test_reading_order_single_column_is_top_to_bottom() -> None:
    boxes = [box(50, 100, 500, 200, "c"), box(50, 500, 500, 600, "a"), box(80, 300, 500, 400, "b")]
    assert [item.name for item in reading_order(boxes, 0, 842)] == ["a", "b", "c"]


def test_level_by_numbers_uses_depth_when_most_headings_are_numbered() -> None:
    headings = [(1, "Paper Title"), (2, "1 Intro"), (2, "1.1 Scope"), (2, "2 Method")]
    assert level_by_numbers(headings) == [1, 2, 3, 2]


def test_level_by_numbers_leaves_mostly_unnumbered_headings_alone() -> None:
    headings = [(1, "Intro"), (2, "Scope"), (2, "2 Method"), (3, "Notes")]
    assert level_by_numbers(headings) == [1, 2, 2, 3]


def test_margin_lines_are_removed_only_when_they_repeat() -> None:
    lines = [line("Report 2026", page=page, box=page, top=0.02) for page in range(1, 6)]
    lines += [line(f"Body of page {page}", page=page, box=10 + page) for page in range(1, 6)]
    lines.append(line("Only once in the margin", page=1, box=99, top=0.98))
    layout = Layout(lines, pages=5)
    strip_margins(layout)
    texts = [item.text for item in layout.lines]
    assert "Report 2026" not in texts
    assert "Only once in the margin" in texts


@pytest.mark.parametrize(
    ("text", "lead", "title"),
    [
        ("Setup. We ran it.", "Setup.", "Setup"),
        ("Data Sources We used two.", "Data Sources", "Data Sources"),
        ("(a) left panel", "(a)", None),
        ("Lemma 2. Let x be", "Lemma 2.", None),
        ("Deﬁnition 3. Let x be", "Deﬁnition 3.", None),
        ("Note, however, that", "Note,", None),
    ],
)
def test_run_in_title(text: str, lead: str, title: str | None) -> None:
    assert run_in_title(line(text, lead=lead), None) == title


def test_run_in_title_needs_a_paragraph_start() -> None:
    previous = line("the end of a sentence", box=1)
    assert run_in_title(line("Setup. We ran it.", box=1, lead="Setup."), previous) is None


@pytest.mark.parametrize(
    ("text", "expected"), [("(a)", False), ("x", False), ("R", False), ("Results", True)]
)
def test_title_like(text: str, expected: bool) -> None:
    assert title_like(text) is expected


# Quote matching on rendered text


@pytest.mark.parametrize(
    ("markdown", "rendered"),
    [
        ("For [pytest](https://pytest.org) based tests", "For pytest based tests"),
        ("see properties](#properties) for more", "see properties for more"),
        ("- Use CapWords for classes", "Use CapWords for classes"),
        ("• Holding files open", "Holding files open"),
        (r"a literal \* star", "a literal * star"),
    ],
)
def test_rendered_text_matches_what_a_reader_sees(markdown: str, rendered: str) -> None:
    assert rendered_text(markdown) == rendered_text(rendered)


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("ABCDEF+Times-Bold", "Times-Bold"),
        (b"\xfe\xff\x00A\x00r\x00i\x00a\x00l\x00-\x00B\x00o\x00l\x00d", "Arial-Bold"),
        (b"Helvetica", "Helvetica"),
    ],
    ids=["subset-prefix", "utf16-bytes", "latin1-bytes"],
)
def test_font_name_decodes_what_pdfminer_returns(name: str | bytes, expected: str) -> None:
    assert pdf.font_name(SimpleNamespace(fontname=name)) == expected


# A reader upgrade must not make human reviews stale


def build_manual(tmp_path: Path, when: dt.datetime) -> tuple[Path, Path, list[str]]:
    """Builds a bundle from the running-header fixture; returns pdf, root, verbs."""
    source_pdf = tmp_path / "manual.pdf"
    if not source_pdf.exists():
        shutil.copy(FIXTURES / "running-header.pdf", source_pdf)
    root = tmp_path / "bundle"
    result = Compiler(VerbatimExtractor(), clock=lambda: when).build(
        Source.open(Fetcher().fetch(str(source_pdf))), root
    )
    return source_pdf, root, [change.verb for change in result.changes]


def test_reader_upgrade_rereads_and_keeps_human_review(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from knowledge.curate import Curator

    _, root, _ = build_manual(tmp_path, AT)
    Curator(root, now=AT + dt.timedelta(hours=1)).verify("chapter-2", "human:ana")
    before = Bundle(root).concept("chapter-2")
    assert before is not None and before.trust_tier is TrustTier.HUMAN_REVIEWED

    # A new reader version that also extracts text differently.
    monkeypatch.setattr(pdf, "READER_VERSION", pdf.READER_VERSION + "-next")
    original = pdf.join_block
    monkeypatch.setattr(pdf, "join_block", lambda lines: original(lines) + " (v2)")
    _, _, verbs = build_manual(tmp_path, AT + dt.timedelta(days=1))

    assert set(verbs) == {"reread"}
    after = Bundle(root).concept("chapter-2")
    assert after is not None
    assert after.trust_tier is TrustTier.HUMAN_REVIEWED
    assert after.document.body == before.document.body
    assert after.document.get("generated") == before.document.get("generated")
    assert "knowledge-pdf/2" in after.document.get("x-knowledge-provenance")["reader"]


def test_changed_pdf_bytes_regenerate_even_with_a_new_reader(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source_pdf, _, _ = build_manual(tmp_path, AT)
    source_pdf.write_bytes(source_pdf.read_bytes() + b"\n% edited\n")
    monkeypatch.setattr(pdf, "READER_VERSION", "2")
    original = pdf.join_block
    monkeypatch.setattr(pdf, "join_block", lambda lines: original(lines) + " (v2)")
    _, _, verbs = build_manual(tmp_path, AT + dt.timedelta(days=1))
    assert "reread" not in verbs
    assert "regenerated" in verbs


def test_markdown_provenance_records_no_reader(tmp_path: Path) -> None:
    guide = tmp_path / "guide.md"
    guide.write_text("# Guide\n\n## Use\n\nRun it.\n", encoding="utf-8")
    root = tmp_path / "bundle"
    Compiler(VerbatimExtractor(), clock=lambda: AT).build(
        Source.open(Fetcher().fetch(str(guide))), root
    )
    concept = Bundle(root).concept("use")
    assert concept is not None
    provenance = concept.document.get("x-knowledge-provenance")
    assert "reader" not in provenance and "source" not in provenance


# Independent confirmation with poppler

needs_poppler = pytest.mark.skipif(shutil.which("pdftotext") is None, reason="needs poppler")


@needs_poppler
def test_poppler_confirms_quotes_on_the_section_pages() -> None:
    source = PdfSource(Fetcher().fetch(str(FIXTURES / "running-header.pdf")))
    chapter = source.sections()[2]
    assert source.confirm(["Content of chapter 2."], chapter) == pdf.CHECKER
    assert source.confirm(["Content of chapter 4."], chapter) is None, "a later page"
    assert source.confirm(["Content of chapter 2.", "not in the PDF"], chapter) is None


@needs_poppler
def test_confirmed_pdf_concepts_carry_a_second_verifier(tmp_path: Path) -> None:
    _, root, _ = build_manual(tmp_path, AT)
    concept = Bundle(root).concept("chapter-2")
    assert concept is not None
    actors = [event["by"] for event in concept.document.get("verified")]
    assert actors == ["process:knowledge-quotecheck", pdf.CHECKER]


def test_without_poppler_there_is_no_second_verifier(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(pdf.shutil, "which", lambda name: None)
    _, root, _ = build_manual(tmp_path, AT)
    concept = Bundle(root).concept("chapter-2")
    assert concept is not None
    assert [event["by"] for event in concept.document.get("verified")] == [
        "process:knowledge-quotecheck"
    ]


def test_pages_drawn_as_one_form_are_read_like_plain_pages() -> None:
    # Some producers draw each page as a single form XObject; its text is
    # only reachable inside that figure.
    assert paths(sections("page-forms.pdf")) == paths(sections("plain.pdf"))


def test_small_bold_capitals_and_roman_numbers_are_headings() -> None:
    # REVTeX and IEEE set section titles in bold below the body size.
    assert looks_like_heading(line("II. EXPERIMENTAL RESULTS", size=9.0, bold=True), 10.0)
    assert looks_like_heading(line("INTRODUCTION", size=9.0, bold=True), 10.0)
    assert not looks_like_heading(line("A. All records", size=9.0, bold=True), 10.0)
    assert not looks_like_heading(line("INTRODUCTION", size=9.0), 10.0)


def test_unbalanced_brackets_are_not_titles() -> None:
    assert not title_like("Sequential (")
    assert title_like("Original Dataset (O)")


def test_a_stack_of_short_headings_is_an_author_block() -> None:
    texts = ["Ana Lima", "Cohere", "Bo Chen", "MIT", "Cy Diaz", "Oxford"]
    lines = [line(text, bold=index % 2 == 0) for index, text in enumerate(texts)]
    lines.append(line("The experiment ran for three weeks on every site we had."))
    lines.append(line("Results", bold=True))
    lines.append(line("All sites reported within a day of each other, as planned."))
    chosen = [(0, 2, None), (2, 2, None), (4, 2, None), (7, 2, None)]
    assert drop_stacks(chosen, lines) == [(7, 2, None)]
    assert drop_stacks(chosen[:2], lines) == chosen[:2]
