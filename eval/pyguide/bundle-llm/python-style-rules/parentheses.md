---
type: Rule
title: Parentheses
description: 'Rule to use parentheses sparingly in Python: optional around tuples, but not in return or conditional statements unless for implied line continuation or to indicate a tuple, with good and bad examples.'
tags:
  - python
  - style
  - parentheses
  - syntax
generated: {by: knowledge/0.2.0+anthropic/claude-sonnet-5-5, at: "2026-12-07T00:00:00Z"}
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
  body: 0f4cda61b6393c5e2747fb58ab38cdf3bf27c11121d73eefd0a0d7477a9efc5c
  extractor: anthropic/claude-sonnet-5-5|prompt-2|tdefault
  quotes: {found: 3, missing: 0}
---

Use parentheses sparingly.[^google-python-style-guide]

## Tuples

It is fine, though not required, to use parentheses around tuples.

## Return and conditional statements

Do not use parentheses in return statements or conditional statements unless they are used for implied line continuation or to indicate a tuple.

## Good examples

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

## Bad examples

```python
No:  if (x):
         bar()
     if not(x):
         bar()
     return (foo)
```

[^google-python-style-guide]: Google Python Style Guide, section "Parentheses"
