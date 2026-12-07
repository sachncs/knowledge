---
type: Reference
title: Threading
description: Do not rely on the atomicity of built-in types.
tags:
  - python language rules
generated: {by: knowledge/0.2.0, at: "2026-12-07T00:00:00Z"}
verified:
  - {by: process:knowledge-quotecheck, at: "2026-12-07T00:00:00Z"}
sources:
  - id: google-python-style-guide
    resource: https://google.github.io/styleguide/pyguide.html#threading
    title: 'Google Python Style Guide: Threading'
x-knowledge-provenance:
  section:
    - Google Python Style Guide
    - 2 Python Language Rules
    - 2.18 Threading
  digest: f41e07750a4d5132fa0590d43ff2125483aeae5c49fd8f549df1ade8b7ee7a7a
  text: 79541496c9295e786895097925326afd6f03efa2218aaf0d01c95b1221eae379
  links: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855
  body: 0d7e973b2e2d8532ffff188b4b9de465e841eebc173f2cc5d31ef97b295a209e
  extractor: knowledge/0.2.0
  quotes: {found: 3, missing: 0}
---

Do not rely on the atomicity of built-in types.[^google-python-style-guide]

While Python's built-in data types such as dictionaries appear to have atomic
operations, there are corner cases where they aren't atomic (e.g. if `__hash__`
or `__eq__` are implemented as Python methods) and their atomicity should not be
relied upon. Neither should you rely on atomic variable assignment (since this
in turn depends on dictionaries).

Use the `queue` module's `Queue` data type as the preferred way to communicate
data between threads. Otherwise, use the `threading` module and its locking
primitives. Prefer condition variables and `threading.Condition` instead of
using lower-level locks.

[^google-python-style-guide]: Google Python Style Guide, section "Threading"
