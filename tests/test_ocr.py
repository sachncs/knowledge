"""Tests for OCR of scanned PDF pages (knowledge.ocr).

No model is called: a scripted transcriber returns the Markdown a vision
model would, so the tests check everything around the call (which pages are
sent, how the Markdown becomes sections, provenance, caching) offline. The
fixtures are the five-page ``running-header.pdf`` turned into images
(``scanned.pdf``), and with only its third page turned into an image
(``mixed.pdf``).
"""

from __future__ import annotations

import datetime as dt
import threading
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

pytest.importorskip("pypdfium2")
pytest.importorskip("pdfminer")

from knowledge.compiler import Compiler  # noqa: E402
from knowledge.corpus import Corpus  # noqa: E402
from knowledge.exceptions import FetchError  # noqa: E402
from knowledge.extract import VerbatimExtractor  # noqa: E402
from knowledge.ocr import (  # noqa: E402
    PROMPT,
    CachedTranscriber,
    Ocr,
    VisionTranscriber,
    markdown_blocks,
    render_pages,
    unfence,
)
from knowledge.okf import Bundle, Linter  # noqa: E402
from knowledge.pdf import PdfSource  # noqa: E402
from knowledge.sources import Fetcher, Source  # noqa: E402

FIXTURES = Path(__file__).parent / "fixtures" / "pdf"
AT = dt.datetime(2026, 12, 1, tzinfo=dt.UTC)
PAGES = {
    1: "# Manual",
    2: "## Chapter 1\n\nContent of chapter 1.",
    3: "## Chapter 2\n\nContent of chapter 2.",
    4: "## Chapter 3\n\nContent of chapter 3.",
    5: "## Chapter 4\n\nContent of chapter 4.",
}


class Scripted:
    """Answers with the Markdown of the page each image came from.

    It tells pages apart by rendering the fixture itself, so it is right
    whatever order the pages are sent in.
    """

    fingerprint = "scripted|1"
    actor = "model:scripted"

    def __init__(self, pdf: Path, pages: dict[int, str]) -> None:
        images = render_pages(pdf.read_bytes(), list(pages), str(pdf))
        self.answers = {image: pages[number] for number, image in images.items() if image}
        self.calls = 0
        self.lock = threading.Lock()

    def transcribe(self, image: bytes) -> str:
        with self.lock:
            self.calls += 1
        return self.answers[image]


def source(name: str, ocr: Ocr | None) -> PdfSource:
    opened = Source.open(Fetcher().fetch(str(FIXTURES / name)), ocr)
    assert isinstance(opened, PdfSource)
    return opened


def test_a_scan_without_ocr_is_refused_with_a_hint() -> None:
    with pytest.raises(FetchError, match="pass --ocr"):
        source("scanned.pdf", None).sections()


def test_a_scan_with_ocr_has_the_sections_of_its_text_original() -> None:
    scripted = Scripted(FIXTURES / "scanned.pdf", PAGES)
    scanned = source("scanned.pdf", Ocr(scripted))
    original = source("running-header.pdf", None)
    assert [s.path for s in scanned.sections()] == [s.path for s in original.sections()]
    assert scanned.layout().method == "ocr"
    assert scanned.layout().transcribed == frozenset(PAGES)
    assert scripted.calls == len(PAGES)


def test_only_pages_without_text_are_sent_for_ocr() -> None:
    scripted = Scripted(FIXTURES / "mixed.pdf", {3: PAGES[3]})
    mixed = source("mixed.pdf", Ocr(scripted))
    found = {s.path[-1]: s for s in mixed.sections()}
    assert scripted.calls == 1
    assert mixed.layout().transcribed == frozenset({3})
    assert "Content of chapter 2." in found["Chapter 2"].text
    assert mixed.transcribed_by(found["Chapter 2"]) == "model:scripted"
    assert mixed.transcribed_by(found["Chapter 3"]) is None


def test_ocr_changes_the_reader_fingerprint() -> None:
    plain = source("running-header.pdf", None).reader
    with_ocr = source("running-header.pdf", Ocr(Scripted(FIXTURES / "scanned.pdf", {}))).reader
    assert with_ocr.startswith(plain) and with_ocr.endswith("ocr/1+scripted")


