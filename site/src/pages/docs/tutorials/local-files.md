---
layout: ../../../layouts/DocsLayout.astro
---

# Build a bundle from a local file

<!-- tutorial: run -->

<!-- setup
cp "$REPO/eval/pyguide/source.md" pyguide.md
-->

`knowledge build` reads a local Markdown or HTML file the same way it reads a
URL. With `--offline` it makes no network or model calls at all. This
tutorial builds from a local Markdown file and a local HTML file, and shows
why `--source-url` matters when the file is a copy of a published document.

## Before you start

- `knowledge` 0.3.0 is installed.
- You have a local copy of the Google Python Style Guide's Markdown source,
  saved as `pyguide.md` (it is `pyguide.md` in the
  [google/styleguide](https://github.com/google/styleguide) repository).

A file is read as HTML when its name ends in `.html` or `.htm`, and as
Markdown otherwise.

## 1. Build from a Markdown file

```console
$ knowledge build pyguide.md ./pyguide-local --offline --license CC-BY-3.0
added       background
added       python-language-rules/lint
...
added       parting-words
40 added, 0 regenerated, 0 retired, 0 conflict, 0 unchanged; 44 file(s) written
```

Look at where the concepts say they came from:

```console
$ grep -n -A3 '^sources:' ./pyguide-local/python-style-rules/naming.md
10:sources:
11-  - id: google-python-style-guide
12-    resource: ../../pyguide.md#naming
13-    title: 'Google Python Style Guide: Naming'
```

Without `--source-url`, `resource` is the path of the local file, relative to
the concept. That path is only meaningful on the machine that ran the build.
Relative links in the source are rewritten the same way:

```console
$ grep -n 'Vim' ./pyguide-local/background.md
29:[settings file for Vim](../google_python_style.vim). For Emacs, the default
```

## 2. Record the public URL with `--source-url`

```console
$ knowledge build pyguide.md ./pyguide --offline --license CC-BY-3.0 \
    --source-url https://google.github.io/styleguide/pyguide.html
added       background
...
40 added, 0 regenerated, 0 retired, 0 conflict, 0 unchanged; 44 file(s) written

$ grep -n -A3 '^sources:' ./pyguide/python-style-rules/naming.md
10:sources:
11-  - id: google-python-style-guide
12-    resource: https://google.github.io/styleguide/pyguide.html#naming
13-    title: 'Google Python Style Guide: Naming'

$ grep -n 'Vim' ./pyguide/background.md
29:[settings file for Vim](https://google.github.io/styleguide/google_python_style.vim). For Emacs, the default
```

`--source-url` does two things:

- It records the published URL, plus the section's `#anchor`, in
  `sources[].resource`, so a reader or an agent can follow the concept back
  to the public text.
- It resolves relative links in the source against that URL, so they point
  at the published files instead of at paths next to your local copy.

Use it whenever the source is a local copy of a published document.

### Pass the same `--source-url` on every run

The URL is not part of the section digest, so `update` does not treat a
missing or different `--source-url` as a change to every concept. Only
concepts whose `#fragment` links resolve differently are regenerated:

```console
$ knowledge update pyguide.md ./pyguide --offline --check
regenerated python-style-rules/comments-and-docstrings
regenerated python-style-rules/type-annotations
2 pending change(s)
$ echo $?
1

$ knowledge update pyguide.md ./pyguide --offline --check \
    --source-url https://google.github.io/styleguide/pyguide.html
0 pending change(s)
```

If you ran the first `update` without `--check`, those two concepts would
get a local-path `resource` while the other 38 kept the URL. Pass the same
`--source-url`, `--depth`, and `--review-every` that the first build used,
in every `update` and in CI.

## 3. Build from an HTML file

A small HTML page, `handbook.html`:

<!-- file: handbook.html -->
```html
<!DOCTYPE html>
<html>
<head><title>Team Handbook</title></head>
<body>
<nav><a href="/">Home</a></nav>
<main>
<h1>Team Handbook</h1>
<h2 id="releases">Releases</h2>
<h3 id="versioning">Versioning</h3>
<p>We use semantic versioning. Every release gets a tag.</p>
<h3 id="changelog">Changelog</h3>
<p>Each pull request adds a line to <a href="CHANGELOG.md">the changelog</a>.</p>
<h2 id="on-call">On-call</h2>
<p>The on-call engineer answers pages within 15 minutes.</p>
</main>
</body>
</html>
```

```console
$ knowledge build handbook.html ./handbook --offline --license CC-BY-4.0 \
    --source-url https://example.com/handbook.html --now 2026-12-07T20:04:20Z
added       releases/versioning
added       releases/changelog
added       on-call
3 added, 0 regenerated, 0 retired, 0 conflict, 0 unchanged; 6 file(s) written

$ find ./handbook -name '*.md' | sort
./handbook/index.md
./handbook/log.md
./handbook/on-call.md
./handbook/releases/changelog.md
./handbook/releases/index.md
./handbook/releases/versioning.md

$ knowledge lint ./handbook
6 files checked: 0 errors, 0 warnings, 0 info. The bundle is conformant.
```

The `<h1>` is the document title. `Releases` has subsections, so it becomes a
directory; `On-call` has none, so it is a concept at the root. The `<nav>`
was skipped. The heading `id` attributes became anchors in `resource`:

```console
$ cat ./handbook/releases/changelog.md
---
type: Reference
title: Changelog
description: Each pull request adds a line to the changelog.
tags:
  - releases
generated: {by: knowledge/0.3.0, at: "2026-12-07T20:04:20Z"}
verified:
  - {by: process:knowledge-quotecheck, at: "2026-12-07T20:04:20Z"}
sources:
  - id: team-handbook
    resource: https://example.com/handbook.html#changelog
    title: 'Team Handbook: Changelog'
x-knowledge-provenance:
  section:
    - Team Handbook
    - Releases
    - Changelog
  digest: 4c3f420f954bcdb7c8d52ad79e69b035309c5d9d29d78a028ad98a6cd95a1bfd
  text: e0db6b6808308cd9556a66a3cb339261ac5a23594bfbd524050470d77da6c968
  links: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855
  body: 9d502cafd7ff54f2b3462c079d56fc292c0a7fc1d76a76635399f89d15285b94
  extractor: knowledge/0.3.0
  quotes: {found: 1, missing: 0}
---

Each pull request adds a line to the changelog.[^team-handbook]

[^team-handbook]: Team Handbook, section "Changelog"
```

The link to `CHANGELOG.md` is gone. An HTML source is reduced to the visible
text of each block: links, inline code, list markers, and code-block fences
are not kept. If the document also exists as Markdown, build from the
Markdown.

## 4. Do the same from Python

`build_handbook.py`:

<!-- file: build_handbook.py -->
```python
from knowledge import Knowledge

k = Knowledge(offline=True)
result = k.build(
    "handbook.html",
    "handbook-py",
    license="CC-BY-4.0",
    source_url="https://example.com/handbook.html",
)
print(result.summary())
print(result.files_written)
print(k.lint("handbook-py").is_conformant)
print(k.check("handbook.html", "handbook-py", source_url="https://example.com/handbook.html"))
```

```console
$ python build_handbook.py
3 added, 0 regenerated, 0 retired, 0 conflict, 0 unchanged
['index.md', 'log.md', 'on-call.md', 'releases/changelog.md', 'releases/index.md', 'releases/versioning.md']
True
[]
```

`check` returns the pending changes, or an empty list when the bundle is
current. See [Python API](/knowledge/docs/api/).

## What you learned

- A local Markdown or HTML file is built the same way as a URL; with
  `--offline` nothing leaves your machine.
- `--source-url` records the public URL as each concept's source and makes
  relative links absolute. Pass the same value on every run.
- HTML sources lose links and code markup; prefer a Markdown source.

## Next steps

- [Keep a bundle in step with its source](/knowledge/docs/tutorials/update-bundle/).
- [Review and retire concepts](/knowledge/docs/tutorials/curate-bundle/).
