---
type: Rule
title: Function and Method Decorators
description: 'Guidance on using Python function and method decorators: use only with clear advantage, follow naming/testing/dependency rules, avoid staticmethod, and limit classmethod to named constructors or global-state routines.'
tags:
  - decorators
  - python
  - staticmethod
  - classmethod
generated: {by: knowledge/0.2.0+anthropic/claude-sonnet-5-5, at: "2026-12-07T00:00:00Z"}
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
  body: 840ce4e56130a7680a20dde70160f7f7ef4f4e4d22c177e7b53336b7ae673642
  extractor: anthropic/claude-sonnet-5-5|prompt-2|tdefault
  quotes: {found: 8, missing: 0}
---

Use decorators judiciously when there is a clear advantage. Avoid `staticmethod` and limit use of `classmethod`.[^google-python-style-guide]

## Definition

Decorators for functions and methods (a.k.a. "the `@` notation"). One common decorator is `@property`, used for converting ordinary methods into dynamically computed attributes. The decorator syntax also allows user-defined decorators. For some function `my_decorator`, this:

```python
class C:
    @my_decorator
    def method(self):
        # method body ...
```

is equivalent to:

```python
class C:
    def method(self):
        # method body ...
    method = my_decorator(method)
```

## Pros

Elegantly specifies some transformation on a method; the transformation might eliminate some repetitive code, enforce invariants, etc.

## Cons

- Decorators can perform arbitrary operations on a function's arguments or return values, resulting in surprising implicit behavior.
- Decorators execute at object definition time. For module-level objects (classes, module functions, ...) this happens at import time.
- Failures in decorator code are pretty much impossible to recover from.

## Decision

- Use decorators judiciously when there is a clear advantage.
- Decorators should follow the same import and naming guidelines as functions.
- A decorator docstring should clearly state that the function is a decorator.
- Write unit tests for decorators.
- Avoid external dependencies in the decorator itself (e.g. don't rely on files, sockets, database connections, etc.), since they might not be available when the decorator runs (at import time, perhaps from `pydoc` or other tools).
- A decorator that is called with valid parameters should (as much as possible) be guaranteed to succeed in all cases.
- Decorators are a special case of "top-level code"; see the main section (3.17) for more discussion.

### staticmethod and classmethod

- Never use `staticmethod` unless forced to in order to integrate with an API defined in an existing library. Write a module-level function instead.
- Use `classmethod` only when writing a named constructor, or a class-specific routine that modifies necessary global state such as a process-wide cache.

[^google-python-style-guide]: Google Python Style Guide, section "Function and Method Decorators"
