---
type: Rule
title: Power Features
description: Tells the reader to avoid Python power features such as metaclasses, bytecode access, dynamic inheritance, and reflection, while allowing standard library modules like abc.ABCMeta, dataclasses, and enum that use them internally.
tags:
  - python
  - power-features
  - readability
  - language-rules
generated: {by: knowledge/0.2.0+anthropic/claude-sonnet-5-5, at: "2026-12-07T00:00:00Z"}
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
  body: b2d31e51023e3e9542006033ef85bebc869668acff979db4e823f4fe59cb54f7
  extractor: anthropic/claude-sonnet-5-5|prompt-2|tdefault
  quotes: {found: 8, missing: 0}
---

**Avoid these features in your code.**[^google-python-style-guide]

## Definition

Python is extremely flexible and offers many fancy features, including:

- custom metaclasses
- access to bytecode
- on-the-fly compilation
- dynamic inheritance
- object reparenting
- import hacks
- reflection (e.g. some uses of `getattr()`)
- modification of system internals
- `__del__` methods implementing customized cleanup

## Pros

These are powerful language features. They can make code more compact.

## Cons

- It is tempting to use these "cool" features when they are not absolutely necessary.
- Code that uses unusual features underneath is harder to read, understand, and debug.
- This does not seem so at first to the original author, but when revisiting the code, it tends to be more difficult than longer code that is straightforward.

## Decision

Avoid these features in your code.

**Exception:** Standard library modules and classes that internally use these features are okay to use. Examples: `abc.ABCMeta`, `dataclasses`, and `enum`.

[^google-python-style-guide]: Google Python Style Guide, section "Power Features"
