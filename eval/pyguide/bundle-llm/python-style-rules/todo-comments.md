---
type: Rule
title: TODO Comments
description: 'Defines when to use TODO comments in Python and their required format: all-caps TODO, parenthesized context link (ideally a bug reference), colon, explanation; avoid naming individuals or teams.'
tags:
  - todo-comments
  - comments
  - formatting
  - python
generated: {by: knowledge/0.2.0+anthropic/claude-sonnet-5-5, at: "2026-12-07T00:00:00Z"}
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
  body: 9ebd1b036d42b9368bb6e234f8a8cd22bb65e03057fcf5308ec4fc5038a08dc7
  extractor: anthropic/claude-sonnet-5-5|prompt-2|tdefault
  quotes: {found: 8, missing: 0}
---

## When to use

Use `TODO` comments for code that is temporary, a short-term solution, or good-enough but not perfect.[^google-python-style-guide]

## Format

A `TODO` comment consists of:

1. The word `TODO` in all caps.
2. A parenthesized link to a resource that contains the context, ideally a bug reference. A bug reference is preferable because bugs are tracked and have follow-up comments.
3. A colon.
4. An explanatory string.

The purpose is to have a consistent `TODO` format that can be searched to find out how to get more details.

Good:

```python
# TODO(example.com/12345): Investigate cpufreq optimizations.
```

Old style, formerly recommended, but discouraged for use in new code:

```python
# TODO: example.com/12345 - Investigate cpufreq optimizations.
```

## Avoid individuals or teams as context

Avoid adding TODOs that refer to an individual or team as the context:

Bad:

```python
# TODO(username): File an issue and use a '*' for repetition.
```

## Future-dated TODOs

If your `TODO` is of the form "At a future date do something", include either:

- a very specific date ("Fix by November 2009"), or
- a very specific event ("Remove this code when all clients can handle XML responses.")

It must be something future code maintainers will comprehend. Issues are ideal for tracking this.

[^google-python-style-guide]: Google Python Style Guide, section "TODO Comments"
