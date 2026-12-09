"""Downloads the PDF evaluation corpus: arXiv papers with their LaTeX source.

Each paper comes as a PDF plus the e-print (LaTeX) it was built from. The
``\\section`` commands in the LaTeX are the ground truth for the headings a
PDF reader should find, so the corpus needs no hand labelling.

Only papers under CC BY 4.0, CC BY-SA 4.0, or CC0 are selected, so samples
may be redistributed. Papers are drawn evenly from several arXiv archives to
vary layout (math, physics, biology, economics, computer science).

The selection is recorded in ``eval/corpus.manifest.json`` (committed). When
that file exists, the script downloads exactly the papers it lists, so the
corpus is reproducible; pass ``--reselect`` to draw a new one. Downloads go
to ``eval/corpus/`` (not committed), are resumable, and are checked against
the manifest's sha256 when it has one.

arXiv asks automated clients to wait 3 seconds between requests; this script
does. A full run of 1000 papers takes about two hours.

Usage:
    python -I scripts/download_corpus.py [--per-set 125] [--reselect]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
import urllib.error
import xml.etree.ElementTree as ET
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent.parent
MANIFEST = ROOT / "eval" / "corpus.manifest.json"
CORPUS = ROOT / "eval" / "corpus"

OAI = "https://oaipmh.arxiv.org/oai"
EXPORT = "https://export.arxiv.org"
AGENT = "knowledge-corpus-fetch/1.0"
DELAY = 3.0
MAX_BYTES = 60 * 1024 * 1024

SETS = ("cs", "math", "physics", "q-bio", "q-fin", "stat", "eess", "econ")
LICENSES = {
    "http://creativecommons.org/licenses/by/4.0/": "CC-BY-4.0",
    "http://creativecommons.org/licenses/by-sa/4.0/": "CC-BY-SA-4.0",
    "http://creativecommons.org/publicdomain/zero/1.0/": "CC0-1.0",
}
NS = {"oai": "http://www.openarchives.org/OAI/2.0/", "ax": "http://arxiv.org/OAI/arXiv/"}


class Client:
    """HTTP GET with a fixed delay between requests and simple retries."""

    def __init__(self, delay: float = DELAY) -> None:
        self.delay = delay
        self.last = 0.0

    def get(self, url: str, attempts: int = 4) -> bytes:
        for attempt in range(attempts):
            wait = self.last + self.delay - time.monotonic()
            if wait > 0:
                time.sleep(wait)
            self.last = time.monotonic()
            try:
                with urlopen(Request(url, headers={"User-Agent": AGENT}), timeout=120) as response:
                    data: bytes = response.read(MAX_BYTES + 1)
                if len(data) > MAX_BYTES:
                    raise ValueError(f"over {MAX_BYTES} bytes: {url}")
                return data
            except urllib.error.HTTPError as error:
                if error.code in (429, 503):
                    retry = error.headers.get("Retry-After", "")
                    time.sleep(int(retry) if retry.isdigit() else 30 * (attempt + 1))
                    continue
                if 400 <= error.code < 500:
                    raise
            except (urllib.error.URLError, TimeoutError, ConnectionError):
                pass
            time.sleep(10 * (attempt + 1))
        raise RuntimeError(f"giving up on {url}")


def select(client: Client, per_set: int, since: str) -> list[dict[str, object]]:
    """Lists recent papers per archive and keeps the openly licensed ones."""
    chosen: dict[str, dict[str, object]] = {}
    for spec in SETS:
        found = 0
        url = f"{OAI}?verb=ListRecords&metadataPrefix=arXiv&set={spec}&from={since}"
        while url and found < per_set:
            root = ET.fromstring(client.get(url))
            for record in root.iterfind(".//oai:record", NS):
                meta = record.find(".//ax:arXiv", NS)
                if meta is None:
                    continue
                license_url = (meta.findtext("ax:license", "", NS) or "").strip()
                paper = (meta.findtext("ax:id", "", NS) or "").strip()
                if license_url not in LICENSES or not paper or paper in chosen:
                    continue
                chosen[paper] = {
                    "id": paper,
                    "set": spec,
                    "license": LICENSES[license_url],
                    "title": " ".join((meta.findtext("ax:title", "", NS) or "").split()),
                    "categories": (meta.findtext("ax:categories", "", NS) or "").split(),
                }
                found += 1
                if found >= per_set:
                    break
            token = root.findtext(".//oai:resumptionToken", "", NS)
            url = f"{OAI}?verb=ListRecords&resumptionToken={token}" if token else ""
        print(f"selected {found} from {spec}", flush=True)
    return sorted(chosen.values(), key=lambda paper: str(paper["id"]))


def filename(paper: str) -> str:
    """A flat, safe file stem for an arXiv id (old ids contain a slash)."""
    return paper.replace("/", "_")


def fetch(client: Client, paper: dict[str, object]) -> bool:
    """Downloads one paper's PDF and e-print, verifying or recording sha256."""
    stem = filename(str(paper["id"]))
    ok = True
    for kind, url, suffix in (
        ("pdf", f"{EXPORT}/pdf/{paper['id']}", ".pdf"),
        ("src", f"{EXPORT}/e-print/{paper['id']}", ".src"),
    ):
        target = CORPUS / kind / f"{stem}{suffix}"
        expected = paper.get(f"{kind}_sha256")
        if target.exists():
            digest = hashlib.sha256(target.read_bytes()).hexdigest()
            if expected in (None, digest):
                paper[f"{kind}_sha256"] = digest
                continue
        try:
            data = client.get(url)
        except Exception as error:  # noqa: BLE001 - recorded and reported, run continues
            print(f"failed {paper['id']} {kind}: {error}", file=sys.stderr, flush=True)
            paper[f"{kind}_error"] = str(error)
            ok = False
            continue
        if kind == "pdf" and not data.startswith(b"%PDF"):
            paper["pdf_error"] = "not a PDF"
            ok = False
            continue
        digest = hashlib.sha256(data).hexdigest()
        if expected not in (None, digest):
            print(f"changed upstream: {paper['id']} {kind}", file=sys.stderr, flush=True)
        target.parent.mkdir(parents=True, exist_ok=True)
        # Write then rename, so a reader never sees a half-written file.
        partial = target.with_name(target.name + ".part")
        partial.write_bytes(data)
        partial.replace(target)
        paper[f"{kind}_sha256"] = digest
        paper.pop(f"{kind}_error", None)
    return ok


def save(papers: list[dict[str, object]]) -> None:
    MANIFEST.write_text(json.dumps({"source": "arXiv", "papers": papers}, indent=1) + "\n")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--per-set", type=int, default=125, help="papers per arXiv archive")
    parser.add_argument("--since", default="2025-01-01", help="OAI datestamp lower bound")
    parser.add_argument("--reselect", action="store_true", help="draw a new selection")
    args = parser.parse_args()
    client = Client()
    if MANIFEST.exists() and not args.reselect:
        papers: list[dict[str, object]] = json.loads(MANIFEST.read_text())["papers"]
    else:
        papers = select(client, args.per_set, args.since)
        save(papers)
    failures = 0
    for number, paper in enumerate(papers, 1):
        failures += not fetch(client, paper)
        if number % 25 == 0:
            save(papers)
            print(f"{number}/{len(papers)} papers, {failures} failed", flush=True)
    save(papers)
    print(f"done: {len(papers)} papers, {failures} failed", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
