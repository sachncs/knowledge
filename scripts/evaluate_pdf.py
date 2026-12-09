r"""Measures the PDF reader against independent ground truth.

Three evaluations, each written to ``eval/results/pdf-<mode>.json``:

``pyguide``
    The oracle. ``eval/pyguide-pdf/*.pdf`` are renderings of
    ``eval/pyguide/source.md``, so the Markdown is the truth. For each PDF
    variant it reports, at the concept level the compiler uses (depth 2):
    concept-id agreement, text similarity of matching concepts, and quote
    survival (the share of the model's cached quotes in
    ``eval/pyguide/cache`` that are still found in the PDF concept with the
    same id). At the section level it reports heading precision, recall, and
    F1, and level accuracy.

``arxiv``
    Real papers. For each paper in ``eval/corpus.manifest.json`` the
    ``\section``-family commands in its LaTeX source are the true headings.
    Reports heading precision, recall, and F1 per paper and in aggregate,
    which method found the headings, failures, and time per page. Also
    reports agreement with poppler's ``pdftotext``, an independent parser:
    the share of each paper's extracted words that pdftotext also finds.

``robustness``
    Hostile input. Runs the reader on every PDF in the pdf.js test suite in
    a subprocess with a time limit, and counts clean results, ``FetchError``
    (the only allowed failure), other exceptions (bugs), and timeouts.

Usage:
    python scripts/evaluate_pdf.py pyguide
    python scripts/evaluate_pdf.py arxiv [--limit N] [--workers 8]
    python scripts/evaluate_pdf.py robustness [--timeout 60] [--workers 8]
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import io
import json
import random
import re
import signal
import statistics
import subprocess
import sys
import tarfile
import tempfile
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor, as_completed
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from knowledge.compiler import Outline  # noqa: E402
from knowledge.exceptions import FetchError  # noqa: E402
from knowledge.isolate import GRACE, NO_LIMITS, Limits  # noqa: E402
from knowledge.pdf import PdfSource, reader_fingerprint, sections_from  # noqa: E402
from knowledge.sources import (  # noqa: E402
    Fetched,
    Fetcher,
    Section,
    Source,
    normalize_text,
    rendered_text,
)

RESULTS = ROOT / "eval" / "results"
PYGUIDE = ROOT / "eval" / "pyguide"
VARIANTS = ROOT / "eval" / "pyguide-pdf"
CORPUS = ROOT / "eval" / "corpus"
MANIFEST = ROOT / "eval" / "corpus.manifest.json"
PDFJS = CORPUS / "pdfjs" / "repo" / "test" / "pdfs"
NUMBERING = re.compile(r"^\s*(?:[IVXLC]+(?:-[A-Z])?|[A-Z]|\d+)(?:\.\d+)*[.:)]?\s+")
# The abstract is a heading in the PDF but not a \section in the LaTeX, so
# neither side counts it.
INCLUDED_PDF = re.compile(r"^[^%\n]*\\includepdf", re.MULTILINE)
NOT_CONTENT = {"references", "bibliography", "reference", "literature cited", "abstract"}


# -- shared ------------------------------------------------------------------


def title_key(title: str) -> str:
    r"""A heading title reduced for matching.

    Drops numbering (``2.1``, ``II-A``, ``B.``), all other digits (a
    ``\ref`` in the LaTeX title is a number in the PDF), punctuation,
    case, and markup.
    """
    text = NUMBERING.sub("", normalize_text(title).replace("``", '"').replace("''", '"'))
    text = re.sub(r"[^\w\s]|\d|_", "", text.lower())
    return " ".join(text.split())


def similar(left: str, right: str) -> float:
    """Similarity of two strings, from 0 to 1."""
    if left == right:
        return 1.0
    if not left or not right:
        return 0.0
    return SequenceMatcher(None, left, right, autojunk=False).ratio()


def match_headings(
    truth: list[tuple[int, str]], found: list[tuple[int, str]], threshold: float = 0.85
) -> dict[str, float]:
    """Aligns two heading sequences in order and scores the alignment.

    Uses a longest-common-subsequence alignment in which two headings match
    when their reduced titles are at least ``threshold`` similar, so a
    heading found out of order counts as a miss.

    Returns:
        precision, recall, f1, matched, level_accuracy (the share of matched
        headings whose relative depth agrees with the truth).
    """
    a = [title_key(title) for _, title in truth]
    b = [title_key(title) for _, title in found]
    rows, cols = len(a), len(b)
    table = [[0] * (cols + 1) for _ in range(rows + 1)]
    for i in range(rows - 1, -1, -1):
        for j in range(cols - 1, -1, -1):
            if similar(a[i], b[j]) >= threshold:
                table[i][j] = table[i + 1][j + 1] + 1
            else:
                table[i][j] = max(table[i + 1][j], table[i][j + 1])
    pairs: list[tuple[int, int]] = []
    i = j = 0
    while i < rows and j < cols:
        if similar(a[i], b[j]) >= threshold and table[i][j] == table[i + 1][j + 1] + 1:
            pairs.append((i, j))
            i, j = i + 1, j + 1
        elif table[i + 1][j] >= table[i][j + 1]:
            i += 1
        else:
            j += 1
    matched = len(pairs)
    precision = matched / cols if cols else 0.0
    recall = matched / rows if rows else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    truth_levels = sorted({level for level, _ in truth})
    found_levels = sorted({level for level, _ in found})
    same = sum(truth_levels.index(truth[i][0]) == found_levels.index(found[j][0]) for i, j in pairs)
    return {
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1": round(f1, 4),
        "matched": matched,
        "truth": rows,
        "found": cols,
        "level_accuracy": round(same / matched, 4) if matched else 0.0,
    }


def content_headings(items: list[tuple[int, str]]) -> list[tuple[int, str]]:
    """Headings without the reference list, which is not content."""
    return [item for item in items if title_key(item[1]) not in NOT_CONTENT]


def headings(sections: list[Section]) -> list[tuple[int, str]]:
    """The (level, title) of every titled section, in order."""
    return [(len(section.path), section.path[-1]) for section in sections if section.path]


def write(name: str, data: dict[str, Any]) -> None:
    RESULTS.mkdir(parents=True, exist_ok=True)
    path = RESULTS / f"pdf-{name}.json"
    text = json.dumps(data, indent=1, sort_keys=True) + "\n"
    # Error messages name the file read; keep results free of this machine's paths.
    path.write_text(text.replace(json.dumps(str(ROOT) + "/")[1:-1], ""))
    print(f"wrote {path.relative_to(ROOT)}")


# -- pyguide oracle ----------------------------------------------------------


def cached_quotes() -> list[str]:
    """Every quote in the committed model drafts."""
    quotes: list[str] = []
    for path in sorted((PYGUIDE / "cache").glob("*.json")):
        draft = json.loads(path.read_text(encoding="utf-8"))
        quotes.extend(
            str(claim["quote"]) for claim in draft.get("claims", []) if claim.get("quote")
        )
    return quotes


def concepts(source: Source) -> dict[str, Section]:
    """The concepts the compiler would plan, by id, at depth 2."""
    planned, _ = Outline(2).plan(source)
    return {item.concept_id: item.section for item in planned}


def scanned_variants(directory: Path) -> list[Path]:
    """Image-only copies of the pyguide PDFs, as a scanner would produce."""
    sys.path.insert(0, str(ROOT / "scripts"))
    from make_pdf_fixtures import scan

    copies = []
    for pdf in sorted(VARIANTS.glob("*.pdf")):
        copy = directory / f"{pdf.stem}-scanned.pdf"
        scan(pdf, copy)
        copies.append(copy)
    return copies


def evaluate_pyguide(args: argparse.Namespace) -> None:
    fetcher = Fetcher()
    ocr = None
    pdfs = sorted(VARIANTS.glob("*.pdf"))
    if args.ocr:
        from pypdf import PdfReader

        from knowledge.ocr import vision_ocr

        ocr = vision_ocr(args.ocr, ROOT / "eval" / "ocr-cache", workers=4)
        pdfs = scanned_variants(Path(tempfile.mkdtemp(prefix="pyguide-scans-")))
        pages = sum(len(PdfReader(str(pdf)).pages) for pdf in pdfs)
        print(f"OCR with {args.ocr}: {len(pdfs)} scanned variants, {pages} pages")
    markdown = Source.open(fetcher.fetch(str(PYGUIDE / "source.md")))
    truth_sections = markdown.sections()
    truth_concepts = concepts(markdown)
    quotes = cached_quotes()
    truth_text = {cid: rendered_text(section.text) for cid, section in truth_concepts.items()}
    quote_home: list[tuple[str, str]] = []
    for quote in quotes:
        needle = rendered_text(quote)
        home = next((cid for cid, text in truth_text.items() if needle in text), None)
        if home:
            quote_home.append((needle, home))
    report: dict[str, Any] = {
        "reader": reader_fingerprint(ocr),
        "truth": {"sections": len(truth_sections), "concepts": len(truth_concepts)},
        "quotes": {"cached": len(quotes), "located_in_markdown": len(quote_home)},
        "variants": {},
    }
    for pdf in pdfs:
        started = time.monotonic()
        source = PdfSource(fetcher.fetch(str(pdf)), ocr)
        layout = source.layout()
        found_sections = sections_from(layout)
        elapsed = time.monotonic() - started
        found_concepts = concepts(source)
        common = sorted(set(truth_concepts) & set(found_concepts))
        union = set(truth_concepts) | set(found_concepts)
        similarity = [
            similar(truth_concepts[cid].plain_text, found_concepts[cid].plain_text)
            for cid in common
        ]
        found_text = {cid: rendered_text(section.text) for cid, section in found_concepts.items()}
        survived = sum(1 for needle, home in quote_home if needle in found_text.get(home, ""))
        anywhere = sum(
            1 for needle, _ in quote_home if any(needle in text for text in found_text.values())
        )
        surviving = [
            (needle, home) for needle, home in quote_home if needle in found_text.get(home, "")
        ]
        confirmed = sum(
            1
            for needle, home in surviving
            if source.confirm([needle], found_concepts[home]) is not None
        )
        report["variants"][pdf.stem] = {
            "method": layout.method,
            "pages": layout.pages,
            "seconds": round(elapsed, 2),
            "headings": match_headings(headings(truth_sections), headings(found_sections)),
            "concepts": {
                "truth": len(truth_concepts),
                "found": len(found_concepts),
                "same_id": len(common),
                "jaccard": round(len(common) / len(union), 4) if union else 0.0,
                "missing": sorted(set(truth_concepts) - set(found_concepts)),
                "extra": sorted(set(found_concepts) - set(truth_concepts)),
            },
            "text_similarity": {
                "mean": round(statistics.fmean(similarity), 4) if similarity else 0.0,
                "min": round(min(similarity), 4) if similarity else 0.0,
            },
            "quote_survival": {
                "same_concept": round(survived / len(quote_home), 4) if quote_home else 0.0,
                "anywhere": round(anywhere / len(quote_home), 4) if quote_home else 0.0,
            },
            "poppler_confirmed": round(confirmed / len(surviving), 4) if surviving else 0.0,
        }
        row = report["variants"][pdf.stem]
        print(
            f"{pdf.stem:18} {row['method']:10} heading-F1 {row['headings']['f1']:.3f}"
            f"  concepts {row['concepts']['same_id']}/{row['concepts']['truth']}"
            f"  text {row['text_similarity']['mean']:.3f}"
            f"  quotes {row['quote_survival']['same_concept']:.3f}"
            f" (anywhere {row['quote_survival']['anywhere']:.3f})"
            f"  poppler {row['poppler_confirmed']:.3f}"
        )
    write("pyguide-ocr" if ocr else "pyguide", report)


# -- arXiv corpus ------------------------------------------------------------

LATEX_HEADING = re.compile(
    r"\\(part|chapter|section|subsection|subsubsection|paragraph)\*?\s*(?:\[[^\]]*\])?\s*\{"
)
LATEX_LEVELS = {
    "part": 0,
    "chapter": 1,
    "section": 2,
    "subsection": 3,
    "subsubsection": 4,
    "paragraph": 5,
}
LATEX_COMMAND = re.compile(r"\\[a-zA-Z@]+\*?\s*(?:\[[^\]]*\])?")


def braced(text: str, start: int) -> tuple[str, int]:
    """The content of the brace group opening at ``start - 1``."""
    depth, index = 1, start
    while index < len(text) and depth:
        if text[index] == "\\":
            index += 2
            continue
        depth += {"{": 1, "}": -1}.get(text[index], 0)
        index += 1
    return text[start : index - 1], index


def plain_title(latex: str) -> str:
    """A LaTeX heading argument as plain text (approximate)."""
    latex = re.sub(r"(?<!\\)%.*", "", latex)
    latex = re.sub(r"\$[^$]*\$", " ", latex)
    latex = re.sub(r"\\\w*ref\*?\s*\{[^}]*\}", " 0 ", latex)
    latex = re.sub(r"\\(?:label|cite\w*|footnote|thanks)\s*\{[^}]*\}", "", latex)
    latex = LATEX_COMMAND.sub(" ", latex)
    latex = latex.replace("~", " ").replace("{", "").replace("}", "").replace("\\", "")
    return " ".join(latex.split())


def latex_files(raw: bytes) -> dict[str, str]:
    """The .tex files of an arXiv e-print (a gzipped tar or a single file).

    Members are read in memory; nothing is extracted to disk.
    """
    try:
        data = gzip.decompress(raw)
    except OSError:
        data = raw
    files: dict[str, str] = {}
    try:
        with tarfile.open(fileobj=io.BytesIO(data)) as archive:
            for member in archive.getmembers():
                if member.isfile() and member.name.endswith(".tex") and member.size < 5_000_000:
                    handle = archive.extractfile(member)
                    if handle:
                        files[member.name] = handle.read().decode("utf-8", "replace")
    except tarfile.TarError:
        text = data.decode("utf-8", "replace")
        if "\\documentclass" in text or "\\section" in text:
            files["main.tex"] = text
    return files


def latex_headings(raw: bytes) -> list[tuple[int, str]] | None:
    r"""The true headings of a paper, from its LaTeX, in document order.

    Follows ``\input`` and ``\include`` from the file with
    ``\documentclass``. Returns None when the source has no LaTeX.
    """
    files = latex_files(raw)
    roots = sorted(
        (name for name, text in files.items() if "\\documentclass" in text),
        key=lambda name: (bool(re.search(r"supp|append", name, re.I)), -len(files[name])),
    )
    if not roots:
        return None
    found: list[tuple[int, str]] = []
    for root in roots:
        found.extend(document_headings(files, root))
    return found


def document_headings(files: dict[str, str], main: str) -> list[tuple[int, str]]:
    """The headings of one top-level LaTeX document, following its includes."""
    by_stem = {re.sub(r"\.tex$", "", name): text for name, text in files.items()}

    def expand(text: str, depth: int) -> str:
        if depth > 8:
            return text
        text = re.sub(r"(?<!\\)%.*", "", text)

        def include(match: re.Match[str]) -> str:
            name = match.group(1).strip()
            base = re.sub(r"\.tex$", "", name)
            folder = str(Path(main).parent)
            for key in (base, f"{folder}/{base}" if folder != "." else base):
                if key in by_stem:
                    return expand(by_stem[key], depth + 1)
            return ""

        return re.sub(r"\\(?:input|include|subfile)\s*\{([^}]*)\}", include, text)

    text = expand(files[main], 0)
    body = text.split("\\begin{document}", 1)[-1]
    body = body.split("\\end{document}", 1)[0]
    body = re.sub(r"\\begin\{comment\}.*?\\end\{comment\}", "", body, flags=re.S)
    found: list[tuple[int, str]] = []
    for match in LATEX_HEADING.finditer(body):
        kind = match.group(1)
        argument, _ = braced(body, match.end())
        title = plain_title(argument)
        if title:
            found.append((LATEX_LEVELS[kind], title))
    return found


def pdftotext_words(pdf: Path) -> Counter[str] | None:
    """Word counts from poppler's pdftotext, or None when it is unavailable."""
    try:
        out = subprocess.run(
            ["pdftotext", "-enc", "UTF-8", str(pdf), "-"],
            capture_output=True,
            timeout=120,
            check=False,
        ).stdout.decode("utf-8", "replace")
    except (OSError, subprocess.TimeoutExpired):
        return None
    return Counter(normalize_text(out).lower().split())


