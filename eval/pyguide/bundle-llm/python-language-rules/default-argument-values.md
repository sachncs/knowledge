---
type: Rule
title: Default Argument Values
description: Explains when Python default argument values are acceptable, their pros and cons, and the rule against mutable defaults, with good and bad examples.
tags:
  - python
  - functions
  - default-arguments
  - mutability
generated: {by: knowledge/0.2.0+anthropic/claude-sonnet-5-5, at: "2026-12-07T00:00:00Z"}
verified:
  - {by: process:knowledge-quotecheck, at: "2026-12-07T00:00:00Z"}
sources:
  - id: google-python-style-guide
    resource: https://google.github.io/styleguide/pyguide.html#default-arguments
    title: 'Google Python Style Guide: Default Argument Values'
x-knowledge-provenance:
  section:
    - Google Python Style Guide
    - 2 Python Language Rules
    - 2.12 Default Argument Values
  digest: 6604d1722c95bd447dd411fe75af30ac2ab908fb9ca9417c03a67b7ba41ad081
  text: 6369f4dcb296aaae8ce7c5a3ccf7f485b1d89e367549e12082f253f34dc57f0b
  links: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855
  body: ff0e1bba93105251e4b6f683cb87cbb986353085f8d52f9193181c5127623cf3
  extractor: anthropic/claude-sonnet-5-5|prompt-2|tdefault
  quotes: {found: 7, missing: 0}
---

Default argument values are okay to use in most cases, with one caveat: **do not use mutable objects as default values in a function or method definition.**[^google-python-style-guide]

## Definition

You can specify values for variables at the end of a function's parameter list, e.g., `def foo(a, b=0):`. If `foo` is called with only one argument, `b` is set to 0. If it is called with two arguments, `b` has the value of the second argument.

## Pros

- A function often uses many default values but occasionally needs to override them. Defaults make this easy without defining many functions for the rare exceptions.
- Python does not support overloaded methods/functions, so default arguments are an easy way of "faking" overloading.

## Cons

- Default arguments are evaluated once at module load time.
- This may cause problems if the argument is a mutable object such as a list or a dictionary. If the function modifies the object (e.g., by appending an item to a list), the default value is modified.

## Decision

Okay to use, but do not use mutable objects as default values.

### Good

```python
Yes: def foo(a, b=None):
         if b is None:
             b = []
Yes: def foo(a, b: Sequence | None = None):
         if b is None:
             b = []
Yes: def foo(a, b: Sequence = ()):  # Empty tuple OK since tuples are immutable.
         ...
```

### Bad

```python
from absl import flags
_FOO = flags.DEFINE_string(...)

No:  def foo(a, b=[]):
         ...
No:  def foo(a, b=time.time()):  # Is `b` supposed to represent when this module was loaded?
         ...
No:  def foo(a, b=_FOO.value):  # sys.argv has not yet been parsed...
         ...
No:  def foo(a, b: Mapping = {}):  # Could still get passed to unchecked code.
         ...
```

[^google-python-style-guide]: Google Python Style Guide, section "Default Argument Values"
