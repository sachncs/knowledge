---
type: Reference
title: True/False Evaluations
description: Use the "implicit" false if at all possible (with a few caveats).
tags:
  - python language rules
generated: {by: knowledge/0.2.0, at: "2026-12-07T00:00:00Z"}
verified:
  - {by: process:knowledge-quotecheck, at: "2026-12-07T00:00:00Z"}
sources:
  - id: google-python-style-guide
    resource: https://google.github.io/styleguide/pyguide.html#truefalse-evaluations
    title: 'Google Python Style Guide: True/False Evaluations'
x-knowledge-provenance:
  section:
    - Google Python Style Guide
    - 2 Python Language Rules
    - 2.14 True/False Evaluations
  digest: 070df26b0517663be742e69b6f50be9f629454b1e8e5f9e112e599ceee3c9d43
  text: 6a103716db810f565044b14a2d376650f7ac678088b24660a204271fd61b005b
  links: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855
  body: 3403b72e3542c75c094bf764b91176a5eb3dd7835a4ad417d6ae5afbf785a8b2
  extractor: knowledge/0.2.0
  quotes: {found: 23, missing: 0}
---

Use the "implicit" false if at all possible (with a few caveats).[^google-python-style-guide]

## Definition

Python evaluates certain values as `False` when in a boolean context. A quick
"rule of thumb" is that all "empty" values are considered false, so
`0, None, [], {}, ''` all evaluate as false in a boolean context.

## Pros

Conditions using Python booleans are easier to read and less error-prone. In
most cases, they're also faster.

## Cons

May look strange to C/C++ developers.

## Decision

Use the "implicit" false if possible, e.g., `if foo:` rather than
`if foo != []:`. There are a few caveats that you should keep in mind though:

-   Always use `if foo is None:` (or `is not None`) to check for a `None` value.
    E.g., when testing whether a variable or argument that defaults to `None`
    was set to some other value. The other value might be a value that's false
    in a boolean context!

-   Never compare a boolean variable to `False` using `==`. Use `if not x:`
    instead. If you need to distinguish `False` from `None` then chain the
    expressions, such as `if not x and x is not None:`.

-   For sequences (strings, lists, tuples), use the fact that empty sequences
    are false, so `if seq:` and `if not seq:` are preferable to `if len(seq):`
    and `if not len(seq):` respectively.

-   When handling integers, implicit false may involve more risk than benefit
    (i.e., accidentally handling `None` as 0). You may compare a value which is
    known to be an integer (and is not the result of `len()`) against the
    integer 0.

    <div class='goodcode'></div>

    ```python
    Yes: if not users:
             print('no users')

         if i % 10 == 0:
             self.handle_multiple_of_ten()

         def f(x=None):
             if x is None:
                 x = []
    ```

    <div class='badcode'></div>

    ```python
    No:  if len(users) == 0:
             print('no users')

         if not i % 10:
             self.handle_multiple_of_ten()

         def f(x=None):
             x = x or []
    ```

-   Note that `'0'` (i.e., `0` as string) evaluates to true.

-   Note that Numpy arrays may raise an exception in an implicit boolean
    context. Prefer the `.size` attribute when testing emptiness of a `np.array`
    (e.g. `if not users.size`).

[^google-python-style-guide]: Google Python Style Guide, section "True/False Evaluations"
