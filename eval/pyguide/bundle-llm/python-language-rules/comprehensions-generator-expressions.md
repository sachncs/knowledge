---
type: Rule
title: Comprehensions & Generator Expressions
description: 'Rule for list, dict, and set comprehensions and generator expressions: allowed only for simple cases, with no multiple for clauses or filter expressions; includes pros, cons, and good and bad examples.'
tags:
  - comprehensions
  - generator-expressions
  - readability
  - python
generated: {by: knowledge/0.2.0+anthropic/claude-sonnet-5-5, at: "2026-12-07T00:00:00Z"}
verified:
  - {by: process:knowledge-quotecheck, at: "2026-12-07T00:00:00Z"}
sources:
  - id: google-python-style-guide
    resource: https://google.github.io/styleguide/pyguide.html#comprehensions
    title: 'Google Python Style Guide: Comprehensions & Generator Expressions'
x-knowledge-provenance:
  section:
    - Google Python Style Guide
    - 2 Python Language Rules
    - 2.7 Comprehensions & Generator Expressions
  digest: c253325c99efa5897e471b875e635c933a42a1c6da299389eb4cf14ebb473c28
  text: 548ab5c3ef65a4bdb58474715a8169dc4a44f00bd83c435e13064330f15a39a7
  links: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855
  body: 1931cda8d35293289a72c9d8c357ab2d59266bd22381ebaa9f56454ac441b7c3
  extractor: anthropic/claude-sonnet-5-5|prompt-2|tdefault
  quotes: {found: 7, missing: 0}
---

Okay to use for simple cases.[^google-python-style-guide]

## Definition

List, Dict, and Set comprehensions as well as generator expressions provide a concise and efficient way to create container types and iterators without resorting to the use of traditional loops, `map()`, `filter()`, or `lambda`.

## Pros

- Simple comprehensions can be clearer and simpler than other dict, list, or set creation techniques.
- Generator expressions can be very efficient, since they avoid the creation of a list entirely.

## Cons

- Complicated comprehensions or generator expressions can be hard to read.

## Decision

Comprehensions are allowed, however multiple `for` clauses or filter expressions are not permitted. Optimize for readability, not conciseness.

### Good examples

```python
Yes:
  result = [mapping_expr for value in iterable if filter_expr]

  result = [
      is_valid(metric={'key': value})
      for value in interesting_iterable
      if a_longer_filter_expression(value)
  ]

  descriptive_name = [
      transform({'key': key, 'value': value}, color='black')
      for key, value in generate_iterable(some_input)
      if complicated_condition_is_met(key, value)
  ]

  result = []
  for x in range(10):
    for y in range(5):
      if x * y > 10:
        result.append((x, y))

  return {
      x: complicated_transform(x)
      for x in long_generator_function(parameter)
      if x is not None
  }

  return (x**2 for x in range(10))

  unique_names = {user.name for user in users if user is not None}
```

### Bad examples

```python
No:
  result = [(x, y) for x in range(10) for y in range(5) if x * y > 10]

  return (
      (x, y, z)
      for x in range(5)
      for y in range(5)
      if x != y
      for z in range(5)
      if y != z
  )
```

[^google-python-style-guide]: Google Python Style Guide, section "Comprehensions & Generator Expressions"
