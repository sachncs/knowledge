---
layout: ../../layouts/DocsLayout.astro
---

# Build report

`knowledge build --report FILE` (and `update`, and `update --check`) writes a
JSON record of the run. Use it to audit a build from CI or a scheduler
without parsing log lines: which documents were read, which were skipped
and why, what changed, and the exit code.

```console
$ knowledge build docs/ handbook/ --offline --report report.json
```

```json
{
  "command": "build",
  "documents": [
    {
      "detail": "docs/broken.pdf: cannot parse PDF: PdfStreamError('Stream has ended unexpectedly')",
      "path": "broken.pdf",
      "reason": "parse",
      "seconds": 0.145,
      "status": "skipped"
    },
    { "path": "install.md", "seconds": 0.001, "status": "read" },
    { "pages": 5, "path": "manual.pdf", "seconds": 0.008, "status": "read" },
    {
      "detail": "docs/scan.pdf: no text layer (scanned PDF?); pass --ocr to transcribe it",
      "path": "scan.pdf",
      "reason": "no-text",
      "seconds": 0.003,
      "status": "skipped"
    }
  ],
  "exit_code": 0,
  "format": "knowledge-build-report/1",
  "knowledge": "0.3.0",
  "source": "docs",
  "summary": {
    "changes": { "added": 6 },
    "documents": { "read": 2, "skipped": 2, "unchanged": 0 },
    "files_written": 11
  }
}
```

## Guarantees

- The report is written atomically, so a reader never sees half a file.
- It is written even when the run fails as a whole (exit code 2); then
  `documents` may be empty and `error` holds the message and reason.
- `source` never contains a password: database URLs keep only the driver,
  host, port, and database.
- The `format` field names the schema version. Within a version, fields are
  only added, never renamed or removed, so a consumer that ignores unknown
  fields keeps working.

## Fields

| Field | Meaning |
|---|---|
| `format` | `knowledge-build-report/1`. |
| `knowledge` | The version that wrote the report. |
| `command` | `build`, `update`, or `check` (`update --check`). |
| `source` | The source as given, with credentials removed. |
| `exit_code` | What the command exited with; see [exit status](/knowledge/docs/cli/#exit-status). |
| `documents[]` | One entry per document of the source. |
| `documents[].status` | `read` (parsed this run), `unchanged` (same content as the last build; not parsed again), or `skipped`. |
| `documents[].reason` | For `skipped`: a code from the table below. |
| `documents[].detail` | For `skipped`: the message, naming the location. |
| `documents[].seconds` | Time spent reading the document. |
| `documents[].pages`, `ocr_pages` | For PDFs: pages read, and pages transcribed by OCR. |
| `summary.documents` | Counts by status. |
| `summary.changes` | Counts by change kind (`added`, `regenerated`, `reread`, `moved`, `retired`, `conflict`, `unchanged`). |
| `summary.files_written` | Files written to the bundle (absent for `--check`). |
| `ocr` | With `--ocr`: `pages` sent to the model, `cached` pages reused, and the `budget`. |
| `error` | When the run failed as a whole: `message`, and `reason` (a code below, or `error`). |

## Reasons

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

## Schema

The schema is `knowledge.report.SCHEMA` (JSON Schema, draft 2020-12). Tests
validate real reports against it.

<!-- BEGIN GENERATED: report-schema -->

Format `knowledge-build-report/1`:

```json
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "title": "knowledge build report",
  "type": "object",
  "required": [
    "format",
    "knowledge",
    "command",
    "source",
    "exit_code",
    "documents",
    "summary"
  ],
  "properties": {
    "format": {
      "const": "knowledge-build-report/1"
    },
    "knowledge": {
      "type": "string"
    },
    "command": {
      "enum": [
        "build",
        "update",
        "check"
      ]
    },
    "source": {
      "type": "string"
    },
    "exit_code": {
      "enum": [
        0,
        1,
        2
      ]
    },
    "error": {
      "type": "object",
      "required": [
        "message",
        "reason"
      ],
      "properties": {
        "message": {
          "type": "string"
        },
        "reason": {
          "enum": [
            "unreadable",
            "missing-extra",
            "config",
            "empty",
            "too-large",
            "encrypted",
            "parse",
            "no-text",
            "timeout",
            "memory",
            "crash",
            "ocr",
            "budget",
            "error"
          ]
        }
      }
    },
    "documents": {
      "type": "array",
      "items": {
        "type": "object",
        "required": [
          "path",
          "status",
          "seconds"
        ],
        "properties": {
          "path": {
            "type": "string"
          },
          "status": {
            "enum": [
              "read",
              "unchanged",
              "skipped"
            ]
          },
          "reason": {
            "enum": [
              "unreadable",
              "missing-extra",
              "config",
              "empty",
              "too-large",
              "encrypted",
              "parse",
              "no-text",
              "timeout",
              "memory",
              "crash",
              "ocr",
              "budget"
            ]
          },
          "detail": {
            "type": "string"
          },
          "seconds": {
            "type": "number",
            "minimum": 0
          },
          "pages": {
            "type": "integer",
            "minimum": 0
          },
          "ocr_pages": {
            "type": "integer",
            "minimum": 0
          }
        },
        "additionalProperties": false
      }
    },
    "summary": {
      "type": "object",
      "required": [
        "documents",
        "changes"
      ],
      "properties": {
        "documents": {
          "type": "object",
          "properties": {
            "read": {
              "type": "integer"
            },
            "unchanged": {
              "type": "integer"
            },
            "skipped": {
              "type": "integer"
            }
          }
        },
        "changes": {
          "type": "object",
          "additionalProperties": {
            "type": "integer"
          }
        },
        "files_written": {
          "type": "integer"
        }
      }
    },
    "ocr": {
      "type": "object",
      "properties": {
        "pages": {
          "type": "integer",
          "minimum": 0
        },
        "cached": {
          "type": "integer",
          "minimum": 0
        },
        "budget": {
          "type": "integer",
          "minimum": 0
        }
      }
    }
  }
}
```

<!-- END GENERATED: report-schema -->

## Using it in CI

Fail a scheduled job when anything was skipped, but keep what was read:

```bash
knowledge update s3://docs-bucket/handbook/ bundle/ --report report.json --strict
```

Or decide in a script:

```bash
jq -e '.summary.documents.skipped == 0' report.json \
  || jq -r '.documents[] | select(.status == "skipped") | "\(.path): \(.reason)"' report.json
```
