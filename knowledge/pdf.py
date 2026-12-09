"""PDF sources: sections from a PDF's outline, or from its typography.

A PDF has no headings in the Markdown sense, only positioned glyphs. This
module recovers them in order of reliability:

1. The bookmark outline, when the PDF has one: it was written by the
   authoring tool, so its titles and levels are exact.
2. Typography: lines set larger than the body text, or wholly bold at body
   size, are headings; distinct styles become levels, largest first.
3. One section per page, when neither finds anything.

Before that, running headers, footers, and page numbers are removed (lines in
the page margins that repeat on many pages), and words hyphenated across a
line break are joined. Every section records the pages it spans, and its
anchor is ``page=N``, the PDF open parameter that viewers follow, so
``sources[].resource`` lands on the right page.

Text extraction uses pdfminer.six (character positions and fonts) and the
outline uses pypdf. Both are optional: install ``knowledge[pdf]``.
"""

from __future__ import annotations

import contextlib
import io
import logging
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
import unicodedata
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from typing import TYPE_CHECKING, Any, override

from knowledge.exceptions import FetchError
from knowledge.isolate import DEFAULT_LIMITS, Limits, limit_memory, run_limited
from knowledge.sources import (
    Fetched,
    Section,
    SectionBuilder,
    Source,
    normalize_text,
    rendered_text,
)

if TYPE_CHECKING:
    from knowledge.ocr import Ocr

READER_VERSION = "2"
MAX_PAGES = 2000
MARGIN = 0.075
REPEAT_SHARE = 0.4
HEADING_MAX_CHARS = 120
HEADING_MAX_WORDS = 16
OCR_MIN_CHARS = 20
OCR_BODY_SIZE = 10.0
SMALL_HEADING = 1.5
ROMAN = re.compile(r"^[IVX]+\.\s+\S")
CAPTION = re.compile(r"^(?:figure|fig\.|table|algorithm|listing|equation)\s*[\dA-Z]", re.I)
PAGE_NUMBER = re.compile(r"^(?:page\s*)?#(?:\s*(?:of|/)\s*#)?$|^[ivxlcdm]+$", re.I)
BOLD = re.compile(r"bold|black|heavy|semibold|demi|medi|cmbx|sfbx|sfbi|cmb\d|\.b$|-b$|-bd", re.I)
MONO = re.compile(r"mono|courier|menlo|consol|code|cmtt|sfmono|inconsolata|typewriter", re.I)
SUBSET = re.compile(r"^[A-Z]{6}\+")
CHECKER = "process:knowledge-pdfcheck"
POPPLER_HYPHEN = re.compile(r"([^\W\d_])[-\u2010\u00ad]\n(?=[^\W\d_]*[a-z])")
THEOREM = re.compile(
    r"^(?:theorem|lemma|proof|definition|corollary|proposition|remark|example|assumption"
    r"|claim|conjecture|note|step|case|problem|exercise|hypothesis|observation|yes|no"
    r"|require|ensure|input|output|procedure|algorithm|keywords?|key words|index terms"
    r"|ccs concepts|acm classification|msc|jel)\b",
    re.I,
)
NUMBERING = re.compile(r"^\s*(?:[A-Z]|\d+)(?:\.\d+)*\.?\s+")
HYPHENATED = re.compile(r"[^\W\d_][-\u2010\u00ad]$")  # ASCII, Unicode, and soft hyphen
RUN_IN_WORDS = 10


@dataclass
class Line:
    """One line of text on a page, with its typography.

    Attributes:
        page: 1-based page number.
        box: Index of the pdfminer text box the line belongs to, document-wide;
            -1 for a synthetic heading line.
        top: Distance from the top of the page, as a fraction of its height.
        text: The line's text.
        size: Median glyph size.
        bold: Whether nearly all glyphs are bold.
        mono: Whether most glyphs are monospaced.
        heading: Level when the line is (part of) a heading, else 0.
        title: Heading text to use instead of ``text`` (from the outline,
            or the bold lead of a run-in heading).
        lead: Leading bold text when the rest of the line is not bold, the
            shape of a run-in heading such as ``Setup. We ...``.
    """

    page: int
    box: int
    top: float
    text: str
    size: float
    bold: bool
    mono: bool
    heading: int = 0
    title: str | None = None
    lead: str = ""


@dataclass
class Layout:
    """Lines of a PDF in reading order, plus what the reader learned.

    Attributes:
        lines: Text lines in reading order, headings marked.
        pages: Page count.
        method: How headings were found: ``outline``, ``typography``, or
            ``pages``.
        body_size: The most common glyph size.
        removed: Header, footer, and page-number lines that were dropped.
        transcribed: Pages whose text came from OCR, not the text layer.
    """

    lines: list[Line]
    pages: int
    method: str = "pages"
    body_size: float = 0.0
    removed: list[str] = field(default_factory=list)
    transcribed: frozenset[int] = frozenset()


