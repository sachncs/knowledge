---
type: Guideline
title: Function length
description: 'Guidance to prefer small, focused functions: no hard length limit, but consider splitting functions over about 40 lines, and refactor long existing functions when they prove hard to work with.'
tags:
  - functions
  - function-length
  - readability
  - refactoring
generated: {by: knowledge/0.2.0+anthropic/claude-sonnet-5-5, at: "2026-12-07T00:00:00Z"}
verified:
  - {by: process:knowledge-quotecheck, at: "2026-12-07T00:00:00Z"}
sources:
  - id: google-python-style-guide
    resource: https://google.github.io/styleguide/pyguide.html#function-length
    title: 'Google Python Style Guide: Function length'
x-knowledge-provenance:
  section:
    - Google Python Style Guide
    - 3 Python Style Rules
    - 3.18 Function length
  digest: 231c83a784971150a1836751745b6141c26dd9f0fa7140e13e91774773108e76
  text: 96c59aba8287cb2fb6bbe0e88c5fe1d8687ddaa4a1d4f7f0963cc13d81be41a9
  links: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855
  body: 0ffd128e871225e14c993e97b43d50d9c2590186127b5c1cc2e6ae8a54852081
  extractor: anthropic/claude-sonnet-5-5|prompt-2|tdefault
  quotes: {found: 7, missing: 0}
---

Prefer small and focused functions.[^google-python-style-guide]

## Length limit

- No hard limit is placed on function length, because long functions are sometimes appropriate.
- If a function exceeds about 40 lines, think about whether it can be broken up without harming the structure of the program.

## Rationale

- Even if a long function works perfectly now, someone modifying it in a few months may add new behavior. This could result in bugs that are hard to find.
- Short, simple functions make it easier for other people to read and modify the code.

## Working with existing long functions

You may find long and complicated functions in existing code. Do not be intimidated by modifying existing code. Consider breaking the function into smaller, more manageable pieces if:

- working with the function proves to be difficult,
- errors in it are hard to debug, or
- you want to use a piece of it in several different contexts.

[^google-python-style-guide]: Google Python Style Guide, section "Function length"
