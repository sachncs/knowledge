---
type: Reference
title: Default Argument Values
description: Okay in most cases.
tags:
  - python language rules
generated: {by: knowledge/0.2.0, at: "2026-12-07T00:00:00Z"}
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
  body: 7f4adb61a6b678f4339f5ee856dbfd3039178fa060db45a2ec89afc55dd477bc
  extractor: knowledge/0.2.0
  quotes: {found: 15, missing: 0}
---

Okay in most cases.[^google-python-style-guide]

## Definition

You can specify values for variables at the end of a function's parameter list,
e.g., `def foo(a, b=0):`. If `foo` is called with only one argument, `b` is set
to 0. If it is called with two arguments, `b` has the value of the second
argument.

## Pros

Often you have a function that uses lots of default values, but on rare
occasions you want to override the defaults. Default argument values provide an
easy way to do this, without having to define lots of functions for the rare
exceptions. As Python does not support overloaded methods/functions, default
arguments are an easy way of "faking" the overloading behavior.

## Cons

Default arguments are evaluated once at module load time. This may cause
problems if the argument is a mutable object such as a list or a dictionary. If
the function modifies the object (e.g., by appending an item to a list), the
default value is modified.

## Decision

Okay to use with the following caveat:

Do not use mutable objects as default values in the function or method
definition.

<div class='goodcode'></div>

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

<div class='badcode'></div>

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
