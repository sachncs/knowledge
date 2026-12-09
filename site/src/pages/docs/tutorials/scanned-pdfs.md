---
layout: ../../../layouts/DocsLayout.astro
---

# Transcribe scanned PDFs with OCR

<!-- tutorial: run -->

<!-- setup
mkdir -p scans
cp "$REPO/tests/fixtures/pdf/scanned.pdf" scans/acme-manual.pdf
python "$REPO/scripts/fake_vision.py" 5066 &
echo $! > "$OUT/vision.pid"
for _ in $(seq 1 100); do curl -s -o /dev/null http://127.0.0.1:5066/ && break; sleep 0.2; done
export ANTHROPIC_API_BASE=http://127.0.0.1:5066 ANTHROPIC_API_KEY=tutorial-key
-->

<!-- teardown
kill "$(cat "$OUT/vision.pid")"
-->

A scanned PDF is a stack of page images with no text in it. `knowledge`
reports such a file instead of building an empty bundle from it, and with
`--ocr` sends the page images to a vision model that transcribes them.
This tutorial shows both, and what the bundle records about text that a
model, not the PDF, produced.

## Before you start

- Install the OCR extra: `pip install 'knowledge[ocr]'`. It adds
  pypdfium2 to render pages and Pillow.
- Set the key for a vision-capable model, for example
  `export ANTHROPIC_API_KEY=...`. OCR uses `--model` (default
  `anthropic/claude-sonnet-5-5`); any vision model litellm supports works.
- Know what you are sending. **With `--ocr`, images of the scanned pages
  are sent to the model provider.** Do not use it on documents that must
  not leave your organization unless the model runs inside it. See
  [Security](/knowledge/docs/security/#what-leaves-your-machine).

The folder here, `scans/`, holds one scanned five-page manual.

## 1. Without OCR, the scan is reported

```console
$ knowledge build scans/ manual/ --offline --now 2026-12-08T09:00:00Z
skipped     acme-manual.pdf: no text layer (scanned PDF?); pass --ocr to transcribe it
1 document(s) skipped; their concepts were kept as they were
0 added, 0 regenerated, 0 retired, 0 conflict, 0 unchanged; 2 file(s) written
```

## 2. Transcribe with `--ocr`

```console
$ knowledge build scans/ manual/ --offline --ocr --now 2026-12-08T09:00:00Z \
    --report report.json
ocr         5 page(s) transcribed, 0 from cache
added       acme-manual/chapter-1
added       acme-manual/chapter-2
added       acme-manual/chapter-3
added       acme-manual/chapter-4
4 added, 0 regenerated, 0 retired, 0 conflict, 0 unchanged; 8 file(s) written
```

`--offline` still applies to drafting: each section is copied verbatim, so
the only model calls are the transcriptions. Pages that have a text layer
are never sent; in a PDF that mixes text and scanned pages, only the
scanned ones are.

## 3. See what was transcribed, and by whom

The model's Markdown headings became the concept structure. Each concept
says the text came from a model:

```console
$ grep '^  transcribed_by:' manual/acme-manual/chapter-2.md
  transcribed_by: model:anthropic/claude-sonnet-5-5
$ tail -n 3 manual/acme-manual/chapter-2.md
Content of chapter 2.[^manual]

[^manual]: Manual, section "Chapter 2"
```

A text-layer PDF is also checked by a second, independent reader
(poppler); transcribed text cannot be, so these concepts are
`machine-confirmed` by the quote check only. Review them before marking
them `human:` verified.

## 4. Control cost

The report counts the pages sent:

```console
$ jq -c .ocr report.json
{"budget":500,"cached":0,"pages":5}
```

- **Budget.** `--ocr-budget` (default 500) caps the pages one build may
  send. A document that would go over it is skipped with reason `budget`;
  run the build again to continue.
- **Cache.** Transcriptions are cached in `manual/.knowledge/cache/ocr`,
  keyed by model and page image, so a rebuild never pays for a page twice.
- **Unchanged files are not read at all.** Running `update` on the same
  folder sends nothing:

```console
$ knowledge update scans/ manual/ --offline --ocr --now 2026-12-08T09:00:00Z
0 added, 0 regenerated, 0 retired, 0 conflict, 4 unchanged; 0 file(s) written
```

## 5. Check the bundle

```console
$ knowledge lint manual/
7 files checked: 0 errors, 0 warnings, 0 info. The bundle is conformant.
```

OCR quality depends on the model and the scan, and `knowledge` has not
benchmarked it yet. Spot-check transcriptions against the page images
(the `#page=N` in each concept's source) before relying on them.

## Next

- [Sources](/knowledge/docs/sources/#scanned-pdfs---ocr): which pages are
  sent, and how transcriptions are labelled.
- [Build a bundle from a folder of PDFs](/knowledge/docs/tutorials/pdf-folder/).
