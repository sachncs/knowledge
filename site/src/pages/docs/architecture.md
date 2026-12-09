---
layout: ../../layouts/DocsLayout.astro
---

# Architecture

`knowledge` is a compiler, a linter, and a small set of curation operations
over one bundle model. The design decision is recorded in
[ADR-003](/knowledge/docs/decisions/0003-okf-v0-3-compiler-and-linter/).

## Modules

```text
knowledge.cli        argparse commands (build, update, lint, status, verify, deprecate, migrate)
knowledge.sdk        Knowledge: the same operations as Python methods
   |
   +-- knowledge.compiler   Outline, Compiler, Change classes (plan / apply)
   |      |
   |      +-- knowledge.corpus    Corpus (file, folder, glob, bucket, database), Manifest
   |      +-- knowledge.sources   Fetcher, Source (Markdown, HTML), Section
   |      +-- knowledge.pdf       PdfSource (outline, typography, page anchors)
   |      +-- knowledge.ocr       Ocr, VisionTranscriber, CachedTranscriber
   |      +-- knowledge.stores    ObjectStore (s3://, gs://, az:// through fsspec)
   |      +-- knowledge.database  DatabaseSource (SQLAlchemy inspector)
   |      +-- knowledge.isolate   Limits, worker-process pool for untrusted parsing
   |      +-- knowledge.extract   Extractor, VerbatimExtractor, LlmExtractor,
   |                              CachedExtractor, QuoteCheck
   +-- knowledge.curate     Curator (verify, deprecate, purge, status), Migrator
   +-- knowledge.report     the --report JSON and its schema
   |
   +-- knowledge.okf        the OKF v0.3 model, used by everything above
          document.py   lossless frontmatter + body (ruamel.yaml, YAML 1.2)
          files.py      BundleFile kinds: Concept, AttestedComputation,
                        RootIndex, IndexFile, LogFile, Asset; each checks itself
          bundle.py     Bundle: file discovery, link and path resolution
          values.py     Actor, Timestamp, Status, TrustTier, Verification
          lint.py       Linter, Report, text / JSON / SARIF reporters
          findings.py   Finding, Severity
```

The CLI and the SDK are thin. All behavior lives in `compiler`, `curate`, and
`okf`.

## Build pipeline

```text
SOURCE --Corpus.open--> members (one per document; prefix, etag)
     --Fetcher / ObjectStore--> Fetched --Source.open--> sections()
     --Outline.plan--> planned concepts (id, merged section)
     --Compiler.plan--> one Change per concept (compares with the bundle on disk)
     --Compiler.apply--> drafts (CachedExtractor, in parallel) -> files
                         -> index.md files regenerated, log.md appended
```

1. **Open.** `Corpus.open` turns the source into members: one document, the
   files of a folder or glob, the objects under a bucket prefix, or one
   database. Each member gets a prefix (its bundle directory). The manifest
   from the last build says which members are unchanged (same digest or
   ETag, same reader); those are not fetched or parsed again.
2. **Fetch.** `Fetcher` reads a file, or an HTTP(S) URL with retries on
   network errors, 429, and 5xx (exponential backoff), a timeout, and a size
   limit; `ObjectStore` reads bucket objects.
3. **Section.** `MarkdownSource` (markdown-it), `HtmlSource` (lxml),
   `PdfSource` (pdfminer.six and pypdf), or `DatabaseSource` (SQLAlchemy)
   yields `Section` objects: heading path, level, text, anchors, and a digest
   of the normalized path and text. PDFs are parsed in a worker process
   (`knowledge.isolate`) with a time and memory limit; a document that fails
   to read raises `FetchError` with a reason code, and the compiler records
   it as skipped and keeps its earlier concepts.
4. **Outline.** `Outline(depth)` groups sections into planned concepts and
   derives ids from heading slugs.
5. **Plan.** `Compiler.plan` loads concepts on disk that carry
   `x-knowledge-provenance` and returns an `Added`, `Unchanged`,
   `Regenerated`, `Conflict`, or `Retired` change for each. A pass over the
   retired concepts links them to new ones with the same or near-identical
   text (`superseded_by`).
   Planning never calls the extractor; `update --check` stops here.
6. **Apply.** Changes that need a draft (`Added`, `Regenerated`) are drafted
   concurrently (`--workers`). Each change then applies itself. `Conflict`
   and `Unchanged` write nothing.
7. **Indexes, log, manifest.** Every `index.md` is regenerated. Root
   metadata keys are added only when absent. Changes are appended to the
   root `log.md` under the build date. The manifest is written last.

A file is written only if its text changed, which is why an unchanged rebuild
reports `0 file(s) written`.

### Interrupted builds