def split_of(paper: dict[str, Any]) -> str:
    """``dev`` or ``test``, fixed per paper by a hash of its id.

    Tune the reader by looking at dev results only; test results are the
    estimate of how it does on papers it was not tuned on.
    """
    digest = hashlib.sha256(str(paper["id"]).encode()).digest()
    return "dev" if digest[0] % 2 == 0 else "test"


class OvertimeError(Exception):
    """A paper took longer than the time limit."""


def on_alarm(signum: int, frame: Any) -> None:
    raise OvertimeError


def evaluate_paper(
    paper: dict[str, Any], timeout: float = 0, isolated: bool = True
) -> dict[str, Any]:
    """Runs the reader on one paper, within a time limit, and scores it.

    Isolated, the product's own limits apply (a child process per paper, as
    in a real build). In-process, a SIGALRM timer stands in, to measure what
    isolation costs.
    """
    if isolated:
        return score_paper(paper, Limits(timeout, 2048))
    if timeout:
        signal.signal(signal.SIGALRM, on_alarm)
        signal.setitimer(signal.ITIMER_REAL, timeout)
    try:
        return score_paper(paper, NO_LIMITS)
    except OvertimeError:
        return {
            "id": paper["id"],
            "set": paper["set"],
            "split": split_of(paper),
            "status": "timeout",
            "seconds": timeout,
        }
    finally:
        if timeout:
            signal.setitimer(signal.ITIMER_REAL, 0)


