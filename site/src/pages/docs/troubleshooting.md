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

## A build stopped halfway (crash, Ctrl-C, killed, out of disk)

Run the same command again. Every file is written atomically (to a
temporary file, then renamed), the log is written before the concepts it
lists, and the manifest last, so an interrupted build leaves a bundle that
the next build finishes: the result is byte-for-byte the bundle an
uninterrupted build would have written. Leftover temporary files
(`.NAME.PID.THREAD.tmp`) are removed by the next build. This is tested by
killing builds at random moments
([`scripts/fault_inject.py`](https://github.com/sachncs/knowledge/blob/master/scripts/fault_inject.py)).

Drafts are cached as each section finishes, so only the sections without a
cached draft are sent to the model again.

## Unreadable documents

When a folder, glob, or bucket contains a document that cannot be read, the
build skips it and goes on:

```text
skipped     scan.pdf: no text layer (scanned PDF?); pass --ocr to transcribe it
1 document(s) skipped; their concepts were kept as they were
```

Concepts from earlier builds of a skipped document are kept, not retired,
so a temporary failure never deletes knowledge. The exit status is 0, or 1
with `--strict`. `--report FILE` records each skipped document with its
reason code. When the source is a single document, the same problems stop
the build with exit status 2 and the message `knowledge: ...`.

<!-- BEGIN GENERATED: reasons -->

| Reason | What happened | What to do |
|---|---|---|
| `unreadable` | The file or URL could not be read: missing, no permission, or a network error after retries. | Check the path or URL; for URLs, retry or raise the fetcher timeout. |
| `missing-extra` | The document needs an optional dependency that is not installed. | Install the extra the message names, such as `pip install 'knowledge[pdf]'`. |
| `config` | The source location or its options are malformed, such as a database URL SQLAlchemy cannot parse or an `env:NAME` variable that is not set. | Fix the location or option the message names. |
| `empty` | A folder, glob, or bucket prefix holds no supported documents. | Check the path or pattern; supported are Markdown, HTML, and PDF. |
| `too-large` | The document is larger than `--max-size` (default 200 MiB), or a PDF has more pages than the reader accepts. | Raise `--max-size` if the document is trusted, or split it. |
| `encrypted` | The PDF is encrypted with a password. | Decrypt it first, for example `qpdf --decrypt --password=... in.pdf out.pdf`. |
| `parse` | The document is damaged or not what its extension says. | Open it in a viewer; re-export or repair it (`qpdf in.pdf out.pdf`). |
| `no-text` | The PDF has no text layer: it is scanned, or its text is drawn as shapes. | Pass `--ocr` to transcribe the pages with a vision model (sends page images to the model provider). |
| `timeout` | Parsing took longer than `--doc-timeout` (default 120 s); the worker was stopped. | Raise `--doc-timeout` for large trusted documents. |
| `memory` | Parsing needed more than `--doc-memory` (default 2048 MiB). Enforced on Linux. | Raise `--doc-memory` for large trusted documents. |
| `crash` | The reader process died, or an internal error occurred while parsing. | Report it with the document if you can share it; the rest of the build is unaffected. |
| `ocr` | The vision model call failed, or a page could not be rendered for it. | Check the model id and API key; failed pages are retried on the next build. |
| `budget` | OCR would exceed `--ocr-budget` pages for this build (default 500). | Raise `--ocr-budget`, or run the build again: documents already built are not read again, so each run continues where the last one stopped. |

<!-- END GENERATED: reasons -->

## A database source fails

- `knowledge: database sources need the sql extra`: install
  `knowledge[sql]`.
- `knowledge: cannot read postgresql+psycopg://host/db: ... No module named
  'psycopg'` (or another driver): install the driver the URL names, such as
  `psycopg[binary]` for `postgresql+psycopg://` or `pymysql` for
  `mysql+pymysql://`.
- `knowledge: environment variable NAME is not set`: export the variable
  that `env:NAME` refers to.
- The connection hangs: the connect and statement timeout is
  `--doc-timeout` (default 120 s). Check the host and firewall.
- A table is missing: only tables and views the connecting role can see are
  read, in every schema except the system ones. Grant the role `SELECT` (or
  at least visibility) on the table.

## A bucket source fails

- `knowledge: s3:// sources need an extra`: install `knowledge[s3]`
  (`[gcs]` for `gs://`, `[azure]` for `az://`).
- Access denied: credentials come from the provider's usual chain. For
  S3-compatible servers (MinIO, SeaweedFS, R2), pass
  `--storage-option endpoint_url=https://...`.
- `knowledge: no supported documents in s3://...` (reason `empty`): check
  the prefix ends with `/` and holds `.md`, `.html`, or `.pdf` objects.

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
that `knowledge --version` prints `knowledge 0.3.0`. If it prints `0.1.x`,
upgrade: the 0.1 commands (`create`, `remove`) no longer exist.
