---
type: Reference
title: Statements
description: Generally only one statement per line.
tags:
  - python style rules
generated: {by: knowledge/0.2.0, at: "2026-12-07T00:00:00Z"}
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
  body: 5b02ad3e4f33697e1929adc726a7eec73bc21badf0889d224979320f189b447a
  extractor: knowledge/0.2.0
  quotes: {found: 10, missing: 0}
---

Generally only one statement per line.[^google-python-style-guide]

However, you may put the result of a test on the same line as the test only if
the entire statement fits on one line. In particular, you can never do so with
`try`/`except` since the `try` and `except` can't both fit on the same line, and
you can only do so with an `if` if there is no `else`.

<div class='goodcode'></div>

```python
Yes:

  if foo: bar(foo)
```

<div class='badcode'></div>

```python
No:

  if foo: bar(foo)
  else:   baz(foo)

  try:               bar(foo)
  except ValueError: baz(foo)

  try:
      bar(foo)
  except ValueError: baz(foo)
```

[^google-python-style-guide]: Google Python Style Guide, section "Statements"
