---
layout: ../../layouts/DocsLayout.astro
---

# Concepts

The terms these docs use, and the rules the compiler follows. Section numbers
(§) refer to the vendored
[OKF v0.3 spec](https://github.com/sachncs/knowledge/blob/master/spec/okf-v0.3/SPEC.md).

## Bundle

An OKF bundle is a directory of Markdown files. `knowledge` writes:

```text
pyguide/
  index.md                      root index: okf_version, title, license, links
  log.md                        dated list of what each build changed (§9)
  background.md                 a concept
  python-language-rules/
    index.md                    directory index (no frontmatter)
    lint.md
    imports.md
    ...
  .knowledge/cache/             cached drafts, one JSON file per section
```

The root `index.md` carries bundle metadata (`okf_version: "0.3"`, `title`,
`description`, `license`). The compiler adds a key only when it is absent and
never changes a value a person set (§8.1). Index bodies are regenerated on
each run. Deprecated concepts are listed last with "(deprecated)".

Each build or update that changes a concept adds entries under a `## YYYY-MM-DD`
heading in the root `log.md`, newest date first: **Creation** for added,
**Update** for regenerated, and **Deprecation** for retired concepts.

## Concept

A Markdown file with YAML frontmatter that has a non-empty `type` (§3.2).
Its id is its bundle-relative path without `.md`.

```markdown
---
type: Reference
title: Versioning
description: We use semantic versioning.
tags:
  - releases
generated: {by: knowledge/0.3.0, at: "2026-12-08T09:00:00Z"}
verified:
  - {by: process:knowledge-quotecheck, at: "2026-12-08T09:00:00Z"}
sources:
  - id: team-handbook
    resource: https://example.com/handbook.html
    title: 'Team Handbook: Versioning'
stale_after: "2027-03-08T09:00:00Z"
x-knowledge-provenance:
  section:
    - Team Handbook
    - Releases
    - Versioning
  digest: 49afe010770058659eb28cd9ab8ec47291ab85d31af8fa4cb3cdd781430754a2
  text: 4bf49100da13bc930dc5bd2fc8287e7306f8b6ae61de818f53c886f98a33bee0
  links: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855
  body: 079119c483c4f5e565e4cccf8d406576bf2fa3f9304259c94de20fdd6308f1df
  extractor: knowledge/0.3.0
  quotes: {found: 3, missing: 0}
---

We use semantic versioning. Every release gets a tag.[^team-handbook]

## Pre-releases

Pre-releases use an `rc` suffix.

[^team-handbook]: Team Handbook, section "Versioning"
```

(`stale_after` appears only because this bundle was built with
`--review-every 90`.)

## Sectioning and concept ids

The source is split by headings with real parsers: markdown-it for Markdown,
lxml for HTML. Headings inside code blocks are ignored. For HTML, the content
of `<main>`, `<article>`, or `<body>` is used, and `<nav>`, `<header>`,
`<footer>`, `<script>`, and `<style>` are skipped.

- If the document has exactly one top-level heading, it is the document
  title and is not part of concept ids.
- Each heading below it becomes a path segment. The id is the slugs of the
  heading path joined with `/`: `## 3 Python Style Rules` and
  `### 3.16 Naming` give `python-style-rules/naming`.
- Slugs are lowercase ASCII with hyphens. Leading section numbers such as
  `3.16` are dropped, so renumbering does not rename concepts.
- `--depth` (default 2) sets how many heading levels become concepts.
  Deeper headings are merged into their parent concept as subheadings.
  With `--depth 1`, `releases/versioning` and `releases/changelog` above
  would be one concept, `releases`.
- Duplicate ids get `-2`, `-3`, and so on. `index` and `log` are never used
  as concept names (§3.1).

The same source always gives the same ids.

## Provenance

Every concept the compiler writes has:

- **`sources`** (§5.1): one entry with `id`, `resource` (the source location,
  plus `#anchor` when the section's heading has an explicit anchor), and `title`
  (`"<document>: <section>"`). `last_modified` is added when known. The body
  cites the source with a footnote.
- **`generated`** (§5.2): `by` is `knowledge/0.3.0` for the offline
  extractor, or `knowledge/0.3.0+<model>` for a model; `at` is the build time.
- **`x-knowledge-provenance`**: the compiler's own record. `section` is the
  heading path; `digest` the SHA-256 of the normalized heading path and text;
  `text` the SHA-256 of the text alone, used to recognize a moved section;
  `links` the SHA-256 of where the section's `#fragment` links resolve in the
  bundle; `body` the SHA-256 of the title, description, and body as written;
  `extractor` the extractor fingerprint; and `quotes` the quote-check counts.
  `retired: true` is added when the compiler deprecates the concept.

An anchor comes from an `id` on an HTML heading (or an element inside it), or
from `<a id="...">` / `<a name="...">` lines directly above a Markdown
heading. Plain Markdown headings get no fragment.

For a local source without `--source-url`, `resource` is a path relative to
the concept file's directory (§6), for example `../../pyguide.md#naming`. Prefer `--source-url` so the bundle points at the published
document.

## Quote-checked verification

Every extractor returns a draft with a list of claims. Each claim has a
statement and a quote that should appear verbatim in the section. The model
extractor asks for up to 8 claims; the offline extractor makes each
paragraph a claim that quotes itself.

The quote check then searches the section's text for each quote, after
normalizing whitespace, emphasis and code markup, curly quotes, and Unicode
(NFKC). The result is recorded in `x-knowledge-provenance.quotes`.

- If there is at least one quote and **every** quote is found, the concept
  gets a `verified` event `{by: process:knowledge-quotecheck, at: <build time>}`.
- Otherwise it gets no new event. The concept is still written, but it is
  unverified (unless earlier events remain current).

So "machine-confirmed" here means a deterministic process found the cited
text in the source. It does not mean a model judged the concept correct, and
it does not check paraphrases. Anyone can rerun the check.

## Trust tiers

The trust tier comes from **current** `verified` events: those whose `at` is
not earlier than `generated.at` (§5.3).

| Tier | When |
|---|---|
| `human-reviewed` | A current event by a `human:` actor. |
| `machine-confirmed` | A current event by any other actor, such as `process:knowledge-quotecheck`. |
| `unverified` | No current event. |

`knowledge verify CONCEPT --by human:<id>` adds a human event. When `update`
later regenerates that concept, `generated.at` moves forward, the human event
is no longer current, and the tier falls back to machine-confirmed until
someone verifies it again. Old events stay in the file as history.

## Freshness

Freshness depends only on `stale_after` (§5.5):

| Value | When |
|---|---|
| `fresh` | `stale_after` is in the future. |
| `stale` | `stale_after` has passed. `lint` reports info `I201`. |
| `malformed` | `stale_after` does not parse. Never treated as fresh. |
| `unknown` | No `stale_after`. |

The compiler writes `stale_after` only with `--review-every DAYS`
(`generated.at` plus DAYS). Without it the compiler does not invent a review
date and keeps any value a person set.

## Lifecycle

`status` is `stable` (also when absent), `draft`, or `deprecated` (§5.4).
`superseded_by` points to the replacement of a deprecated concept.
`knowledge status --current` shows only `stable` and `draft` concepts.

## Merge, not overwrite

`build` and `update` compare the planned concepts with the concepts on disk
that carry `x-knowledge-provenance`:

| Situation | Result |
|---|---|
| Section digest and link targets unchanged | `unchanged`. The file is not touched, even if a person edited it. |
| Section changed, concept not edited | `regenerated`. Compiler-owned fields are replaced. |
| Section changed, title, description, or body edited by hand | `conflict`. Not written. Exit status 1. |
| New section | `added`. |
| New section, but a file the tool did not write is at that path | `conflict` ("a file this tool did not write"). Not written. |
| Section gone | `retired`: `status: deprecated` is set, the file stays, and provenance is marked `retired: true`. |
| Section gone, and a new section has the same text or at least 90% similar text | `retired` with `superseded_by` pointing to the new concept. |
| Concept the compiler retired, and its section is back | `regenerated`, and `status`/`superseded_by` are removed. |
| Concept a person deprecated (`knowledge deprecate`) | Kept deprecated. If its section changes, it is regenerated and `status`/`superseded_by` stay. |

The section digest is computed from normalized text, so reflowing lines or
changing whitespace does not regenerate a concept. A change elsewhere that
changes where one of the section's `#fragment` links points (for example, a
new heading anchor) does.

When a concept is regenerated, the compiler replaces only the fields it owns:
`type`, `title`, `description`, `tags`, `generated`, `sources`, the body,
`x-knowledge-provenance`, and `stale_after` when `--review-every` is set. It
adds a quote-check event to `verified` and keeps earlier events. Any other
key, including your own `x-*` extension keys, is kept with its value and
position. Frontmatter is read and written with a round-trip YAML 1.2 parser,
so untouched values stay byte for byte.

### Resolving a conflict

A conflict means you edited a concept and the source section also changed.
The tool will not choose for you. Either:

- restore the generated text (for example from version control) and run
  `update` again, which regenerates the concept from the new source; or
- delete the concept file and run `update`, which adds it again; or
- copy your additions somewhere else first (another concept, or a file
  outside the bundle), then do one of the above.

Do not remove `x-knowledge-provenance` to "keep" an edit. The compiler then
treats the file as one it did not write and reports a conflict on every run.

## Draft cache

Each draft is stored as JSON under `BUNDLE/.knowledge/cache/` (or `--cache`).
The key is a SHA-256 of the extractor fingerprint (model id, prompt version,
temperature) and the section digest. Consequences:

- An unchanged section never costs a model call.
- A failed build can be rerun; finished sections are not drafted again.
- If you commit the cache, anyone can rerun the model build with no API key
  and get the same files, given the same `--now`, metadata, and
  `--source-url`. The `eval/pyguide/` bundle in this repository is built
  that way.

## Lint findings

`knowledge lint` checks a bundle against
[`spec/clauses.yaml`](https://github.com/sachncs/knowledge/blob/master/spec/clauses.yaml),
a list of the normative clauses of OKF v0.3. Each finding has a severity, a
code, and the id of the clause it enforces:

- **Error** (`E0xx`): the bundle is not conformant (§11.1).
- **Warning** (`W1xx`): something another part of the spec asks for is
  missing or wrong, such as a broken link or a malformed `verified` event.
- **Info** (`I2xx`): no fix needed, such as a stale concept or extension keys
  without the `x-` prefix.
- **`K301`, `K302`**: warnings only `knowledge` reports (a path with a
  space; two files that differ only by case).

The `E`, `W`, and `I` codes match the upstream `validate.py` for the same
check, so the two tools can be compared finding by finding.

## Actors

Identities in `generated.by` and `verified[].by` follow §7: either
`<producer>/<version>` (`knowledge/0.3.0`) or `<scheme>:<id>`
(`human:ana`, `team:docs`, `process:knowledge-quotecheck`). Only `human:`
gives the human-reviewed tier.
