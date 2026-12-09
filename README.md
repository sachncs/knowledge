<p align="center">
  <h1 align="center">knowledge</h1>
  <p align="center">Compile, lint, and curate OKF v0.3 knowledge bundles with verified provenance.</p>
  <p align="center">
    <a href="#install"><img src="https://img.shields.io/badge/python-3.12%20%7C%203.13-blue" alt="Python"></a>
    <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-green" alt="License"></a>
    <a href="https://github.com/sachncs/knowledge/actions"><img src="https://img.shields.io/github/actions/workflow/status/sachncs/knowledge/ci.yml?branch=master" alt="CI"></a>
    <a href="https://pypi.org/project/knowledge/"><img src="https://img.shields.io/pypi/v/knowledge" alt="PyPI"></a>
    <a href="SECURITY.md"><img src="https://img.shields.io/badge/security-policy-blue" alt="Security"></a>
    <a href="https://sachncs.github.io/knowledge/"><img src="https://img.shields.io/badge/site-sachncs.github.io%2Fknowledge-indigo" alt="Site"></a>
  </p>
</p>

`knowledge` turns documents (Markdown, HTML, and PDF; one file, a folder, a
bucket, or a database schema) into an
[Open Knowledge Format (OKF) v0.3](spec/okf-v0.3/SPEC.md) bundle: a directory
of Markdown concept files that an AI agent can read. It then keeps the bundle
in step with its sources, checks it against the spec, and records who reviewed
what.

It has three parts:

- **Compiler** (`build`, `update`). Splits the source by headings, writes one
  concept per section, and records where each concept came from. On later runs
  it merges instead of overwriting.
- **Linter** (`lint`). Checks any OKF bundle, not only ones this tool wrote.
  Every finding cites a clause of the spec. Text, JSON, and SARIF output.
- **Curation** (`status`, `verify`, `deprecate`, `migrate`). Shows the trust
  tier and freshness of each concept, records human review, and retires
  concepts without deleting them.

## Why

An agent skill can write a bundle once. Teams that keep a bundle in a
repository need more than that:

- **Reproducible output.** Sectioning and concept ids are deterministic.
  Model drafts are cached by section content, so a committed cache replays a
  model build with no API calls.
- **Safe updates.** Unchanged sections are not rewritten. Hand edits are
  reported as conflicts and never overwritten. Removed sections are deprecated,
  not deleted.
- **Checkable provenance.** Each concept names its source section. A concept
  is marked machine-confirmed only when every quote the extractor cited is
  found verbatim in that section. Human review is a separate, explicit step.

See [ADR-003](site/src/pages/docs/decisions/0003-okf-v0-3-compiler-and-linter.md)
for the design decision.

## Install

Python 3.12 or later.

```bash
pip install knowledge
# or the latest code:
pip install "git+https://github.com/sachncs/knowledge@master"
```

Optional extras, by source:

| Extra | Adds |
|---|---|
| `knowledge[pdf]` | PDF documents (pypdf, pdfminer.six). Install poppler's `pdftotext` too for the second, independent quote check. |
| `knowledge[s3]`, `[gcs]`, `[azure]` | Buckets and containers, through fsspec. |
| `knowledge[sql]` | Database schemas, through SQLAlchemy. Add the driver for your database (`psycopg`, `pymysql`, ...). |
| `knowledge[ocr]` | `--ocr` for scanned PDFs: pages are rendered with pypdfium2 and transcribed by a vision model through litellm. |

## Quickstart

Build a bundle without a model. `--offline` copies each section verbatim, so
no API key is needed:

```console
$ knowledge build pyguide.md pyguide/ --offline --license CC-BY-3.0 \
    --source-url https://google.github.io/styleguide/pyguide.html
added       background
added       python-language-rules/lint
added       python-language-rules/imports
...
added       parting-words
40 added, 0 regenerated, 0 retired, 0 conflict, 0 unchanged; 44 file(s) written

$ knowledge lint pyguide/
44 files checked: 0 errors, 0 warnings, 0 info. The bundle is conformant.

$ knowledge verify pyguide/ python-style-rules/naming --by human:ana
verified python-style-rules/naming: human-reviewed

$ knowledge status pyguide/
CONCEPT                                     TIER               FRESHNESS  STATUS      ATTESTABLE
background                                  machine-confirmed  unknown    stable      no
...
python-style-rules/naming                   human-reviewed     unknown    stable      no
```

To have a model rewrite each section instead, drop `--offline` and set the
provider's API key in the environment:

```bash
export ANTHROPIC_API_KEY=...        # read from the environment; never put keys in files
knowledge build https://google.github.io/styleguide/pyguide.html pyguide/
```

The default model is `anthropic/claude-sonnet-5-5`. Override it with
`--model` or `$KNOWLEDGE_MODEL`. Any [litellm](https://docs.litellm.ai/)
model id works, with that provider's usual environment variable.

When the source changes, run `knowledge update` with the same arguments.
`knowledge update --check` writes nothing and exits 1 if the bundle is out of
date.

## Sources

The `SOURCE` argument of `build` and `update` can be any of these.

| Source | Example | Concepts |
|---|---|---|
| A Markdown or HTML file or URL | `docs/guide.md`, `https://.../guide.html` | One per section. |
| A PDF file or URL | `manual.pdf` | One per section. Headings come from the PDF outline, else from typography, else one per page. `resource` ends in `#page=N`. |
| A folder or glob | `docs/`, `'reports/**/*.pdf'` | Each document under a directory named after its path. |
| A bucket prefix | `s3://bucket/docs/`, `gs://...`, `az://...` | As for a folder. `resource` names the object version. |
| A database | `env:APP_DSN` | One per table and view: columns, keys, indexes, comments. Foreign keys become links. |

**PDF.** Text is read with its layout: columns in reading order, running
headers and footers removed, hyphenated words joined. Scanned pages, with no
text layer, are refused unless you pass `--ocr` (needs `knowledge[ocr]`): each
such page is then rendered and transcribed to Markdown by the `--model`
vision model, and only those pages are sent. Concepts built from transcribed
pages record `transcribed_by` in their provenance, since their text is model
output, not the PDF's; poppler cannot confirm them. Transcriptions are cached
in `.knowledge/cache/ocr/`, so a rebuild costs nothing. Every quote a concept cites is found in the
text again; with poppler installed, `process:knowledge-pdfcheck` confirms the
quotes in poppler's own extraction of those pages too. A new reader version
on unchanged bytes refreshes provenance and keeps human reviews.

**Folders, globs, and buckets.** Hidden files are skipped. The bundle keeps
`.knowledge/manifest.json`, so an update parses only documents that changed
and recognises a moved document by its bytes (its concepts move, reviews
intact). A document that moved *and* changed retires its old concepts with
`superseded_by`. In a bucket, unchanged objects are recognised by ETag and
not downloaded. Credentials come from the provider's usual chain and are
never written; pass endpoints with `--storage-option endpoint_url=...`.

**Databases.** Give the URL as `env:NAME` so the password stays out of shell
history; the recorded `resource` has no user, password, or query string. No
row values are read unless you pass `--sample N` (row counts and N distinct
values per column). Each concept is confirmed against a second, fresh read of
the catalog (`process:knowledge-schemacheck`), and `update --check` reports
schema drift. On PostgreSQL, `sources[].usage_count` and `usage_window`
record how often each table was scanned.

**Documents you did not write.** PDFs are parsed in worker processes with a
time limit (`--doc-timeout`, default 120 s) and, on Linux, a memory limit
(`--doc-memory`, default 2048 MiB); documents over `--max-size` (200 MiB)
are not read. A document that is damaged, encrypted, scanned, too large, or
too slow is skipped with a reason code and keeps its earlier concepts; the
rest of the build goes on. `--strict` turns any skip into exit 1, and
`--report FILE` writes every document's outcome as JSON. Every file is
written atomically, so a build killed at any moment is finished by the next
one. See [Security](site/src/pages/docs/security.md).

Google Cloud Storage and Azure sources are experimental (tested only
through the code they share with S3), and OCR accuracy has not been
measured; see the [roadmap](ROADMAP.md).

## What a concept looks like

```markdown
---
type: Reference
title: Naming
description: ...
tags:
  - python style rules
generated: {by: knowledge/0.3.0, at: "2026-12-07T19:36:42Z"}
verified:
  - {by: process:knowledge-quotecheck, at: "2026-12-07T19:36:42Z"}
  - {by: human:ana, at: "2026-12-07T19:36:55Z"}
sources:
  - id: google-python-style-guide
    resource: https://google.github.io/styleguide/pyguide.html#naming
    title: 'Google Python Style Guide: Naming'
x-knowledge-provenance:
  section: [...]
  digest: 5d43...      # SHA-256 of the section's heading path and text
  text: a1bf...        # SHA-256 of the section's text alone (detects moves)
  links: 356d...       # SHA-256 of where the section's fragment links point
  body: 7666...        # SHA-256 of title, description, and body as written
  extractor: knowledge/0.3.0
  quotes: {found: 46, missing: 0}
---

`module_name`, `package_name`, `ClassName`, ...[^google-python-style-guide]
```

The concept id (`python-style-rules/naming`) comes from the heading path.
`x-knowledge-provenance` is an OKF extension key the compiler uses to decide,
on the next run, whether the section or the concept changed.

## Commands

| Command | What it does |
|---|---|
| `knowledge build SOURCE BUNDLE` | Compile a file, URL, folder, glob, bucket prefix, or database into a bundle, merging with what is there. |
| `knowledge update SOURCE BUNDLE [--check]` | Same as `build`. `--check` writes nothing and exits 1 if changes are pending. |
| `knowledge lint BUNDLE [--format text\|json\|sarif] [--strict] [--now T]` | Check a bundle against OKF v0.3. Exits 1 on errors, or on warnings with `--strict`. |
| `knowledge status BUNDLE [--json] [--current] [--now T]` | Trust tier, freshness, lifecycle status, and attestability per concept. |
| `knowledge verify BUNDLE CONCEPT... --by human:<id>` | Record that someone confirmed a concept against its sources. |
| `knowledge deprecate BUNDLE CONCEPT... [--superseded-by PATH \| --purge]` | Retire a concept (`status: deprecated`), or delete its file with `--purge`. |
| `knowledge migrate BUNDLE` | Upgrade a bundle written by knowledge 0.1 to OKF v0.3. |

Main `build`/`update` options: `--offline`, `--model`, `--depth`, `--license`,
`--title`, `--description`, `--source-url`, `--source-modified`, `--cache`,
`--workers`, `--review-every DAYS`, `--now`; for sources, `--ocr`,
`--ocr-budget`, `--storage-option`, `--sample`; for failures, `--strict`,
`--report`, `--doc-timeout`, `--doc-memory`, `--max-size`. Exit status is 0
on success (including a build that skipped unreadable documents), 1 for
findings, pending changes, conflicts, or a skip under `--strict`, and 2 when
nothing was done. See the [CLI reference](site/src/pages/docs/cli.md).

## Python API

```python
from knowledge import Knowledge

k = Knowledge(offline=True)              # or Knowledge(model="anthropic/claude-sonnet-5-5")
result = k.build("guide.md", "bundle", license="CC-BY-4.0")
print(result.summary())                  # 3 added, 0 regenerated, 0 retired, 0 conflict, 0 unchanged

report = k.lint("bundle")
print(report.is_conformant)              # True

k.verify("bundle", "releases/versioning", by="human:ana")
for row in k.status("bundle"):
    print(row.concept_id, row.tier)      # releases/versioning human-reviewed

pending = k.check("guide.md", "bundle")  # [] when the bundle is current
```

See the [Python API reference](site/src/pages/docs/api.md).

## CI

The repository ships a composite GitHub Action that lints a bundle, uploads a
SARIF report for code scanning, and optionally fails when the bundle is out of
date with its source:

```yaml
permissions:
  contents: read
  security-events: write
steps:
  - uses: actions/checkout@v4
  - uses: sachncs/knowledge@master
    with:
      bundle: pyguide
      source: docs/pyguide.md
      source-url: https://google.github.io/styleguide/pyguide.html
      strict: "true"
  - uses: github/codeql-action/upload-sarif@v3
    if: always()
    with:
      sarif_file: knowledge.sarif
```

And a [pre-commit](https://pre-commit.com/) hook:

```yaml
repos:
  - repo: https://github.com/sachncs/knowledge
    rev: master
    hooks:
      - id: knowledge-lint          # or knowledge-lint-strict
        args: [pyguide]
```

## How it is tested

- **Conformance tests, one or more per spec clause.**
  [`spec/clauses.yaml`](spec/clauses.yaml) lists every normative clause of
  OKF v0.3. A coverage test fails if an in-scope clause has no test, or if a
  test cites a clause that does not exist.
- **Differential test against upstream `validate.py`.** The linter reuses the
  upstream finding codes (`E0xx`, `W1xx`, `I2xx`), so both tools are run on
  the upstream example bundles and on single-mutation copies of them, and
  their findings are compared. Codes `K301` and `K302` are checks only this
  tool makes.
- **Property tests** (Hypothesis) for lossless frontmatter round-trips and
  trust-tier invariants, such as "a later `generated.at` never raises the
  tier".
- **History replay.** [`scripts/replay_history.py`](scripts/replay_history.py)
  replays recent commits of the Google Python Style Guide through
  `knowledge update` and checks that each step changes exactly the concepts
  whose sections changed, lints clean, is idempotent, and matches a fresh
  build.
- **Real servers.** Store tests run against moto and a real S3-compatible
  server (SeaweedFS); database tests against SQLite, PostgreSQL, and MySQL.
- **Hostile input and crashes.** PDF fuzzing; the 1,121-file pdf.js corpus
  and 2,000 damaged copies of it with zero failures; and
  [`scripts/fault_inject.py`](scripts/fault_inject.py), which kills real
  builds with SIGKILL and checks the next build produces the same bytes as
  an uninterrupted one.
- **Docs that run.** Every tutorial command and its output is executed in CI
  ([`scripts/run_tutorials.py`](scripts/run_tutorials.py)), and the CLI and
  API reference tables are generated from the code.
- **Packaging.** The wheel is installed alone with each extra, at the newest
  and the lowest allowed dependency versions, smoke-tested, and audited with
  pip-audit.

For extraction quality on a real document, and the robustness and crash
results, see [BENCHMARK.md](BENCHMARK.md).

## Development

```bash
pip install -e ".[dev]"
pytest
ruff check knowledge/ tests/ scripts/ && ruff format --check knowledge/ tests/ scripts/
mypy knowledge/
python scripts/gen_reference.py --check   # reference docs match the code
python scripts/run_tutorials.py           # tutorial commands and output
```

See [CONTRIBUTING.md](CONTRIBUTING.md). Documentation pages live in
[`site/src/pages/docs/`](site/src/pages/docs/) and are published at
<https://sachncs.github.io/knowledge/>.

## Project links

- [CHANGELOG.md](CHANGELOG.md), [ROADMAP.md](ROADMAP.md)
- [SECURITY.md](SECURITY.md), [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md)
- The vendored spec: [`spec/okf-v0.3/SPEC.md`](spec/okf-v0.3/SPEC.md)
  (Apache-2.0, pinned to upstream commit `527e81a`)

## License

[MIT](LICENSE) © 2026 Sachin
