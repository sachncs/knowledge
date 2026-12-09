# Roadmap

## Done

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

These were deliberately left out of v0.2.0 (see ADR-003).

- **Unreleased: PDF, folders, buckets, databases.** Done; see the
  changelog. OCR has offline tests but no measured accuracy yet
  (`scripts/evaluate_pdf.py pyguide --ocr MODEL`). Still open: filled-in AcroForm field
  text, tables as structured data, and usage history for databases other
  than PostgreSQL.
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
