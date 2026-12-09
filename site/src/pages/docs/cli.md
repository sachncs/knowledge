---
layout: ../../layouts/DocsLayout.astro
---

# CLI reference

The `knowledge` command compiles documents, folders, buckets, and database
schemas into an OKF v0.3 bundle, checks bundles, and records curation
decisions.

## Synopsis

```text
knowledge build     SOURCE BUNDLE [build options]
knowledge update    SOURCE BUNDLE [build options] [--check]
knowledge lint      BUNDLE [--format text|json|sarif] [--strict] [--now T]
knowledge status    BUNDLE [--json] [--current] [--now T]
knowledge verify    BUNDLE CONCEPT... --by ACTOR
knowledge deprecate BUNDLE CONCEPT... [--superseded-by PATH | --purge]
knowledge migrate   BUNDLE
knowledge --version
```

`CONCEPT` is a concept id: the bundle-relative path without `.md`, for
example `python-style-rules/naming`. A leading `/` or a trailing `.md` is
accepted.

Times (`--now`, `--source-modified`) are RFC 3339 date-times with an offset,
for example `2026-12-08T00:00:00Z`.

The option tables on this page are generated from the command's own
`--help`, so they always match the installed version.

## Exit status

| Code | Meaning |
|---|---|
| `0` | Success. A build that skipped unreadable documents still exits 0 unless `--strict` is given; the skipped documents are listed on stderr and in `--report`. |
| `1` | The command ran and found something the caller asked to fail on: lint errors (or warnings with `--strict`), pending changes with `update --check`, conflicts after `build`/`update`, or a skipped document with `--strict`. |
| `2` | Nothing was done: a usage error, or a source that cannot be read as a whole (a missing file, an unreadable single document, an empty folder, a database that refuses the connection), a failed model call, an unknown concept id, or a malformed actor. The message starts with `knowledge:` on stderr. |

## build

