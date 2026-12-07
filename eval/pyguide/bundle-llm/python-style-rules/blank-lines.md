---
type: Rule
title: Blank Lines
description: Specifies how many blank lines to use between top-level definitions, methods, and after def lines, and notes that comments may directly precede definitions without a blank line.
tags:
  - blank-lines
  - formatting
  - whitespace
  - comments
generated: {by: knowledge/0.2.0+anthropic/claude-sonnet-5-5, at: "2026-12-07T00:00:00Z"}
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
  body: cc96467b5cca3bca1897c892a4e7b25b0432b386ae7f03189b36711a0da47529
  extractor: anthropic/claude-sonnet-5-5|prompt-2|tdefault
  quotes: {found: 6, missing: 0}
---

## Blank line rules

- Use **two blank lines** between top-level definitions, whether function or class definitions.
- Use **one blank line** between method definitions.
- Use **one blank line** between the docstring of a `class` and the first method.
- Use **no blank line** following a `def` line.
- Within functions or methods, use single blank lines as you judge appropriate.[^google-python-style-guide]

## Comments and definitions

Blank lines need not be anchored to the definition. For example, related comments immediately preceding function, class, and method definitions can make sense.

Consider whether your comment might be more useful as part of the docstring.

[^google-python-style-guide]: Google Python Style Guide, section "Blank Lines"