def test_bundle_from_a_scan_says_the_text_was_transcribed(tmp_path: Path) -> None:
    root = tmp_path / "bundle"
    ocr = Ocr(Scripted(FIXTURES / "scanned.pdf", PAGES))
    Compiler(VerbatimExtractor(), clock=lambda: AT).build(
        Corpus.open(str(FIXTURES / "scanned.pdf"), ocr=ocr), root
    )
    chapter = Bundle(root).concept("chapter-2")
    assert chapter is not None
    provenance = chapter.document.get("x-knowledge-provenance")
    assert provenance["transcribed_by"] == "model:scripted"
    assert "ocr/1+scripted" in provenance["reader"]
    checkers = [event["by"] for event in chapter.document.get("verified")]
    assert "process:knowledge-pdfcheck" not in checkers  # poppler has no text to confirm
    assert chapter.sources[0]["resource"].endswith("scanned.pdf#page=3")
    assert not Linter(Bundle(root), AT).run().findings


def test_cached_transcriptions_make_rebuilds_free_and_identical(tmp_path: Path) -> None:
    root = tmp_path / "bundle"
    scripted = Scripted(FIXTURES / "scanned.pdf", PAGES)

    def build(at: dt.datetime) -> Any:
        ocr = Ocr(CachedTranscriber(scripted, tmp_path / "cache"))
        corpus = Corpus.open(str(FIXTURES / "scanned.pdf"), ocr=ocr)
        return Compiler(VerbatimExtractor(), clock=lambda: at).build(corpus, root)

    build(AT)
    assert scripted.calls == len(PAGES)
    again = build(AT + dt.timedelta(days=1))
    assert scripted.calls == len(PAGES)
    assert again.files_written == []


def test_a_failed_transcription_is_a_fetch_error() -> None:
    class Broken:
        fingerprint = "broken|1"
        actor = "model:broken"

        def transcribe(self, image: bytes) -> str:
            raise FetchError("OCR call to broken failed: 529 overloaded")

    with pytest.raises(FetchError, match="overloaded"):
        source("scanned.pdf", Ocr(Broken())).sections()


def test_page_limit_is_enforced_before_any_call() -> None:
    scripted = Scripted(FIXTURES / "scanned.pdf", PAGES)
    with pytest.raises(FetchError, match="budget of 2 pages") as caught:
        source("scanned.pdf", Ocr(scripted, budget=2)).sections()
    assert caught.value.reason == "budget"
    assert scripted.calls == 0


def test_blank_pages_are_not_sent(tmp_path: Path) -> None:
    from pypdf import PdfWriter

    writer = PdfWriter()
    writer.add_blank_page(612, 792)
    blank = tmp_path / "blank.pdf"
    with blank.open("wb") as handle:
        writer.write(handle)
    assert render_pages(blank.read_bytes(), [1], "blank.pdf") == {1: None}


def test_markdown_blocks_keep_headings_paragraphs_and_rows() -> None:
    text = "# Title\n\nFirst line\nsecond line.\n\n- one\n- two\n\n| a | b |\n|---|---|\n## End ##"
    assert markdown_blocks(text) == [
        (1, "Title"),
        (0, "First line second line."),
        (0, "- one"),
        (0, "- two"),
        (0, "| a | b |"),
        (0, "|---|---|"),
        (2, "End"),
    ]
    assert unfence("```markdown\n# Title\n```") == "# Title"


def test_vision_transcriber_sends_the_image_and_prompt(monkeypatch: pytest.MonkeyPatch) -> None:
    import litellm

    sent: dict[str, Any] = {}

    def completion(**kwargs: Any) -> Any:
        sent.update(kwargs)
        message = SimpleNamespace(content="```\n# Page\n```")
        return SimpleNamespace(choices=[SimpleNamespace(message=message, finish_reason="stop")])

    monkeypatch.setattr(litellm, "completion", completion)
    text = VisionTranscriber("anthropic/claude-sonnet-5-5").transcribe(b"\x89PNG fake")
    assert text == "# Page"
    assert sent["model"] == "anthropic/claude-sonnet-5-5"
    image, prompt = sent["messages"][0]["content"]
    assert image["image_url"]["url"].startswith("data:image/png;base64,")
    assert prompt == {"type": "text", "text": PROMPT}


def test_a_truncated_transcription_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    import litellm

    def completion(**kwargs: Any) -> Any:
        message = SimpleNamespace(content="# Page\n\nHalf a sen")
        return SimpleNamespace(choices=[SimpleNamespace(message=message, finish_reason="length")])

    monkeypatch.setattr(litellm, "completion", completion)
    with pytest.raises(FetchError, match="token limit"):
        VisionTranscriber("anthropic/claude-sonnet-5-5").transcribe(b"\x89PNG fake")
