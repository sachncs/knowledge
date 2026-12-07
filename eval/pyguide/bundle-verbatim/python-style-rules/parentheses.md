---
type: Reference
title: Parentheses
description: Use parentheses sparingly.
tags:
  - python style rules
generated: {by: knowledge/0.2.0, at: "2026-12-07T00:00:00Z"}
verified:
  - {by: process:knowledge-quotecheck, at: "2026-12-07T00:00:00Z"}
sources:
  - id: google-python-style-guide
    resource: https://google.github.io/styleguide/pyguide.html#parentheses
    title: 'Google Python Style Guide: Parentheses'
x-knowledge-provenance:
  section:
    - Google Python Style Guide
    - 3 Python Style Rules
    - 3.3 Parentheses
  digest: d227ac7fd918357fc19ffeb20485d8d3bd4667c1b8dfa97cdb124b7980642bbf
  text: cc30129380db7fe50c41f7e999decefa039464074d724f6d2975979870cf679b
  links: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855
  body: 02a6c24ced1282e41c47e002109725fef711cbdc03f8106171c4d1c6bedbfd24
  extractor: knowledge/0.2.0
  quotes: {found: 6, missing: 0}
---

Use parentheses sparingly.[^google-python-style-guide]

It is fine, though not required, to use parentheses around tuples. Do not use
them in return statements or conditional statements unless using parentheses for
implied line continuation or to indicate a tuple.

<div class='goodcode'></div>

```python
Yes: if foo:
         bar()
     while x:
         x = bar()
     if x and y:
         bar()
     if not x:
         bar()
     # For a 1 item tuple the ()s are more visually obvious than the comma.
     onesie = (foo,)
     return foo
     return spam, beans
     return (spam, beans)
     for (x, y) in dict.items(): ...
```

<div class='badcode'></div>

```python
No:  if (x):
         bar()
     if not(x):
         bar()
     return (foo)
```

[^google-python-style-guide]: Google Python Style Guide, section "Parentheses"
