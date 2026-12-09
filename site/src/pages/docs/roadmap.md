---
layout: ../../layouts/DocsLayout.astro
---

# Roadmap

## Done

### v0.3.0: more sources, safe on untrusted input

- PDF documents, folders and globs, S3, Google Cloud Storage, and Azure
  buckets, and database schemas, compiled into one bundle with a manifest
  so updates read only what changed.
- OCR of scanned PDFs through a vision model (`--ocr`), with a page budget
  and a cache.
- Worker-process parsing with time and memory limits, a reason code for
  every skipped document, `--strict`, and a JSON build report.
- Atomic writes, checked by killing real builds at random moments.

### v0.2.0: OKF v0.3 compiler and linter

- Compiler (`build`, `update`) with deterministic sectioning, heading-path
  concept ids, `sources`, `generated`, and quote-checked verification.
- Merge on update: unchanged sections are left alone, hand edits become
  conflicts, removed sections are deprecated, unknown keys are kept.
- Linter (`lint`) with upstream-compatible finding codes, clause ids, and
  text, JSON, and SARIF output.
- Curation commands: `status`, `verify`, `deprecate`, `migrate`.
- Offline verbatim extractor and a replayable draft cache.
- GitHub Action and pre-commit hooks.
- Conformance tests per spec clause, a differential test against upstream
  `validate.py`, property tests, and a history replay.

### v0.1.0

- First release: OKF v0.1 bundles from a single LLM pass. Replaced by v0.2.0.

## Next

- **Measured OCR accuracy.** OCR is tested offline against a fake vision
  model, but its accuracy on real scans has not been measured
  (`scripts/evaluate_pdf.py pyguide --ocr MODEL` does it; it calls a paid
  model).
- **Google Cloud Storage and Azure, tested against the real services.** Both
  go through the same fsspec code as S3, which is tested against moto and a
  real S3-compatible server, but neither has been run against its real
  service. They are experimental until it has.
- **Memory limits outside Linux.** `--doc-memory` uses `RLIMIT_AS`, which
  macOS does not enforce and Windows does not have; there, only the time
  limit applies.
- **More of each PDF.** Filled-in AcroForm field text, tables as structured
  data, and headings for PDFs with no outline and uniform fonts (F1 0.65 to
  0.68 on such arXiv papers, against 0.85 with an outline).
- **Database usage history** for databases other than PostgreSQL.
- **More providers, tested.** Any litellm model id works today, but only the
  Anthropic default and the offline extractor are exercised in the evaluation.
  Add recorded evaluations for other providers and local models.
- **Typed relations.** OKF v0.3 defers typed relationships between concepts
  (§12.2). Experiment with them under `x-knowledge-*` extension keys and
  follow the spec if it adds them.
- **Attestation executor.** `knowledge` lints Attested Computation concepts
  (§10) but does not run them. A runtime that executes a computation and
  records an attester event is future work.

## Later

- v1.0: a stable public API under semantic versioning, after the OKF spec
  itself reaches 1.0.
