---
layout: ../../layouts/DocsLayout.astro
---

# Sources

`knowledge build SOURCE BUNDLE` accepts one document, many documents, or a
database. This page says what each reader takes from its source, how changes
are detected on `update`, and what each needs installed.

| Source | Example | Install |
|---|---|---|
| Markdown or HTML file or URL | `guide.md`, `https://example.com/guide.html` | `pip install knowledge` |
| PDF file or URL | `manual.pdf` | `pip install 'knowledge[pdf]'` |
| Scanned PDF | `scan.pdf --ocr` | `pip install 'knowledge[ocr]'` |
| Folder or glob | `docs/`, `"docs/**/*.pdf"` | as for the documents in it |
| Bucket | `s3://bucket/prefix/`, `gs://…`, `az://…` | `knowledge[s3]`, `[gcs]`, `[azure]` |
| Database | `postgresql+psycopg://host/db`, `env:DATABASE_URL` | `knowledge[sql]` and the driver |

## One document

A Markdown, HTML, or PDF file, or an `http(s)` URL. Each heading down to
`--depth` levels below the title becomes a concept; deeper headings stay in
their parent's body. HTML is recognised by its `Content-Type` or a
`.html`/`.htm` extension, PDF by its `%PDF-` signature or a `.pdf`
extension. Everything else is read as Markdown.

Concept ids come straight from the headings: `## Install` under
`# Guide` becomes `install`, with no prefix.

## Many documents: folders, globs, and buckets

A directory, a quoted glob, or a bucket prefix is a **corpus**: every
`.md`, `.markdown`, `.html`, `.htm`, and `.pdf` file in it, in path order.
Hidden files and folders (names starting with `.`) are left out.

Each document compiles under its own directory, named after its path:

| Document | Concepts under |
|---|---|
| `docs/install.md` | `install/` |
| `docs/reports/2026/q3.pdf` | `reports/2026/q3/` |
| `docs/faq.md` and `docs/faq.html` | `faq-md/` and `faq-html/` |

### Updates

The bundle keeps a manifest (`.knowledge/manifest.json`) of what each
document was when last compiled: its digest, the reader version, and its
concepts. On `update`:

- A document whose bytes did not change is **not parsed again**; its
  concepts are reported `unchanged`. For buckets the object's ETag is
  compared first, so unchanged objects are not even downloaded.
- A changed document is read again; only concepts whose text changed are
  regenerated.
- A document that moved or was renamed, with the same bytes, keeps its
  concepts, which are reported `moved` and keep their verifications.
- A document that was deleted has its concepts `retired` (marked
  deprecated, not deleted).
- A document that cannot be read this time is `skipped`; its concepts are
  kept as they were. See [unreadable documents](/knowledge/docs/cli/#unreadable-documents).
- When a new version of `knowledge` reads a format differently (the PDF
  reader's version is recorded), affected documents are read again and
  their concepts reported `reread` if only the reading changed.

### Buckets

`s3://bucket/prefix/`, `gs://bucket/prefix/`, and `az://container/prefix/`,
and globs such as `s3://bucket/**/*.pdf`, are read through fsspec.

- **Credentials** come only from each provider's standard chain:
  environment variables, config files, or instance and workload identity.
  Nothing about them is written to the bundle.
- **Settings** such as an endpoint for an S3-compatible server go in
  `--storage-option KEY=VALUE` (repeatable), for example
  `--storage-option endpoint_url=http://127.0.0.1:9000`. In Python, pass
  `Knowledge(storage_options={...})`.
- **Versions**: when the bucket keeps object versions, each concept cites
  the exact version it was built from (`?versionId=` for S3,
  `?generation=` for GCS).
- **Limits**: a listing may hold at most 10,000 documents and 10 GiB in
  total; a larger listing stops the run (reason `too-large`) before anything
  is downloaded. An object over `--max-size` (200 MiB by default) is
  skipped without being downloaded.

S3 and S3-compatible servers are tested against moto and a real SeaweedFS
server in CI. Google Cloud Storage and Azure Blob Storage use the same
code path through fsspec but are not yet tested against the real services;
treat them as experimental.

## PDF

The PDF reader recovers headings in order of reliability:

1. **The bookmark outline**, when the PDF has one: its titles and levels
   are exact.
2. **Typography**: lines set larger than the body text, or wholly bold at
   body size, are headings; distinct styles become levels. Numbered
   headings (`2.1`, `2.1.3`) are re-levelled by their numbers.
3. **One section per page**, when neither finds anything.

Running headers, footers, and page numbers are removed, words hyphenated
across lines are joined, and two-column pages are read column by column.
Every concept records the pages it came from, and cites them as
`file.pdf#page=N`, which PDF viewers open at that page.

Measured on 520 arXiv papers, headings are recovered with a mean F1 of
0.84 against the papers' LaTeX source; see the
[benchmark](/knowledge/docs/benchmark/) for the method and the failures.

PDFs are parsed in a separate process with a time and memory limit; see
[limits for untrusted documents](/knowledge/docs/cli/#limits-for-untrusted-documents).
A PDF may have at most 2,000 pages.

### Scanned PDFs (`--ocr`)

A scanned page has no text layer. Without `--ocr` such a PDF is skipped
with reason `no-text`. With `--ocr`, each page that is mostly an image and
has almost no text is rendered and transcribed by the vision model named by
`--model` (any vision-capable litellm model); pages with a text layer are
read as usual. In Python, `Knowledge(ocr=True)` uses `model`, and
`Knowledge(ocr="MODEL")` names a different model for OCR.

- Transcribed sections record the model in their provenance
  (`transcribed_by`), because the text is model output, not bytes in the
  PDF.
- Transcriptions are cached under `BUNDLE/.knowledge/cache/ocr`, keyed by
  the model and the page image, so a rebuild never pays for a page twice.
- `--ocr-budget` (default 500) caps the pages one build sends.
- **Page images leave your machine** for the model provider. See
  [Security](/knowledge/docs/security/#what-leaves-your-machine).
- OCR accuracy has not been benchmarked yet.

## Databases

A SQLAlchemy URL compiles the database's schema: one concept per table and
view. When the database has more than one schema, names are qualified
(`sales.orders`).

```bash
export DATABASE_URL='postgresql+psycopg://reader:secret@db.internal:5432/shop'
knowledge build env:DATABASE_URL shop-schema/ --offline
```

Each concept holds the table's comment, its columns (type, nullability,
default, and comment), primary key, foreign keys as links to the referenced
table's concept, the tables that reference it, and its indexes (marked
unique where they are). On PostgreSQL, tables also record how often they
were scanned since statistics were last reset (`usage_count`).

- **No row data by default.** `--sample N` adds the row count and up to `N`
  distinct values per column. Sampled values are written to the bundle and,
  unless `--offline`, sent to the model.
- **Credentials**: prefer `env:NAME`. The recorded location keeps only the
  driver, host, port, and database; never the user, password, or query.
- **Drift**: because each concept's text is a rendering of the schema,
  `knowledge update env:DATABASE_URL shop-schema/ --check` exits 1 when the
  schema changed, for example after a migration.
- **Timeouts**: the connection and each statement time out after
  `--doc-timeout` seconds (default 120).

Tested against SQLite, PostgreSQL, and MySQL 8.4. Other dialects that
SQLAlchemy supports should work with their drivers but are not tested.
