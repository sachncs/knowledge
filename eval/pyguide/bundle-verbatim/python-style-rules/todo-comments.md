---
type: Reference
title: TODO Comments
description: Use TODO comments for code that is temporary, a short-term solution, or good-enough but not perfect.
tags:
  - python style rules
generated: {by: knowledge/0.2.0, at: "2026-12-07T00:00:00Z"}
verified:
  - {by: process:knowledge-quotecheck, at: "2026-12-07T00:00:00Z"}
sources:
  - id: google-python-style-guide
    resource: https://google.github.io/styleguide/pyguide.html#todo
    title: 'Google Python Style Guide: TODO Comments'
x-knowledge-provenance:
  section:
    - Google Python Style Guide
    - 3 Python Style Rules
    - 3.12 TODO Comments
  digest: 60de0bb6ce0b8a3f906d0aa64ddea34f14e992896bf2d83c71685843e2f42929
  text: 2907117d30c2a4ed7cca9d6a1151ba3a53a88199fd5d1f0a691d5510ba647600
  links: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855
  body: 07be7d3f99e519e9ca85364cdeed66c3cf24ba9a5c4749971ec28a54b7a1f5ed
  extractor: knowledge/0.2.0
  quotes: {found: 11, missing: 0}
---

Use `TODO` comments for code that is temporary, a short-term solution, or
good-enough but not perfect.[^google-python-style-guide]

A `TODO` comment begins with the word `TODO` in all caps, and a parenthesized
link to a resource that contains the context, ideally a bug reference. A bug
reference is preferable because bugs are tracked and have follow-up comments.
Follow this piece of context with a colon and an explanatory string.

The purpose is to have a consistent `TODO` format that can be searched to find
out how to get more details.

<div class='goodcode'></div>

```python
# TODO(example.com/12345): Investigate cpufreq optimizations.
```

Old style, formerly recommended, but discouraged for use in new code:

```python
# TODO: example.com/12345 - Investigate cpufreq optimizations.
```

Avoid adding TODOs that refer to an individual or team as the context:

<div class='badcode'></div>

```python
# TODO(username): File an issue and use a '*' for repetition.
```

If your `TODO` is of the form "At a future date do something" make sure that you
either include a very specific date ("Fix by November 2009") or a very specific
event ("Remove this code when all clients can handle XML responses.") that
future code maintainers will comprehend. Issues are ideal for tracking this.

[^google-python-style-guide]: Google Python Style Guide, section "TODO Comments"
