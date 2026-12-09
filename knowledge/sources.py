"""Source documents: fetching them and splitting them into sections.

A :class:`Source` turns raw HTML or Markdown into an ordered list of
:class:`Section` objects. Splitting is deterministic and uses real parsers
(lxml for HTML, markdown-it for Markdown), so headings inside code blocks are
ignored and every section carries the plain text that quote checks compare
against, plus a digest that tells updates whether the section changed.
"""

from __future__ import annotations

import datetime as dt
import email.utils
import hashlib
import re
import time
import unicodedata
import urllib.error
from dataclasses import dataclass
from pathlib import Path
from typing import Any, override
from urllib.parse import urlparse
from urllib.request import Request, urlopen

from lxml import html as lxml_html
from markdown_it import MarkdownIt

from knowledge.exceptions import FetchError
from knowledge.version import __version__

#: Largest document read from a file, URL, or object store (200 MiB).
MAX_DOCUMENT_BYTES = 200 * 1024 * 1024
HEADING_NUMBER = re.compile(r"^\s*(?:§\s*)?\d+(?:\.\d+)*\.?\s+")
WHITESPACE = re.compile(r"\s+")
MARKUP = re.compile(r"[*_`]|<!--.*?-->|<a\s[^>]*></a>|<a\s[^>]*>|</a>", re.DOTALL)
NOISE_LINE = re.compile(r"^\s*(?:<a\s[^>]*></a>\s*)+$|^\s*<!--.*?-->\s*$", re.MULTILINE)
SLUG_INVALID = re.compile(r"[^a-z0-9]+")
QUOTES = str.maketrans({"‘": "'", "’": "'", "“": '"', "”": '"'})


def normalize_text(text: str) -> str:
    """Normalizes text for quote matching.

    Removes emphasis and code markup, unifies curly quotes, applies NFKC,
    and collapses whitespace, so a quote copied from rendered text matches
    its Markdown source.

    Args:
        text: Any text.

    Returns:
        The normalized text.
    """
    text = unicodedata.normalize("NFKC", text).translate(QUOTES)
    text = MARKUP.sub("", text)
    return WHITESPACE.sub(" ", text).strip()


LINK_TARGET = re.compile(r"\]\((?:[^()]|\([^()]*\))*\)|\]\[[^\]]*\]")
ESCAPE = re.compile(r"\\([\\`*_{}\[\]()#+\-.!|<>~])")
LIST_MARKER = re.compile(r"(?m)^\s*(?:[-*+\u2022\u25e6\u25aa\u2013]|\d{1,3}[.)])\s+")
BULLET = re.compile(r"(?<!\S)[\u2022\u25e6\u25aa](?=\s)")


def rendered_text(text: str) -> str:
    """Normalizes text as a reader would see it, for quote matching.

    On top of :func:`normalize_text`, drops what a rendered document never
    shows: link targets (``[text](url)`` reads as ``text``), backslash
    escapes, and list markers and bullets. A quote copied from Markdown
    source then matches the same passage in a PDF or HTML rendering, and the
    other way round.

    Not used for :attr:`Section.digest`, so changing it never invalidates a
    bundle.

    Args:
        text: Markdown or plain text.

    Returns:
        The normalized visible text.
    """
    text = LINK_TARGET.sub("", text).replace("[", "")
    text = ESCAPE.sub(r"\1", text)
    text = BULLET.sub(" ", LIST_MARKER.sub("", text))
    return normalize_text(text)


def slugify(text: str) -> str:
    """Makes a filesystem- and URL-safe slug from a heading.

    Leading section numbers such as ``2.1`` are dropped, so renumbering a
    document does not rename its concepts.

    Args:
        text: Heading text.

    Returns:
        A lowercase kebab-case slug, or ``"section"`` when nothing remains.
    """
    text = HEADING_NUMBER.sub("", normalize_text(text))
    ascii_text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    slug = SLUG_INVALID.sub("-", ascii_text.lower()).strip("-")
    return slug[:60].strip("-") or "section"