def score_paper(paper: dict[str, Any], limits: Limits) -> dict[str, Any]:
    """Runs the reader on one paper and scores it against its LaTeX."""
    stem = str(paper["id"]).replace("/", "_")
    pdf = CORPUS / "pdf" / f"{stem}.pdf"
    src = CORPUS / "src" / f"{stem}.src"
    row: dict[str, Any] = {"id": paper["id"], "set": paper["set"], "split": split_of(paper)}
    if not pdf.exists() or not src.exists():
        row["status"] = "missing"
        return row
    # Only bytes the manifest vouches for: not a half-downloaded or altered file.
    if hashlib.sha256(pdf.read_bytes()).hexdigest() != paper.get("pdf_sha256"):
        row["status"] = "missing"
        return row
    raw = src.read_bytes()
    truth = latex_headings(raw)
    # Pages pulled in with \includepdf carry headings the LaTeX cannot show,
    # so such a paper's heading truth is incomplete: it is not scored.
    if truth and any(INCLUDED_PDF.search(text) for text in latex_files(raw).values()):
        truth = None
        row["truth_incomplete"] = "includepdf"
    started = time.monotonic()
    try:
        source = PdfSource(Fetcher().fetch(str(pdf)), limits=limits)
        layout = source.layout()
        sections = sections_from(layout)
    except FetchError as error:
        if isinstance(error.__cause__, OvertimeError):
            raise OvertimeError from error  # the reader wrapped our time limit
        if error.reason == "timeout":
            row.update(status="timeout", seconds=limits.timeout)
            return row
        row.update(status="fetch-error", error=str(error)[:200])
        return row
    except OvertimeError:
        raise
    except Exception as error:  # noqa: BLE001 - a bug in the reader; recorded, not raised
        row.update(status="crash", error=repr(error)[:300])
        return row
    row["seconds"] = round(time.monotonic() - started, 2)
    row["pages"] = layout.pages
    row["method"] = layout.method
    row["status"] = "ok"
    found = content_headings([(level, title) for level, title in headings(sections) if level > 0])
    truth = content_headings(truth) if truth else truth
    if truth:
        # The paper title is not a \section; drop a single top-level heading.
        top = min((level for level, _ in found), default=0)
        if sum(1 for level, _ in found if level == top) == 1:
            found = [item for item in found if item[0] != top]
        row["headings"] = match_headings(truth, found)
    else:
        row["headings"] = None
    words = pdftotext_words(pdf)
    if words:
        ours = Counter(word for section in sections for word in section.plain_text.lower().split())
        overlap = sum((ours & words).values())
        row["poppler_agreement"] = {
            "ours_in_poppler": round(overlap / max(sum(ours.values()), 1), 4),
            "poppler_in_ours": round(overlap / max(sum(words.values()), 1), 4),
        }
    return row


