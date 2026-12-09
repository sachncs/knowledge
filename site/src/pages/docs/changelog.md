---
layout: ../../layouts/DocsLayout.astro
---

# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

Dates are ISO 8601. Each entry references the short SHA of the originating
commit (merge commits and dependabot PRs are footnoted rather than
duplicated as features).

## [Unreleased]

## [0.3.0] - 2026-12-09

Sources beyond a single Markdown or HTML document, and the failure handling
needed to run on documents you did not write.

### Added

- PDF sources (`knowledge[pdf]`). Layout-aware reading (XY-cut reading order,
  running header and footer removal, hyphenation), headings from the outline,
  typography, or page breaks, and `#page=N` anchors. A second quote check
  against poppler's `pdftotext` records `process:knowledge-pdfcheck`.
  Provenance records the source bytes' digest and the reader version; a new
  reader on unchanged bytes is a `reread` that keeps human reviews.
  Pages drawn as a single form XObject (including pages merged in with
  `\includepdf`) are read; scanned PDFs with no text layer are refused.
- `--ocr` (SDK `ocr=True`, extra `knowledge[ocr]`): scanned PDF pages are
  rendered with pypdfium2 and transcribed to Markdown by the `--model` vision
  model through litellm; the Markdown headings become sections. Only pages
  with no text that are covered by an image are sent. Concepts from them
  record `transcribed_by`, and the reader fingerprint gains `ocr/1+<model>`.
  Transcriptions are cached by model, prompt version and page image.
- Folders and globs as sources, compiled into one bundle with a manifest at
  `.knowledge/manifest.json`. Unchanged documents are not parsed again; a
  moved document keeps its concepts and reviews (`moved`); a moved and
  edited one supersedes its old concepts. Unreadable documents are reported
  and keep their existing concepts.
- Object stores (`knowledge[s3]`, `[gcs]`, `[azure]`) through fsspec.
  Resources name the object version; unchanged objects are recognised by
  ETag without downloading. `--storage-option KEY=VALUE`.
- Database schemas (`knowledge[sql]`) through SQLAlchemy: one `Table` or
  `View` concept per table, foreign keys as links, `env:NAME` connection
  strings, no row data unless `--sample N`, confirmation against a fresh read
  of the catalog (`process:knowledge-schemacheck`), and PostgreSQL usage
  counts in `usage_count` and `usage_window`.
- Evaluation: `scripts/evaluate_pdf.py` scores PDF reading against a
  rendered-PDF oracle, 1,000 openly licensed arXiv papers with their LaTeX
  sources (dev/test split; `scripts/download_corpus.py`), and the 1,121-file
  pdf.js test corpus for robustness. Results are in BENCHMARK.md section 7.

- Containment for untrusted documents: PDFs are parsed in a pool of worker
  processes with a time limit (`--doc-timeout`, default 120 s) and, on Linux,
  a memory limit (`--doc-memory`, default 2048 MiB). A document that hangs,
  exhausts memory, or crashes its worker is skipped; the build goes on. The
  same timeout bounds database connections and statements and bucket
  requests. SDK: `Knowledge(limits=Limits(...))`; `--doc-timeout 0
  --doc-memory 0` parses in-process.
- Every skipped document has a reason code (`FetchError.reason`, one of
  `knowledge.FETCH_REASONS`: `unreadable`, `missing-extra`, `config`,
  `empty`, `too-large`, `encrypted`, `parse`, `no-text`, `timeout`, `memory`,
  `crash`, `ocr`, `budget`), shown in the output and the report.
- `--report FILE`: a JSON build report (`knowledge-build-report/1`) with each
  document's outcome, concepts, and changes; its JSON Schema is in the docs.
  Database passwords and bucket credentials never appear in it.
- `--strict`: exit 1 when any document was skipped, after writing what could
  be read. `BuildResult.documents` and `BuildResult.skipped`.
- `--ocr-budget PAGES` (default 500; SDK `ocr_budget`): the most pages one
  build sends for OCR. Documents past the budget are skipped with reason
  `budget` and read on a later build.
- `verify --now` and `deprecate --now`, for reproducible curation.
- Help text for every CLI argument; Google-style docstrings across the public
  API, checked by ruff's pydocstyle rules.
