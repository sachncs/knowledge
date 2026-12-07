---
layout: ../../layouts/DocsLayout.astro
---

# CLI reference

The `knowledge` command compiles a source document into an OKF v0.3 bundle,
checks bundles, and records curation decisions.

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

## Exit status

| Code | Meaning |
|---|---|
| `0` | Success. |
| `1` | The command ran and found something the caller asked to fail on: lint errors (or warnings with `--strict`), pending changes with `update --check`, or conflicts after `build`/`update`. |
| `2` | Usage error, or a runtime error such as an unreadable source, a failed model call, an unknown concept id, or a malformed actor. The message starts with `knowledge:` on stderr. |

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

`SOURCE` is an `http(s)` URL or a file path. HTML is detected from the
`Content-Type` or the `.html`/`.htm` extension; anything else is read as
Markdown.

| Option | Default | Meaning |
|---|---|---|
| `--offline` | off | Copy sections verbatim. No model calls. Excludes `--model`. |
| `--model ID` | `$KNOWLEDGE_MODEL`, else `anthropic/claude-sonnet-5-5` | litellm model id used to draft each concept. |
| `--depth N` | `2` | Heading levels, below the document title, that become directories and concepts. Deeper headings stay inside their parent concept. |
| `--license SPDX` | none | `license` for the root `index.md`, added only when absent. |
| `--title TEXT` | source title | `title` for the root `index.md`, added only when absent. |
| `--description TEXT` | none | `description` for the root `index.md`, added only when absent. |
| `--source-url URL` | none | Canonical URL to record in `sources[].resource` for a local source. Relative links in the source are made absolute against it. |
| `--source-modified T` | none | Recorded as `sources[].last_modified`. For URL sources without `--source-url`, the HTTP `Last-Modified` header is used. |
| `--cache DIR` | `BUNDLE/.knowledge/cache` | Where model drafts are cached. |
| `--workers N` | `4` | Concurrent model calls. |
| `--review-every DAYS` | never | Set `stale_after` to `generated.at` plus DAYS on each concept written. Without it, `stale_after` is never written, and a value a person set is kept. |
| `--now T` | current time | Instant recorded in `generated.at` and `verified[].at`. For reproducible builds and replays. |

Output: one line per concept that is not unchanged, then a summary. Change
kinds are `added`, `regenerated`, `retired` (with `-> PATH` when the section
moved), and `conflict` (with the reason).

## update

`update` takes the same arguments as `build` and behaves the same, plus:

| Option | Meaning |
|---|---|
| `--check` | Write nothing. Print pending changes and exit 1 if there are any. |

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

| Option | Default | Meaning |
|---|---|---|
| `--format` | `text` | `text`, `json` (the shape of upstream `validate.py --json`, plus a `clause` per finding), or `sarif` (SARIF 2.1.0). |
| `--strict` | off | Also exit 1 on warnings. |
| `--now T` | current time | Instant used to decide whether `stale_after` has passed. |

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

| Option | Meaning |
|---|---|
| `--json` | Print a JSON array with `concept_id`, `type`, `tier`, `freshness`, `status`, `current_id`, `attestable`. |
| `--current` | Only concepts whose status is `stable` or `draft`. |
| `--now T` | Instant used for freshness. |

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

## deprecate

Retires concepts by setting `status: deprecated`. The file stays, so links to
it keep working.

```console
$ knowledge deprecate handbook/ releases/changelog --superseded-by /on-call.md
deprecated releases/changelog
```

| Option | Meaning |
|---|---|
| `--superseded-by PATH` | Also set `superseded_by`. The path must resolve to a file in the bundle. |
| `--purge` | Delete the file instead. Prefer deprecation (SPEC.md §5.4). |

A deprecation you make by hand is kept when `build` or `update` later
regenerates the concept. Only concepts the compiler itself retired (because
their section left the source) are revived when the section comes back.

## migrate

Upgrades a bundle written by knowledge 0.1 (OKF v0.1) to OKF v0.3.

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