@dataclass(frozen=True)
class Section:
    """One heading-delimited part of a source.

    Attributes:
        path: Heading titles from the outermost ancestor to this section.
        level: Heading level, 1 to 6 (0 for text before the first heading).
        text: The section's own content, excluding its heading and its
            subsections, as Markdown (for Markdown sources) or plain text.
        anchors: Fragment ids that point at the heading, primary one last.
        inner_anchors: Fragment ids of merged subsections (see
            :meth:`knowledge.compiler.Outline.merge`).
        pages: First and last page the section spans, for paged sources
            such as PDF; empty otherwise. Not part of :attr:`digest`.
        kind: The concept type the source itself establishes (a database
            table is a ``Table``); empty to let the extractor decide.
    """

    path: tuple[str, ...]
    level: int
    text: str
    anchors: tuple[str, ...] = ()
    inner_anchors: tuple[str, ...] = ()
    pages: tuple[int, ...] = ()
    kind: str = ""

    @property
    def anchor(self) -> str | None:
        """The primary fragment id of the heading, if any."""
        return self.anchors[-1] if self.anchors else None

    @property
    def title(self) -> str:
        """The section heading, without leading numbering."""
        return HEADING_NUMBER.sub("", self.path[-1]).strip() if self.path else "Introduction"

    @property
    def digest(self) -> str:
        """SHA-256 of the normalized heading path and text.

        Whitespace and markup changes do not change the digest; content
        changes do.
        """
        material = "\x1f".join(normalize_text(part) for part in self.path)
        material += "\x1e" + normalize_text(self.text)
        return hashlib.sha256(material.encode("utf-8")).hexdigest()

    @property
    def plain_text(self) -> str:
        """The normalized text quote checks compare against."""
        return normalize_text(self.text)

    @property
    def is_empty(self) -> bool:
        """Whether the section has no content of its own."""
        return not self.plain_text


@dataclass(frozen=True)
class Fetched:
    """Raw content of a source.

    Attributes:
        location: URL or file path it came from.
        text: Decoded content; empty for binary formats such as PDF.
        content_type: MIME type, guessed from the extension for files.
        last_modified: When the source last changed, if known.
        data: The raw bytes, kept for binary formats such as PDF.
    """

    location: str
    text: str
    content_type: str
    last_modified: dt.datetime | None = None
    data: bytes | None = None


def fetched_from_bytes(location: str, raw: bytes, modified: dt.datetime | None = None) -> Fetched:
    """Wraps a file's bytes, telling the format from its extension or content.

    PDF (by extension or by its ``%PDF-`` signature) keeps its bytes; HTML
    (``.html``, ``.htm``) and everything else (Markdown) are decoded as UTF-8.

    Args:
        location: Where the bytes came from; its extension names the format.
        raw: The content.
        modified: When the file last changed, if known.

    Returns:
        The fetched content.
    """
    suffix = Path(urlparse(location).path).suffix.lower()
    if suffix == ".pdf" or raw.startswith(b"%PDF-"):
        return Fetched(location, "", "application/pdf", modified, raw)
    text = raw.decode("utf-8", errors="replace")
    content_type = "text/html" if suffix in (".html", ".htm") else "text/markdown"
    return Fetched(location, text, content_type, modified)


