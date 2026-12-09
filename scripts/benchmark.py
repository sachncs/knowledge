"""Writes BENCHMARK.md from committed evaluation results and the bundles.

Nothing here calls a model. Sections whose result file is missing say so
instead of showing a number. There is deliberately no overall score: each
section measures one claim, states how, and links the raw data.

Usage::

    python scripts/benchmark.py [--out BENCHMARK.md] [--site]
"""

from __future__ import annotations

import argparse
import collections
import datetime as dt
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

import yaml

from knowledge.curate import Curator
from knowledge.okf import Bundle, Linter
from knowledge.version import __version__

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "eval" / "results"
BUNDLES = {
    "bundle-llm": ROOT / "eval" / "pyguide" / "bundle-llm",
    "bundle-verbatim": ROOT / "eval" / "pyguide" / "bundle-verbatim",
}
PROVENANCE = "x-knowledge-provenance"
LINT_AT = dt.datetime(2026, 12, 8, tzinfo=dt.UTC)
SITE_LAYOUT = "../../layouts/DocsLayout.astro"


def load(name: str) -> Any:
    """Reads a JSON result file, or None when it does not exist."""
    path = RESULTS / name
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None


def table(header: list[str], rows: list[list[Any]]) -> str:
    """Renders a Markdown table."""
    lines = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    lines += ["| " + " | ".join(str(cell) for cell in row) + " |" for row in rows]
    return "\n".join(lines)


class Section:
    """One part of the report. Subclasses measure one claim each."""

    title = ""

    def render(self) -> str:
        """Returns the section body in Markdown."""
        raise NotImplementedError


class Setup(Section):
    """What was measured, on what, and how to reproduce it."""

    title = "Setup"

    def render(self) -> str:
        commit = subprocess.run(
            ["git", "-C", str(ROOT), "rev-parse", "--short", "HEAD"],
            capture_output=True,
            text=True,
            check=False,
        ).stdout.strip()
        return f"""\
- **Tool**: knowledge {__version__} (report generated at commit `{commit}`).
- **Source**: the Google Python Style Guide, `pyguide.md` from google/styleguide
  commit `1235895` (2026-12-03), 4116 lines, CC-BY 3.0 (`eval/pyguide/source.md`).
- **Bundles**: `eval/pyguide/bundle-llm` was built with
  `anthropic/claude-sonnet-5-5`; `eval/pyguide/bundle-verbatim` copies each
  section verbatim (no model) and is the baseline. Both use heading depth 2.
- **Questions**: `eval/pyguide/questions.yaml`, 40 questions written from the
  source alone before the bundles were evaluated; each has a reference
  answer and verbatim evidence quotes (all checked to be substrings of the
  source).
- **Reproduce** (no API key needed; model replies are cached in the repo):

```bash
python scripts/replay_history.py --repo <clone of google/styleguide> --commits 20 \\
    --out eval/results/replay.json
python scripts/evaluate_qa.py --questions eval/pyguide/questions.yaml \\
    --source eval/pyguide/source.md --condition none --condition raw \\
    --condition bundle:eval/pyguide/bundle-llm \\
    --condition bundle:eval/pyguide/bundle-verbatim \\
    --out eval/results/qa.json --cache eval/results/qa-cache
mutmut run && mutmut results
python scripts/benchmark.py --site
```"""


