---
layout: ../../layouts/DocsLayout.astro
---

# Getting started

This page takes you from install to a checked, reviewed bundle. The first
part needs no API key.

## Install

`knowledge` needs Python 3.12 or later.

```bash
pip install knowledge
# or the latest code:
pip install "git+https://github.com/sachncs/knowledge@master"
```

Check it:

```console
$ knowledge --version
knowledge 0.2.0
```

## Build a bundle offline

`--offline` copies each section of the source verbatim. It makes no model
calls and needs no network for a local file.

```console
$ knowledge build pyguide.md pyguide/ --offline --license CC-BY-3.0 \
    --source-url https://google.github.io/styleguide/pyguide.html
added       background
added       python-language-rules/lint
added       python-language-rules/imports
...
added       parting-words
40 added, 0 regenerated, 0 retired, 0 conflict, 0 unchanged; 44 file(s) written
```

What happened:

1. The source was split into sections by heading. Concept ids come from the
   heading path: `## 3 Python Style Rules` / `### 3.16 Naming` becomes
   `python-style-rules/naming`. Leading section numbers are dropped, so
   renumbering the document does not rename concepts.
2. Headings deeper than `--depth` (default 2) are kept inside their parent
   concept as subheadings. "Definition", "Pros", "Cons", and "Decision"
   subsections become one concept, not four.
3. Each concept got `sources`, `generated`, and, because every quoted
   paragraph was found in the section, a `verified` event by
   `process:knowledge-quotecheck`.
4. An `index.md` was written for the root and for each directory, and the
   changes were recorded under today's date in the root `log.md`.

`--source-url` records the public URL in `sources[].resource` and turns
relative links in the source into absolute ones. Use it whenever the source
is a local copy of a published document.

## Check it

```console
$ knowledge lint pyguide/
44 files checked: 0 errors, 0 warnings, 0 info. The bundle is conformant.
```

`lint` works on any OKF bundle, not only bundles this tool wrote. See
[CLI reference](/knowledge/docs/cli/#lint).

## Review a concept

A person who has read a concept and confirmed it against its source records
that with `verify`:

```console
$ knowledge verify pyguide/ python-style-rules/naming --by human:ana
verified python-style-rules/naming: human-reviewed

$ knowledge status pyguide/
CONCEPT                                     TIER               FRESHNESS  STATUS      ATTESTABLE
background                                  machine-confirmed  unknown    stable      no
...
python-style-rules/naming                   human-reviewed     unknown    stable      no
```

Freshness is `unknown` because no review date was set. Pass
`--review-every 90` to `build` to set `stale_after` 90 days after each
(re)generation.

## Build with a model

Without `--offline`, each section is sent to a model, which returns a cleaned
body, a description, a type, tags, and up to 8 claims with supporting quotes.
Set your provider's API key in the environment:

```bash
export ANTHROPIC_API_KEY=...
knowledge build https://google.github.io/styleguide/pyguide.html pyguide-llm/ --license CC-BY-3.0
```

The default model is `anthropic/claude-sonnet-5-5`. Use `--model` or
`$KNOWLEDGE_MODEL` for another [litellm](https://docs.litellm.ai/) model id,
for example `--model ollama/llama3` for a local Ollama model. Never put API
keys in files you commit. See [Configuration](/knowledge/docs/configuration/).

Drafts are cached in `pyguide-llm/.knowledge/cache/`. Commit that directory
and anyone can rerun the build with no API key. With the same options and the
same `--now`, they get the same files byte for byte.

## Keep it current

When the source changes, run `update` with the same arguments. In this run
the source gained a section, lost one, renamed one, and changed two; one
changed concept had been edited by hand, and someone had put their own file
where the new section would go:

```console
$ knowledge update pyguide.md pyguide/ --offline \
    --source-url https://google.github.io/styleguide/pyguide.html
conflict    python-language-rules/lint (edited by hand while the source changed; not overwritten)
regenerated python-language-rules/imports
added       python-language-rules/ternary-expressions
conflict    python-language-rules/new-thing (a file this tool did not write; not overwritten)
retired     python-language-rules/conditional-expressions -> /python-language-rules/ternary-expressions.md
retired     python-language-rules/lambda-functions
1 added, 1 regenerated, 2 retired, 2 conflict, 36 unchanged; 6 file(s) written
```

Only changed sections are rewritten; the 36 unchanged concept files are
byte-identical. Removed sections are marked `status: deprecated`, not deleted,
and a renamed section is linked with `superseded_by`. Conflicts are never
overwritten, and the command exits 1 while any remain. See
[Concepts](/knowledge/docs/concepts/#merge-not-overwrite) for how to resolve
them.

In CI, `knowledge update --check` writes nothing and exits 1 when the bundle
is out of date.

## Use it from Python

```python
from knowledge import Knowledge

k = Knowledge(offline=True)
result = k.build("guide.md", "bundle", license="CC-BY-4.0")
print(result.summary())   # 3 added, 0 regenerated, 0 retired, 0 conflict, 0 unchanged
print(k.lint("bundle").is_conformant)
```

See [Python API](/knowledge/docs/api/).

## Next steps

- [CLI reference](/knowledge/docs/cli/) for every command and option.
- [Concepts](/knowledge/docs/concepts/) for trust tiers, freshness, and the merge rules.
- [Configuration](/knowledge/docs/configuration/) for models, the cache, CI, and pre-commit.