def require() -> tuple[Any, Any]:
    """Imports the optional PDF libraries.

    Returns:
        The ``pypdf`` and ``pdfminer.high_level`` modules.

    Raises:
        FetchError: If the ``pdf`` extra is not installed.
    """
    try:
        import pypdf
        from pdfminer import high_level
    except ImportError as error:
        raise FetchError(
            "PDF sources need the pdf extra: pip install 'knowledge[pdf]'", "missing-extra"
        ) from error
    return pypdf, high_level


def reader_fingerprint(ocr: Ocr | None = None) -> str:
    """Identifies the reader and its parsers (and OCR model, if on), for provenance."""
    pypdf, _ = require()
    import pdfminer

    found = (
        f"knowledge-pdf/{READER_VERSION} pypdf/{pypdf.__version__} pdfminer/{pdfminer.__version__}"
    )
    return f"{found} {ocr.fingerprint}" if ocr is not None else found


class PdfSource(Source):
    """A PDF document. Sections hold the text of their pages, in reading order."""

    def __init__(
        self, fetched: Fetched, ocr: Ocr | None = None, limits: Limits = DEFAULT_LIMITS
    ) -> None:
        """Wraps a fetched PDF.

        Args:
            fetched: The raw document.
            ocr: Settings for transcribing pages that have no text layer;
                None refuses a document without one.
            limits: Time and memory limits for parsing it (see
                :mod:`knowledge.isolate`).
        """
        super().__init__(fetched)
        self.ocr = ocr
        self.limits = limits
        self.parsed: Layout | None = None

    @property
    @override
    def reader(self) -> str:
        return reader_fingerprint(self.ocr)

    def stats(self) -> dict[str, int]:
        """Pages, and pages transcribed by OCR, once the PDF has been read."""
        if self.parsed is None:
            return {}
        return {"pages": self.parsed.pages, "ocr_pages": len(self.parsed.transcribed)}

    @override
    def transcribed_by(self, section: Section) -> str | None:
        if self.ocr is None or self.parsed is None or len(section.pages) != 2:
            return None
        first, last = section.pages
        pages = set(range(first, last + 1))
        return self.ocr.transcriber.actor if pages & self.parsed.transcribed else None

    def confirm(self, quotes: list[str], section: Section) -> str | None:
        """Confirms quotes with poppler's ``pdftotext``, a separate parser.

        The quote check compares quotes with this reader's own extraction,
        which could share its mistakes. Here every quote must also appear in
        the text poppler extracts from the section's pages (and the page
        after, for a passage that runs over a page break).

        Returns:
            ``process:knowledge-pdfcheck`` when every quote is confirmed;
            None when one is not, or when ``pdftotext`` is not installed.
        """
        if not quotes or len(section.pages) != 2:
            return None
        pages = self.poppler_pages()
        if pages is None:
            return None
        first, last = section.pages
        haystack = rendered_text(" ".join(pages[first - 1 : last + 1]))
        needles = [rendered_text(quote) for quote in quotes]
        return CHECKER if all(needle and needle in haystack for needle in needles) else None

    def poppler_pages(self) -> list[str] | None:
        """Page texts from ``pdftotext``, computed once; None if unavailable."""
        if not hasattr(self, "_poppler"):
            self._poppler = poppler_pages(self.data, self.limits)
        return self._poppler

    @property
    def data(self) -> bytes:
        """The PDF bytes."""
        if self.fetched.data is None:
            raise FetchError(f"{self.location}: no PDF bytes were read")
        return self.fetched.data

    @override
    def sections(self) -> list[Section]:
        return sections_from(self.layout())

    def layout(self) -> Layout:
        """Reads the PDF once and keeps the result (see :meth:`read`)."""
        if self.parsed is None:
            self.parsed = self.read()
        return self.parsed

    def read(self) -> Layout:
        """Reads the PDF into lines and marks headings.

        Pages without a text layer are transcribed when OCR is on; their
        Markdown headings are kept as headings.

        Returns:
            The lines in reading order, with headings marked.

        Raises:
            FetchError: If the PDF cannot be parsed, is encrypted, is too
                long, has no text layer, or exceeds the time or memory limit.
        """
        require()
        count, lines, pictured, outline = run_limited(
            parse, (self.data, self.location, MAX_PAGES), self.limits, self.location
        )
        transcribed: dict[int, str] = {}
        if self.ocr is not None:
            per_page = Counter[int]()
            for line in lines:
                per_page[line.page] += len(line.text.strip())
            # A scanned page: (almost) no text, and an image over most of it.
            missing = [page for page in sorted(pictured) if per_page[page] < OCR_MIN_CHARS]
            if missing:
                transcribed = self.ocr.transcribe(self.data, missing, self.location)
        if sum(len(line.text) for line in lines) + sum(map(len, transcribed.values())) < 5 * max(
            count, 1
        ):
            hint = "no text found by OCR either" if self.ocr else "pass --ocr to transcribe it"
            raise FetchError(f"{self.location}: no text layer (scanned PDF?); {hint}", "no-text")
        layout = Layout(lines, count, transcribed=frozenset(transcribed))
        strip_margins(layout)
        layout.body_size = body_size(layout.lines) or OCR_BODY_SIZE
        if transcribed:
            layout.lines = merge_transcribed(layout, transcribed)
        marked = any(line.heading for line in layout.lines)
        if outline and apply_outline(layout, outline):
            layout.method = "outline"
            mark_below_outline(layout)
        elif mark_typographic_headings(layout):
            layout.method = "typography"
        elif marked:
            layout.method = "ocr"
        else:
            layout.lines = page_headings(layout.lines)
        return layout


