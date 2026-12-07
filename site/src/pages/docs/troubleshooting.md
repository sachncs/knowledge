---
layout: ../../layouts/DocsLayout.astro
---

# Troubleshooting

Common problems and how to fix them. If yours is not here, check the
[FAQ](/knowledge/docs/faq/) or open an issue on
[GitHub](https://github.com/sachncs/knowledge/issues).

Errors are printed on stderr with a `knowledge:` prefix and exit status 2.

## `knowledge: model call failed: litellm.AuthenticationError: Missing Anthropic API Key`

The build needs a model and no key is set. Either set the key in the
environment:

```bash
export ANTHROPIC_API_KEY=...
```

or build without a model:

```bash
knowledge build SOURCE BUNDLE --offline
```

For another provider, pass `--model` and set that provider's variable. See
[Configuration](/knowledge/docs/configuration/#model-and-api-keys).

## A model build stopped halfway

Drafts are cached as each section finishes. Run the same command again; only
the sections without a cached draft are sent to the model. The bundle
directory may exist but be empty after a failed first build; that is
harmless.

## `knowledge: model output was not a usable draft`

The model returned something that is not the expected JSON twice in a row.
Run the build again (other sections are cached), or try another model with
`--model`.

## `knowledge: cannot read guide.md: [Errno 2] No such file or directory`

The source path is wrong. Paths are relative to the current directory.

## A URL source fails or times out

The fetcher tries 3 times with backoff on network errors, 429, and 5xx, and
rejects bodies over 50 MiB. For a slow or large source, download it and build
from the file with `--source-url` set to the URL, or pass a custom
`Fetcher` in Python (see [Configuration](/knowledge/docs/configuration/#fetching)).

## `update` reports `conflict ... (edited by hand while the source changed; not overwritten)`

Someone edited the concept's title, description, or body, and its source
section changed too. The concept was not written, and the command exits 1.
See [Resolving a conflict](/knowledge/docs/concepts/#resolving-a-conflict).

## `update` reports `conflict ... (a file this tool did not write; not overwritten)`

A new section maps to a path where a file already exists without
`x-knowledge-provenance`. Move or rename that file and run `update` again.
This also happens after `knowledge migrate`, because 0.1 concepts carry no
provenance; build into a new directory instead.

## `update --check` reports changes right after a build

Use the same options for both: the same `--depth` and the same
`--source-url`. A different depth gives different concept ids.

## Every concept says `unverified`

The extractor's quotes were not found in the section text. With a model this
usually means it paraphrased inside the quotes. Look at
`x-knowledge-provenance.quotes` in the concept. Review the concept and record
a human verification, or try another model.

## A human review no longer counts

`knowledge status` shows `machine-confirmed` for a concept that someone
verified. The concept was regenerated after the review, so the review is
older than `generated.at` and is not current (§5.3). Review the new content
and run `knowledge verify` again.

`verify` also prints this note when the event is already older than
`generated.at`, which can happen when a build used `--now` with a future
time:

```text
note: generated.at (2026-12-08T10:00:00Z) is later than now, so this event is not current (SPEC.md section 5.3)
```

## `knowledge: 'ana' is not an actor such as human:<id> (SPEC.md section 7)`

`--by` needs an actor with a scheme, for example `--by human:ana`.

## `knowledge: no concept 'naming' in /path/to/bundle`

Use the full concept id, which includes directories:
`python-style-rules/naming`. `knowledge status BUNDLE` lists them.

## `knowledge: superseded_by '/nope.md' is not in the bundle`

`--superseded-by` must point to a file in the bundle. Use a bundle-absolute
path such as `/on-call.md`, or a path relative to the deprecated concept.

## Lint warning `W116 sources[0].resource '../guide.md' does not resolve`

The bundle was built from a local file without `--source-url`. Each concept
then cites the source by a path relative to its own directory, which stops
resolving when the bundle or the source file moves. Rebuild with
`--source-url` set to the document's public URL, so the citation does not
depend on where the files live.

## Lint warning `W115 link target '...' is not in the bundle`

A relative link in the source points to something that is not a concept,
such as `google_python_style.vim`. For a local source without
`--source-url` the compiler rewrites such links relative to the source
file, so they break when files move. Build with `--source-url` so relative
links become absolute URLs.

## Lint error `E004 an index.md below the bundle root has no frontmatter`

The rule is that subdirectory `index.md` files must not have frontmatter (§8).
This is typical of bundles written by knowledge 0.1. Run
`knowledge migrate BUNDLE`.

## Lint warning `W125 add okf_version: "0.3" to the root index.md`

Add `okf_version: "0.3"` to the root `index.md` frontmatter, or run
`knowledge migrate BUNDLE`.

## `knowledge: missing-dir is not a directory`

`lint`, `status`, `verify`, `deprecate`, and `migrate` need an existing
bundle directory.

## The command is not found

Check that the environment where you installed `knowledge` is active, and
that `knowledge --version` prints `knowledge 0.2.0`. If it prints `0.1.x`,
upgrade: the 0.1 commands (`create`, `remove`) no longer exist.
