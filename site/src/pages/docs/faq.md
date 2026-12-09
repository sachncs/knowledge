---
layout: ../../layouts/DocsLayout.astro
---

# Frequently asked questions

## General

### What is an OKF bundle?

A directory of Markdown files with YAML frontmatter that describes knowledge
for AI agents: one file per concept, plus `index.md` files that list them.
OKF v0.3 adds standard fields for provenance (`sources`), trust (`generated`,
`verified`), and lifecycle (`status`, `superseded_by`, `stale_after`). The
spec is vendored in
[`spec/okf-v0.3/SPEC.md`](https://github.com/sachncs/knowledge/blob/master/spec/okf-v0.3/SPEC.md).
See [Concepts](/knowledge/docs/concepts/).

### How is this different from an agent skill that writes bundles?

A skill run is not reproducible and does not know what changed since the last
run. `knowledge` is a compiler: the same source gives the same concept ids,
unchanged sections are not rewritten, hand edits are not overwritten, and
"machine-confirmed" means a deterministic quote check passed. It also lints
any bundle, including ones a skill wrote. See
[ADR-003](/knowledge/docs/decisions/0003-okf-v0-3-compiler-and-linter/).

### Do I need an API key?

Only to draft concepts with a model. `--offline` copies sections verbatim
with no model. `lint`, `status`, `verify`, `deprecate`, `migrate`, and
`update --check` never call a model. A build whose drafts are all in the
cache makes no API calls either.

### Which models work?

Any [litellm](https://docs.litellm.ai/) model id, passed with `--model` or
`$KNOWLEDGE_MODEL`. The default is `anthropic/claude-sonnet-5-5`. Only the
default and `--offline` are covered by the project's evaluation.

### Where do I put the API key?

In the environment, for example `export ANTHROPIC_API_KEY=...`, or a CI
secret mapped to that variable. Never in a file in the repository.

## Building

### Which sources are supported?

Markdown, HTML, and PDF documents from a file path or an HTTP(S) URL;
folders and quoted globs of them; `s3://`, `gs://`, and `az://` bucket
prefixes; and database schemas through SQLAlchemy URLs. Scanned PDFs need
`--ocr`. See [Sources](/knowledge/docs/sources/).

### What happens to a document that cannot be read?

In a folder, glob, or bucket, it is skipped with a reason code (damaged,
encrypted, scanned, too large, too slow) and the build goes on; its
concepts from earlier builds are kept. `--strict` makes the exit status 1
when anything was skipped, and `--report` records every document's
outcome. See [unreadable documents](/knowledge/docs/troubleshooting/#unreadable-documents).

### Is it safe to run on documents I did not write?

PDFs are parsed in a separate process with time and memory limits, so a
hostile or broken file cannot hang or crash the build. See
[Security](/knowledge/docs/security/#untrusted-documents) for the limits and
what is (and is not) enforced on each platform.

### How are concept ids chosen?

From the heading path, slugified, with leading section numbers removed:
`## 3 Python Style Rules` / `### 3.16 Naming` becomes
`python-style-rules/naming`. The model does not choose ids.

### Why is one concept so long?

`--depth` (default 2) sets how many heading levels become concepts. Deeper
headings are merged into their parent as subheadings. Use `--depth 3` for
smaller concepts. Changing depth changes ids, so choose it before you start
curating.

### Why is a concept unverified?

The quote check did not find every quote the extractor cited in the section,
or the extractor gave no quotes. This happens when a model paraphrases inside
a quote. The concept is still written. Check
`x-knowledge-provenance.quotes` for the counts, then review it and run
`knowledge verify CONCEPT --by human:<you>` if it is correct.

### Can I rebuild a model bundle without paying for it again?

Yes, if you keep the draft cache (`BUNDLE/.knowledge/cache/`, or `--cache`).
Commit it, and a rebuild with the same model, `--now`, and options produces
the same files with no API calls.

### Why does `sources[].resource` have no `#anchor`?

The heading has no explicit anchor. Markdown headings get one only from an
`<a id="...">` line directly above them; HTML headings from their `id`.

### Why does `sources[].resource` contain a long relative path?

For a local source without `--source-url`, the compiler records the path of
the file relative to each concept's directory (SPEC.md section 6), so nested
concepts get more `../` segments. Pass `--source-url` with the public URL of
the document instead.

## Updating

### Will `update` overwrite my edits?

No. If you edited a concept's title, description, or body and its source
section has not changed, the concept is left alone. If the section has also
changed, `update` reports a `conflict`, writes nothing for that concept, and
exits 1. See [Resolving a conflict](/knowledge/docs/concepts/#resolving-a-conflict).

### What happens to my own frontmatter keys?

They are kept, with their values and position. Use the `x-` prefix for your
own keys (§4.1); `lint` reports unprefixed unknown keys as info `I203`.

### What happens when a section is removed from the source?

Its concept gets `status: deprecated` and stays in the bundle, so links to it
keep working. If the text moved to a new section, `superseded_by` points to
the new concept. Use `knowledge status --current` to list only current
concepts.

### Why did my human review disappear after an update?

It did not disappear; it is no longer current. When a concept is regenerated,
`generated.at` moves forward and earlier `verified` events stop counting
(§5.3). The concept drops to machine-confirmed until someone verifies the new
content.

### Will `update` undo a deprecation I made by hand?

No. A concept you deprecated with `knowledge deprecate` stays deprecated,
even if its section changes and the concept is regenerated. Only concepts
the compiler retired itself are revived when their section returns to the
source.

## Linting

### Can I lint bundles that `knowledge` did not write?

Yes. `lint` checks any directory against OKF v0.3.

### How do the finding codes relate to upstream `validate.py`?

`E`, `W`, and `I` codes are the upstream codes for the same check, and a
differential test compares the two tools on the upstream example bundles.
`K301` and `K302` are extra checks. Every finding also names its clause in
`spec/clauses.yaml`.

### What makes a bundle non-conformant?

Errors only. Warnings and info do not, unless you pass `--strict`, which
makes the command exit 1 on warnings.

### I have a bundle from knowledge 0.1. What do I do?

Run `knowledge migrate BUNDLE`. It sets `okf_version: "0.3"` and removes
frontmatter from subdirectory index files. To recompile from the source with
0.2, build into a new directory.