def parse(
    data: bytes, location: str, max_pages: int = MAX_PAGES
) -> tuple[int, list[Line], set[int], list[tuple[int, str, int]]]:
    """Parses PDF bytes; the part of reading that touches untrusted input.

    It runs in a child process under :func:`knowledge.isolate.run_limited`,
    so it is a module-level function of picklable arguments and result.

    Args:
        data: The PDF bytes.
        location: The document, named in errors.
        max_pages: Refuse a document with more pages. Passed in, rather
            than read from :data:`MAX_PAGES` here, because this may run in
            a child process that does not see the parent's settings.

    Returns:
        The page count, the text lines in reading order, the pages mostly
        covered by an image, and the outline entries.

    Raises:
        FetchError: If the PDF is encrypted, too long, or cannot be parsed.
    """
    pypdf, high_level = require()
    with quiet_parsers():
        return parse_quietly(pypdf, high_level, data, location, max_pages)


@contextlib.contextmanager
def quiet_parsers() -> Iterator[None]:
    """Silences pypdf's and pdfminer's warnings about damaged files.

    A damaged file's problems reach the user once, as the document's skip
    reason or not at all when the parser recovers; the libraries' own log
    lines ("EOF marker not found") would only repeat them as noise.
    """
    loggers = [logging.getLogger(name) for name in ("pypdf", "pdfminer")]
    levels = [logger.level for logger in loggers]
    for logger in loggers:
        logger.setLevel(logging.ERROR + 10)
    try:
        yield
    finally:
        for logger, level in zip(loggers, levels, strict=True):
            logger.setLevel(level)


def parse_quietly(
    pypdf: Any, high_level: Any, data: bytes, location: str, max_pages: int
) -> tuple[int, list[Line], set[int], list[tuple[int, str, int]]]:
    """The body of :func:`parse`, with the parser modules already imported."""
    try:
        reader = pypdf.PdfReader(io.BytesIO(data))
        if reader.is_encrypted and not reader.decrypt(""):
            raise FetchError(f"{location}: the PDF is encrypted", "encrypted")
        count = len(reader.pages)
        if count > max_pages:
            raise FetchError(f"{location}: {count} pages, over the {max_pages} limit", "too-large")
        lines, pictured = read_lines(high_level, data)
        outline = read_outline(reader)
    except FetchError:
        raise
    except MemoryError:
        raise
    except Exception as error:  # noqa: BLE001 - untrusted input: any parser failure is a fetch failure
        if raised_here(error):
            raise FetchError(
                f"{location}: internal error in the PDF reader (please report it): {error!r}",
                "crash",
            ) from error
        raise FetchError(f"{location}: cannot parse PDF: {error!r}", "parse") from error
    return count, lines, pictured, outline


def raised_here(error: BaseException) -> bool:
    """Whether an exception came from this module's code, not a parser library.

    A parser library rejecting malformed bytes is the document's fault; an
    exception raised in this module is a bug in the reader.
    """
    import traceback

    frames = traceback.extract_tb(error.__traceback__)
    return bool(frames) and frames[-1].filename == __file__


def merge_transcribed(layout: Layout, transcribed: dict[int, str]) -> list[Line]:
    """Adds lines from OCR transcriptions to the layout, in page order.

    Transcribed body text takes the body size, so it never looks like a
    heading by typography; transcribed headings keep their Markdown level.
    """
    from knowledge.ocr import transcribed_lines

    body = layout.body_size

    def make(page: int, box: int, top: float, text: str, level: int) -> Line:
        title = text if level else None
        return Line(page, box, top, text, body, bool(level), False, level, title)

    first = max((line.box for line in layout.lines), default=0)
    added = transcribed_lines(transcribed, first, make)
    return sorted([*layout.lines, *added], key=lambda line: line.page)