def evaluate_arxiv(args: argparse.Namespace) -> None:
    papers = [
        paper
        for paper in json.loads(MANIFEST.read_text())["papers"]
        if args.split == "all" or split_of(paper) == args.split
    ][: args.limit or None]
    rows: list[dict[str, Any]] = []
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        futures = [
            pool.submit(evaluate_paper, paper, args.timeout, not args.in_process)
            for paper in papers
        ]
        for done, future in enumerate(as_completed(futures), 1):
            rows.append(future.result())
            if done % 50 == 0:
                print(f"{done}/{len(papers)}", flush=True)
    rows.sort(key=lambda row: str(row["id"]))
    ok = [row for row in rows if row["status"] == "ok"]
    scored = [row for row in ok if row.get("headings")]

    def mean(values: list[float]) -> float:
        return round(statistics.fmean(values), 4) if values else 0.0

    def summary(subset: list[dict[str, Any]]) -> dict[str, Any]:
        return {
            "papers": len(subset),
            "f1_mean": mean([row["headings"]["f1"] for row in subset]),
            "f1_median": round(statistics.median([row["headings"]["f1"] for row in subset]), 4)
            if subset
            else 0.0,
            "precision_mean": mean([row["headings"]["precision"] for row in subset]),
            "recall_mean": mean([row["headings"]["recall"] for row in subset]),
            "level_accuracy_mean": mean(
                [row["headings"]["level_accuracy"] for row in subset if row["headings"]["matched"]]
            ),
            "f1_at_least_0.8": round(
                sum(row["headings"]["f1"] >= 0.8 for row in subset) / len(subset), 4
            )
            if subset
            else 0.0,
        }

    agreement = [row["poppler_agreement"] for row in ok if "poppler_agreement" in row]
    report = {
        "reader": reader_fingerprint(),
        "papers": len(rows),
        "status": dict(Counter(row["status"] for row in rows)),
        "timeouts": [row["id"] for row in rows if row["status"] == "timeout"],
        "methods": dict(Counter(row["method"] for row in ok)),
        "seconds_per_page": round(
            sum(row["seconds"] for row in ok) / max(sum(row["pages"] for row in ok), 1), 3
        ),
        "split": args.split,
        "headings": summary(scored),
        "headings_by_split": {
            name: summary([row for row in scored if row["split"] == name])
            for name in sorted({row["split"] for row in scored})
        },
        "unscored_includepdf": sum(1 for row in rows if row.get("truth_incomplete")),
        "headings_by_method": {
            method: summary([row for row in scored if row["method"] == method])
            for method in sorted({row["method"] for row in scored})
        },
        "headings_by_set": {
            name: summary([row for row in scored if row["set"] == name])
            for name in sorted({row["set"] for row in scored})
        },
        "poppler_agreement": {
            "ours_in_poppler_mean": mean([item["ours_in_poppler"] for item in agreement]),
            "poppler_in_ours_mean": mean([item["poppler_in_ours"] for item in agreement]),
        },
        "rows": rows,
    }
    print(json.dumps({key: value for key, value in report.items() if key != "rows"}, indent=1))
    write(args.output or f"arxiv-{args.split}", report)


