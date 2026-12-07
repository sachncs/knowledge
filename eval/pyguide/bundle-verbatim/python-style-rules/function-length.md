---
type: Reference
title: Function length
description: Prefer small and focused functions.
tags:
  - python style rules
generated: {by: knowledge/0.2.0, at: "2026-12-07T00:00:00Z"}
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
  body: 95ff2994bc35dc9590bb35bd571c3d2cdcdc13fed3a47360c39757fed8870be8
  extractor: knowledge/0.2.0
  quotes: {found: 4, missing: 0}
---

Prefer small and focused functions.[^google-python-style-guide]

We recognize that long functions are sometimes appropriate, so no hard limit is
placed on function length. If a function exceeds about 40 lines, think about
whether it can be broken up without harming the structure of the program.

Even if your long function works perfectly now, someone modifying it in a few
months may add new behavior. This could result in bugs that are hard to find.
Keeping your functions short and simple makes it easier for other people to read
and modify your code.

You could find long and complicated functions when working with some code. Do
not be intimidated by modifying existing code: if working with such a function
proves to be difficult, you find that errors are hard to debug, or you want to
use a piece of it in several different contexts, consider breaking up the
function into smaller and more manageable pieces.

[^google-python-style-guide]: Google Python Style Guide, section "Function length"
