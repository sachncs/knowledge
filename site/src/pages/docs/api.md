---
layout: ../../layouts/DocsLayout.astro
title: Python API
description: Public Python classes, methods, data models, and exceptions in knowledge.
---

# Python API

`knowledge.Knowledge` is a facade over the compiler, the linter, and the
curation operations. Every CLI command has a method here.

```python
from knowledge import Knowledge

k = Knowledge(offline=True)
result = k.build("guide.md", "bundle", license="CC-BY-4.0")
print(result.summary())
# 3 added, 0 regenerated, 0 retired, 0 conflict, 0 unchanged
print(result.files_written)
# ['index.md', 'log.md', 'on-call.md', 'releases/changelog.md', 'releases/index.md', 'releases/versioning.md']

report = k.lint("bundle")
print(report.is_conformant, report.exit_code(strict=True))

concept = k.verify("bundle", "releases/versioning", by="human:ana")
print(concept.trust_tier.label)
# human-reviewed

for row in k.status("bundle"):
    print(row.concept_id, row.tier, row.freshness, row.status)
# on-call machine-confirmed unknown stable
# releases/changelog machine-confirmed unknown stable
# releases/versioning human-reviewed unknown stable

print(k.check("guide.md", "bundle"))
# []
```

<!-- BEGIN GENERATED: api-knowledge -->

## `Knowledge`

```python
Knowledge(
    model: str = 'anthropic/claude-sonnet-5-5',
    offline: bool = False,
    depth: int = 2,
    workers: int = 4,
    review_every: dt.timedelta | None = None,
    fetcher: Fetcher | None = None,
    extractor: Extractor | None = None,
    storage_options: dict[str, Any] | None = None,
    sample: int = 0,
    ocr: bool | str = False,
    ocr_budget: int = 500,
    limits: Limits = Limits(timeout=120.0, memory=2048),
)
```

Configures the SDK.

| Argument | Meaning |
|---|---|
| `model` | litellm model id for extraction. |
| `offline` | Copy sections verbatim instead of calling a model. |
| `depth` | Heading levels that become concepts. |
| `workers` | Concurrent model calls. |
| `review_every` | Review policy that sets `stale_after`; None never sets it. |
| `fetcher` | Custom fetcher (timeouts, retries). |
| `extractor` | Custom extractor; overrides `model` and `offline`. |
| `storage_options` | fsspec options for `s3://`, `gs://`, and `az://` sources, such as `{"endpoint_url": ...}`. |
| `sample` | For database sources, distinct values to read per column; 0 reads no row data. |
| `ocr` | Transcribe PDF pages that have no text layer with a vision model: True uses `model`, a string names another litellm model. Transcriptions are cached in the bundle. |
| `ocr_budget` | Most pages one build may send for OCR; 0 for no limit. |
| `limits` | Per-document time and memory limits for parsing untrusted documents, also the database and store network timeout (see `knowledge.isolate`). |

### `build`

```python
build(
    source: str,
    bundle: PathLike,
    license: str | None = None,
    title: str | None = None,
    description: str | None = None,
    source_url: str | None = None,
    now: dt.datetime | None = None,
) -> BuildResult
```

Compiles a source into a bundle, merging with what exists.

A document that cannot be read is skipped and its concepts kept as
they were; see `BuildResult.documents` and `BuildResult.skipped`.

| Argument | Meaning |
|---|---|
| `source` | What to compile: a Markdown, HTML, or PDF file or `http(s)` URL; a directory or quoted glob of them; an `s3://`, `gs://`, or `az://` prefix; or a SQLAlchemy database URL (`env:NAME` reads it from the environment). |
| `bundle` | Bundle directory. |
| `license` | SPDX license to add when the root index has none. |
| `title` | Bundle title to add when absent. |
| `description` | Bundle description to add when absent. |
| `source_url` | Canonical URL to record for a local source. |
| `now` | Instant to record, for reproducible builds. |

**Returns:** What changed, and each document's outcome.

| Exception | Meaning |
|---|---|
| `FetchError` | The source as a whole cannot be read (a single document that is unreadable, or a folder with no documents). |
| `ExtractionError` | A model call failed after retries. |
| `BundleError` | The existing bundle cannot be merged with. |

### `check`

```python
check(source: str, bundle: PathLike, source_url: str | None = None) -> list[Change]
```

Lists the changes an update would make, writing nothing.

No model is called, so no API key is needed.

| Argument | Meaning |
|---|---|
| `source` | What to compile: a Markdown, HTML, or PDF file or `http(s)` URL; a directory or quoted glob of them; an `s3://`, `gs://`, or `az://` prefix; or a SQLAlchemy database URL (`env:NAME` reads it from the environment). |
| `bundle` | Bundle directory. |
| `source_url` | Canonical URL recorded for a local source. |