# -- robustness and fuzzing -------------------------------------------------


def mutate(data: bytes, rng: random.Random) -> bytes:
    """One seeded corruption of a PDF, of the kinds damaged files show."""
    buffer = bytearray(data)
    kind = rng.choice(("flip", "truncate", "splice", "zero", "length"))
    if kind == "flip":
        for _ in range(rng.randint(1, 64)):
            buffer[rng.randrange(len(buffer))] = rng.randrange(256)
    elif kind == "truncate":
        del buffer[rng.randrange(1, len(buffer)) :]
    elif kind == "splice":
        start = rng.randrange(len(buffer))
        chunk = buffer[start : start + rng.randint(1, 4096)]
        at = rng.randrange(len(buffer))
        buffer[at:at] = chunk * rng.randint(1, 8)
    elif kind == "zero":
        start = rng.randrange(len(buffer))
        buffer[start : start + rng.randint(1, 4096)] = bytes(min(4096, len(buffer) - start))
    else:  # an absurd stream length or object count
        text = bytes(buffer)
        spots = [match.start(1) for match in re.finditer(rb"/(?:Length|Count|Size) (\d+)", text)]
        if spots:
            at = rng.choice(spots)
            end = at + len(re.match(rb"\d+", text[at:]).group(0))  # type: ignore[union-attr]
            buffer[at:end] = rng.choice((b"999999999", b"0", b"-1", b"2147483648"))
    return bytes(buffer)


