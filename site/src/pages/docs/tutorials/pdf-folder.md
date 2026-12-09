---
layout: ../../../layouts/DocsLayout.astro
---

# Build a bundle from a folder of PDFs

<!-- tutorial: run -->

<!-- setup
mkdir -p manuals/papers
cp "$REPO/tests/fixtures/pdf/running-header.pdf" manuals/acme-manual.pdf
cp "$REPO/tests/fixtures/pdf/outline.pdf" manuals/handbook.pdf
cp "$REPO/tests/fixtures/pdf/two-columns.pdf" manuals/papers/two-columns.pdf
cp "$REPO/tests/fixtures/pdf/encrypted.pdf" manuals/locked.pdf
-->

A folder of manuals, papers, and reports becomes one bundle: each PDF gets
its own directory of concepts, each concept cites the pages it came from,
and documents that cannot be read are reported, not fatal. This tutorial
builds a bundle from a folder, inspects what was skipped, and keeps the
bundle current.

## Before you start

- Install the PDF extra: `pip install 'knowledge[pdf]'`.
- Have a folder of PDFs. This tutorial uses one called `manuals/`:

```console
$ find manuals -type f | sort
manuals/acme-manual.pdf
manuals/handbook.pdf
manuals/locked.pdf
manuals/papers/two-columns.pdf
```

`locked.pdf` is encrypted with a password, to show what happens to a
document that cannot be read.

## 1. Build the bundle

```console
$ knowledge build manuals/ library/ --offline --now 2026-12-08T09:00:00Z \
    --report report.json
skipped     locked.pdf: the PDF is encrypted
1 document(s) skipped; their concepts were kept as they were
added       acme-manual/chapter-1
added       acme-manual/chapter-2
added       acme-manual/chapter-3
added       acme-manual/chapter-4
added       handbook/install
added       handbook/use
added       handbook/use/options
added       papers/two-columns/part-1
...
13 added, 0 regenerated, 0 retired, 0 conflict, 0 unchanged; 21 file(s) written
$ echo $?
0
```

Each PDF compiled under a directory named after its path. Headings came
from the PDF's bookmarks when it has them (`handbook.pdf`), and from font
sizes otherwise (`acme-manual.pdf`). The encrypted file was skipped and the
build went on; the exit status is still 0.

`--offline` copies each section verbatim. Drop it to have a model draft each
concept (set `ANTHROPIC_API_KEY` or another provider's key first).

## 2. See where a concept came from

```console
$ sed -n '/^sources:/,/^x-knowledge/p' library/acme-manual/chapter-2.md
sources:
  - id: manual
    resource: ../../manuals/acme-manual.pdf#page=3
    title: 'Manual: Chapter 2'
x-knowledge-provenance:
```

The `#page=3` fragment opens the PDF at the right page in a viewer. The
running header ("ACME Manual") and the page numbers were removed from the
text:

```console
$ tail -n 3 library/acme-manual/chapter-2.md
Content of chapter 2.[^manual]

[^manual]: Manual, section "Chapter 2"
```

## 3. Check what was skipped

The report lists every document with its outcome, and a reason code for
each skipped one:

```console
$ jq -r '.documents[] | "\(.path) \(.status) \(.reason // "")"' report.json
acme-manual.pdf read
handbook.pdf read
locked.pdf skipped encrypted
papers/two-columns.pdf read
```

[Troubleshooting](/knowledge/docs/troubleshooting/#unreadable-documents)
says what each reason means. For `encrypted`, decrypt the file
(`qpdf --decrypt --password=... locked.pdf unlocked.pdf`) or remove it.

In a scheduled job, `--strict` turns any skipped document into exit status
1, after writing everything that could be read:

```console
$ knowledge update manuals/ library/ --offline --now 2026-12-08T09:00:00Z --strict
skipped     locked.pdf: the PDF is encrypted
1 document(s) skipped; their concepts were kept as they were
0 added, 0 regenerated, 0 retired, 0 conflict, 13 unchanged; 0 file(s) written
$ echo $?
1
```

Nothing was parsed again: the PDFs had not changed since the last build, so
their concepts are `unchanged`.

## 4. Lint the bundle

```console
$ knowledge lint library/
20 files checked: 0 errors, 0 warnings, 0 info. The bundle is conformant.
```

## 5. Keep it current

Move the locked file out of the folder, and check whether the bundle is in
step with its sources:

```console
$ mv manuals/locked.pdf .
$ knowledge update manuals/ library/ --offline --check
0 pending change(s)
$ echo $?
0
```

When a PDF changes, `update` reads that one again and regenerates only the
concepts whose text changed; when a PDF is deleted, its concepts are
retired (marked deprecated, not deleted). See
[Keep a bundle in step with its source](/knowledge/docs/tutorials/update-bundle/).

## Next

- [Scanned PDFs](/knowledge/docs/tutorials/scanned-pdfs/): transcribe pages
  with no text layer.
- [Sources](/knowledge/docs/sources/#pdf): how headings are found.
