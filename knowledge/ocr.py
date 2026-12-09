"""OCR for scanned PDF pages, by a vision model through litellm.

A page with no text layer (a scan, a photo of a page) is rendered to an
image and a vision model transcribes it as Markdown. The transcription's
``#`` headings become section headings, its paragraphs body text.

Transcribed text is model output, not bytes in the PDF, so it is labelled:
each section built from transcribed pages records the model in its
provenance (``transcribed_by``), and poppler's independent check, which
reads the PDF's own text layer, cannot confirm it. Transcriptions are cached
on disk by model, prompt version, and the rendered page image, so rebuilding
never pays for, or changes, a page twice.

Needs the ``ocr`` extra (pypdfium2 and Pillow) and a vision-capable model.
"""

from __future__ import annotations

import base64
import hashlib
import io
import os
import re
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol, override

from knowledge.exceptions import FetchError

PROMPT_VERSION = "1"
LONG_EDGE = 1600
#: Pages one build may send for OCR unless told otherwise.
BUDGET = 500
BLANK_RANGE = 12
PROMPT = """\
Transcribe the text on this page image exactly, as GitHub Markdown.

- Keep the words, spelling, numbers, and reading order exactly as printed;
  do not correct, summarise, translate, or add anything.
- Mark section headings with # (largest) to ###### (smallest), as the page
  shows them; keep their numbering ("2.1 Results").
- Write each paragraph on one line, separated by a blank line.
- Write tables as Markdown tables and lists as Markdown lists.
- Leave out running headers, running footers, and page numbers.
- Leave out the content of figures and photographs; keep their captions.
- If the page has no text, reply with nothing.

Reply with the transcription only."""
HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")
FENCE = re.compile(r"^```[a-zA-Z]*\n(.*?)\n```$", re.DOTALL)
LIST_ITEM = re.compile(r"^(?:[-*+]\s|\d+[.)]\s|\|)")


class Transcriber(Protocol):
    """Turns one page image into Markdown."""

    @property
    def fingerprint(self) -> str:
        """Identifies the transcriber and its settings, for caching."""
        ...

    @property
    def actor(self) -> str:
        """The OKF actor recorded as ``transcribed_by``."""
        ...

    def transcribe(self, image: bytes) -> str:
        """Returns the page's Markdown.

        Raises:
            FetchError: If the page cannot be transcribed.
        """
        ...


class VisionTranscriber(Transcriber):
    """Transcribes pages with a vision model through litellm."""

    def __init__(self, model: str, max_tokens: int = 8000) -> None:
        """Configures the model call.

        Args:
            model: A vision-capable litellm model id, such as
                ``"anthropic/claude-sonnet-5-5"``.
            max_tokens: Output limit per page.
        """
        self.model = model
        self.max_tokens = max_tokens

    @property
    @override
    def fingerprint(self) -> str:
        return f"{self.model}|ocr-prompt-{PROMPT_VERSION}|{LONG_EDGE}px"

    @property
    @override
    def actor(self) -> str:
        return f"model:{self.model}"

    @override
    def transcribe(self, image: bytes) -> str:
        os.environ.setdefault("LITELLM_LOCAL_MODEL_COST_MAP", "True")
        import litellm

        url = "data:image/png;base64," + base64.b64encode(image).decode("ascii")
        message = {
            "role": "user",
            "content": [
                {"type": "image_url", "image_url": {"url": url}},
                {"type": "text", "text": PROMPT},
            ],
        }
        try:
            response = litellm.completion(
                model=self.model, messages=[message], max_tokens=self.max_tokens, timeout=300
            )
        except Exception as error:  # noqa: BLE001 - litellm raises many provider-specific types
            raise FetchError(f"OCR call to {self.model} failed: {error}", "ocr") from error
        choice = response.choices[0]
        if choice.finish_reason == "length":
            raise FetchError(f"OCR by {self.model} hit the {self.max_tokens}-token limit", "ocr")
        return unfence(str(choice.message.content or ""))


class CachedTranscriber(Transcriber):
    """Keeps transcriptions on disk, keyed by transcriber and page image."""

    def __init__(self, inner: Transcriber, directory: str | os.PathLike[str]) -> None:
        """Wraps a transcriber.

        Args:
            inner: Called on a cache miss.
            directory: Where transcriptions are stored.
        """
        self.inner = inner
        self.directory = Path(directory)
        self.hits = 0
        self.misses = 0

    @property
    @override
    def fingerprint(self) -> str:
        return self.inner.fingerprint

    @property
    @override
    def actor(self) -> str:
        return self.inner.actor

    @override
    def transcribe(self, image: bytes) -> str:
        material = self.inner.fingerprint.encode() + b"\x1f" + hashlib.sha256(image).digest()
        path = self.directory / f"{hashlib.sha256(material).hexdigest()}.md"
        if path.is_file():
            self.hits += 1
            return path.read_text(encoding="utf-8")
        self.misses += 1
        text = self.inner.transcribe(image)
        self.directory.mkdir(parents=True, exist_ok=True)
        from knowledge.okf.files import write_atomic

        write_atomic(path, text)
        return text