def probe(name: str, data: bytes, limits: Limits) -> dict[str, Any]:
    """Reads one document through the product path: PdfSource under limits.

    Returns the outcome; ``bug`` when an exception escaped that was not a
    FetchError (the build would have died), ``hang`` when the call outlived
    the time limit by more than the kill grace period.
    """
    fetched = Fetched(name, "", "application/pdf", data=data)
    started = time.monotonic()
    row: dict[str, Any] = {"file": name}
    try:
        sections = PdfSource(fetched, limits=limits).sections()
        row.update(status="ok", detail=str(len(sections)))
    except FetchError as error:
        row.update(status=error.reason, detail=str(error).replace(name + ": ", "")[:200])
    except Exception as error:  # noqa: BLE001 - this is what the probe looks for
        row.update(status="bug", detail=f"{type(error).__name__}: {error}"[:300])
    row["seconds"] = round(time.monotonic() - started, 2)
    if limits.timeout and row["seconds"] > limits.timeout + GRACE + 10:
        row["status"] = "hang"
    return row


def run_probes(
    items: list[tuple[str, bytes]], limits: Limits, workers: int
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(probe, name, data, limits) for name, data in items]
        for done, future in enumerate(as_completed(futures), 1):
            rows.append(future.result())
            if done % 200 == 0:
                print(f"{done}/{len(items)}", flush=True)
    rows.sort(key=lambda row: str(row["file"]))
    return rows