**Returns:** Pending changes (everything except unchanged concepts).

### `lint`

```python
lint(bundle: PathLike, now: dt.datetime | None = None) -> Report
```

Checks a bundle against OKF v0.3.

| Argument | Meaning |
|---|---|
| `bundle` | Bundle directory. |
| `now` | Instant used to decide staleness; the current time if None. |

**Returns:** The findings; `report.is_conformant` is True without errors.

| Exception | Meaning |
|---|---|
| `NotADirectoryError` | The bundle directory does not exist. |

### `status`

```python
status(bundle: PathLike, current_only: bool = False) -> list[ConceptStatus]
```

Reports trust, freshness, lifecycle, and attestability per concept.

| Argument | Meaning |
|---|---|
| `bundle` | Bundle directory. |
| `current_only` | Leave out deprecated and superseded concepts. |

**Returns:** One row per concept, sorted by id.

| Exception | Meaning |
|---|---|
| `NotADirectoryError` | The bundle directory does not exist. |

### `verify`

```python
verify(bundle: PathLike, concept_id: str, by: str) -> Concept
```

Records a verification event for a concept, at the current time.

| Argument | Meaning |
|---|---|
| `bundle` | Bundle directory. |
| `concept_id` | Bundle-relative path without `.md`. |
| `by` | The verifying actor, such as `human:ana`. |

**Returns:** The updated concept.

| Exception | Meaning |
|---|---|
| `BundleError` | The actor is malformed or the concept does not exist. |

### `deprecate`

```python
deprecate(
    bundle: PathLike,
    concept_id: str,
    superseded_by: str | None = None,
) -> Concept
```

Retires a concept without deleting it.

| Argument | Meaning |
|---|---|
| `bundle` | Bundle directory. |
| `concept_id` | Bundle-relative path without `.md`. |
| `superseded_by` | The concept that replaces it, if any. |

**Returns:** The updated concept, with `status: deprecated`.

| Exception | Meaning |
|---|---|
| `BundleError` | The concept, or `superseded_by`, is not in the bundle. |

### `migrate`

```python
migrate(bundle: PathLike) -> list[str]
```

Upgrades a knowledge 0.1 bundle to OKF v0.3.

| Argument | Meaning |
|---|---|
| `bundle` | Bundle directory. |

**Returns:** The bundle-relative paths that changed.

`update` is the same method as `build`.

<!-- END GENERATED: api-knowledge -->

The API key is read from the environment by litellm (for example
`ANTHROPIC_API_KEY`). Do not pass keys in code or store them in files. The
SDK does not read `$KNOWLEDGE_MODEL`; pass the model id explicitly.

