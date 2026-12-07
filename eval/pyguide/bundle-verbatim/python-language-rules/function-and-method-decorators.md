---
type: Reference
title: Function and Method Decorators
description: Use decorators judiciously when there is a clear advantage.
tags:
  - python language rules
generated: {by: knowledge/0.2.0, at: "2026-12-07T00:00:00Z"}
verified:
  - {by: process:knowledge-quotecheck, at: "2026-12-07T00:00:00Z"}
sources:
  - id: google-python-style-guide
    resource: https://google.github.io/styleguide/pyguide.html#decorators
    title: 'Google Python Style Guide: Function and Method Decorators'
x-knowledge-provenance:
  section:
    - Google Python Style Guide
    - 2 Python Language Rules
    - 2.17 Function and Method Decorators
  digest: 54c67b147016471ebe071da0f643bd84936e73c9ef25d5d64abb75b8c987c9cb
  text: cca7f722f68461d9435cc513a4074a64bd0e4f5728679c14c26352d759863fd7
  links: 939046c8e1f8458b1fc1451f0eb5e755f9855826f15bd7cbff994191d98fc52a
  body: aa44da188894d02365502274f33c16433753c14bbe7a541530b7eb67028f717a
  extractor: knowledge/0.2.0
  quotes: {found: 18, missing: 0}
---

Use decorators judiciously when there is a clear advantage. Avoid `staticmethod`
and limit use of `classmethod`.[^google-python-style-guide]

## Definition

[Decorators for Functions and Methods](https://docs.python.org/3/glossary.html#term-decorator)
(a.k.a "the `@` notation"). One common decorator is `@property`, used for
converting ordinary methods into dynamically computed attributes. However, the
decorator syntax allows for user-defined decorators as well. Specifically, for
some function `my_decorator`, this:

<div class='goodcode'></div>

```python
class C:
    @my_decorator
    def method(self):
        # method body ...
```

is equivalent to:

<div class='goodcode'></div>

```python
class C:
    def method(self):
        # method body ...
    method = my_decorator(method)
```

## Pros

Elegantly specifies some transformation on a method; the transformation might
eliminate some repetitive code, enforce invariants, etc.

## Cons

Decorators can perform arbitrary operations on a function's arguments or return
values, resulting in surprising implicit behavior. Additionally, decorators
execute at object definition time. For module-level objects (classes, module
functions, ...) this happens at import time. Failures in decorator code are
pretty much impossible to recover from.

## Decision

Use decorators judiciously when there is a clear advantage. Decorators should
follow the same import and naming guidelines as functions. A decorator docstring
should clearly state that the function is a decorator. Write unit tests for
decorators.

Avoid external dependencies in the decorator itself (e.g. don't rely on files,
sockets, database connections, etc.), since they might not be available when the
decorator runs (at import time, perhaps from `pydoc` or other tools). A
decorator that is called with valid parameters should (as much as possible) be
guaranteed to succeed in all cases.

Decorators are a special case of "top-level code" - see [main](../python-style-rules/naming.md) for
more discussion.

Never use `staticmethod` unless forced to in order to integrate with an API
defined in an existing library. Write a module-level function instead.

Use `classmethod` only when writing a named constructor, or a class-specific
routine that modifies necessary global state such as a process-wide cache.

[^google-python-style-guide]: Google Python Style Guide, section "Function and Method Decorators"
