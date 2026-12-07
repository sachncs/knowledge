---
type: Rule
title: Generators
description: Generators are acceptable to use as needed; this covers what they are, their pros and cons, the "Yields:" docstring convention, and forcing cleanup of expensive resources via a context manager.
tags:
  - generators
  - python
  - docstrings
  - resource-cleanup
generated: {by: knowledge/0.2.0+anthropic/claude-sonnet-5-5, at: "2026-12-07T00:00:00Z"}
verified:
  - {by: process:knowledge-quotecheck, at: "2026-12-07T00:00:00Z"}
sources:
  - id: google-python-style-guide
    resource: https://google.github.io/styleguide/pyguide.html#generators
    title: 'Google Python Style Guide: Generators'
x-knowledge-provenance:
  section:
    - Google Python Style Guide
    - 2 Python Language Rules
    - 2.9 Generators
  digest: c81047a3e612cd0a11f3887b7699c2ec5ed69366409f6e19eb87e6f82b33ee10
  text: 165f232fcba2e77bd58cc95c9093908d64dc6be10c1df7c07385ec3153f92938
  links: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855
  body: 58486113bdb74d13ed1148e2f0e89be3838aeaeaa03622867e240a971be95200
  extractor: anthropic/claude-sonnet-5-5|prompt-2|tdefault
  quotes: {found: 7, missing: 0}
---

Use generators as needed.[^google-python-style-guide]

## Definition

A generator function returns an iterator that yields a value each time it executes a yield statement. After it yields a value, the runtime state of the generator function is suspended until the next value is needed.

## Pros

- Simpler code, because the state of local variables and control flow are preserved for each call.
- A generator uses less memory than a function that creates an entire list of values at once.

## Cons

- Local variables in the generator will not be garbage collected until the generator is either consumed to exhaustion or itself garbage collected.

## Decision

Generators are fine to use.

- Use "Yields:" rather than "Returns:" in the docstring for generator functions.
- If the generator manages an expensive resource, make sure to force the clean up.
- A good way to do the clean up is by wrapping the generator with a context manager (PEP-0533: https://peps.python.org/pep-0533/).

[^google-python-style-guide]: Google Python Style Guide, section "Generators"