@dataclass
class Ocr:
    """OCR settings for the PDF reader.

    Attributes:
        transcriber: Reads one page image.
        workers: Pages transcribed at once.
        budget: Pages one build may send for transcription, across all its
            documents (cached pages count too, as the cache may be cold);
            a document that would go over it is refused before any call.
            0 means no limit.
        pages: Pages transcribed so far, across documents.
    """

    transcriber: Transcriber
    workers: int = 4
    budget: int = BUDGET
    pages: int = field(default=0, compare=False)

    @property
    def fingerprint(self) -> str:
        """The part of the PDF reader fingerprint that OCR contributes."""
        return f"ocr/{PROMPT_VERSION}+{self.transcriber.fingerprint.split('|')[0]}"

    def transcribe(self, data: bytes, numbers: list[int], location: str) -> dict[int, str]:
        """Renders and transcribes pages (1-based); blank pages are skipped.

        Raises:
            FetchError: If there are too many pages, rendering fails, or a
                transcription fails.
        """
        if self.budget and self.pages + len(numbers) > self.budget:
            raise FetchError(
                f"{location}: {len(numbers)} pages need OCR, which would exceed the build's "
                f"budget of {self.budget} pages ({self.pages} used); raise --ocr-budget",
                "budget",
            )
        images = render_pages(data, numbers, location)
        work = {number: image for number, image in images.items() if image is not None}
        with ThreadPoolExecutor(max_workers=max(1, self.workers)) as pool:
            texts = dict(
                zip(work, pool.map(self.transcriber.transcribe, work.values()), strict=True)
            )
        self.pages += len(work)
        return texts


def vision_ocr(
    model: str, cache: str | os.PathLike[str], workers: int = 4, budget: int = BUDGET
) -> Ocr:
    """OCR with a vision model through litellm, cached in a directory.

    Args:
        model: A vision-capable litellm model id.
        cache: Directory for cached transcriptions.
        workers: Pages transcribed at once.
        budget: Pages the build may send (see :class:`Ocr`).

    Returns:
        The OCR settings.
    """
    return Ocr(CachedTranscriber(VisionTranscriber(model), cache), workers, budget)


def require() -> Any:
    """Imports pypdfium2.

    Raises:
        FetchError: If the ``ocr`` extra is not installed.
    """
    try:
        import pypdfium2
    except ImportError as error:
        raise FetchError(
            "OCR needs the ocr extra: pip install 'knowledge[ocr]'", "missing-extra"
        ) from error
    return pypdfium2


def render_pages(data: bytes, numbers: list[int], location: str) -> dict[int, bytes | None]:
    """Renders pages to grey PNG with the long edge at :data:`LONG_EDGE` pixels.

    A page that renders blank maps to None.

    Raises:
        FetchError: If pdfium cannot open or render the document.
    """
    pdfium = require()
    rendered: dict[int, bytes | None] = {}
    try:
        document = pdfium.PdfDocument(data)
        try:
            for number in numbers:
                page = document[number - 1]
                width, height = page.get_size()
                scale = min(LONG_EDGE / max(width, height, 1.0), 4.0)
                image = page.render(scale=scale).to_pil().convert("L")
                low, high = image.getextrema()
                if high - low < BLANK_RANGE:
                    rendered[number] = None
                    continue
                buffer = io.BytesIO()
                image.save(buffer, format="PNG", optimize=True)
                rendered[number] = buffer.getvalue()
        finally:
            document.close()
    except FetchError:
        raise
    except Exception as error:  # noqa: BLE001 - untrusted input: any renderer failure
        raise FetchError(f"{location}: cannot render pages for OCR: {error!r}", "ocr") from error
    return rendered


def unfence(text: str) -> str:
    """Removes a code fence the model may wrap its whole answer in."""
    stripped = text.strip()
    match = FENCE.match(stripped)
    return match.group(1) if match else stripped


def markdown_blocks(text: str) -> list[tuple[int, str]]:
    """Splits a transcription into (heading level or 0, text) blocks.

    Paragraph lines are joined; each list item or table row is its own
    block, so rows stay apart.
    """
    blocks: list[tuple[int, str]] = []
    paragraph: list[str] = []

    def flush() -> None:
        if paragraph:
            blocks.append((0, " ".join(paragraph)))
            paragraph.clear()

    for raw in text.splitlines():
        line = raw.strip()
        heading = HEADING.match(line)
        if not line:
            flush()
        elif heading:
            flush()
            blocks.append((len(heading.group(1)), heading.group(2).strip()))
        elif LIST_ITEM.match(line):
            flush()
            blocks.append((0, line))
        else:
            paragraph.append(line)
    flush()
    return blocks


LineFactory = Callable[[int, int, float, str, int], Any]


def transcribed_lines(texts: dict[int, str], first_box: int, make: LineFactory) -> list[Any]:
    """Turns transcriptions into reader lines, page by page.

    Args:
        texts: Markdown per 1-based page number.
        first_box: Text-box numbers start after this one; each block is a box.
        make: Builds a line from (page, box, top, text, heading level).

    Returns:
        The lines, in page order. Their tops spread over the middle of the
        page, so margin stripping (meant for running headers) leaves them.
    """
    lines: list[Any] = []
    box = first_box
    for page in sorted(texts):
        blocks = markdown_blocks(texts[page])
        for index, (level, text) in enumerate(blocks):
            box += 1
            top = 0.1 + 0.8 * index / max(len(blocks), 1)
            lines.append(make(page, box, top, text, level))
    return lines