Compiles a source into a bundle. If the bundle already exists, `build` merges
with it (see [merge rules](/knowledge/docs/concepts/#merge-not-overwrite)), so
running it twice is safe.

```console
$ knowledge build guide.md handbook/ --offline --review-every 90 \
    --source-url https://example.com/handbook.html --now 2026-12-08T09:00:00Z
added       releases/versioning
added       releases/changelog
added       on-call
3 added, 0 regenerated, 0 retired, 0 conflict, 0 unchanged; 6 file(s) written
```

<!-- BEGIN GENERATED: cli-build -->

| Argument | Meaning |
|---|---|
| `SOURCE` | URL or path of a Markdown, HTML, or PDF document, or a directory or quoted glob ("docs/**/*.pdf") of them; each document compiles under its own directory |
| `BUNDLE` | bundle directory; created, or merged into if it exists |
| `--model MODEL` | litellm model id (default: $KNOWLEDGE_MODEL or anthropic/claude-sonnet-5-5) |
| `--offline` | copy sections verbatim; no model calls |
| `--depth DEPTH` | heading levels per concept |
| `--title TITLE` | bundle title, when the root index has none |
| `--description DESCRIPTION` | bundle description, when absent |
| `--license LICENSE` | SPDX license of the bundle content, when absent |
| `--source-url SOURCE_URL` | canonical URL to record for a local source |
| `--source-modified SOURCE_MODIFIED` | when the source last changed |
| `--cache CACHE` | draft and OCR cache (default: BUNDLE/.knowledge/cache) |
| `--workers WORKERS` | concurrent model calls |
| `--review-every DAYS` | set stale_after this many days after each (re)generation; default: never |
| `--now NOW` | instant to record (for replays) |
| `--ocr` | transcribe PDF pages with no text layer using the --model vision model |
| `--ocr-budget PAGES` | most pages one run may send for OCR; 0 for no limit (default 500) |
| `--strict` | exit 1 if any document of the source was skipped |
| `--report FILE` | write a JSON report of every document's outcome (see docs: build report) |
| `--sample N` | for a database, read row counts and N distinct values per column (default 0) |
| `--storage-option KEY=VALUE` | fsspec option for s3://, gs://, az:// sources, e.g. endpoint_url=URL; repeatable |

Limits for untrusted documents:

| Argument | Meaning |
|---|---|
| `--doc-timeout SECONDS` | time to parse one document, and the database/store network timeout (default 120; 0 with --doc-memory 0 parses in-process) |
| `--doc-memory MIB` | memory to parse one document, enforced on Linux (default 2048) |
| `--max-size MIB` | largest document read (default 200) |

<!-- END GENERATED: cli-build -->

Output: one line per concept that is not unchanged, then a summary. Change
kinds are `added`, `regenerated`, `reread` (the reader changed, the content
did not), `moved`, `retired` (with `-> PATH` when the section moved), and
`conflict` (with the reason).

### Sources

| `SOURCE` | Read as |
|---|---|
| `guide.md`, `https://example.com/guide.html` | One document. HTML is detected from the `Content-Type` or the `.html`/`.htm` extension, PDF from `%PDF-` or `.pdf`; anything else is Markdown. |
| `docs/`, `"docs/**/*.pdf"` | Every Markdown, HTML, and PDF file under the folder, or matching the quoted glob. Each document compiles under its own directory, named after its path. Hidden files and folders are skipped. |
| `s3://bucket/prefix/`, `gs://…`, `az://…` | The objects under the prefix, like a folder. Needs `knowledge[s3]`, `[gcs]`, or `[azure]`. Credentials come from the provider's usual chain (environment, profile, instance role); pass endpoints and other settings with `--storage-option KEY=VALUE`. Object versions are recorded when the bucket keeps them. |
| `postgresql+psycopg://host/db`, `sqlite:///shop.db`, `env:DATABASE_URL` | One concept per table and view, with columns, keys, indexes, links, and comments. Needs `knowledge[sql]` and the database's driver. `env:NAME` reads the URL from an environment variable. The password is never written to the bundle or the report. |

See [Sources](/knowledge/docs/sources/) for what each reader extracts and how
changes are detected.

### Unreadable documents

A folder, glob, or bucket can contain documents that cannot be read:
damaged, encrypted, scanned without `--ocr`, too large, or too slow to
parse. Such a document is **skipped**: it is listed on stderr, its concepts
from earlier builds are kept as they were (not retired), and the rest of the
build goes on.

```console
$ knowledge build docs/ handbook/ --offline
skipped     broken.pdf: cannot parse PDF: PdfStreamError('Stream has ended unexpectedly')
skipped     scan.pdf: no text layer (scanned PDF?); pass --ocr to transcribe it
2 document(s) skipped; their concepts were kept as they were
added       install/linux
...
6 added, 0 regenerated, 0 retired, 0 conflict, 0 unchanged; 11 file(s) written
```

With `--strict` the build still writes what it read, then exits 1. Each
skip has a stable reason code; [Troubleshooting](/knowledge/docs/troubleshooting/#unreadable-documents)
says what each means and what to do. When the source is a single document
that cannot be read, nothing is written and the exit status is 2.

### Limits for untrusted documents

PDFs are parsed in a separate worker process with a time limit
(`--doc-timeout`, default 120 s) and a memory limit (`--doc-memory`, default
2048 MiB, enforced on Linux). A document that exceeds either is skipped with
reason `timeout` or `memory`, and a reader that crashes is skipped with
reason `crash`; the build itself is unaffected. Files larger than
`--max-size` (default 200 MiB) are not read. `--doc-timeout` is also the
network timeout for databases and buckets. `--doc-timeout 0 --doc-memory 0`
parses in-process with no limits, for trusted input. See
[Security](/knowledge/docs/security/).

### Build report

`--report FILE` writes a JSON record of the run: each document's status
(`read`, `unchanged`, or `skipped` with a reason), time, and page counts;
the changes by kind; OCR pages; and the exit code. It is written even when
the run fails. See [Build report](/knowledge/docs/build-report/) for the
schema.

## update

`update` takes the same arguments as `build` and behaves the same, plus:

<!-- BEGIN GENERATED: cli-update -->

| Argument | Meaning |
|---|---|
| `SOURCE` | URL or path of a Markdown, HTML, or PDF document, or a directory or quoted glob ("docs/**/*.pdf") of them; each document compiles under its own directory |
| `BUNDLE` | bundle directory; created, or merged into if it exists |
| `--model MODEL` | litellm model id (default: $KNOWLEDGE_MODEL or anthropic/claude-sonnet-5-5) |
| `--offline` | copy sections verbatim; no model calls |
| `--depth DEPTH` | heading levels per concept |
| `--title TITLE` | bundle title, when the root index has none |
| `--description DESCRIPTION` | bundle description, when absent |
| `--license LICENSE` | SPDX license of the bundle content, when absent |
| `--source-url SOURCE_URL` | canonical URL to record for a local source |
| `--source-modified SOURCE_MODIFIED` | when the source last changed |
| `--cache CACHE` | draft and OCR cache (default: BUNDLE/.knowledge/cache) |
| `--workers WORKERS` | concurrent model calls |
| `--review-every DAYS` | set stale_after this many days after each (re)generation; default: never |
| `--now NOW` | instant to record (for replays) |
| `--ocr` | transcribe PDF pages with no text layer using the --model vision model |
| `--ocr-budget PAGES` | most pages one run may send for OCR; 0 for no limit (default 500) |
| `--strict` | exit 1 if any document of the source was skipped |
| `--report FILE` | write a JSON report of every document's outcome (see docs: build report) |
| `--sample N` | for a database, read row counts and N distinct values per column (default 0) |
| `--storage-option KEY=VALUE` | fsspec option for s3://, gs://, az:// sources, e.g. endpoint_url=URL; repeatable |
| `--check` | write nothing; exit 1 if the bundle is stale |

Limits for untrusted documents:

| Argument | Meaning |
|---|---|
| `--doc-timeout SECONDS` | time to parse one document, and the database/store network timeout (default 120; 0 with --doc-memory 0 parses in-process) |
| `--doc-memory MIB` | memory to parse one document, enforced on Linux (default 2048) |
| `--max-size MIB` | largest document read (default 200) |

<!-- END GENERATED: cli-update -->

```console
$ knowledge update guide.md handbook/ --offline --check
added       security
1 pending change(s)
$ echo $?
1
```

`--check` does not call the model, so it needs no API key. Pass the same
`--source-url` and `--depth` that the build used.

## lint

Checks a bundle against OKF v0.3. It reads any OKF bundle.

<!-- BEGIN GENERATED: cli-lint -->

| Argument | Meaning |
|---|---|
| `BUNDLE` | bundle directory to check |
| `--format {json,sarif,text}` | output format: text, json (upstream validate.py shape), or sarif 2.1.0 |
| `--strict` | also fail on warnings |
| `--now NOW` | instant for staleness checks |

<!-- END GENERATED: cli-lint -->

```console
$ knowledge lint handbook/ --now 2027-04-01T00:00:00Z
on-call.md:13: info I201 the concept is stale: stale_after 2027-03-08T09:00:00Z has passed (section 5.5)
releases/changelog.md:14: info I201 the concept is stale: stale_after 2027-03-08T09:00:00Z has passed (section 5.5)
releases/versioning.md:14: info I201 the concept is stale: stale_after 2027-03-08T09:00:00Z has passed (section 5.5)
6 files checked: 0 errors, 0 warnings, 3 info. The bundle is conformant.
```

JSON output (`bundle` is the absolute path):

```json
{
  "bundle": "/home/ana/pyguide",
  "okf_version": "0.3",
  "files_checked": 44,
  "errors": 0,
  "warnings": 1,
  "info": 0,
  "findings": [
    {
      "path": "background.md",
      "line": 26,
      "level": "warning",
      "code": "W115",
      "clause": "OKF-6.1-accept-broken-links",
      "message": "link target 'google_python_style.vim' is not in the bundle (section 6.1)"
    }
  ]
}
```

Only errors make a bundle non-conformant. Codes:

- `E0xx` errors, `W1xx` warnings, and `I2xx` info use the same codes as the
  upstream `validate.py` for the same check.
- `K301` (a path field contains a space) and `K302` (two files differ only
  by case) are checks only `knowledge` makes. Both are warnings.

Every finding names the clause in
[`spec/clauses.yaml`](https://github.com/sachncs/knowledge/blob/master/spec/clauses.yaml)
that it enforces.

## status

Shows what a consumer would conclude about each concept.

```console
$ knowledge status pyguide/
CONCEPT                                        TIER               FRESHNESS  STATUS      ATTESTABLE
python-language-rules/conditional-expressions  machine-confirmed  unknown    deprecated  no -> python-language-rules/ternary-expressions
python-language-rules/lambda-functions         machine-confirmed  unknown    deprecated  no -> (no current version)
python-language-rules/ternary-expressions      machine-confirmed  unknown    stable      no
python-style-rules/naming                      human-reviewed     unknown    stable      no
```

| Column | Values |
|---|---|
| TIER | `unverified`, `machine-confirmed`, `human-reviewed`, from current `verified` events only. |
| FRESHNESS | `fresh`, `stale`, `malformed` (unparseable `stale_after`), or `unknown` (none set). |
| STATUS | `status` as written; `stable` when absent. |
| ATTESTABLE | `yes` only for an Attested Computation with a runtime, an attester, and a locatable computation. |

A `-> ID` suffix shows where `superseded_by` leads.

<!-- BEGIN GENERATED: cli-status -->

| Argument | Meaning |
|---|---|
| `BUNDLE` | bundle directory |
| `--json` | print JSON instead of a table |
| `--current` | only current concepts |
| `--now NOW` | instant for staleness checks |

<!-- END GENERATED: cli-status -->

`--json` prints an array of objects with `concept_id`, `type`, `tier`,
`freshness`, `status`, `current_id`, and `attestable`.

## verify

Records that an actor confirmed one or more concepts against their sources.
It appends `{by: ACTOR, at: now}` to `verified` and keeps earlier events.

```console
$ knowledge verify pyguide/ python-style-rules/naming --by human:ana
verified python-style-rules/naming: human-reviewed
```

`--by` is required and must be an actor in one of the two SPEC.md §7 forms:
`<scheme>:<id>` (`human:ana`, `team:docs`, `process:nightly`) or
`<producer>/<version>` (`my-agent/1.2`). Only `human:` actors raise a concept
to human-reviewed; `team:` and other actors give machine-confirmed. Use `human:` only when a person read the current
content.

The event counts only while it is not older than `generated.at`. When
`update` regenerates the concept, the tier drops back to machine-confirmed
until someone verifies again. `verify` prints a note on stderr if the event
is already older than `generated.at`.

`verify` changes only `verified`. It never touches the body or `generated`.

<!-- BEGIN GENERATED: cli-verify -->

| Argument | Meaning |
|---|---|
| `BUNDLE` | bundle directory |
| `CONCEPT` | concept id, e.g. guides/install |
| `--by BY` | actor, e.g. human:<id> (SPEC.md §7) |
| `--now NOW` | instant to record (default: the current time) |

<!-- END GENERATED: cli-verify -->

## deprecate

Retires concepts by setting `status: deprecated`. The file stays, so links to
it keep working.

```console
$ knowledge deprecate handbook/ releases/changelog --superseded-by /on-call.md
deprecated releases/changelog
```

<!-- BEGIN GENERATED: cli-deprecate -->

| Argument | Meaning |
|---|---|
| `BUNDLE` | bundle directory |
| `CONCEPT` | concept id, e.g. guides/install |
| `--superseded-by SUPERSEDED_BY` | path of the replacement concept |
| `--purge` | delete the file instead |
| `--now NOW` | instant to log (default: the current time) |

<!-- END GENERATED: cli-deprecate -->

`--superseded-by` must resolve to a file in the bundle. Prefer deprecation
to `--purge` (SPEC.md §5.4).

A deprecation you make by hand is kept when `build` or `update` later
regenerates the concept. Only concepts the compiler itself retired (because
their section left the source) are revived when the section comes back.

## migrate

Upgrades a bundle written by knowledge 0.1 (OKF v0.1) to OKF v0.3.

<!-- BEGIN GENERATED: cli-migrate -->

| Argument | Meaning |
|---|---|
| `BUNDLE` | bundle directory to upgrade in place |

<!-- END GENERATED: cli-migrate -->

```console
$ knowledge lint old/
index.md:1: warning W125 add okf_version: "0.3" to the root index.md (section 8.1)
rules/index.md:1: error E004 an index.md below the bundle root has no frontmatter (section 8)
rules/tabs.md:1: info I203 extension keys without the x- prefix: id (section 4.1)
3 files checked: 1 errors, 1 warnings, 1 info. The bundle is not conformant.

$ knowledge migrate old/
migrated index.md
migrated rules/index.md
2 file(s) changed

$ knowledge lint old/
rules/tabs.md:1: info I203 extension keys without the x- prefix: id (section 4.1)
3 files checked: 0 errors, 0 warnings, 1 info. The bundle is conformant.
```

It adds `okf_version: "0.3"` to the root `index.md` (creating one if missing)
and removes frontmatter from subdirectory `index.md` files. Concept files are
not changed: v0.1 concepts are valid v0.3 concepts, and unknown keys such as
`id` must be kept. Running it again changes nothing.

Migrated concepts carry no compiler provenance, so a later `build` into the
same directory treats them as files it did not write and reports conflicts
for matching ids. To recompile a 0.1 bundle, build into a new directory.