def outcome_report(rows: list[dict[str, Any]], limits: Limits) -> dict[str, Any]:
    status = Counter(row["status"] for row in rows)
    seconds = sorted(row["seconds"] for row in rows)
    return {
        "reader": reader_fingerprint(),
        "platform": sys.platform,
        "limits": {"timeout": limits.timeout, "memory": limits.memory},
        "files": len(rows),
        "status": dict(sorted(status.items())),
        "failures": status["bug"] + status["hang"],
        "seconds": {
            "median": seconds[len(seconds) // 2] if seconds else 0,
            "max": seconds[-1] if seconds else 0,
        },
        "rows": rows,
    }


def evaluate_robustness(args: argparse.Namespace) -> None:
    files = sorted(PDFJS.glob("*.pdf"))[: args.limit or None]
    limits = Limits(args.timeout, args.memory)
    rows = run_probes([(pdf.name, pdf.read_bytes()) for pdf in files], limits, args.workers)
    report = outcome_report(rows, limits)
    print(json.dumps({key: value for key, value in report.items() if key != "rows"}, indent=1))
    write("robustness", report)


def evaluate_fuzz(args: argparse.Namespace) -> None:
    files = sorted(PDFJS.glob("*.pdf"))
    rng = random.Random(args.seed)
    items = []
    for number in range(args.count):
        pdf = rng.choice(files)
        items.append((f"{pdf.stem}~{number}.pdf", mutate(pdf.read_bytes(), rng)))
    limits = Limits(args.timeout, args.memory)
    report = outcome_report(run_probes(items, limits, args.workers), limits)
    report["seed"] = args.seed
    print(json.dumps({key: value for key, value in report.items() if key != "rows"}, indent=1))
    write("fuzz", report)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="mode", required=True)
    pyguide = commands.add_parser("pyguide")
    pyguide.add_argument(
        "--ocr",
        metavar="MODEL",
        help="scan the variants to images and read them with this vision model (costs money)",
    )
    pyguide.set_defaults(run=evaluate_pyguide)
    arxiv = commands.add_parser("arxiv")
    arxiv.add_argument("--limit", type=int, default=0)
    arxiv.add_argument("--workers", type=int, default=8)
    arxiv.add_argument("--split", choices=("dev", "test", "all"), default="dev")
    arxiv.add_argument("--timeout", type=float, default=180.0)
    arxiv.add_argument(
        "--in-process",
        action="store_true",
        help="parse in the worker with a SIGALRM limit, to measure what isolation costs",
    )
    arxiv.add_argument("--output", help="result name (default: arxiv-SPLIT)")
    arxiv.set_defaults(run=evaluate_arxiv)
    robust = commands.add_parser("robustness")
    robust.add_argument("--limit", type=int, default=0)
    fuzz = commands.add_parser("fuzz")
    fuzz.add_argument("--count", type=int, default=2000)
    fuzz.add_argument("--seed", type=int, default=20261209)
    for command in (robust, fuzz):
        command.add_argument("--workers", type=int, default=8)
        command.add_argument("--timeout", type=float, default=60.0)
        command.add_argument("--memory", type=int, default=2048, help="MiB (Linux only)")
    robust.set_defaults(run=evaluate_robustness)
    fuzz.set_defaults(run=evaluate_fuzz)
    args = parser.parse_args()
    args.run(args)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
