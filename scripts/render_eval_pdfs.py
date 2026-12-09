"""Renders the pyguide evaluation source to PDF in several layouts.

The PDFs are the oracle for the PDF reader: their true sections and text are
the Markdown in ``eval/pyguide/source.md``, so a bundle built from a PDF can
be compared with the bundle built from the Markdown.

Variants (written to ``eval/pyguide-pdf/``):

- ``latex.pdf``: pandoc + XeLaTeX, with a bookmark outline.
- ``latex-plain.pdf``: the same without bookmarks, so headings must be found
  from font sizes.
- ``html.pdf``: Markdown -> HTML -> WeasyPrint, with bookmarks.
- ``html-plain-2col.pdf``: two columns and no bookmarks, the hardest case.

Requires pandoc and XeLaTeX on PATH and the ``eval`` extra (WeasyPrint).
The output depends on installed fonts, so the PDFs are committed and this
script only needs to run when the source or a variant changes.

Usage:
    python scripts/render_eval_pdfs.py
"""

from __future__ import annotations

import subprocess
import tempfile
from pathlib import Path

from markdown_it import MarkdownIt

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "eval" / "pyguide" / "source.md"
OUTPUT = ROOT / "eval" / "pyguide-pdf"

CSS = """
@page { size: A4; margin: 2cm; @bottom-center { content: counter(page); } }
body { font-family: Helvetica, Arial, sans-serif; font-size: 10pt; line-height: 1.35; }
h1 { font-size: 20pt; } h2 { font-size: 16pt; } h3 { font-size: 13pt; } h4 { font-size: 11pt; }
pre, code { font-family: Menlo, monospace; font-size: 8.5pt; }
pre { white-space: pre-wrap; background: #f4f4f4; padding: 4pt; }
table { border-collapse: collapse; } td, th { border: 0.5pt solid #999; padding: 2pt 4pt; }
"""
PLAIN = "h1, h2, h3, h4, h5, h6 { bookmark-level: none; }"
TWO_COLUMNS = "body { columns: 2; column-gap: 1cm; } pre { font-size: 7pt; }"


def latex(target: Path, bookmarks: bool) -> None:
    """Renders with pandoc and XeLaTeX."""
    command = [
        "pandoc",
        str(SOURCE),
        "--from=gfm",
        f"--output={target}",
        "--pdf-engine=xelatex",
        "--variable=geometry:margin=1in",
        "--variable=mainfont=Helvetica",
        "--variable=monofont=Menlo",
    ]
    subprocess.run(command, check=True, capture_output=True)
    if not bookmarks:
        strip_outline(target)


def strip_outline(target: Path) -> None:
    """Rewrites a PDF without its bookmark outline."""
    from pypdf import PdfReader, PdfWriter

    writer = PdfWriter(clone_from=PdfReader(target))
    root = writer._root_object
    for key in ("/Outlines", "/PageMode"):
        if key in root:
            del root[key]
    writer.write(target)


def html(target: Path, *styles: str) -> None:
    """Renders Markdown to HTML with markdown-it, then to PDF with WeasyPrint."""
    from weasyprint import HTML

    body = MarkdownIt("commonmark").enable("table").render(SOURCE.read_text(encoding="utf-8"))
    style = "\n".join((CSS, *styles))
    page = f"<!DOCTYPE html><html><head><style>{style}</style></head><body>{body}</body></html>"
    with tempfile.TemporaryDirectory() as scratch:
        HTML(string=page, base_url=scratch).write_pdf(target)


def main() -> int:
    OUTPUT.mkdir(parents=True, exist_ok=True)
    latex(OUTPUT / "latex.pdf", bookmarks=True)
    latex(OUTPUT / "latex-plain.pdf", bookmarks=False)
    html(OUTPUT / "html.pdf")
    html(OUTPUT / "html-plain-2col.pdf", PLAIN, TWO_COLUMNS)
    for pdf in sorted(OUTPUT.glob("*.pdf")):
        print(f"{pdf.relative_to(ROOT)}: {pdf.stat().st_size} bytes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