Drafts are cached under `BUNDLE/.knowledge/cache`. Deleting a concept file
(the CLI's `deprecate --purge`) is
`knowledge.curate.Curator(bundle).purge(concept_id)`.

## `Limits`

<!-- BEGIN GENERATED: api-limits -->

```python
Limits(timeout=120.0, memory=2048)
```

Per-document limits for reading untrusted documents.

| Field | Meaning |
|---|---|
| `timeout` | Seconds one document may take to parse; 0 for no limit. |
| `memory` | MiB of address space the parser may use; 0 for no limit. Enforced on Linux only. |

<!-- END GENERATED: api-limits -->

```python
from knowledge import Knowledge, Limits

# Trusted, very large PDFs: more time and memory per document.
k = Knowledge(offline=True, limits=Limits(timeout=600, memory=8192))
```

`Limits(timeout=0, memory=0)` parses in-process with no limits.

## Results

### `BuildResult` (`knowledge.compiler`)

| Member | Meaning |
|---|---|
| `changes` | One `Change` per concept considered. |
| `documents` | One `DocumentOutcome` per document of the source: `relpath`, `status` (`read`, `unchanged`, or `skipped`), `reason` and `detail` when skipped, `seconds`, `pages`, `ocr_pages`. |
| `skipped` | The `documents` that could not be read; their concepts were kept as they were. |
| `files_written` | Sorted bundle-relative paths that were written. |
| `conflicts` | The `Conflict` changes, which were not applied. |
| `is_noop` | `True` when nothing was written. |
| `summary()` | One line of counts per change kind. |
| `count(kind)` | Number of changes of one class. |

`Change` subclasses: `Unchanged`, `Added`, `Regenerated`, `Reread`, `Moved`,
`Conflict` (with a `reason`), and `Retired` (with `superseded_by`). Each has `concept_id`,
`verb`, and `describe()`.

### `Report` (`knowledge.okf`)

| Member | Meaning |
|---|---|
| `findings` | `Finding` objects with `path`, `line`, `severity`, `code`, `clause`, `message`. |
| `files_checked` | Markdown files examined. |
| `is_conformant` | `True` when there are no errors. |
| `count(severity)` | Findings of one `Severity` (`ERROR`, `WARNING`, `INFO`). |
| `exit_code(strict=False)` | `0` or `1`, as the CLI would return. |

To render a report, use `knowledge.okf.REPORTERS["text" | "json" | "sarif"]().render(report)`.

### `ConceptStatus` (`knowledge.curate`)

Fields: `concept_id`, `type`, `tier`, `freshness`, `status`, `current_id`,
`attestable`. `as_dict()` returns JSON-ready data.

### `Concept` (`knowledge.okf`)

A concept file. Useful members: `concept_id`, `title`, `description`,
`type`, `trust_tier` (a `TrustTier` with `.label`), `generated_at`,
`status`, `superseded_by`, `is_current`, `sources`, and `freshness(now)`.
`document` gives lossless access to the frontmatter and body.

## Lower-level modules

| Module | Contents |
|---|---|
| `knowledge.compiler` | `Compiler` (`plan`, `apply`, `build`), `Outline`, `BundleMetadata`, change classes. |
| `knowledge.extract` | `Extractor`, `VerbatimExtractor`, `LlmExtractor`, `CachedExtractor`, `Draft`, `Claim`, `QuoteCheck`. |
| `knowledge.sources` | `Fetcher`, `Source` (`MarkdownSource`, `HtmlSource`), `Section`, `slugify`. |
| `knowledge.corpus` | `Corpus` (the documents of a file, folder, glob, bucket, or database), `Manifest`. |
| `knowledge.pdf` | `PdfSource`: headings from the outline or from font sizes, running headers and footers removed. |
| `knowledge.ocr` | `Ocr`, `VisionTranscriber`, `CachedTranscriber`, `vision_ocr`. |
| `knowledge.stores` | `ObjectStore`: `s3://`, `gs://`, `az://` listing and fetching through fsspec. |
| `knowledge.database` | `DatabaseSource`, `redact`: tables and views through SQLAlchemy. |
| `knowledge.isolate` | `Limits`, `run_limited`: parsing in worker processes. |
| `knowledge.report` | The `--report` JSON (`FORMAT`, `SCHEMA`, `report`). |
| `knowledge.curate` | `Curator`, `Migrator`, `ConceptStatus`. |
| `knowledge.okf` | `Bundle`, `Document`, `Concept`, `Linter`, `Report`, `Finding`, `Severity`, `Actor`, `Timestamp`, `TrustTier`, `Status`. |

To use a different extraction strategy, subclass `Extractor`, implement
`extract(section, document) -> Draft`, and pass it as
`Knowledge(extractor=...)`. Override `actor` to set `generated.by`.

## Exceptions

All raised errors derive from `knowledge.exceptions.KnowledgeError`:

| Exception | Raised when |
|---|---|
| `FetchError` | A source or document cannot be read. Its `reason` is a stable code from `knowledge.FETCH_REASONS`; see below. |
| `ExtractionError` | A model call fails, or its output is not a usable draft after one retry. |
| `BundleError` | A concept id or `superseded_by` target is not in the bundle, an actor is malformed, or the root `index.md` frontmatter does not parse. |

### `FetchError`

<!-- BEGIN GENERATED: api-fetch-error -->

The source document could not be fetched or read.

Raised, for example, when:

* A URL returns a non-retryable HTTP error (4xx except 429), or all
  retries for network errors are exhausted.
* A file, object, or response exceeds a size limit.
* A local path, object, or database cannot be read.
* A PDF is encrypted, unparseable, scanned without OCR, or too slow or
  large to read within the per-document limits.

The message names the location and the problem; `reason` is a
stable code from `FETCH_REASONS` for programs and reports.

<!-- END GENERATED: api-fetch-error -->

```python
from knowledge import FetchError, Knowledge

try:
    Knowledge(offline=True).build("scan.pdf", "bundle/")
except FetchError as error:
    print(error.reason)  # "no-text"
```

When the source is a folder, bucket, or glob, one unreadable document does
not raise; it is reported in `BuildResult.skipped`. The codes are listed in
[Troubleshooting](/knowledge/docs/troubleshooting/#unreadable-documents).

`lint`, `status`, `verify`, `deprecate`, and `migrate` raise the built-in
`NotADirectoryError` when the bundle directory does not exist.