def poppler_pages(data: bytes, limits: Limits = DEFAULT_LIMITS) -> list[str] | None:
    """Extracts page texts with poppler's ``pdftotext``, if it is installed.

    Words hyphenated across lines are rejoined, as the reader does. It runs
    under the same time and memory limits as the reader.

    Args:
        data: The PDF bytes.
        limits: Time and memory limits for ``pdftotext``.

    Returns:
        One text per page, or None if poppler is missing, fails, or exceeds
        a limit (the check is then skipped, not failed).
    """
    binary = shutil.which("pdftotext")
    if binary is None:
        return None
    with tempfile.TemporaryDirectory() as scratch:
        path = f"{scratch}/source.pdf"
        with open(path, "wb") as handle:
            handle.write(data)
        try:
            done = subprocess.run(
                [binary, "-enc", "UTF-8", path, "-"],
                capture_output=True,
                timeout=limits.timeout or None,
                check=False,
                preexec_fn=memory_capper(limits.memory),
            )
        except (OSError, subprocess.TimeoutExpired):
            return None
    if done.returncode != 0:
        return None
    text = POPPLER_HYPHEN.sub(r"\1", done.stdout.decode("utf-8", "replace"))
    return text.split("\f")


def memory_capper(mebibytes: int) -> Any:
    """A ``preexec_fn`` capping a subprocess's memory, or None for no cap."""
    if not mebibytes or sys.platform == "win32":
        return None

    def cap() -> None:
        limit_memory(mebibytes)

    return cap


def sections_from(layout: Layout) -> list[Section]:
    """Turns marked lines into sections, recording the pages each spans."""
    builder = SectionBuilder()
    spans: list[list[int]] = []
    pages: list[int] = []

    def close() -> None:
        nonlocal pages
        before = len(builder.sections)
        builder.flush()
        if len(builder.sections) > before:
            spans.append(pages)
        pages = []

    lines = layout.lines
    carry = ""

    def emit(paragraph: str, mono: bool) -> None:
        nonlocal carry
        if carry:
            if paragraph[:1].islower():
                paragraph = carry[:-1] + paragraph
            else:
                builder.text(carry)
            carry = ""
        if not mono and HYPHENATED.search(paragraph):
            carry = paragraph
        else:
            builder.text(paragraph)

    position = 0
    while position < len(lines):
        line = lines[position]
        if line.heading:
            if carry:
                builder.text(carry)
                carry = ""
            close()
            parts = [line.title if line.title is not None else line.text]
            if line.title is None:
                while (
                    position + 1 < len(lines)
                    and lines[position + 1].heading == line.heading
                    and lines[position + 1].box == line.box
                    and lines[position + 1].title is None
                ):
                    position += 1
                    parts.append(lines[position].text)
            title = " ".join(" ".join(parts).split())
            while builder.stack and builder.stack[-1][0] >= line.heading:
                builder.stack.pop()
            builder.stack.append((line.heading, title))
            builder.level = line.heading
            builder.anchors = (f"page={line.page}",)
            pages = [line.page]
            position += 1
            continue
        block = [line]
        while (
            position + 1 < len(lines)
            and lines[position + 1].box == line.box
            and not lines[position + 1].heading
        ):
            position += 1
            block.append(lines[position])
        emit(join_block(block), is_mono(block))
        pages.extend(item.page for item in block)
        if not builder.anchors:
            builder.anchors = (f"page={line.page}",)
        position += 1
    if carry:
        builder.text(carry)
    close()
    return [
        Section(
            section.path,
            section.level,
            section.text,
            section.anchors,
            pages=(min(span), max(span)) if span else (),
        )
        for section, span in zip(builder.sections, spans, strict=True)
    ]


def page_headings(lines: list[Line]) -> list[Line]:
    """Opens one section per page, titled ``Page N``."""
    result: list[Line] = []
    seen: set[int] = set()
    for line in lines:
        if line.page not in seen:
            seen.add(line.page)
            result.append(Line(line.page, -1, 0.0, "", 0.0, False, False, 1, f"Page {line.page}"))
        result.append(line)
    return result


def read_lines(high_level: Any, data: bytes) -> tuple[list[Line], set[int]]:
    """Extracts text lines with their fonts, in reading order (see :func:`reading_order`).

    A page drawn as one form XObject holds its text inside a figure, where
    pdfminer does not lay text out by default. Such pages, and only those,
    are read a second time with layout inside figures turned on.

    Returns:
        The lines, and the numbers of pages mostly covered by an image (the
        shape of a scanned page).
    """
    from pdfminer.layout import LAParams, LTFigure, LTImage, LTTextBox

    pages = list(
        high_level.extract_pages(io.BytesIO(data), laparams=LAParams(detect_vertical=True))
    )
    wrapped = [
        index
        for index, page in enumerate(pages)
        if not any(isinstance(element, LTTextBox) for element in page)
        and any(
            isinstance(element, LTFigure)
            and element.width * element.height >= PAGE_FIGURE * page.width * page.height
            for element in page
        )
    ]
    if wrapped:
        params = LAParams(detect_vertical=True, all_texts=True)
        again = high_level.extract_pages(io.BytesIO(data), page_numbers=wrapped, laparams=params)
        for index, page in zip(wrapped, again, strict=True):
            pages[index] = page
    pictured = {
        number
        for number, page in enumerate(pages, 1)
        if any(
            isinstance(element, LTFigure | LTImage)
            and element.width * element.height >= PAGE_FIGURE * page.width * page.height
            for element in page
        )
    }
    lines: list[Line] = []
    box_index = 0
    for number, page in enumerate(pages, 1):
        box_index = page_lines(page, number, box_index, lines)
    return lines, pictured


