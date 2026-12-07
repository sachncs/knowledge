---
type: Reference
title: Blank Lines
description: Two blank lines between top-level definitions, be they function or class definitions.
tags:
  - python style rules
generated: {by: knowledge/0.2.0, at: "2026-12-07T00:00:00Z"}
verified:
  - {by: process:knowledge-quotecheck, at: "2026-12-07T00:00:00Z"}
sources:
  - id: google-python-style-guide
    resource: https://google.github.io/styleguide/pyguide.html#blank-lines
    title: 'Google Python Style Guide: Blank Lines'
x-knowledge-provenance:
  section:
    - Google Python Style Guide
    - 3 Python Style Rules
    - 3.5 Blank Lines
  digest: 68df12127de5b89f30188cb0f8c2da1b116054f27aaf923e4045ee15495a139b
  text: bfa0c13e1c21fc931ad16f949d156bf6ef4575d21946b68d746a175efc098008
  links: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855
  body: bd796691c7d9888dd7f03aea04291ef553e580083ba76fddd1640b67b4ec18ac
  extractor: knowledge/0.2.0
  quotes: {found: 2, missing: 0}
---

Two blank lines between top-level definitions, be they function or class
definitions. One blank line between method definitions and between the docstring
of a `class` and the first method. No blank line following a `def` line. Use
single blank lines as you judge appropriate within functions or methods.[^google-python-style-guide]

Blank lines need not be anchored to the definition. For example, related
comments immediately preceding function, class, and method definitions can make
sense. Consider if your comment might be more useful as part of the docstring.

[^google-python-style-guide]: Google Python Style Guide, section "Blank Lines"