Every file is written atomically: to `.NAME.PID.THREAD.tmp`, flushed to disk,
then renamed over the target, so a file is either old or new, never half
written. The log is written before the concepts it lists (its entries are
idempotent per day), and the manifest after everything else. A build killed
at any moment therefore leaves a bundle the next build finishes, producing
the same bytes as an uninterrupted build; leftover temporary files are
removed at the start of the next build. `scripts/fault_inject.py` checks
this by killing real builds with SIGKILL at random moments and comparing the
recovered bundle with a clean one, including through the upstream
`okf-consume` scanner.

The merge policy is the set of `Change` classes. To change what happens in a
situation, change the class that `Compiler.compare` returns for it.

## Extraction and the quote check

An `Extractor` turns a section into a `Draft`: `description`, `type`, `tags`,
`body`, and `claims` (statement plus verbatim quote).

- `VerbatimExtractor` copies the section. Each paragraph is a claim that
  quotes itself. Its `generated.by` is `knowledge/<version>`.
- `LlmExtractor` sends one prompt per section through litellm and parses a
  JSON reply, retrying once on unusable output. Its `generated.by` is
  `knowledge/<version>+<model>`.
- `CachedExtractor` wraps either one and stores drafts by
  `sha256(fingerprint, section digest)`.

`QuoteCheck` is independent of the extractor. It normalizes the section and
each quote and checks containment. Only if every quote is found does the
compiler add a `process:knowledge-quotecheck` event. The extractor never
writes `verified` itself.

## Bundle model

`knowledge.okf` is shared by the compiler, the linter, and curation:

- `Document` keeps the original frontmatter text and edits it through a
  round-trip YAML parser, so unknown keys, key order, comments, and untouched
  values survive a save. Duplicate keys and non-mapping frontmatter are
  detected and reported, not silently fixed.
- Each `BundleFile` subclass knows its own checks (`check(now)`), so the
  linter is a loop plus two bundle-wide checks (root index presence and case
  collisions).
- `Bundle` resolves links and path fields both relative to the file and from
  the bundle root, as §6 requires.

## Curation

`Curator` changes only lifecycle and trust fields: `verify` appends to
`verified`, `deprecate` sets `status` and `superseded_by`. It never touches
the body or `generated`, so a human verification stays current until the
content is regenerated.

`Migrator` upgrades 0.1 bundles: it sets `okf_version` on the root index and
strips frontmatter from subdirectory indexes. It does not touch concepts.

## Testing

| Layer | How |
|---|---|
| Spec clauses | `spec/clauses.yaml` lists each normative clause. Tests in `tests/conformance/` are marked with the clause they prove; a coverage test fails on an in-scope clause with no test. |
| Linter vs upstream | `tests/differential/` runs the upstream `validate.py` (vendored from the pinned spec commit) and `knowledge lint` on the upstream example bundles and on single-mutation copies, and compares `(path, code)` multisets. |
| Frontmatter and trust | `tests/property/` uses Hypothesis for round-trip and trust-tier invariants. |
| Updates over real history | `scripts/replay_history.py` replays recent commits of the Google Python Style Guide through `update` and checks each step against an independent diff of the outline, lint, idempotence, and a fresh build. |
| Unit and CLI | `tests/test_*.py`. |
| Real servers | Store tests run against moto and, when `KNOWLEDGE_TEST_S3_URL` is set, a real S3-compatible server (SeaweedFS in CI); database tests use SQLite, a throwaway PostgreSQL, and MySQL when `KNOWLEDGE_TEST_MYSQL_URL` is set. |
| Hostile input | `tests/test_pdf_fuzz.py` (Hypothesis) damages PDFs and checks every failure is a `FetchError` with a known reason within the time limit; `scripts/evaluate_pdf.py robustness` and `fuzz` run the same check over the pdf.js corpus and 2,000 mutants. |
| Crash safety | `tests/test_crash_safety.py` and `scripts/fault_inject.py`. |
| Docs | Every tutorial command and its output run in CI (`scripts/run_tutorials.py`); reference tables are generated from the code (`scripts/gen_reference.py --check`). |
| Packaging | CI installs the built wheel alone with each extra, at the newest and the lowest allowed dependency versions, and smoke-tests it (`scripts/smoke_install.py`); `pip-audit` checks each set. |

Extraction quality is measured separately; see
[Benchmark](/knowledge/docs/benchmark/).

## Concurrency

Model calls and OCR calls run in a thread pool of `--workers` threads. PDF
parsing runs in a pool of worker processes (`python -m knowledge.isolate`),
recycled after 100 documents and replaced after a timeout, memory error, or
crash. Everything else is single-threaded. Two processes writing the same
bundle at once are not supported.