class Fetcher:
    """Reads a URL or a local file, with retries for URLs and a size limit for both."""

    def __init__(
        self,
        timeout: float = 30.0,
        retries: int = 3,
        retry_delay: float = 1.0,
        max_bytes: int = MAX_DOCUMENT_BYTES,
    ) -> None:
        """Configures fetching.

        Args:
            timeout: Seconds per HTTP request.
            retries: Attempts for transient HTTP failures.
            retry_delay: Base delay; doubles after each attempt.
            max_bytes: Largest body accepted.
        """
        self.timeout = timeout
        self.retries = retries
        self.retry_delay = retry_delay
        self.max_bytes = max_bytes

    def fetch(self, location: str) -> Fetched:
        """Reads a source.

        Args:
            location: An ``http(s)`` URL or a file path.

        Returns:
            The fetched content.

        Raises:
            FetchError: If the source cannot be read.
        """
        if urlparse(location).scheme in ("http", "https"):
            return self.fetch_url(location)
        return self.read_file(location)

    def read_file(self, location: str) -> Fetched:
        """Reads a local file.

        Args:
            location: A file path.

        Returns:
            The content, with the file's modification time.

        Raises:
            FetchError: If the file is missing, unreadable, or larger than
                ``max_bytes``.
        """
        path = Path(location)
        try:
            size = path.stat().st_size
            if size > self.max_bytes:
                raise FetchError(
                    f"{location}: {size} bytes, over the {self.max_bytes} limit", "too-large"
                )
            raw = path.read_bytes()
            modified = dt.datetime.fromtimestamp(path.stat().st_mtime, dt.UTC)
        except OSError as error:
            raise FetchError(f"cannot read {location}: {error}") from error
        return fetched_from_bytes(str(location), raw, modified)

    def fetch_url(self, url: str) -> Fetched:
        """Fetches a URL, retrying network errors, 429, and 5xx responses.

        Args:
            url: An ``http(s)`` URL.

        Returns:
            The decoded body and its metadata.

        Raises:
            FetchError: On a permanent HTTP error, exhausted retries, or an
                oversized body.
        """
        last_error = f"failed to fetch {url}"
        for attempt in range(self.retries):
            try:
                request = Request(url, headers={"User-Agent": f"knowledge/{__version__}"})
                with urlopen(request, timeout=self.timeout) as response:
                    declared = response.headers.get("Content-Length")
                    if declared and declared.isdigit() and int(declared) > self.max_bytes:
                        raise FetchError(f"response too large: {declared} bytes", "too-large")
                    raw: bytes = response.read(self.max_bytes + 1)
                    if len(raw) > self.max_bytes:
                        raise FetchError(
                            f"response too large: over {self.max_bytes} bytes", "too-large"
                        )
                    content_type = response.headers.get("Content-Type", "text/html")
                    content_type = content_type.split(";")[0].strip()
                    modified = response.headers.get("Last-Modified")
                    when = email.utils.parsedate_to_datetime(modified) if modified else None
                    if content_type == "application/pdf" or raw.startswith(b"%PDF-"):
                        return Fetched(url, "", "application/pdf", when, raw)
                    charset = response.headers.get_content_charset() or "utf-8"
                    return Fetched(url, raw.decode(charset, errors="replace"), content_type, when)
            except urllib.error.HTTPError as error:
                last_error = f"HTTP {error.code} {error.reason} for {url}"
                if 400 <= error.code < 500 and error.code != 429:
                    break
            except (urllib.error.URLError, OSError) as error:
                last_error = f"connection failed for {url}: {error}"
            if attempt + 1 < self.retries:
                time.sleep(self.retry_delay * 2**attempt)
        raise FetchError(last_error)


