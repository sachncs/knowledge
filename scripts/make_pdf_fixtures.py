"""Writes the small PDFs that tests/test_pdf.py reads.

Each fixture isolates one thing the PDF reader must handle. They are
committed; rerun this only to change one. Requires the ``eval`` extra
(WeasyPrint) and the ``pdf`` extra (pypdf, for the encrypted fixture).

Usage:
    python scripts/make_pdf_fixtures.py
"""

from __future__ import annotations

import io
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = ROOT / "tests" / "fixtures" / "pdf"

BASE = """
@page { size: A5; margin: 1.5cm; }
body { font-family: Helvetica, Arial, sans-serif; font-size: 10pt; }
h1 { font-size: 20pt; } h2 { font-size: 15pt; } h3 { font-size: 12pt; }
"""
PLAIN = "h1, h2, h3 { bookmark-level: none; }"

GUIDE = """
<h1>Field Guide</h1>
<p>This guide explains how to install and use the tool.</p>
<h2>Install</h2>
<p>Download the package and run the installer as an administrator.</p>
<p>Restart the computer when the installer finishes.</p>
<h2>Use</h2>
<p>Open the application from the start menu.</p>
<h3>Options</h3>
<p>Every option has a default that suits most teams.</p>
"""

NUMBERED = """
<h1>Operations Handbook</h1>
<h2>1 Scope</h2>
<p>This handbook covers daily operations of the warehouse.</p>
<h3>1.1 Audience</h3>
<p>Shift leads and new staff are the intended readers.</p>
<h2>2 Receiving</h2>
<p>Every pallet is scanned at the dock before it is stored.</p>
<h3>2.1 Damaged goods</h3>
<p>Damaged goods are photographed and set aside for the carrier.</p>
"""

RUN_IN = """
<h1>Study Notes</h1>
<p><b>Setup.</b> We measured the response time of three servers over a week.</p>
<p><b>Results.</b> The second server was slowest during the evening peak.</p>
<p><b>(a)</b> a subfigure label is not a heading.</p>
<p><b>Theorem 1.</b> A theorem label is not a heading either.</p>
"""

HYPHENATED = """
<h1>Hyphenation</h1>
<p style="width: 3.2cm; hyphens: auto" lang="en">Internationalization
considerations notwithstanding, comprehensive documentation substantially
accelerates understanding.</p>
"""

COLUMNS = "<h1>Two Columns</h1>" + "".join(
    f"<h2>{number} Part {number}</h2>"
    + "".join(f"<p>Sentence {number}.{line} of part {number}.</p>" for line in range(1, 9))
    for number in range(1, 7)
)


def pages_with_header(count: int) -> str:
    return "".join(
        f"<h2 style='break-before: page'>Chapter {number}</h2><p>Content of chapter {number}.</p>"
        for number in range(1, count + 1)
    )


def render(name: str, body: str, *styles: str) -> None:
    from weasyprint import HTML

    style = "\n".join((BASE, *styles))
    page = f"<!DOCTYPE html><html><head><style>{style}</style></head><body>{body}</body></html>"
    with tempfile.TemporaryDirectory() as scratch:
        HTML(string=page, base_url=scratch).write_pdf(FIXTURES / name)


def wrap_pages_in_forms(source: Path, target: Path) -> None:
    """Writes a copy whose every page is drawn by one form XObject.

    Some PDF producers do this; the page then holds a single figure that
    contains all of its text.
    """
    from pypdf import PdfReader, PdfWriter
    from pypdf.generic import (
        ArrayObject,
        DecodedStreamObject,
        DictionaryObject,
        FloatObject,
        NameObject,
    )

    writer = PdfWriter(clone_from=PdfReader(source))
    for page in writer.pages:
        form = DecodedStreamObject()
        form.set_data(page.get_contents().get_data())
        box = [FloatObject(value) for value in page.mediabox]
        form.update(
            {
                NameObject("/Type"): NameObject("/XObject"),
                NameObject("/Subtype"): NameObject("/Form"),
                NameObject("/BBox"): ArrayObject(box),
                NameObject("/Resources"): page["/Resources"],
            }
        )
        reference = writer._add_object(form)
        page[NameObject("/Resources")] = DictionaryObject(
            {NameObject("/XObject"): DictionaryObject({NameObject("/Page0"): reference})}
        )
        content = DecodedStreamObject()
        content.set_data(b"q /Page0 Do Q")
        page.replace_contents(content)
    buffer = io.BytesIO()
    writer.write(buffer)
    target.write_bytes(buffer.getvalue())


def scan(source: Path, target: Path) -> None:
    """Writes a copy of a PDF whose pages are only images, like a scan."""
    import pypdfium2
    from PIL import Image

    document = pypdfium2.PdfDocument(source.read_bytes())
    images: list[Image.Image] = []
    for page in document:
        images.append(page.render(scale=150 / 72).to_pil().convert("L"))
    document.close()
    buffer = io.BytesIO()
    images[0].save(buffer, format="PDF", resolution=150, save_all=True, append_images=images[1:])
    target.write_bytes(buffer.getvalue())


def mix(text: Path, scanned: Path, target: Path, scanned_page: int) -> None:
    """Writes the text PDF with one page swapped for its scanned image."""
    from pypdf import PdfReader, PdfWriter

    pages, images = PdfReader(text), PdfReader(scanned)
    writer = PdfWriter()
    for number, page in enumerate(pages.pages, 1):
        writer.add_page(images.pages[number - 1] if number == scanned_page else page)
    buffer = io.BytesIO()
    writer.write(buffer)
    target.write_bytes(buffer.getvalue())


def main() -> int:
    from pypdf import PdfReader, PdfWriter

    FIXTURES.mkdir(parents=True, exist_ok=True)
    render("outline.pdf", GUIDE)
    render("plain.pdf", GUIDE, PLAIN)
    render("numbered.pdf", NUMBERED, PLAIN, "h2, h3 { font-size: 10pt; font-weight: bold; }")
    render("run-in.pdf", RUN_IN, PLAIN)
    render("hyphenated.pdf", HYPHENATED, PLAIN)
    render(
        "two-columns.pdf",
        COLUMNS,
        PLAIN,
        "body { columns: 2; column-gap: 1cm; } @page { size: A4; }",
    )
    render(
        "running-header.pdf",
        "<h1>Manual</h1>" + pages_with_header(4),
        PLAIN,
        "@page { @top-center { content: 'ACME Manual'; }"
        " @bottom-center { content: counter(page); } }",
    )
    render(
        "no-text.pdf",
        "<svg width='200' height='100'><rect width='200' height='100' fill='teal'/></svg>",
    )
    writer = PdfWriter(clone_from=PdfReader(FIXTURES / "outline.pdf"))
    writer.encrypt(user_password="secret", owner_password="owner")
    buffer = io.BytesIO()
    writer.write(buffer)
    (FIXTURES / "encrypted.pdf").write_bytes(buffer.getvalue())
    wrap_pages_in_forms(FIXTURES / "plain.pdf", FIXTURES / "page-forms.pdf")
    scan(FIXTURES / "running-header.pdf", FIXTURES / "scanned.pdf")
    mix(FIXTURES / "running-header.pdf", FIXTURES / "scanned.pdf", FIXTURES / "mixed.pdf", 3)
    for path in sorted(FIXTURES.glob("*.pdf")):
        print(f"{path.relative_to(ROOT)}: {path.stat().st_size} bytes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
