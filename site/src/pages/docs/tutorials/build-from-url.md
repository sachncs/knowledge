---
layout: ../../../layouts/DocsLayout.astro
---

# Build a bundle from a URL

<!-- tutorial: run -->

<!-- setup
cp "$REPO/eval/pyguide/source.md" pyguide.md
-->

This tutorial compiles the
[Google Python Style Guide](https://google.github.io/styleguide/pyguide.html)
into an OKF v0.3 bundle, checks it with `lint`, and reads its trust tiers
with `status`.

## What you will build

A `./pyguide/` directory with one concept file per section of the guide:

```text
pyguide/
├── index.md                    root index: okf_version, title, license, links
├── log.md                      what each build changed, by date
├── background.md
├── parting-words.md
├── python-language-rules/
│   ├── index.md
│   ├── lint.md
│   ├── imports.md
│   └── ...
├── python-style-rules/
│   ├── index.md
│   ├── naming.md
│   └── ...
└── .knowledge/cache/           cached drafts
```

## Before you start

- `knowledge` 0.3.0 is installed (`pip install knowledge`).
- For a model build, the API key for your provider is set in the
  environment. The offline build below needs no key.

## 1. Build

With a model, run:

```bash
export ANTHROPIC_API_KEY=...        # read from the environment; never put keys in files
knowledge build https://google.github.io/styleguide/pyguide.html ./pyguide --license CC-BY-3.0
```

`build`:

1. Fetches the page. HTML is detected from the `Content-Type` header or the
   `.html` extension. The content of `<main>`, `<article>`, or `<body>` is
   used; `<nav>`, `<header>`, `<footer>`, `<script>`, and `<style>` are
   skipped.
2. Splits it by headings. The one top-level heading is the document title.
   Headings up to two levels below it (`--depth 2`) become directories and
   concepts; deeper headings such as "Pros", "Cons", and "Decision" stay
   inside their parent concept.
3. Sends each section to the model, which returns a body, a description, a
   type, tags, and up to 8 claims, each with a quote from the section.
4. Searches the section for every quote. If all are found verbatim, the
   concept gets a `verified` event by `process:knowledge-quotecheck`.
5. Writes the concept files, an `index.md` per directory, and `log.md`.

The default model is `anthropic/claude-sonnet-5-5`, called through
[litellm](https://docs.litellm.ai/). Use `--model` or `$KNOWLEDGE_MODEL` for
any other litellm model id; litellm reads that provider's key from the
environment. `--license CC-BY-3.0` records the guide's license in the root
`index.md`.

An HTML page is reduced to the visible text of each block, so links, inline
code, list markers, and code-block fences are not kept. The guide is also
published as Markdown (`pyguide.md` in the
[google/styleguide](https://github.com/google/styleguide) repository). A
Markdown source keeps all of that, so prefer it when it exists.

To follow along with no network access and no API key, build offline from a
local copy of `pyguide.md`. `--offline` copies each section verbatim instead
of calling a model, and `--source-url` records the public URL as the source.
The output in the rest of this tutorial comes from this command:

```console
$ knowledge build pyguide.md ./pyguide --offline --license CC-BY-3.0 \
    --source-url https://google.github.io/styleguide/pyguide.html --now 2026-12-07T20:03:03Z
added       background
added       python-language-rules/lint
added       python-language-rules/imports
...
added       python-style-rules/type-annotations
added       parting-words
40 added, 0 regenerated, 0 retired, 0 conflict, 0 unchanged; 44 file(s) written
```

The 44 files are 40 concepts, three `index.md` files, and `log.md`. Concept
ids come from the heading path with section numbers dropped:
`## 3 Python Style Rules` / `### 3.16 Naming` becomes
`python-style-rules/naming`.

Running the same command again changes nothing:

```console
$ knowledge build pyguide.md ./pyguide --offline --license CC-BY-3.0 \
    --source-url https://google.github.io/styleguide/pyguide.html
0 added, 0 regenerated, 0 retired, 0 conflict, 40 unchanged; 0 file(s) written
```

## 2. Inspect the bundle

The root `index.md` carries the bundle metadata and links to every concept
and directory:

```console
$ cat ./pyguide/index.md
---
okf_version: "0.3"
title: Google Python Style Guide
license: CC-BY-3.0
---

# Concepts

* [Background](background.md) - Python is the main dynamic language used at Google.
* [Parting Words](parting-words.md) - BE CONSISTENT.

# Sections

* [Python Language Rules](python-language-rules/)
* [Python Style Rules](python-style-rules/)
```

A concept file has YAML frontmatter and a Markdown body:

```console
$ cat ./pyguide/python-style-rules/semicolons.md
---
type: Reference
title: Semicolons
description: Do not terminate your lines with semicolons, and do not use semicolons to put two statements on the same line.
tags:
  - python style rules
generated: {by: knowledge/0.3.0, at: "2026-12-07T20:03:03Z"}
verified:
  - {by: process:knowledge-quotecheck, at: "2026-12-07T20:03:03Z"}
sources:
  - id: google-python-style-guide
    resource: https://google.github.io/styleguide/pyguide.html#semicolons
    title: 'Google Python Style Guide: Semicolons'
x-knowledge-provenance:
  section:
    - Google Python Style Guide
    - 3 Python Style Rules
    - 3.1 Semicolons
  digest: 7118d427b3ce35a4f08cd3997af399fd2f215d7328904ebcdda0a625559c4202
  text: 3c455b899389258f72b497dc4252eddb686a9f66edf294dae7f667d24ca48770
  links: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855
  body: bc6f80efdfd20ce5d0bb72f5a04ca948f880ccf575cf66318002d4eccf199c0f
  extractor: knowledge/0.3.0
  quotes: {found: 1, missing: 0}
---

Do not terminate your lines with semicolons, and do not use semicolons to put
two statements on the same line.[^google-python-style-guide]

[^google-python-style-guide]: Google Python Style Guide, section "Semicolons"
```

- `sources` names the section, with its `#semicolons` anchor.
- `generated` records which tool wrote the concept and when. A model build
  records `knowledge/0.3.0+<model>`.
- `verified` holds the quote-check event: the one quote cited
  (`quotes: {found: 1, missing: 0}`) was found in the section.
- `x-knowledge-provenance` holds the hashes that the next `update` uses to
  decide whether the section or the concept changed.

See [Concepts](/knowledge/docs/concepts/#provenance) for every field.

## 3. Lint

```console
$ knowledge lint ./pyguide
44 files checked: 0 errors, 0 warnings, 0 info. The bundle is conformant.
```

`lint` checks any OKF bundle against OKF v0.3, not only bundles this tool
wrote. To see a finding, add a link to a file that is not in the bundle. Do
it in a copy, so `./pyguide` stays as the compiler wrote it:

```console
$ cp -R ./pyguide ./pyguide-copy
$ printf '\nSee [the Vim settings](google_python_style.vim).\n' >> ./pyguide-copy/background.md
$ knowledge lint ./pyguide-copy
background.md:38: warning W115 link target 'google_python_style.vim' is not in the bundle (section 6.1)
44 files checked: 0 errors, 1 warnings, 0 info. The bundle is conformant.
```

Each finding gives the file, the line, a severity, a code, and the section of
the spec it comes from. Only errors make a bundle non-conformant, so this
command exits 0. `--strict` also fails on warnings:

```console
$ knowledge lint ./pyguide-copy --strict
background.md:38: warning W115 link target 'google_python_style.vim' is not in the bundle (section 6.1)
44 files checked: 0 errors, 1 warnings, 0 info. The bundle is conformant.
$ echo $?
1
```

`--format json` adds the id of the clause in
[`spec/clauses.yaml`](https://github.com/sachncs/knowledge/blob/master/spec/clauses.yaml)
that the finding enforces:

```console
$ knowledge lint ./pyguide-copy --format json
{
  "bundle": "/home/ana/pyguide-copy",
  "okf_version": "0.3",
  "files_checked": 44,
  "errors": 0,
  "warnings": 1,
  "info": 0,
  "findings": [
    {
      "path": "background.md",
      "line": 38,
      "level": "warning",
      "code": "W115",
      "clause": "OKF-6.1-accept-broken-links",
      "message": "link target 'google_python_style.vim' is not in the bundle (section 6.1)"
    }
  ]
}
```

(`bundle` is the absolute path of the bundle, shown here as
`/home/ana/pyguide-copy`.) `--format sarif` writes SARIF
2.1.0, which GitHub code scanning can show on a pull request:

```bash
knowledge lint ./pyguide-copy --format sarif > lint.sarif
```

## 4. Read the status

```console
$ knowledge status ./pyguide
CONCEPT                                                          TIER               FRESHNESS  STATUS      ATTESTABLE
background                                                       machine-confirmed  unknown    stable      no
parting-words                                                    machine-confirmed  unknown    stable      no
python-language-rules/comprehensions-generator-expressions       machine-confirmed  unknown    stable      no
...
python-style-rules/type-annotations                              machine-confirmed  unknown    stable      no
python-style-rules/whitespace                                    machine-confirmed  unknown    stable      no
```

- **TIER** is `machine-confirmed` because each concept has a current
  quote-check event. A person raises a concept to `human-reviewed` with
  `knowledge verify`; see
  [Review and retire concepts](/knowledge/docs/tutorials/curate-bundle/).
- **FRESHNESS** is `unknown` because no review date was set. Build with
  `--review-every 90` to set `stale_after` 90 days after each
  (re)generation.
- **STATUS** is `stable` for every concept that has no `status` key.
- **ATTESTABLE** is `yes` only for Attested Computation concepts, which this
  compiler does not write.

`knowledge status ./pyguide --json` prints the same rows as JSON.

## What you learned

- `knowledge build SOURCE BUNDLE` compiles a URL or file into an OKF v0.3
  bundle; `--offline` does it without a model.
- Each concept records its source section, who generated it, and a
  quote-check `verified` event.
- `knowledge lint` reports findings with a code and a spec section, in text,
  JSON, or SARIF.
- `knowledge status` shows the trust tier, freshness, and lifecycle status of
  each concept.

## Next steps

- [Build a bundle from a local file](/knowledge/docs/tutorials/local-files/):
  local Markdown or HTML, and why `--source-url` matters.
- [Keep a bundle in step with its source](/knowledge/docs/tutorials/update-bundle/):
  `update`, `update --check`, and what happens to hand edits.
- [Review and retire concepts](/knowledge/docs/tutorials/curate-bundle/):
  `verify`, `deprecate`, and `migrate`.
