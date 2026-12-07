---
type: Reference
title: Conditional Expressions
description: Okay for simple cases.
tags:
  - python language rules
generated: {by: knowledge/0.2.0, at: "2026-12-07T00:00:00Z"}
verified:
  - {by: process:knowledge-quotecheck, at: "2026-12-07T00:00:00Z"}
sources:
  - id: google-python-style-guide
    resource: https://google.github.io/styleguide/pyguide.html#conditional-expressions
    title: 'Google Python Style Guide: Conditional Expressions'
x-knowledge-provenance:
  section:
    - Google Python Style Guide
    - 2 Python Language Rules
    - 2.11 Conditional Expressions
  digest: b0cbcf289241b402053210e72d1c25406e36533ba130e924d3f7b8213e096bd6
  text: 47404204aed7a069375bd0971c51c111c2261ec02f91d0f54bd53369973f7e35
  links: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855
  body: a1adafb25d69643a744b812b6867a671b121e2a9a79cfb5b5d070819c2b4b010
  extractor: knowledge/0.2.0
  quotes: {found: 13, missing: 0}
---

Okay for simple cases.[^google-python-style-guide]

## Definition

Conditional expressions (sometimes called a “ternary operator”) are mechanisms
that provide a shorter syntax for if statements. For example:
`x = 1 if cond else 2`.

## Pros

Shorter and more convenient than an if statement.

## Cons

May be harder to read than an if statement. The condition may be difficult to
locate if the expression is long.

## Decision

Okay to use for simple cases. Each portion must fit on one line:
true-expression, if-expression, else-expression. Use a complete if statement
when things get more complicated.

<div class='goodcode'></div>

```python
Yes:
    one_line = 'yes' if predicate(value) else 'no'
    slightly_split = ('yes' if predicate(value)
                      else 'no, nein, nyet')
    the_longest_ternary_style_that_can_be_done = (
        'yes, true, affirmative, confirmed, correct'
        if predicate(value)
        else 'no, false, negative, nay')
```

<div class='badcode'></div>

```python
No:
    bad_line_breaking = ('yes' if predicate(value) else
                         'no')
    portion_too_long = ('yes'
                        if some_long_module.some_long_predicate_function(
                            really_long_variable_name)
                        else 'no, false, negative, nay')
```

[^google-python-style-guide]: Google Python Style Guide, section "Conditional Expressions"