def text_boxes(container: Any, area: float) -> list[Any]:
    """The text boxes of a page, including those inside a page-sized figure."""
    from pdfminer.layout import LTFigure, LTTextBox, LTTextBoxVertical

    found = []
    for element in container:
        if isinstance(element, LTTextBox) and not isinstance(element, LTTextBoxVertical):
            found.append(element)
        elif isinstance(element, LTFigure) and element.width * element.height >= PAGE_FIGURE * area:
            found.extend(text_boxes(element, area))
    return found


def page_lines(page: Any, number: int, box_index: int, lines: list[Line]) -> int:
    """Appends one page's lines; returns the last text box number used."""
    from pdfminer.layout import LTChar, LTTextLine

    height = (page.y1 - page.y0) or 1.0
    boxes = text_boxes(page, ((page.x1 - page.x0) * height) or 1.0)
    for element in reading_order(boxes, page.y0, page.y1):
        box_index += 1
        for item in element:
            if not isinstance(item, LTTextLine):
                continue
            text = item.get_text().rstrip("\n")
            glyphs = [char for char in item if isinstance(char, LTChar) and char.get_text().strip()]
            if not text.strip() or not glyphs:
                continue
            fonts = [font_name(char) for char in glyphs]
            lead = bold_lead(item, LTChar, text)
            size = statistics.median(round(char.size, 1) for char in glyphs)
            bold = sum(bool(BOLD.search(font)) for font in fonts) >= 0.9 * len(fonts)
            mono = sum(bool(MONO.search(font)) for font in fonts) > 0.5 * len(fonts)
            top = (page.y1 - item.y1) / height
            lines.append(Line(number, box_index, top, text, size, bold, mono, lead=lead))
    return box_index


COLUMN_GAP = 6.0
PAGE_FIGURE = 0.5


def reading_order(boxes: list[Any], bottom: float, top: float) -> list[Any]:
    """Orders a page's text boxes for reading, columns before rows.

    Boxes wholly inside the top or bottom margin (running headers, footers,
    page numbers) are set aside so they cannot bridge the gutter between
    columns; they come first and last. The rest is ordered by a recursive
    XY-cut: a region splits into columns at a vertical strip of white space
    that crosses all of it, read left to right; failing that, into rows at a
    horizontal strip, read top to bottom; each part is ordered the same way.

    Args:
        boxes: Objects with ``x0``, ``y0``, ``x1``, ``y1`` (PDF coordinates,
            y grows upwards).
        bottom: The page's lowest y.
        top: The page's highest y.

    Returns:
        The boxes in reading order.
    """
    band = (top - bottom) * MARGIN
    header = [box for box in boxes if box.y0 >= top - band]
    footer = [box for box in boxes if box.y1 <= bottom + band and box not in header]
    body = [box for box in boxes if box not in header and box not in footer]

    def by_position(items: list[Any]) -> list[Any]:
        return sorted(items, key=lambda box: (-box.y1, box.x0))

    return by_position(header) + xy_cut(body) + by_position(footer)


def xy_cut(boxes: list[Any], merge: bool = True) -> list[Any]:
    """Orders boxes by recursive XY-cut (see :func:`reading_order`).

    Plain XY-cut fails when a full-width element (a title, a wide figure)
    blocks the column cut and the columns happen to have white space at the
    same height: it then reads left-top, right-top, left-bottom,
    right-bottom. So after a row cut, consecutive rows that each split into
    columns are merged again and cut into columns as one region.

    Args:
        boxes: The boxes of one region.
        merge: Whether to merge multi-column rows; off when the region is
            itself such a merge, which ends the recursion.
    """
    if len(boxes) <= 1:
        return list(boxes)
    columns = split(boxes, lambda box: (box.x0, box.x1), COLUMN_GAP)
    if len(columns) > 1:
        return [box for column in columns for box in xy_cut(column)]
    rows = split(boxes, lambda box: (-box.y1, -box.y0), 0.0)
    if len(rows) == 1:
        return sorted(boxes, key=lambda box: (-box.y1, box.x0))
    if not merge:
        return [box for row in rows for box in xy_cut(row)]
    regions: list[tuple[bool, list[list[Any]]]] = []
    for row in rows:
        wide = len(split(row, lambda box: (box.x0, box.x1), COLUMN_GAP)) > 1
        if wide and regions and regions[-1][0]:
            regions[-1][1].append(row)
        else:
            regions.append((wide, [row]))
    ordered: list[Any] = []
    for wide, group in regions:
        if wide and len(group) > 1:
            ordered.extend(xy_cut([box for row in group for box in row], merge=False))
        else:
            ordered.extend(box for row in group for box in xy_cut(row))
    return ordered


