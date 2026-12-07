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

## `Knowledge`

```python
Knowledge(
    model: str = "anthropic/claude-sonnet-5-5",
    offline: bool = False,
    depth: int = 2,
    workers: int = 4,
    review_every: datetime.timedelta | None = None,
    fetcher: Fetcher | None = None,
    extractor: Extractor | None = None,
)
```

| Argument | Meaning |
|---|---|
| `model` | litellm model id used to draft concepts. The SDK does not read `$KNOWLEDGE_MODEL`; pass the id explicitly. |
| `offline` | Use the verbatim extractor. No model calls. |
| `depth` | Heading levels, below the document title, that become concepts. |
| `workers` | Concurrent model calls. |
| `review_every` | When set, each concept written gets `stale_after = generated.at + review_every`. When `None`, `stale_after` is never written. |
| `fetcher` | A `knowledge.sources.Fetcher` with custom `timeout`, `retries`, `retry_delay`, or `max_bytes`. |
| `extractor` | A custom `knowledge.extract.Extractor`. Overrides `model` and `offline`. |

The API key is read from the environment by litellm (for example
`ANTHROPIC_API_KEY`). Do not pass keys in code or store them in files.

Drafts are always cached under `BUNDLE/.knowledge/cache`.

### `build(source, bundle, license=None, title=None, description=None, source_url=None, now=None) -> BuildResult`

Compiles `source` (URL or file path) into `bundle`, merging with what is
there. `license`, `title`, and `description` are added to the root
`index.md` only when absent. `source_url` is the canonical URL to record for
a local source. `now` fixes the recorded time, for reproducible builds.

### `update(...)`

The same method as `build`.

### `check(source, bundle, source_url=None) -> list[Change]`

Plans an update and writes nothing. Returns every change that is not
`unchanged`; an empty list means the bundle is current.

```python
open("guide.md", "a").write("\n## Security\n\nReport issues privately.\n")
print([c.describe() for c in k.check("guide.md", "bundle")])
# ['added       security']
```

### `lint(bundle, now=None) -> Report`

Checks a bundle against OKF v0.3. Static method.

### `status(bundle, current_only=False) -> list[ConceptStatus]`

One row per concept, sorted by id. Static method.

### `verify(bundle, concept_id, by) -> Concept`

Appends a `verified` event by actor `by` at the current time. Raises
`BundleError` if the actor is not well formed or the concept does not exist.
Static method.

### `deprecate(bundle, concept_id, superseded_by=None) -> Concept`

Sets `status: deprecated`, and `superseded_by` when given. Raises
`BundleError` if `superseded_by` does not resolve in the bundle. Static
method. (Deleting a file, the CLI's `--purge`, is
`knowledge.curate.Curator(bundle).purge(concept_id)`.)

### `migrate(bundle) -> list[str]`

Upgrades a knowledge 0.1 bundle to OKF v0.3. Returns the bundle-relative
paths it changed. Static method.

## Results

### `BuildResult` (`knowledge.compiler`)

| Member | Meaning |
|---|---|
| `changes` | One `Change` per concept considered. |
| `files_written` | Sorted bundle-relative paths that were written. |
| `conflicts` | The `Conflict` changes, which were not applied. |
| `is_noop` | `True` when nothing was written. |
| `summary()` | One line of counts per change kind. |
| `count(kind)` | Number of changes of one class. |

`Change` subclasses: `Unchanged`, `Added`, `Regenerated`, `Conflict` (with a
`reason`), and `Retired` (with `superseded_by`). Each has `concept_id`,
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
| `knowledge.curate` | `Curator`, `Migrator`, `ConceptStatus`. |
| `knowledge.okf` | `Bundle`, `Document`, `Concept`, `Linter`, `Report`, `Finding`, `Severity`, `Actor`, `Timestamp`, `TrustTier`, `Status`. |

To use a different extraction strategy, subclass `Extractor`, implement
`extract(section, document) -> Draft`, and pass it as
`Knowledge(extractor=...)`. Override `actor` to set `generated.by`.

## Exceptions

All raised errors derive from `knowledge.exceptions.KnowledgeError`:

| Exception | Raised when |
|---|---|
| `FetchError` | A source cannot be read, an HTTP request fails after retries, or the body is larger than `max_bytes`. |
| `ExtractionError` | A model call fails, or its output is not a usable draft after one retry. |
| `BundleError` | A concept id or `superseded_by` target is not in the bundle, an actor is malformed, or the root `index.md` frontmatter does not parse. |

`lint`, `status`, `verify`, `deprecate`, and `migrate` raise the built-in
`NotADirectoryError` when the bundle directory does not exist.
