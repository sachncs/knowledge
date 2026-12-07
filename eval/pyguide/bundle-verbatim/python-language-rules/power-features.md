---
type: Reference
title: Power Features
description: Avoid these features.
tags:
  - python language rules
generated: {by: knowledge/0.2.0, at: "2026-12-07T00:00:00Z"}
verified:
  - {by: process:knowledge-quotecheck, at: "2026-12-07T00:00:00Z"}
sources:
  - id: google-python-style-guide
    resource: https://google.github.io/styleguide/pyguide.html#power-features
    title: 'Google Python Style Guide: Power Features'
x-knowledge-provenance:
  section:
    - Google Python Style Guide
    - 2 Python Language Rules
    - 2.19 Power Features
  digest: 137d303ffe0bf8d538b49812c568ce505c5e8e621ade322aee09397b05b12284
  text: 796ab4bd5b3c5e35859b41f5158b9501ddad76c7c7a07a488220b1924f37a588
  links: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855
  body: d149b2b4d9243b62526c681389b2ac7e929c63b9decce4c6be60be4bbd03ccf5
  extractor: knowledge/0.2.0
  quotes: {found: 10, missing: 0}
---

Avoid these features.[^google-python-style-guide]

## Definition

Python is an extremely flexible language and gives you many fancy features such
as custom metaclasses, access to bytecode, on-the-fly compilation, dynamic
inheritance, object reparenting, import hacks, reflection (e.g. some uses of
`getattr()`), modification of system internals, `__del__` methods implementing
customized cleanup, etc.

## Pros

These are powerful language features. They can make your code more compact.

## Cons

It's very tempting to use these "cool" features when they're not absolutely
necessary. It's harder to read, understand, and debug code that's using unusual
features underneath. It doesn't seem that way at first (to the original author),
but when revisiting the code, it tends to be more difficult than code that is
longer but is straightforward.

## Decision

Avoid these features in your code.

Standard library modules and classes that internally use these features are okay
to use (for example, `abc.ABCMeta`, `dataclasses`, and `enum`).

[^google-python-style-guide]: Google Python Style Guide, section "Power Features"