def split(boxes: list[Any], span: Any, gap: float) -> list[list[Any]]:
    """Groups boxes whose spans on one axis overlap or nearly touch.

    Args:
        boxes: The boxes.
        span: Returns a box's (start, end) on the axis, start <= end.
        gap: White space narrower than this does not separate groups.

    Returns:
        Groups in axis order.
    """
    ordered = sorted(boxes, key=lambda box: span(box)[0])
    groups: list[list[Any]] = []
    end = float("-inf")
    for box in ordered:
        start, stop = span(box)
        if groups and start < end + gap:
            groups[-1].append(box)
            end = max(end, stop)
        else:
            groups.append([box])
            end = stop
    return groups


def font_name(glyph: Any) -> str:
    """A glyph's font name without its subset prefix.

    pdfminer passes some names through as raw bytes, sometimes UTF-16 with
    a byte-order mark.
    """
    name = getattr(glyph, "fontname", "")
    if isinstance(name, bytes):
        encoding = "utf-16" if name[:2] in (b"\xfe\xff", b"\xff\xfe") else "latin-1"
        name = name.decode(encoding, "replace")
    return SUBSET.sub("", str(name).replace("\x00", ""))


def bold_lead(item: Any, glyph_type: type, text: str) -> str:
    """The bold text a line starts with, when the rest of the line is not bold."""
    lead = ""
    for child in item:
        piece = child.get_text()
        if isinstance(child, glyph_type) and piece.strip():
            if not BOLD.search(font_name(child)):
                break
        lead += piece
    else:
        return ""
    lead = lead.strip()
    return lead if lead and len(lead) < len(text.strip()) else ""


def read_outline(reader: Any) -> list[tuple[int, str, int]]:
    """Flattens the bookmark outline to (level, title, page) entries."""
    entries: list[tuple[int, str, int]] = []

    def walk(items: list[Any], level: int) -> None:
        for item in items:
            if isinstance(item, list):
                walk(item, level + 1)
                continue
            try:
                page = reader.get_destination_page_number(item) + 1
            except Exception:  # noqa: BLE001 - a broken destination is skipped
                continue
            title = " ".join(str(getattr(item, "title", "") or "").split())
            if title and page > 0:
                entries.append((min(level, 6), title, page))

    walk(reader.outline, 1)
    return entries


def margin_key(text: str) -> str:
    """Text with digits generalised, so 'Page 3' and 'Page 4' repeat."""
    return re.sub(r"\d+", "#", normalize_text(text).lower())


def strip_margins(layout: Layout) -> None:
    """Removes running headers, footers, and page numbers."""

    def in_margin(line: Line) -> bool:
        return line.top < MARGIN or line.top > 1 - MARGIN

    pages_with: dict[str, set[int]] = {}
    for line in layout.lines:
        if in_margin(line):
            pages_with.setdefault(margin_key(line.text), set()).add(line.page)
    threshold = max(3, REPEAT_SHARE * layout.pages)
    repeated = {key for key, pages in pages_with.items() if len(pages) >= threshold}
    kept: list[Line] = []
    for line in layout.lines:
        key = margin_key(line.text)
        if in_margin(line) and (key in repeated or PAGE_NUMBER.match(key)):
            layout.removed.append(line.text)
            continue
        kept.append(line)
    layout.lines = kept


def body_size(lines: list[Line]) -> float:
    """The most common glyph size, weighted by characters."""
    weights: Counter[float] = Counter()
    for line in lines:
        weights[round(line.size * 2) / 2] += len(line.text)
    return weights.most_common(1)[0][0] if weights else 0.0


def similar(left: str, right: str) -> float:
    """Similarity of two titles after normalization, from 0 to 1."""
    a, b = normalize_text(left).lower(), normalize_text(right).lower()
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    return SequenceMatcher(None, a, b, autojunk=False).ratio()


def apply_outline(layout: Layout, outline: list[tuple[int, str, int]]) -> bool:
    """Marks the lines the outline points at as headings.

    An outline entry is matched to the line on its page whose text best
    matches its title (a long title may span two lines of one box). When no
    line matches, a heading line is inserted before the page's first line,
    so the entry still opens a section.

    Returns:
        Whether the outline was usable (two or more entries).
    """
    if len(outline) < 2:
        return False
    lines = layout.lines
    continuation: set[int] = set()
    inserts: list[tuple[int, Line]] = []
    for level, title, page in outline:
        best, score, spans_two = None, 0.0, False
        for index, line in enumerate(lines):
            if line.page != page or line.heading:
                continue
            value, two = similar(line.text, title), False
            if index + 1 < len(lines) and lines[index + 1].box == line.box:
                joined = similar(f"{line.text} {lines[index + 1].text}", title)
                if joined > value:
                    value, two = joined, True
            if value > score:
                best, score, spans_two = index, value, two
        if best is not None and score >= 0.8:
            lines[best].heading = level
            lines[best].title = title
            if spans_two:
                continuation.add(best + 1)
        else:
            position = next((i for i, line in enumerate(lines) if line.page >= page), len(lines))
            inserts.append((position, Line(page, -1, 0.0, "", 0.0, False, False, level, title)))
    before: dict[int, list[Line]] = {}
    for position, heading in inserts:
        before.setdefault(position, []).append(heading)
    rebuilt: list[Line] = []
    for index in range(len(lines) + 1):
        rebuilt.extend(before.get(index, ()))
        if index < len(lines) and index not in continuation:
            rebuilt.append(lines[index])
    layout.lines = rebuilt
    return True


