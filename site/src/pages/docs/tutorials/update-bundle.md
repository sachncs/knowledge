---
layout: ../../../layouts/DocsLayout.astro
---

# Keep a bundle in step with its source

<!-- tutorial: run -->

<!-- setup
cp "$REPO/eval/pyguide/source.md" pyguide.md
-->

When the source document changes, `knowledge update` merges the change into
the bundle. It rewrites only the concepts whose sections changed, never
overwrites a hand edit, and deprecates concepts whose sections were removed
instead of deleting them. `knowledge update --check` makes the same plan and
writes nothing, so CI can fail when a bundle falls behind its source.

## Before you start

- You have read [Build a bundle from a URL](/knowledge/docs/tutorials/build-from-url/).
- You have a local copy of the guide's Markdown source as `pyguide.md`. All
  commands here run offline. With a model, drop `--offline`; the merge
  rules are the same.

## 1. Build the bundle with a review policy

```console
$ knowledge build pyguide.md ./pyguide --offline --license CC-BY-3.0 \
    --source-url https://google.github.io/styleguide/pyguide.html --review-every 90 \
    --now 2026-12-07T20:05:22Z
added       background
...
40 added, 0 regenerated, 0 retired, 0 conflict, 0 unchanged; 44 file(s) written

$ grep -n '^stale_after:' ./pyguide/python-language-rules/imports.md
14:stale_after: "2027-03-07T20:05:22Z"
```

`--review-every 90` sets `stale_after` to 90 days after `generated.at` on
every concept the compiler writes. Without it, the compiler writes no
`stale_after` and freshness is `unknown`.

## 2. Edit the bundle by hand

A teammate adds a line to two concepts and reviews a third:

```console
$ echo 'We also run pylint in pre-commit.' >> ./pyguide/python-language-rules/lint.md
$ echo 'Our team also allows `l` in list comprehensions.' >> ./pyguide/python-style-rules/naming.md
$ knowledge verify ./pyguide python-language-rules/imports --by human:ana \
    --now 2026-12-07T20:05:30Z
verified python-language-rules/imports: human-reviewed
```

## 3. The source changes

Later, the upstream guide changes:

- The first sentence of **2.1 Lint** gains "all of".
- **2.2 Imports** gains a sentence.
- **2.10 Lambda Functions** is removed.
- **2.11 Conditional Expressions** is renamed **2.11 Ternary Expressions**,
  with the same text.
- **3.16 Naming** does not change.

<!-- run
python - <<'EOF'
from pathlib import Path
path = Path("pyguide.md")
text = path.read_text()
text = text.replace("Run `pylint` over your code", "Run `pylint` over all of your code", 1)
text = text.replace(
    "classes, or functions.\n",
    "classes, or functions. Import each module by its full package path.\n",
    1,
)
start = text.index('<a id="s2.10-lambda-functions"></a>')
end = text.index('<a id="s2.11-conditional-expressions"></a>')
text = text[:start] + text[end:]
text = text.replace("### 2.11 Conditional Expressions", "### 2.11 Ternary Expressions", 1)
path.write_text(text)
EOF
-->

## 4. See what an update would do

```console
$ knowledge update pyguide.md ./pyguide --offline \
    --source-url https://google.github.io/styleguide/pyguide.html --review-every 90 --check
conflict    python-language-rules/lint (edited by hand while the source changed; not overwritten)
regenerated python-language-rules/imports
added       python-language-rules/ternary-expressions
retired     python-language-rules/conditional-expressions -> /python-language-rules/ternary-expressions.md
retired     python-language-rules/lambda-functions
5 pending change(s)
$ echo $?
1
```

`--check` writes nothing and exits 1 when anything is pending. It never
calls a model, so it needs no API key even for a bundle built with one. Pass
the same `--source-url` and `--depth` that the build used.

### In CI

The repository ships a GitHub Action that lints the bundle, writes a SARIF
report, and runs `update --check` when `source` is set:

```yaml
permissions:
  contents: read
  security-events: write
steps:
  - uses: actions/checkout@v4
  - uses: sachncs/knowledge@master
    with:
      bundle: pyguide
      source: pyguide.md
      source-url: https://google.github.io/styleguide/pyguide.html
      strict: "true"
  - uses: github/codeql-action/upload-sarif@v3
    if: always()
    with:
      sarif_file: knowledge.sarif
```

In any other CI, run the same commands:

```bash
knowledge lint ./pyguide --strict
knowledge update pyguide.md ./pyguide --check \
  --source-url https://google.github.io/styleguide/pyguide.html
```

See [Configuration](/knowledge/docs/configuration/) for the action's inputs
and the pre-commit hook.

## 5. Update

```console
$ knowledge update pyguide.md ./pyguide --offline \
    --source-url https://google.github.io/styleguide/pyguide.html --review-every 90 \
    --now 2026-12-07T20:05:33Z
conflict    python-language-rules/lint (edited by hand while the source changed; not overwritten)
regenerated python-language-rules/imports
added       python-language-rules/ternary-expressions
retired     python-language-rules/conditional-expressions -> /python-language-rules/ternary-expressions.md
retired     python-language-rules/lambda-functions
1 added, 1 regenerated, 2 retired, 1 conflict, 36 unchanged; 6 file(s) written
$ echo $?
1
```