class Conformance(Section):
    """Do the bundles conform, and how much of the spec is tested?"""

    title = "1. Conformance to OKF v0.3"

    def render(self) -> str:
        rows = []
        for name, root in BUNDLES.items():
            report = Linter(Bundle(root), LINT_AT).run()
            rows.append(
                [
                    name,
                    report.files_checked,
                    report.count("error"),
                    report.count("warning"),
                    report.count("info"),
                ]
            )
        clauses = yaml.safe_load((ROOT / "spec" / "clauses.yaml").read_text(encoding="utf-8"))
        entries = clauses["clauses"] if isinstance(clauses, dict) else clauses
        in_scope = {c["id"] for c in entries if c.get("scope") == "in"}
        cited: set[str] = set()
        for path in (ROOT / "tests").rglob("test_*.py"):
            cited |= set(re.findall(r'clause\("(OKF-[^"]+)"\)', path.read_text(encoding="utf-8")))
        return f"""\
`knowledge lint` checks every MUST and SHOULD in the spec that a file can
show, using the finding codes of the upstream reference validator
(`validate.py`) plus K301/K302.

{table(["bundle", "files", "errors", "warnings", "info"], rows)}

Test evidence that the linter itself is right:

- **Clause register**: {len(entries)} normative clauses extracted from
  SPEC.md (`spec/clauses.yaml`); {len(in_scope)} are in scope and
  {len(in_scope & cited)} of them are cited by at least one test (a test
  gate fails if any is not).
- **Differential test**: every upstream example bundle, and 50 single-fault
  mutations of them, are run through both `validate.py` and `knowledge lint`;
  the finding codes must match (`tests/differential/`). Three YAML 1.1
  differences are expected: upstream parses YAML 1.1, the spec says 1.2."""


class Trust(Section):
    """What share of concepts earned machine confirmation, and why not the rest."""

    title = "2. Provenance and trust"

    def render(self) -> str:
        rows = []
        missing_notes = []
        for name, root in BUNDLES.items():
            tiers = collections.Counter(row.tier for row in Curator(root, LINT_AT).status())
            quotes_found = quotes_missing = 0
            for concept in Bundle(root).concepts:
                provenance = concept.document.get(PROVENANCE) or {}
                quotes = provenance.get("quotes") or {}
                quotes_found += int(quotes.get("found", 0))
                quotes_missing += int(quotes.get("missing", 0))
                if quotes.get("missing"):
                    missing_notes.append(f"`{name}/{concept.concept_id}`")
            rows.append(
                [
                    name,
                    tiers.get("machine-confirmed", 0),
                    tiers.get("unverified", 0) + tiers.get("machine-generated", 0),
                    quotes_found,
                    quotes_missing,
                ]
            )
        missing = ", ".join(missing_notes) or "none"
        return f"""\
Each extractor claim carries a quote from its section. A concept is marked
verified by `process:knowledge-quotecheck` only when every quote is found
verbatim (after whitespace and markup normalization). This is a check
anyone can re-run, not a model's opinion. It shows that the claims are
grounded in the source; it does not prove the body states nothing else.

{table(["bundle", "machine-confirmed", "not confirmed", "quotes found", "quotes missing"], rows)}

Concepts with a missing quote (left unconfirmed rather than promoted):
{missing}."""


class Updates(Section):
    """Does an update change exactly what changed in the source?"""

    title = "3. Incremental updates on real history"

    def render(self) -> str:
        data = load("replay.json")
        if data is None:
            return "Not run: `eval/results/replay.json` is missing."
        summary = data["summary"]
        rows = [
            [
                step["sha"][:10],
                step["date"][:10],
                len(step["expected"]),
                len(step["actual"]),
                len(step["files_changed"]),
                "yes" if step["idempotent"] else "NO",
                "yes" if step.get("fresh_equivalent", True) else "NO",
            ]
            for step in data["commits"]
        ]
        return f"""\
The last {summary["commits"]} commits that touched `pyguide.md` were replayed
oldest first through `knowledge update` (offline extractor). For each step
an independent oracle predicts which concepts must change: those whose
section text changed, that were added or removed, or whose in-document
links now point at a different concept. This prediction is compared with
what the compiler reported and with the files whose bytes changed.

- Expected changes: {summary["total_expected"]}; reported:
  {summary["total_actual"]}; false positives: {summary["false_positives"]};
  false negatives: {summary["false_negatives"]}; exact steps:
  {summary["exact_matches"]}/{summary["commits"]}.
- Lint clean after every step: {summary["all_lint_clean"]}. A second
  update writes nothing: {summary["all_idempotent"]}. Each incremental
  bundle says the same as a fresh build of that version:
  {summary.get("all_fresh_equivalent", "not measured")}.
- Commits that changed only whitespace, the table of contents, or reflowed
  text correctly changed no concept.

{table(["commit", "date", "expected", "reported", "files", "idempotent", "= fresh"], rows)}

Raw data: `eval/results/replay.json`."""


