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
   |      +-- knowledge.sources   Fetcher, Source (Markdown, HTML), Section
   |      +-- knowledge.extract   Extractor, VerbatimExtractor, LlmExtractor,
   |                              CachedExtractor, QuoteCheck
   +-- knowledge.curate     Curator (verify, deprecate, purge, status), Migrator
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
SOURCE --Fetcher--> Fetched --Source.open--> sections()
     --Outline.plan--> planned concepts (id, merged section)
     --Compiler.plan--> one Change per concept (compares with the bundle on disk)
     --Compiler.apply--> drafts (CachedExtractor, in parallel) -> files
                         -> index.md files regenerated, log.md appended
```

1. **Fetch.** `Fetcher` reads a file, or an HTTP(S) URL with retries on
   network errors, 429, and 5xx (exponential backoff), a timeout, and a size
   limit.
2. **Section.** `MarkdownSource` (markdown-it) or `HtmlSource` (lxml) yields
   `Section` objects: heading path, level, text, anchors, and a digest of the
   normalized path and text.
3. **Outline.** `Outline(depth)` groups sections into planned concepts and
   derives ids from heading slugs.
4. **Plan.** `Compiler.plan` loads concepts on disk that carry
   `x-knowledge-provenance` and returns an `Added`, `Unchanged`,
   `Regenerated`, `Conflict`, or `Retired` change for each. A pass over the
   retired concepts links them to new ones with the same or near-identical
   text (`superseded_by`).
   Planning never calls the extractor; `update --check` stops here.
5. **Apply.** Changes that need a draft (`Added`, `Regenerated`) are drafted
   concurrently (`--workers`). Each change then applies itself. `Conflict`
   and `Unchanged` write nothing.
6. **Indexes and log.** Every `index.md` is regenerated. Root metadata keys
   are added only when absent. Changes are appended to the root `log.md`
   under the build date.

A file is written only if its text changed, which is why an unchanged rebuild
reports `0 file(s) written`.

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

Extraction quality is measured separately; see
[Benchmark](/knowledge/docs/benchmark/).

## Concurrency

Model calls run in a thread pool of `--workers` threads. Everything else is
single-threaded. Two processes writing the same bundle at once are not
supported.