class Source:
    """A fetched document that can split itself into sections.

    Use :meth:`open` to get the subclass that matches the content.
    """

    def __init__(self, fetched: Fetched) -> None:
        """Wraps fetched content.

        Args:
            fetched: The raw document.
        """
        self.fetched = fetched

    @property
    def location(self) -> str:
        """URL or path of the source."""
        return self.fetched.location

    @property
    def reader(self) -> str | None:
        """Identifies the parser that turns raw bytes into text, if one does.

        None for Markdown and HTML, whose sections are the text itself.
        """
        return None

    def usage(self, section: Section) -> dict[str, Any] | None:
        """How much the thing a section describes is used, if the source knows.

        Returns:
            ``{"usage_count": int, "since": datetime}`` for the window from
            ``since`` until now (§5.1), or None.
        """
        return None

    def stats(self) -> dict[str, int]:
        """Counts for the build report, such as ``pages`` and ``ocr_pages``.

        Returns:
            Nothing for formats without pages; subclasses add what they know.
        """
        return {}

    def transcribed_by(self, section: Section) -> str | None:
        """The model that transcribed a section's text, when OCR produced it.

        None for text read from the source itself (the default).
        """
        return None

    def confirm(self, quotes: list[str], section: Section) -> str | None:
        """Confirms quotes against the source with an independent parser.

        Sources whose sections are their own text (Markdown, HTML) have
        nothing to add to the quote check, so the default confirms nothing.

        Args:
            quotes: Quotes the quote check already found in the section.
            section: The section they came from.

        Returns:
            The actor that confirmed every quote, or None.
        """
        return None

    @property
    def digest(self) -> str:
        """SHA-256 of the raw content."""
        raw = self.fetched.data
        return hashlib.sha256(raw if raw is not None else self.fetched.text.encode()).hexdigest()

    @property
    def title(self) -> str:
        """The document title: the first level-1 heading, else the location."""
        for section in self.sections():
            if section.level == 1 and section.path:
                return section.title
        return Path(urlparse(self.location).path).stem or self.location

    def sections(self) -> list[Section]:
        """Splits the document into sections in document order.

        Returns:
            Sections, including empty ones that only hold subsections.
        """
        raise NotImplementedError

    @staticmethod
    def open(fetched: Fetched, ocr: Any = None, limits: Any = None) -> Source:
        """Returns the subclass that can read the content.

        Args:
            fetched: The raw document.
            ocr: :class:`~knowledge.ocr.Ocr` settings for scanned PDF pages;
                None leaves such pages unread.
            limits: :class:`~knowledge.isolate.Limits` for parsing a PDF;
                None uses the defaults.

        Returns:
            A :class:`~knowledge.pdf.PdfSource` for PDF, an
            :class:`HtmlSource` for HTML, else a :class:`MarkdownSource`.
        """
        if fetched.content_type == "application/pdf":
            from knowledge.isolate import DEFAULT_LIMITS
            from knowledge.pdf import PdfSource

            return PdfSource(fetched, ocr, limits or DEFAULT_LIMITS)
        looks_html = fetched.text.lstrip()[:200].lower().startswith(("<!doctype html", "<html"))
        if "html" in fetched.content_type or looks_html:
            return HtmlSource(fetched)
        return MarkdownSource(fetched)


class SectionBuilder:
    """Accumulates headings and text into :class:`Section` objects."""

    def __init__(self) -> None:
        """Starts with an untitled preamble section."""
        self.sections: list[Section] = []
        self.stack: list[tuple[int, str]] = []
        self.level = 0
        self.anchors: tuple[str, ...] = ()
        self.parts: list[str] = []

    def heading(self, level: int, title: str, anchors: tuple[str, ...]) -> None:
        """Closes the current section and opens a new one.

        Args:
            level: Heading level.
            title: Heading text.
            anchors: Fragment ids that point at the heading.
        """
        self.flush()
        while self.stack and self.stack[-1][0] >= level:
            self.stack.pop()
        self.stack.append((level, title))
        self.level = level
        self.anchors = anchors

    def text(self, content: str) -> None:
        """Adds content to the current section, dropping anchor-only lines.

        Args:
            content: A block of text.
        """
        content = NOISE_LINE.sub("", content)
        if content.strip():
            self.parts.append(content.strip("\n"))

    def flush(self) -> None:
        """Emits the current section if it has a heading or content."""
        content = "\n\n".join(self.parts)
        if self.stack or content.strip():
            path = tuple(title for _, title in self.stack)
            self.sections.append(Section(path, self.level, content, self.anchors))
        self.parts = []

    def finish(self) -> list[Section]:
        """Closes the last section and returns all of them."""
        self.flush()
        return self.sections


