---
type: Rule
title: Type Annotated Code
description: "Explains Google's rule on Python type annotations: how to write them, their pros and cons, and the expectation to annotate public APIs and enable type checking, with a TODO fallback."
tags:
  - type-hints
  - type-checking
  - python
  - annotations
generated: {by: knowledge/0.2.0+anthropic/claude-sonnet-5-5, at: "2026-12-07T00:00:00Z"}
verified:
  - {by: process:knowledge-quotecheck, at: "2026-12-07T00:00:00Z"}
sources:
  - id: google-python-style-guide
    resource: https://google.github.io/styleguide/pyguide.html#typed-code
    title: 'Google Python Style Guide: Type Annotated Code'
x-knowledge-provenance:
  section:
    - Google Python Style Guide
    - 2 Python Language Rules
    - 2.21 Type Annotated Code
  digest: c09772ca70f83f909f12651f125c8025248af42d306ce018083fb53d005f1706
  text: ecbc5667df907d8336cfdec117a897f63d10f23fb464eb4c14eac603dc2c4e52
  links: ed044996cc3212ded542b10d9070eef918e43828698441502b7221ff3976d13a
  body: 8293e59dfde58acc2815348d32997c66e8883d219eb8d7788117da8873509dce
  extractor: anthropic/claude-sonnet-5-5|prompt-2|tdefault
  quotes: {found: 8, missing: 0}
---

You can annotate Python code with [type hints](https://docs.python.org/3/library/typing.html). Type-check the code at build time with a type checking tool like [pyrefly](https://pyrefly.org/). In most cases, when feasible, type annotations are in source files. For third-party or extension modules, annotations can be in [stub `.pyi` files](https://peps.python.org/pep-0484/#stub-files).[^google-python-style-guide]

## Definition

Type annotations (or "type hints") are for function or method arguments and return values:

```python
def func(a: int) -> list[int]:
```

You can also declare the type of a variable using similar syntax:

```python
a: SomeType = some_func()
```

## Pros

- Type annotations improve the readability and maintainability of your code.
- The type checker will convert many runtime errors to build-time errors.
- The type checker reduces your ability to use Power Features.

## Cons

- You will have to keep the type declarations up to date.
- You might see type errors that you think are valid code.
- Use of a type checker may reduce your ability to use Power Features.

## Decision

- You are strongly encouraged to enable Python type analysis when updating code.
- When adding or modifying public APIs, include type annotations and enable type-checking in the build system.
- Static analysis is relatively new to Python, so undesired side-effects (such as wrongly inferred types) may prevent adoption by some projects.
- In those situations, authors are encouraged to add a comment with a TODO or link to a bug describing the issue(s) currently preventing type annotation adoption. Put it in the BUILD file or in the code itself, as appropriate.

[^google-python-style-guide]: Google Python Style Guide, section "Type Annotated Code"