- Docs: Sources and Build report pages; tutorials for a folder of PDFs, an S3
  bucket, a PostgreSQL schema, and scanned PDFs; a threat model on the
  Security page. Every tutorial command and its output is run in CI, and the
  CLI and API reference tables are generated from the code.
- Verification: crash-safety fault injection (`scripts/fault_inject.py`,
  builds killed with SIGKILL at random moments must recover to the same
  bytes, checked with the upstream `okf-consume` scanner); PDF fuzzing; tests
  against a real S3-compatible server and MySQL in CI; each extra installed
  alone at the newest and the lowest allowed dependency versions and audited
  with pip-audit.

### Changed

- Quote checks compare rendered text (Markdown links, escapes, and bullets
  removed), so a quote found in a PDF's text counts. Section digests are
  unchanged; existing bundles report no pending changes.
- The size limit is now `--max-size` (default 200 MiB, was a fixed 50 MiB)
  and applies to local files and bucket objects as well as URLs.
- Exit status: 2 when nothing was done (a missing file, an unreadable
  single document, an empty folder, a database that refuses the
  connection); 1 for conflicts, pending changes under `--check`, lint
  errors, or a skip under `--strict`; 0 otherwise, including a folder build
  that skipped some documents.
- Every bundle file is written atomically (temporary file, fsync, rename),
  `log.md` before the concepts it lists and the manifest last, so a killed
  build is completed by the next one with identical output. Repeated log
  entries for the same day are not duplicated.
- A skipped document's line no longer repeats its path.

### Removed

- The per-document OCR page limit (`max_pages`); use the per-build
  `--ocr-budget` instead.

### Fixed

- Database concepts kept identifiers such as `orders_id_seq` intact; text
  normalization had removed `_`, `*`, and backticks from table cells. Column
  defaults are now shown as inline code. The SQL reader version is now 2, so
  existing database concepts are reread (human reviews are kept).
- `--cache` help named the wrong default directory.

## [0.2.0] - 2026-12-08

`knowledge` is now an OKF v0.3 compiler, linter, and curation tool. The 0.1
pipeline, which generated OKF v0.1 bundles and overwrote them on every update,
is gone. See ADR-003 (`site/src/pages/docs/decisions/0003-okf-v0-3-compiler-and-linter.md`).

### Breaking

- The CLI subcommands `create`, `update` (overwrite), and `remove` are
  replaced by `build`, `update`, `lint`, `status`, `verify`, `deprecate`, and
  `migrate`. `--model` is now an option of `build` and `update`, not a global
  flag.
- The Python API changed. `Knowledge.create`, `Knowledge.create_bundle`,
  `Knowledge.remove`, `Knowledge.remove_with_unknowns`, `Concept`,
  `KnowledgeGraph`, `BundleSerializer`, `KnowledgeBundleManager`,
  `LLMExtractor`, and `fetch_url` are removed. Use `Knowledge.build`,
  `update`, `check`, `lint`, `status`, `verify`, `deprecate`, and `migrate`.
- Bundles are written in OKF v0.3. Bundles written by 0.1 can be upgraded
  with `knowledge migrate`.
- The default model is `anthropic/claude-sonnet-5-5` (was `gpt-4o`).
- The `KNOWLEDGE_DEFAULT_MODEL`, `KNOWLEDGE_MAX_BODY_SIZE`,
  `KNOWLEDGE_REQUEST_TIMEOUT`, and `KNOWLEDGE_MAX_RETRIES` environment
  variables are no longer read. The CLI reads `KNOWLEDGE_MODEL`; fetch limits
  are arguments of `knowledge.sources.Fetcher`.

### Added

- `knowledge build` and `knowledge update`: a compiler that splits the source
  deterministically by heading path (markdown-it for Markdown, lxml for HTML),
  derives concept ids from heading slugs, and groups subsections deeper than
  `--depth` into their parent concept.
- Provenance on every concept: `sources` (resource URL with the section
  anchor, and title), `generated` `{by, at}`, and a per-claim footnote.
- Quote-checked verification. The extractor returns claims, each with a
  verbatim quote. A concept gets a `verified` event by
  `process:knowledge-quotecheck` (machine-confirmed) only when every quote is
  found in its section.
