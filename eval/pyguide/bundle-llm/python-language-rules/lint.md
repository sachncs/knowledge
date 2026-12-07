---
type: Rule
title: Lint
description: Google requires running pylint with its pylintrc on all Python code, and explains how to suppress warnings properly, including line-level disables and handling unused arguments.
tags:
  - pylint
  - lint
  - python
  - warnings
generated: {by: knowledge/0.2.0+anthropic/claude-sonnet-5-5, at: "2026-12-07T00:00:00Z"}
verified:
  - {by: process:knowledge-quotecheck, at: "2026-12-07T00:00:00Z"}
sources:
  - id: google-python-style-guide
    resource: https://google.github.io/styleguide/pyguide.html#lint
    title: 'Google Python Style Guide: Lint'
x-knowledge-provenance:
  section:
    - Google Python Style Guide
    - 2 Python Language Rules
    - 2.1 Lint
  digest: bf574303d6e4b9492a11c2aba784ebae63a274318238cad66fc7d13283c9442e
  text: 70e81192e8f9df7fce70f6acfd40ee8d111242df9624f821313dabaa5bf728b5
  links: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855
  body: bf4fe472153df301aea38727a3dc9f03e155c184644b348a231c5b2cd52388c5
  extractor: anthropic/claude-sonnet-5-5|prompt-2|tdefault
  quotes: {found: 8, missing: 0}
---

Run `pylint` over your code using this [pylintrc](https://google.github.io/styleguide/pylintrc).[^google-python-style-guide]

## Definition

`pylint` is a tool for finding bugs and style problems in Python source code. It finds problems that are typically caught by a compiler for less dynamic languages like C and C++. Because of Python's dynamic nature, some warnings may be incorrect; however, spurious warnings should be fairly infrequent.

## Pros

Catches easy-to-miss errors like typos, using-vars-before-assignment, etc.

## Cons

`pylint` isn't perfect. To take advantage of it, sometimes we'll need to write around it, suppress its warnings or fix it.

## Decision

Make sure you run `pylint` on your code.

### Suppressing warnings

Suppress warnings if they are inappropriate so that other issues are not hidden. To suppress warnings, set a line-level comment:

```python
def do_PUT(self):  # WSGI name, so pylint: disable=invalid-name
  ...
```

- `pylint` warnings are each identified by symbolic name (`empty-docstring`). Google-specific warnings start with `g-`.
- If the reason for the suppression is not clear from the symbolic name, add an explanation.
- Suppressing this way has the advantage that suppressions can be easily searched for and revisited.
- Prefer `pylint: disable` to the deprecated older form `pylint: disable-msg`.

### Finding warnings

List all `pylint` warnings:

```shell
pylint --list-msgs
```

Get more information on a particular message:

```shell
pylint --help-msg=invalid-name
```

### Unused arguments

Unused argument warnings can be suppressed by deleting the variables at the beginning of the function. Always include a comment explaining why you are deleting it. "Unused." is sufficient. For example:

```python
def viking_cafe_order(spam: str, beans: str, eggs: str | None = None) -> str:
    del beans, eggs  # Unused by vikings.
    return spam + spam + spam
```

Other common forms of suppressing this warning are using `_` as the identifier for the unused argument, prefixing the argument name with `unused_`, or assigning them to `_`. These forms are allowed but no longer encouraged, because they break callers that pass arguments by name and do not enforce that the arguments are actually unused.

[^google-python-style-guide]: Google Python Style Guide, section "Lint"