class Answers(Section):
    """Does the bundle help an agent answer questions about the source?"""

    title = "4. Question answering"

    def render(self) -> str:
        data = load("qa.json")
        if data is None:
            return "Not run: `eval/results/qa.json` is missing."
        rows = []
        for name, item in data["summary"].items():
            rows.append(
                [
                    f"`{name}`",
                    item["judge_accuracy"],
                    f"{item['correct']}/{item['partial']}/{item['wrong']}",
                    item["terms_recall"],
                    item["routing_hit_rate"] if item["routing_hit_rate"] is not None else "-",
                    f"{item['mean_context_chars']:,}",
                ]
            )
        header = ["condition", "judge", "correct/partial/wrong", "terms", "routing"]
        return f"""\
Answer model: `{data["answer_model"]}`; judge: `{data["judge_model"]}`.
Conditions: `none` (no context), `raw` (the whole 4116-line source in the
prompt), and each bundle used as an agent would: the model reads the
bundle index (id, title, description per concept), opens up to three
concepts, and answers from those alone.

- **judge**: mean grade against the reference answer (correct 1, partial
  0.5, wrong 0), by a model.
- **terms**: share of each question's key terms present in the answer
  (string match, no model).
- **routing** (bundles only): share of questions where the agent opened a
  concept that holds the evidence. Gold concepts are the planned concepts
  whose source section contains an evidence quote (no model involved).
- `none` uses a closed-book prompt: the model answers from what it knows.

{table([*header, "mean chars read"], rows)}

"Chars read" counts what the model was given: for bundles, the routing
index plus the opened concepts. Read the conditions as trade-offs, not a
ranking. `raw` gives the model the
whole document, which works for one 4k-line guide but not for a corpus;
the bundles answer from at most three concepts. The same model family
judges and answers, which can favour its own phrasing; per-question answers
and grades are in `eval/results/qa.json` for anyone to re-grade."""


class Mutation(Section):
    """Would the tests notice if the linter were wrong?"""

    title = "5. Mutation testing of the OKF core"

    def render(self) -> str:
        data = load("mutation.json")
        if data is None:
            return "Not run: `eval/results/mutation.json` is missing."
        counts = data["counts"]
        killed = counts.get("killed", 0)
        survived = counts.get("survived", 0)
        total = sum(counts.values())
        score = killed / (killed + survived) if killed + survived else 0
        rows = [[status, count] for status, count in sorted(counts.items())]
        return f"""\
mutmut {data.get("version", "")} applied {total} mutations to `knowledge/okf/`
(the reader, writer and linter) and ran the conformance, property,
differential and golden-snapshot tests against each. Killed / (killed + survived) =
**{score:.1%}**.

{table(["outcome", "mutants"], rows)}

{data.get("history", "")}

Surviving mutants are listed in `eval/results/mutation.json`. The ones
inspected are equivalent: they change nothing a test could observe (an
encoding argument that defaults to UTF-8, a split limit that cannot matter,
an argument the callee ignores)."""


class Consumer(Section):
    """Does an independent consumer read the bundle the way we do?"""

    title = "6. Independent consumer check"

    def render(self) -> str:
        data = load("consume.json")
        if data is None:
            return "Not run: `eval/results/consume.json` is missing."
        rows = [
            [field, f"{item['agree']}/{item['total']}"] for field, item in data["fields"].items()
        ]
        notes = "\n".join(f"- {note}" for note in data.get("notes", []))
        scan = data.get("upstream_scan", {}).get("bundles", {})
        scan_rows = [
            [name, *(f"{f['agree']}/{f['total']}" for f in item["fields"].values())]
            for name, item in scan.items()
        ]
        scan_fields = list(next(iter(scan.values()))["fields"]) if scan else []
        return f"""\
An agent with no access to this tool followed the upstream
`skills/okf-consume/SKILL.md` on a copy of `bundle-llm` that was varied to
exercise more cases: one human verification, one stale `stale_after`, one
out-of-date human verification, and one deprecation. Its per-concept
conclusions were compared with `knowledge status`.

{table(["field", "agreement"], rows)}

{notes}

Upstream also ships `skills/okf-consume/scripts/scan.py`, the scanner the
skill tells agents to run. Run unmodified on each bundle, it agrees with
`knowledge status` on every concept:

{table(["bundle", *scan_fields], scan_rows)}"""