class MarkdownSource(Source):
    """A CommonMark document. Sections keep their Markdown text."""

    @override
    def sections(self) -> list[Section]:
        text = self.fetched.text
        lines = text.splitlines(keepends=True)
        tokens = MarkdownIt("commonmark").enable("table").parse(text)
        builder = SectionBuilder()
        cursor = 0
        position = 0
        while position < len(tokens):
            token = tokens[position]
            if token.type == "heading_open" and token.map:
                start, end = token.map
                builder.text("".join(lines[cursor:start]))
                title = tokens[position + 1].content.strip()
                builder.heading(int(token.tag[1]), title, self.anchors_before(lines, start))
                cursor = end
            position += 1
        builder.text("".join(lines[cursor:]))
        return builder.finish()

    @staticmethod
    def anchors_before(lines: list[str], start: int) -> tuple[str, ...]:
        """Collects ``<a id="...">`` ids on the lines right before a heading."""
        found: list[str] = []
        back = start - 1
        while back >= 0:
            line = lines[back]
            ids = re.findall(r'<a\s+(?:id|name)="([^"]+)"', line)
            if ids:
                found[:0] = ids
            elif line.strip():
                break
            back -= 1
        return tuple(found)


class HtmlSource(Source):
    """An HTML page. Sections hold the visible text of their blocks."""

    SKIP = frozenset({"script", "style", "nav", "header", "footer", "noscript", "template"})
    BLOCKS = frozenset(
        {"p", "pre", "li", "table", "blockquote", "dt", "dd", "figcaption", "td", "th"}
    )

    @override
    def sections(self) -> list[Section]:
        try:
            tree = lxml_html.fromstring(self.fetched.text)
        except (ValueError, lxml_html.etree.ParserError):
            return [Section((), 0, self.fetched.text)]
        root = next(
            (
                found
                for found in (tree.find(".//main"), tree.find(".//article"), tree.find(".//body"))
                if found is not None
            ),
            tree,
        )
        builder = SectionBuilder()
        self.visit(root, builder)
        return builder.finish()

    def visit(self, node: lxml_html.HtmlElement, builder: SectionBuilder) -> None:
        """Emits one element: a heading, a text block, or its children in order."""
        tag = node.tag if isinstance(node.tag, str) else ""
        if tag in self.SKIP:
            return
        if re.fullmatch(r"h[1-6]", tag):
            title = WHITESPACE.sub(" ", node.text_content()).strip()
            anchor = node.get("id") or self.inner_anchor(node)
            builder.heading(int(tag[1]), title, (anchor,) if anchor else ())
        elif tag == "pre":
            builder.text(node.text_content())
        elif not self.has_structure(node):
            builder.text(WHITESPACE.sub(" ", node.text_content()))
        else:
            if node.text and node.text.strip():
                builder.text(WHITESPACE.sub(" ", node.text))
            for child in node:
                self.visit(child, builder)
                if child.tail and child.tail.strip():
                    builder.text(WHITESPACE.sub(" ", child.tail))

    def has_structure(self, element: lxml_html.HtmlElement) -> bool:
        """Whether an element holds headings or blocks, so it must be walked.

        A block or an inline-only container is emitted as one text block.
        """
        if element.tag in self.BLOCKS:
            return self.has_heading(element)
        return any(
            isinstance(node.tag, str)
            and (node.tag in self.BLOCKS or node.tag == "pre" or re.fullmatch(r"h[1-6]", node.tag))
            for node in element.iterdescendants()
        )

    @staticmethod
    def has_heading(element: lxml_html.HtmlElement) -> bool:
        """Whether a block contains a heading (so it must be walked)."""
        return any(
            isinstance(node.tag, str) and re.fullmatch(r"h[1-6]", node.tag)
            for node in element.iterdescendants()
        )

    @staticmethod
    def inner_anchor(element: lxml_html.HtmlElement) -> str | None:
        """Returns the id of an anchor nested in a heading, if any."""
        for node in element.iterdescendants():
            if isinstance(node.tag, str) and (node.get("id") or node.get("name")):
                return str(node.get("id") or node.get("name"))
        return None