def looks_like_heading(line: Line, body: float) -> bool:
    """Whether a whole line's text and style could be a heading."""
    text = unicodedata.normalize("NFKC", line.text).strip()
    if line.mono or line.heading or not title_like(text):
        return False
    if len(text) > HEADING_MAX_CHARS or len(text.split()) > HEADING_MAX_WORDS:
        return False
    if CAPTION.match(text) or THEOREM.match(text) or text.endswith((",", ";")):
        return False
    words = NUMBERING.sub("", text).replace(" ", "")
    if sum(char.isalpha() for char in words) < 0.5 * len(words):
        return False
    if line.size >= body + 1.0:
        return True
    if not line.bold or text.endswith((".", ":")):
        return False
    if line.size >= body - 0.25:
        return True
    # REVTeX and IEEE set section titles in small bold capitals or with
    # roman numbers ("II. RESULTS"), below the body size.
    small_caps = text.isupper() or bool(ROMAN.match(text))
    return small_caps and line.size >= body - SMALL_HEADING


def title_like(text: str) -> bool:
    """Whether text has a word of two or more letters, as titles do.

    Rules out subfigure labels such as ``(a)``, single bold symbols, the
    letters of rotated margin text, and fragments cut out of figures and
    tables, whose brackets do not close (``Sequential (``).
    """
    if text.count("(") != text.count(")") or text.count("[") != text.count("]"):
        return False
    return any(sum(char.isalpha() for char in word) >= 2 for word in text.split())


def run_in_title(line: Line, previous: Line | None) -> str | None:
    """The title of a run-in heading (``Setup. We ...``), if the line opens one.

    The line must start a paragraph, and its bold lead must be short, read
    like a title, and be followed by a sentence.
    """
    lead = unicodedata.normalize("NFKC", line.lead)
    if not lead or line.mono or line.heading:
        return None
    if previous is not None and previous.box == line.box:
        return None
    if len(lead.split()) > RUN_IN_WORDS or not title_like(lead):
        return None
    if CAPTION.match(lead) or THEOREM.match(lead) or lead.endswith((",", ";")):
        return None
    rest = line.text.strip()[len(line.lead) :].strip()
    if not (lead.endswith((".", ":")) or rest[:1].isupper()):
        return None
    return lead.rstrip(".: ") or None


Style = tuple[float, bool, bool]