- Merge on update instead of overwrite: unchanged sections are not rewritten
  (section digest), hand-edited concepts are reported as conflicts, unknown
  and `x-*` keys are kept, removed sections are deprecated (with
  `superseded_by` when the text moved), files the tool did not write are
  never overwritten, and deprecations made by hand are kept.
- A root `log.md` (§9) with dated Creation, Update, and Deprecation entries
  for each build that changes a concept.
- `knowledge update --check` for CI: writes nothing, exits 1 when the bundle
  is out of date.
- `--offline` verbatim extractor that needs no model or network.
- Draft cache keyed by extractor and section digest (`BUNDLE/.knowledge/cache`
  or `--cache`), so a committed cache replays a model build with no API calls
  (`7e667dd`, `7433a88`).
- `--review-every DAYS` review policy that sets `stale_after`; without it the
  compiler never writes `stale_after` (`b28ee88`).
- `--source-url`, `--source-modified`, `--title`, `--description`,
  `--license`, `--workers`, and `--now` build options.
- `knowledge lint`: checks any bundle against OKF v0.3. Finding codes match
  upstream `validate.py` (`E`, `W`, `I`) plus `K301` and `K302`; each finding
  cites a clause id from `spec/clauses.yaml`. Text, JSON, and SARIF 2.1.0
  output; `--strict` fails on warnings.
- `knowledge status`: trust tier, freshness, lifecycle status, and
  attestability per concept, as text or JSON.
- `knowledge verify --by human:<id>`: records a human review event. It counts
  as human-reviewed while it is not older than `generated.at`.
- `knowledge deprecate` (with `--superseded-by` or `--purge`) and
  `knowledge migrate`.
- Lossless YAML 1.2 frontmatter I/O (ruamel.yaml) that keeps unknown keys,
  key order, and untouched values byte for byte.
- A composite GitHub Action (`action.yml`) and pre-commit hooks
  (`knowledge-lint`, `knowledge-lint-strict`) (`3bd9034`).
- The vendored spec (`spec/okf-v0.3/SPEC.md`, upstream commit `527e81a`) and a
  clause list (`spec/clauses.yaml`).
- Tests: conformance tests per clause with a coverage check, a differential
  test against upstream `validate.py`, Hypothesis property tests, and a
  history replay script (`scripts/replay_history.py`).
- Evaluation bundles for the Google Python Style Guide, built by a model and
  offline, with a replayable draft cache (`eval/pyguide/`).

### Changed

- Model output is capped at 16,000 tokens per section so long sections are
  not truncated (`37ac15b`).
- The fetcher sends `User-Agent: knowledge/<version>`.

### Fixed