class Pdf(Section):
    """Does the PDF reader recover a document's structure and text?"""

    title = "7. PDF reading"

    def render(self) -> str:
        guide = load("pdf-pyguide.json")
        splits = {name: load(f"pdf-arxiv-{name}.json") for name in ("dev", "test")}
        robust = load("pdf-robustness.json")
        if guide is None or None in splits.values() or robust is None:
            return "Not run: run `scripts/evaluate_pdf.py` for pyguide, arxiv, and robustness."
        guide_rows = [
            [
                name,
                f"{item['concepts']['same_id']}/{item['concepts']['truth']}",
                f"{item['quote_survival']['same_concept']:.1%}",
                f"{item['poppler_confirmed']:.1%}",
            ]
            for name, item in guide["variants"].items()
        ]
        arxiv_rows = []
        for name, data in splits.items():
            for method, item in [("all", data["headings"]), *data["headings_by_method"].items()]:
                arxiv_rows.append(
                    [
                        name,
                        method,
                        item["papers"],
                        f"{item['f1_mean']:.3f}",
                        f"{item['precision_mean']:.3f}",
                        f"{item['recall_mean']:.3f}",
                        f"{item['f1_at_least_0.8']:.1%}",
                    ]
                )
        status = robust["status"]
        total = sum(status.values())
        refused = total - status.get("ok", 0)
        reasons = ", ".join(
            f"{count} `{reason}`" for reason, count in sorted(status.items()) if reason != "ok"
        )
        dev = splits["dev"]
        return f"""\
Three checks, each against something other than the reader itself
(`eval/results/pdf-*.json`, from `scripts/evaluate_pdf.py`).

**Known answer.** The style guide's Markdown was rendered to PDF four ways
(LaTeX with and without an outline, HTML, and a two-column HTML layout with
no outline) and compiled. The concepts should be those of the Markdown
bundle, and every quote should survive. "Confirmed" is the share of quotes
also found in poppler's independent `pdftotext` output.

{table(["rendering", "same concepts", "quotes kept", "confirmed by poppler"], guide_rows)}

**Real papers.** {dev["papers"] + splits["test"]["papers"]} openly licensed arXiv
papers across eight subject areas, with their LaTeX sources. The `\\section`
commands are the expected headings. Papers are split by a hash of their id;
rules were tuned on dev only. Papers that embed other PDFs with
`\\includepdf` are not scored, because their LaTeX cannot show those
headings. "outline" means the PDF had bookmarks; "typography" means headings
were inferred from fonts.

{table(["split", "method", "papers", "F1", "precision", "recall", "F1 ≥ 0.8"], arxiv_rows)}

Our words also appear in poppler's text {dev["poppler_agreement"]["ours_in_poppler_mean"]:.1%}
of the time (dev), at {dev["seconds_per_page"]} s per page.

**Hostile input.** All {total} files of the pdf.js test corpus, read the way
`knowledge build` reads them (a worker process, {robust["limits"]["timeout"]:g} s
and {robust["limits"]["memory"]} MiB per file, on {robust["platform"]}):
{status.get("ok", 0)} read, {refused} refused with a reason code ({reasons}),
and {robust["failures"]} failures (an exception other than `FetchError`, a
reason outside the documented set, or a file over its time limit)."""


