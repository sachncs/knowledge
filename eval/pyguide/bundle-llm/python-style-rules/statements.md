---
type: Rule
title: Statements
description: States the Google Python rule of one statement per line, and the narrow exception allowing a test and its result on one line only for an `if` without `else`, never for `try`/`except`.
tags:
  - statements
  - formatting
  - python
  - style
generated: {by: knowledge/0.2.0+anthropic/claude-sonnet-5-5, at: "2026-12-07T00:00:00Z"}
verified:
  - {by: process:knowledge-quotecheck, at: "2026-12-07T00:00:00Z"}
sources:
  - id: google-python-style-guide
    resource: https://google.github.io/styleguide/pyguide.html#statements
    title: 'Google Python Style Guide: Statements'
x-knowledge-provenance:
  section:
    - Google Python Style Guide
    - 3 Python Style Rules
    - 3.14 Statements
  digest: 2e4d7cf2c3d90a67b686a610effde8b57cc922b2c735021d811029a7431c43e7
  text: 35a0047a2aedff50fcd8103179a366f3d6b641090ff67c05bcbdb711c9f3a32b
  links: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855
  body: 338c7faa10b7f5b0760d8af3ea61116bfb5767d6132d383771b2bd7a3d4675c4
  extractor: anthropic/claude-sonnet-5-5|prompt-2|tdefault
  quotes: {found: 4, missing: 0}
---

## Rule

Generally, put only one statement per line.[^google-python-style-guide]

## Exception: a test and its result on one line

You may put the result of a test on the same line as the test only if the entire statement fits on one line.

- `try`/`except`: never allowed, because the `try` and `except` can't both fit on the same line.
- `if`: allowed only when there is no `else`.

## Examples

Yes:

```python
  if foo: bar(foo)
```

No:

```python
  if foo: bar(foo)
  else:   baz(foo)

  try:               bar(foo)
  except ValueError: baz(foo)

  try:
      bar(foo)
  except ValueError: baz(foo)
```

[^google-python-style-guide]: Google Python Style Guide, section "Statements"
