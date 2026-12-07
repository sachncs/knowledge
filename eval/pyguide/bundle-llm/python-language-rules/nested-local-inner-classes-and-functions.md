---
type: Rule
title: Nested/Local/Inner Classes and Functions
description: 'Guidance on nested, local and inner functions and classes in Python: acceptable when closing over a local value other than self or cls, otherwise avoided, with module-level underscore names preferred for hiding.'
tags:
  - python
  - nested-functions
  - inner-classes
  - scoping
generated: {by: knowledge/0.2.0+anthropic/claude-sonnet-5-5, at: "2026-12-07T00:00:00Z"}
verified:
  - {by: process:knowledge-quotecheck, at: "2026-12-07T00:00:00Z"}
sources:
  - id: google-python-style-guide
    resource: https://google.github.io/styleguide/pyguide.html#nested-classes-functions
    title: 'Google Python Style Guide: Nested/Local/Inner Classes and Functions'
x-knowledge-provenance:
  section:
    - Google Python Style Guide
    - 2 Python Language Rules
    - 2.6 Nested/Local/Inner Classes and Functions
  digest: 3d8372e8b7c0c13f2b91cc3526a26a63a248219cf9dd7593c68347d7df91e5d7
  text: 93826f296908566666971969a25f4bad7d9c6e167f526d74287f8422207afabd
  links: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855
  body: a19aea9d41ad5b2c94ed00f16bf47e23fc1b074bcdcf165af046272ab2e5ed28
  extractor: anthropic/claude-sonnet-5-5|prompt-2|tdefault
  quotes: {found: 8, missing: 0}
---

Nested local functions or classes are fine when used to close over a local variable. Inner classes are fine.[^google-python-style-guide]

## Definition

- A class can be defined inside a method, function, or class.
- A function can be defined inside a method or function.
- Nested functions have read-only access to variables defined in enclosing scopes.

## Pros

- Allows definition of utility classes and functions that are only used inside a very limited scope.
- Very ADT-y (abstract data type).
- Commonly used for implementing decorators.

## Cons

- Nested functions and classes cannot be directly tested.
- Nesting can make the outer function longer and less readable.

## Decision

They are fine with some caveats.

- Avoid nested functions or classes except when closing over a local value other than `self` or `cls`.
- Do not nest a function just to hide it from users of a module. Instead, prefix its name with an `_` at the module level so that it can still be accessed by tests.

[^google-python-style-guide]: Google Python Style Guide, section "Nested/Local/Inner Classes and Functions"