def mark_typographic_headings(
    layout: Layout,
    floor: int = 0,
    max_size: float | None = None,
    exclude: frozenset[Style] = frozenset(),
    start: int = 0,
) -> bool:
    """Marks headings found from font size and weight.

    Each distinct style of the candidate lines, (size, bold, run-in), is a
    level: largest first, then bold before regular, then whole lines before
    run-in leads. A style used by more than a fifth of all lines is body
    text, not a heading style. When most headings carry section numbers,
    the numbering decides their levels instead (see :func:`level_by_numbers`).

    Args:
        layout: The layout to mark.
        floor: Level of the deepest heading already marked; new levels
            start below it.
        max_size: Only consider styles no larger than this.
        exclude: Styles that must not become heading styles.
        start: Index of the first line that may become a heading; lines
            before it are front matter.

    Returns:
        Whether any heading was found.
    """
    body = layout.body_size
    lines = layout.lines
    candidates: list[tuple[int, Style, str | None]] = []
    for index, line in enumerate(lines):
        if index < start:
            continue
        size = round(line.size * 2) / 2
        if looks_like_heading(line, body):
            candidates.append((index, (size, line.bold, False), None))
            continue
        title = run_in_title(line, lines[index - 1] if index else None)
        if title:
            candidates.append((index, (size, True, True), title))
    styles: Counter[Style] = Counter(style for _, style, _ in candidates)
    limit = max(5, len(lines) // 5)
    usable = sorted(
        (
            style
            for style, count in styles.items()
            if count <= limit
            and style not in exclude
            and (max_size is None or style[0] <= max_size)
        ),
        key=lambda style: (-style[0], not style[1], style[2]),
    )
    levels = {style: min(floor + rank, 6) for rank, style in enumerate(usable, 1)}
    chosen = [
        (index, levels[style], title) for index, style, title in candidates if style in levels
    ]
    chosen = drop_stacks(chosen, lines)
    renumbered = level_by_numbers(
        [(level, title or lines[index].text) for index, level, title in chosen], floor
    )
    split: dict[int, Line] = {}
    for (index, _, title), level in zip(chosen, renumbered, strict=True):
        line = lines[index]
        if title is None:
            line.heading = level
            continue
        split[index] = Line(
            line.page, line.box, line.top, title, line.size, True, False, level, title
        )
        line.text = line.text.strip()[len(line.lead) :].strip()
        line.lead = ""
    if split:
        rebuilt: list[Line] = []
        for index, line in enumerate(lines):
            if index in split:
                rebuilt.append(split[index])
            rebuilt.append(line)
        layout.lines = rebuilt
    return bool(chosen)


SECTION_NUMBER = re.compile(r"^\s*(\d+(?:\.\d+)*)\.?\s+\S")


STACK = 3
STACK_WORDS = 6
STACK_BODY = 8


def drop_stacks(
    chosen: list[tuple[int, int, str | None]], lines: list[Line]
) -> list[tuple[int, int, str | None]]:
    """Drops runs of short same-level headings that introduce almost nothing.

    A heading introduces content. Three or more short lines in one heading
    style on one page, each followed by at most a few words before the next
    (an affiliation, an email address), are a block such as a list of
    authors, not a run of sections. Longer lines (a wrapped title) and
    run-in headings, which carry their own text, are kept.
    """

    def short(item: tuple[int, int, str | None]) -> bool:
        return item[2] is None and len(lines[item[0]].text.split()) <= STACK_WORDS

    def joined(left: tuple[int, int, str | None], right: tuple[int, int, str | None]) -> bool:
        between = lines[left[0] + 1 : right[0]]
        return (
            left[1] == right[1]
            and lines[left[0]].page == lines[right[0]].page
            and sum(len(line.text.split()) for line in between) <= STACK_BODY
        )

    dropped: set[int] = set()
    run: list[tuple[int, int, str | None]] = []
    for item in [*chosen, (len(lines), -1, "")]:
        if run and short(item) and joined(run[-1], item):
            run.append(item)
            continue
        if len(run) >= STACK:
            dropped.update(index for index, _, _ in run)
        run = [item] if short(item) else []
    return [item for item in chosen if item[0] not in dropped]


def level_by_numbers(headings: list[tuple[int, str]], floor: int = 0) -> list[int]:
    r"""Re-levels numbered headings by the depth of their section numbers.

    Typography alone cannot tell apart two heading commands set in the same
    font, such as LaTeX's bold ``\subsubsection`` and bold run-in
    ``\paragraph``; their numbers (``2.1.2`` against ``2.1``) can. When at
    least 60 per cent of the headings are numbered, a numbered heading's
    level is its number's depth plus the offset most numbered headings
    already agree on; unnumbered ones keep their style level.

    Args:
        headings: (style level, text) of each heading, in order.
        floor: Levels at or above this belong to an outline; never go there.

    Returns:
        The level of each heading.
    """
    depths = [
        len(match.group(1).split(".")) if (match := SECTION_NUMBER.match(text)) else 0
        for _, text in headings
    ]
    numbered = [(level, depth) for (level, _), depth in zip(headings, depths, strict=True) if depth]
    if not headings or len(numbered) < 0.6 * len(headings):
        return [level for level, _ in headings]
    offset = Counter(level - depth for level, depth in numbered).most_common(1)[0][0]
    return [
        min(max(depth + offset, floor + 1), 6) if depth else level
        for (level, _), depth in zip(headings, depths, strict=True)
    ]


def mark_below_outline(layout: Layout) -> None:
    """Finds headings deeper than a shallow outline from typography.

    Outlines often stop at two or three levels. Lines in a style smaller
    than every heading the outline matched, and not one of those styles,
    become headings one level and more below the outline's deepest level.
    Lines before the first outline heading are front matter (title,
    authors, affiliations) and are left alone.
    """
    matched = [line for line in layout.lines if line.heading and line.box >= 0]
    if not matched:
        return
    floor = max(line.heading for line in layout.lines if line.heading)
    smallest = min(round(line.size * 2) / 2 for line in matched)
    styles = frozenset((round(line.size * 2) / 2, line.bold, False) for line in matched)
    first = next(index for index, line in enumerate(layout.lines) if line.heading)
    mark_typographic_headings(
        layout, floor=floor, max_size=smallest, exclude=styles, start=first + 1
    )


def is_mono(lines: list[Line]) -> bool:
    """Whether most lines of a block are monospaced (code)."""
    return sum(line.mono for line in lines) > len(lines) / 2


def join_block(lines: list[Line]) -> str:
    """Joins the lines of one text box into a paragraph.

    Monospaced boxes keep their line breaks. Elsewhere lines are joined with
    spaces, and a word hyphenated across a break is rejoined when the next
    line starts in lower case.
    """
    if is_mono(lines):
        return "\n".join(line.text.rstrip() for line in lines)
    text = ""
    for line in lines:
        piece = line.text.strip()
        if not text:
            text = piece
        elif HYPHENATED.search(text) and piece[:1].islower():
            text = text[:-1] + piece
        else:
            text = f"{text} {piece}"
    return text