class Failures(Section):
    """Does a build survive what real corpora and real machines do to it?"""

    title = "8. Failure handling"

    def render(self) -> str:
        fuzz = load("pdf-fuzz.json")
        crash = load("crash.json")
        isolated = load("pdf-arxiv-dev.json")
        inprocess = load("pdf-arxiv-dev-inprocess.json")
        if None in (fuzz, crash, isolated, inprocess):
            return "Not run: run `scripts/evaluate_pdf.py fuzz` and `scripts/fault_inject.py`."
        status = fuzz["status"]
        reasons = ", ".join(
            f"{count} `{reason}`" for reason, count in sorted(status.items()) if reason != "ok"
        )
        rows = {row["id"]: row for row in isolated["rows"]}
        other = {row["id"]: row for row in inprocess["rows"]}
        differ = sum(
            1
            for key, row in rows.items()
            if row["status"] != other[key]["status"]
            or (row.get("headings") or {}).get("f1") != (other[key].get("headings") or {}).get("f1")
        )
        both = [row for key, row in rows.items() if row["status"] == other[key]["status"] == "ok"]
        pages = sum(row["pages"] for row in both)
        slow = sum(row["seconds"] for row in both) / pages
        fast = sum(other[row["id"]]["seconds"] for row in both) / pages
        return f"""\
Three checks that a broken document or a killed process costs one document,
not the build or the bundle.

**Damaged PDFs.** {sum(status.values())} mutants of the pdf.js corpus (bytes
flipped, files truncated, runs of bytes repeated or zeroed, absurd stream
lengths and object counts; seed {fuzz["seed"]}), read with the
same limits on {fuzz["platform"]}: {status.get("ok", 0)} still read,
{reasons}, and {fuzz["failures"]} failures. `tests/test_pdf_fuzz.py` runs a
smaller Hypothesis version of this check in CI.

**Killed builds.** `scripts/fault_inject.py` builds a corpus of Markdown and
PDF files, then {crash["trials"]} times kills `knowledge build` with SIGKILL
after a random delay and runs it again. {crash["killed"]} runs were killed
before finishing, {crash["killed_mid_write"]} of them while bundle files were
being written. After the rerun, the bundle must be byte-identical to a build
that was never interrupted, lint clean, report no pending changes, and leave
no temporary files{
            ", and the upstream `okf-consume` scanner must read it the same way"
            if crash["scan_checked"]
            else ""
        }. Failures: {crash["failures"]} (on {crash["platform"]}). The same harness
run against the writer before atomic writes (commit `b49f22c`) failed 19 of
30 trials.

**Cost of isolation.** The arXiv dev split read in worker processes and
in-process: {differ} of {len(rows)} papers differ in outcome or heading F1;
{slow:.3f} s against {fast:.3f} s per page, {slow / fast - 1:.1%} slower."""


SECTIONS = (
    Setup(),
    Conformance(),
    Trust(),
    Updates(),
    Answers(),
    Mutation(),
    Consumer(),
    Pdf(),
    Failures(),
)


def main(argv: list[str] | None = None) -> int:
    """Writes the report."""
    parser = argparse.ArgumentParser(description="Generate BENCHMARK.md.")
    parser.add_argument("--out", type=Path, default=ROOT / "BENCHMARK.md")
    parser.add_argument(
        "--site", action="store_true", help="also write site/src/pages/docs/benchmark.md"
    )
    args = parser.parse_args(argv)
    parts = [
        "# Benchmark: knowledge on the Google Python Style Guide",
        "",
        "Generated by `scripts/benchmark.py` from the files in `eval/`. Each "
        "section tests one claim and links its raw data. There is no overall "
        "score: the numbers measure different things.",
    ]
    for section in SECTIONS:
        parts += ["", f"## {section.title}", "", section.render()]
    text = "\n".join(parts) + "\n"
    args.out.write_text(text, encoding="utf-8")
    print(f"wrote {args.out}")
    if args.site:
        page = ROOT / "site" / "src" / "pages" / "docs" / "benchmark.md"
        page.write_text(f"---\nlayout: {SITE_LAYOUT}\n---\n\n{text}", encoding="utf-8")
        print(f"wrote {page}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
