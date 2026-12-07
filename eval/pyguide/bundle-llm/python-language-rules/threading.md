---
type: Rule
title: Threading
description: 'Python threading rules: do not rely on atomicity of built-in types or variable assignment; prefer queue.Queue for inter-thread data, otherwise threading locking primitives, preferring threading.Condition.'
tags:
  - python
  - threading
  - concurrency
  - atomicity
generated: {by: knowledge/0.2.0+anthropic/claude-sonnet-5-5, at: "2026-12-07T00:00:00Z"}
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
  body: 65fcbbe9ab8603abb235bb9bdcd07d785586184af9863aa0e9a7de73d108ae04
  extractor: anthropic/claude-sonnet-5-5|prompt-2|tdefault
  quotes: {found: 6, missing: 0}
---

## Do not rely on atomicity of built-in types

- Built-in data types such as dictionaries appear to have atomic operations, but there are corner cases where they are not atomic. For example, this happens if `__hash__` or `__eq__` are implemented as Python methods.
- Do not rely on their atomicity.
- Do not rely on atomic variable assignment either, since it in turn depends on dictionaries.[^google-python-style-guide]

## Communicating data between threads

- Preferred: use the `queue` module's `Queue` data type to communicate data between threads.
- Otherwise: use the `threading` module and its locking primitives.
- Prefer condition variables and `threading.Condition` over lower-level locks.

[^google-python-style-guide]: Google Python Style Guide, section "Threading"
