---
type: Rule
title: True/False Evaluations
description: Rule to use implicit boolean truthiness in Python conditions, with caveats for None, False, sequences, integers, the string '0', and Numpy arrays.
tags:
  - python
  - booleans
  - conditions
  - style
generated: {by: knowledge/0.2.0+anthropic/claude-sonnet-5-5, at: "2026-12-07T00:00:00Z"}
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
  body: 65162b01777792819b86a6206d440a7e728a74b0bc8e0e7a628645e05a94a275
  extractor: anthropic/claude-sonnet-5-5|prompt-2|tdefault
  quotes: {found: 8, missing: 0}
---

Use the "implicit" false if at all possible, with a few caveats.[^google-python-style-guide]

## Definition

Python evaluates certain values as `False` in a boolean context. As a rule of thumb, all "empty" values are false, so `0, None, [], {}, ''` all evaluate as false.

## Pros

- Conditions using Python booleans are easier to read and less error-prone.
- In most cases they are also faster.

## Cons

- May look strange to C/C++ developers.

## Decision

Use the implicit false if possible, e.g., `if foo:` rather than `if foo != []:`. Keep these caveats in mind:

- **None:** Always use `if foo is None:` (or `is not None`) to check for a `None` value, e.g., when testing whether a variable or argument that defaults to `None` was set to some other value. The other value might be false in a boolean context.
- **False:** Never compare a boolean variable to `False` using `==`. Use `if not x:`. To distinguish `False` from `None`, chain the expressions: `if not x and x is not None:`.
- **Sequences (strings, lists, tuples):** Empty sequences are false, so `if seq:` and `if not seq:` are preferable to `if len(seq):` and `if not len(seq):`.
- **Integers:** Implicit false may involve more risk than benefit (i.e., accidentally handling `None` as 0). You may compare a value known to be an integer (and not the result of `len()`) against the integer 0.
- **String `'0'`:** `'0'` (i.e., `0` as a string) evaluates to true.
- **Numpy:** Numpy arrays may raise an exception in an implicit boolean context. Prefer the `.size` attribute when testing emptiness of an `np.array` (e.g. `if not users.size`).

### Good

```python
Yes: if not users:
         print('no users')

     if i % 10 == 0:
         self.handle_multiple_of_ten()

     def f(x=None):
         if x is None:
             x = []
```

### Bad

```python
No:  if len(users) == 0:
         print('no users')

     if not i % 10:
         self.handle_multiple_of_ten()

     def f(x=None):
         x = x or []
```

[^google-python-style-guide]: Google Python Style Guide, section "True/False Evaluations"
