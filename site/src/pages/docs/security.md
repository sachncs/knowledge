---
layout: ../../layouts/DocsLayout.astro
---

# Security

## Supported versions

| Version | Supported |
|---|---|
| 0.3.x | Yes |
| 0.2.x and earlier | No; upgrade to 0.3 |

## Reporting a vulnerability

**Do not open a public GitHub issue.** Report security vulnerabilities
privately by email to **sachncs@gmail.com**.

You will receive an acknowledgment within 48 hours, and we will work with
you to understand the scope and impact of the issue.

| Event | Expected timeframe |
|---|---|
| Initial acknowledgment | 48 hours |
| Triage and investigation | 5 business days |
| Fix development | 10 business days |
| Patch release | 15 business days |

Public disclosure is delayed until a fix is available and users have had
reasonable time to upgrade. We will credit you in the advisory unless you
prefer otherwise.

## Threat model and safe use

`knowledge` reads documents it did not write and, when not `--offline`,
sends their text to a model provider. These are the boundaries.

### Untrusted documents

A PDF can be built to exhaust memory, loop forever, or trigger parser bugs.
`knowledge` assumes any document may be hostile:

- PDFs are parsed in a separate worker process, never in the process that
  writes the bundle. A worker that runs past `--doc-timeout` (default
  120 s) is killed; on Linux a worker is also capped at `--doc-memory`
  (default 2048 MiB) of address space. On macOS and Windows the memory cap
  is not enforced; the time limit still is. Run large untrusted batches on
  Linux, or in a container with a memory limit.
- A worker that crashes, is killed, or raises an unexpected error makes
  that one document `skipped`; the build goes on and the bundle is never
  half-written.
- Files larger than `--max-size` (default 200 MiB) are not read; URL
  downloads stop at the same size.
- These limits are tested: 1,121 real-world PDFs from the pdf.js test
  suite and 2,000 deliberately damaged ones were read with no hang and no
  crash of the build ([benchmark](/knowledge/docs/benchmark/)).
- Markdown and HTML are parsed as text; no scripts run, and nothing the
  document links to is fetched.

`--doc-timeout 0 --doc-memory 0` turns the isolation off. Use it only for
documents you trust.

### Credentials

- Model API keys are read by litellm from the environment
  (`ANTHROPIC_API_KEY`, and so on). They are never written to the bundle,
  the cache, or the build report.
- Database URLs may contain a password. Prefer `env:DATABASE_URL` so the
  URL stays out of shell history and process listings. The password is
  removed before the URL is recorded anywhere: `sources[].resource`, the
  manifest, and the report keep only the driver, host, port, and database.
  Tests check that a known password never appears in any written file.
- Use a read-only database role. `knowledge` only reads the schema and,
  with `--sample N`, `SELECT DISTINCT` values from each column; with the
  default `--sample 0` it reads no row data at all.
- Bucket credentials come from the provider's standard chain (environment,
  profile, instance role). Avoid passing secrets with `--storage-option`,
  which is visible in the process list; they are never written to the
  bundle.

### What leaves your machine

- With a model (the default), the text of every section is sent to the
  model provider you configured. With `--offline`, nothing is sent.
- With `--ocr`, **images of the scanned pages** are sent to the vision
  model. Do not use `--ocr` on documents that may not leave your
  organization unless the model runs inside it (litellm supports local and
  self-hosted models). `--ocr-budget` (default 500 pages a build) caps
  how many pages one run can send.
- With `--sample N`, sampled column values appear in the bundle, and are
  sent to the model unless `--offline` is set. Do not sample columns that
  hold personal or secret data.

### The bundle

A bundle is plain Markdown that agents will read and trust. Content copied
from a source carries any instructions that source contains; trust tiers
(`unverified`, `machine-confirmed`, `human-reviewed`) tell a consumer how
far to rely on each concept. Review concepts before marking them
`human:` verified.

### Dependencies

Keep `knowledge` and its dependencies up to date, and audit your
environment, for example with `pip-audit`. CI audits every extra's
dependency set on each change.