- Code-fence stripping of model output is case-insensitive, so uppercase or
  mixed-case JSON fences are stripped (#44).

### Removed

- The OKF v0.1 serializer, the Pydantic `Concept` and `KnowledgeGraph`
  models, the hand-written line-based YAML reader and writer, and the
  `knowledge.kmd` and `knowledge.llm` packages.
- The `pydantic` runtime dependency.

## [0.1.0] - 2026-07-05

Initial alpha release. LLM-powered OKF v0.1 bundle creation from
documentation sources, distributed as a Python SDK with a CLI.

### Added

#### Core SDK
- `Knowledge` SDK class with `create`, `create_bundle`, `update`, and
  `remove` lifecycle methods (`f3baa2b`, `0089194`).
- `KnowledgeBundleManager` orchestrating extraction and bundle writing
  (`f3baa2b`).
- Resilient URL fetcher with retries, exponential backoff, size limits
  (50 MiB), charset detection, and HTTP error classification (`f3baa2b`,
  `d04295c`).
- Concept ID slug validation enforcing `^[a-z][a-z0-9-]*$` (`ca9d3a9`).
- `DEFAULT_MODEL` constant in `knowledge.version` and used consistently
  across all modules (`68de5ef`, `d537a03`).

#### Models
- Pydantic models `Concept` and `KnowledgeGraph` (frozen/immutable) with
  `KnowledgeGraph.add_concept()` and `KnowledgeGraph.remove_concept()`
  (`190f43c`, `fe17398`, `ec03862`).
- Exception hierarchy in `knowledge.exceptions` (`f1d2072`,
  `4a385a9`).

#### LLM Extraction
- `LLMExtractor` with section-aware splitting for HTML (`<h2>`–`<h4>`)
  and Markdown (`##`) headings, routed through `litellm` to support
  OpenAI, Anthropic, Ollama, vLLM, NVIDIA NIM, and 100+ providers
  (`a7395b9`, `670b4c8`).
- `YAML` frontmatter serialization with proper escaping and unescaping
  (`ca9d3a9`).

#### OKF v0.1 Bundle Serialization
- `BundleSerializer` for the OKF v0.1 directory format (`index.md` plus
  per-concept Markdown files, YAML frontmatter, tag-based subdirectory
  grouping) (`d498bf5`, `6adc396`).
- Structural bundle validation: link resolution, orphan detection,
  absolute URL skipping in `links_in_index` (`9d79c3e`, `6adc396`).

#### CLI
- `knowledge` console script with `create`, `update`, and `remove`
  subcommands and a `--model` flag for LLM selection (`f3baa2b`,
  `cbdb936`).

#### Tooling
- Hatchling build backend with `py.typed` PEP 561 marker
  (`4c978da`, `391993e`).
- `pytest` test suite (66+ tests) covering SDK, bundle, CLI, and import
  paths (`3c1c5ad`, `24e06fb`).
- `ruff` (lint + format), `mypy --strict` with the `pydantic` plugin,
  and `vulture` for dead-code detection (`391993e`, `6b2b750`,
  `bfc54f6`).
- `cleanup.sh` for removing caches, build artifacts, and generated
  bundles (`b9d8a74`).

#### CI
- GitHub Actions CI on `master` for Python 3.12 and 3.13:
  `ruff check`, `ruff format --check`, `mypy`, `pytest --cov`,
  and `python -m build` (`7c3fa8b`, `80f56c9`).
- Release workflow publishing to PyPI on `release: published` events
  via `pypa/gh-action-pypi-publish` (`214852c`).
- Dependabot configuration for pip, GitHub Actions, and Docker
  (`214852c`).
- Issue templates (`bug_report.md`, `feature_request.md`) and a pull
  request template (`106265b`).

#### Documentation
- `README.md` with badges, features, configuration tables, quick-start
  examples, and tech stack (`5f43bdc`, `2685996`).
- MkDocs Material site with `index`, `getting-started`, `architecture`,
  and `faq` pages (`2aef421`, `214852c`).
- `docs/decisions/0001-kmd-flat-format-superseded.md` and
  `docs/decisions/0002-okf-v0-1-bundle-format.md` (the latter supersedes the
  former) (`0ec88a1`, `ce0e2e9`).
- `CONTRIBUTING.md`, `CODE_OF_CONDUCT.md` (Contributor Covenant v2.1),
  and `SECURITY.md` (`e68d8a1`).
- `BENCHMARK.md` covering large-graph scenarios and a Google Python
  Style Guide OKF bundle example (`214852c`, `7d00c2a`,
  `730301a`).
- `ROADMAP.md` aligned with the bundle-only SDK direction
  (`b054124`, `81c3e41`).
- `.env.example` documenting `KNOWLEDGE_DEFAULT_MODEL`,
  `KNOWLEDGE_MAX_BODY_SIZE`, `KNOWLEDGE_REQUEST_TIMEOUT`,
  `KNOWLEDGE_MAX_RETRIES`, and provider keys (`9f09668`,
  `be7706b`).
- `.editorconfig` and `.gitattributes` for consistent editor and
  line-ending behaviour (`9f09668`).

### Changed

- **Architecture:** The package was stripped to a bundle-only SDK;
  the KMD flat format, extraction pipeline, pass framework, verification
  engine, and normalization modules from the v0.1.0 design phase were
  removed before tagging (`2cc9e68`).
- **API:** Removed dead `source_url` parameter, dead `check_duplicates`
  helper, and the unused `ValidationError` exception class
  (`ca9d3a9`, `c4d03f9`).
- **CLI:** Replaced `print()` calls with structured `logging` and
  removed semi-private naming throughout (`6b2b750`,
  `2677c94`).
- **Tooling:** Removed the redundant `black` dependency, aligned
  formatter line-length to 100, and removed stale entries from
  `.gitignore` (`6376a93`).
- **Documentation:** Replaced `anomalyco/knowledge` and the
  `knowledge-sdk.dev` placeholder with the canonical
  `sachncs/knowledge` repository URL across all files
  (`98dccc3`, `1885059`).
- **Documentation:** Corrected Ollama env-var documentation
  (`OLLAMA_HOST`) and vLLM endpoint guidance (`356c1b5`).
- **Documentation:** Replaced the older KMD and verification-engine
  content in `README`, `CONTRIBUTING`, and `SECURITY` with material
  that matches the current bundle-only SDK (`005674b`).
- **License:** Copyright year updated to 2026 (`1e6cb09`).

### Fixed

- Corrected 6 bugs in extraction, URL fetching, and YAML
  serialization (`d04295c`).
- `BundleSerializer` now skips empty intermediate directories in the
  root `index.md`, restricts the link regex to bundle-relative paths,
  and removes stale files on re-serialization (`6adc396`).
- The bundle validator now skips absolute URLs in `links_in_index`
  rather than flagging them as broken (`9d79c3e`).
- `StrEnum` is used in place of `str + Enum`, and a redundant
  `cast` was removed (`32d1d97`).
- Fixed brittle version-format tests and strengthened validation
  assertions (`8db14f7`).
- Renamed a CLI test to clarify the intent of the `--model` flag
  (`6116211`).
- Benchmarks run without requiring `pytest-benchmark` as a hard
  dependency (`f38ee07`).
- Confidence range is now enforced by the repair pass rather than the
  Pydantic model, restoring model responsibility for semantics
  (`5a5f17a`).
- `CONTRIBUTING.md` references the `master` branch rather than `main`
  (`5cbaee0`).
- Ruff format pass applied to source files with long docstrings
  (`947a5e9`, `acb5892`).
- Unused imports removed from the test tree (`af2cb8c`).

### Dependencies

- Runtime: `pydantic>=2.0`, `litellm>=1.91.0` (`dd50451`).
- Dev: `pytest>=9.1.1` (`9bec050`), `pytest-cov>=7.1.0` (`5d84af7`),
  `ruff>=0.15.20` (`5f80933`), `mypy>=2.1.0` (`09d6501`),
  `vulture>=2.7`.
- Docs: `mkdocs>=1.6.1` (`d302fb2`), `mkdocstrings[python]>=0.25.0`,
  `mkdocs-material>=9.5.0`.
- CI: `actions/setup-python` bumped from 5 to 6 (`6da0b5e`).

### Dependabot PRs merged into 0.1.0

- #2 — `actions/setup-python` 5 → 6 (`6da0b5e`, merged `fba210b`).
- #6 — ruff 0.6.0 → 0.15.20 (`5f80933`, merged `690990c`).
- #7 — pytest 8.0 → 9.1.1 (`9bec050`, merged `0994e7c`).
- #8 — mypy 1.11.0 → 2.1.0 (`09d6501`, merged `f2497d5`).
- #9 — mkdocs 1.6.0 → 1.6.1 (`d302fb2`, merged `debc595`).
- #13 — litellm 1.40.0 → 1.91.0 (`dd50451`, merged `cf87a2f`).
- #14 — pytest-cov 5.0 → 7.1.0 (`5d84af7`, merged `066c380`).

### Release

- Tagged `0.1.0-alpha` (`7b4cc36`).
- Version constant `0.1.0` in `knowledge/version.py` and
  `pyproject.toml`.
- `User-Agent` header for HTTP requests set to `knowledge-sdk/0.1.0`
  (`knowledge/sdk.py`).

[Unreleased]: https://github.com/sachncs/knowledge/compare/0.3.0...HEAD
[0.3.0]: https://github.com/sachncs/knowledge/compare/0.2.0...0.3.0
[0.2.0]: https://github.com/sachncs/knowledge/compare/0.1.0...0.2.0
[0.1.0]: https://github.com/sachncs/knowledge/releases/tag/0.1.0