Each line is one of the merge rules in
[Concepts](/knowledge/docs/concepts/#merge-not-overwrite).

### Unchanged sections are not touched

The 36 unchanged concept files are not rewritten, so their bytes, and any
hand edits in them, stay as they were. The Naming section did not change, so
the line added to `naming.md` is still there:

```console
$ tail -n 1 ./pyguide/python-style-rules/naming.md
Our team also allows `l` in list comprehensions.
```

### Hand edits are never overwritten

The Lint section changed and `lint.md` had been edited by hand. The compiler
will not choose between the two, so it reports a `conflict`, leaves the file
as it was, and exits 1:

```console
$ tail -n 1 ./pyguide/python-language-rules/lint.md
We also run pylint in pre-commit.
```

A file at a new concept's path that the compiler did not write is also a
conflict ("a file this tool did not write"), and is also left alone.

### Changed sections are regenerated

`imports.md` was regenerated from the new text. The compiler replaced only
the fields it owns and kept the earlier `verified` events as history:

```console
$ grep -n -A5 '^generated:' ./pyguide/python-language-rules/imports.md
7:generated: {by: knowledge/0.3.0, at: "2026-12-07T20:05:33Z"}
8-verified:
9-  - {by: process:knowledge-quotecheck, at: "2026-12-07T20:05:22Z"}
10-  - {by: human:ana, at: "2026-12-07T20:05:30Z"}
11-  - {by: process:knowledge-quotecheck, at: "2026-12-07T20:05:33Z"}
```

Ana's review is earlier than the new `generated.at`, so it no longer counts:
she reviewed text that has since changed. The concept drops from
`human-reviewed` to `machine-confirmed` until someone verifies it again.

### Removed sections are deprecated, not deleted

The Lambda Functions section is gone, so its concept is retired: the file
stays, so links to it keep working, and it is marked deprecated:

```console
$ grep -n -A2 '^  retired' ./pyguide/python-language-rules/lambda-functions.md
26:  retired: true
27-status: deprecated
28----
```

The Conditional Expressions section moved: a new section, Ternary
Expressions, has the same text. The compiler adds the new concept and points
the old one at it with `superseded_by`. A section is treated as moved when
its text is identical or at least 90% similar.

```console
$ grep -n -A3 '^  retired' ./pyguide/python-language-rules/conditional-expressions.md
26:  retired: true
27-status: deprecated
28-superseded_by: /python-language-rules/ternary-expressions.md
29----
```

Deprecated concepts are listed last in their directory index, and every
change is logged under today's date in `log.md`:

```console
$ grep -n 'deprecated' ./pyguide/python-language-rules/index.md
22:* [Conditional Expressions (deprecated)](conditional-expressions.md) - Okay for simple cases.
23:* [Lambda Functions (deprecated)](lambda-functions.md) - Okay for one-liners.

$ head -n 8 ./pyguide/log.md
# Update Log

## 2026-12-07
* **Update**: regenerated [python-language-rules/imports](python-language-rules/imports.md)
* **Creation**: added [python-language-rules/ternary-expressions](python-language-rules/ternary-expressions.md)
* **Deprecation**: retired [python-language-rules/conditional-expressions](python-language-rules/conditional-expressions.md)
* **Deprecation**: retired [python-language-rules/lambda-functions](python-language-rules/lambda-functions.md)
* **Creation**: added [background](background.md)
```

`status` shows the result:

```console
$ knowledge status ./pyguide
CONCEPT                                                          TIER               FRESHNESS  STATUS      ATTESTABLE
...
python-language-rules/conditional-expressions                    machine-confirmed  fresh      deprecated  no -> python-language-rules/ternary-expressions
...
python-language-rules/imports                                    machine-confirmed  fresh      stable      no
python-language-rules/lambda-functions                           machine-confirmed  fresh      deprecated  no -> (no current version)
...
python-language-rules/ternary-expressions                        machine-confirmed  fresh      stable      no
...
```

If a retired section comes back, the next update regenerates the concept and
removes `status` and `superseded_by`. A concept that a person deprecated with
`knowledge deprecate` stays deprecated.

## 6. Resolve the conflict

Keep your edit somewhere else, remove the concept, and update again. The
compiler adds the concept from the new source:

```console
$ cp ./pyguide/python-language-rules/lint.md ./lint-my-edit.md
$ rm ./pyguide/python-language-rules/lint.md
$ knowledge update pyguide.md ./pyguide --offline \
    --source-url https://google.github.io/styleguide/pyguide.html --review-every 90
added       python-language-rules/lint
1 added, 0 regenerated, 0 retired, 0 conflict, 40 unchanged; 3 file(s) written

$ knowledge update pyguide.md ./pyguide --offline \
    --source-url https://google.github.io/styleguide/pyguide.html --review-every 90 --check
0 pending change(s)
```

If the bundle is in version control, restoring the generated version of the
file and running `update` again works too. Then put your addition back in a
place the compiler does not own, such as another file. Do not remove
`x-knowledge-provenance` to keep an edit: the compiler then treats the file
as one it did not write, and reports a conflict on every run.

## 7. Review dates

Every concept written in this tutorial has a `stale_after`. Concepts that
were regenerated or added got a new one, 90 days after their new
`generated.at`; unchanged concepts kept theirs. Once a date passes, `lint`
reports it as info and `status` shows `stale`. `--now` checks a date in the
future:

```console
$ knowledge lint ./pyguide --now 2027-04-01T00:00:00Z
background.md:13: info I201 the concept is stale: stale_after 2027-03-07T20:05:22Z has passed (section 5.5)
...
python-language-rules/imports.md:16: info I201 the concept is stale: stale_after 2027-03-07T20:05:33Z has passed (section 5.5)
...
45 files checked: 0 errors, 0 warnings, 41 info. The bundle is conformant.

$ knowledge status ./pyguide --now 2027-04-01T00:00:00Z
CONCEPT                                                          TIER               FRESHNESS  STATUS      ATTESTABLE
background                                                       machine-confirmed  stale      stable      no
...
```

Stale concepts are still conformant. Reviewing them is a curation task; see
[Review and retire concepts](/knowledge/docs/tutorials/curate-bundle/).

## What you learned

- `update` rewrites only concepts whose sections changed.
- `update --check` writes nothing and exits 1 when the bundle is behind its
  source; the GitHub Action runs it in CI.
- A hand edit is never overwritten. If its section also changed, `update`
  reports a conflict and exits 1.
- A removed section's concept is deprecated, and a moved section's concept
  gets `superseded_by`.
- Regeneration makes earlier human reviews non-current.
- `--review-every DAYS` sets a review date that `lint` and `status` check.

## Next steps

- [Review and retire concepts](/knowledge/docs/tutorials/curate-bundle/).
- [CLI reference](/knowledge/docs/cli/#update).
