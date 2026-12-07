---
type: Rule
title: Lambda Functions
description: "Google's rule on lambda functions: allowed for one-liners, with guidance to prefer generator expressions over map/filter with lambda, use nested functions for long lambdas, and use operator module functions."
tags:
  - python
  - lambda
  - style
  - readability
generated: {by: knowledge/0.2.0+anthropic/claude-sonnet-5-5, at: "2026-12-07T00:00:00Z"}
verified:
  - {by: process:knowledge-quotecheck, at: "2026-12-07T00:00:00Z"}
sources:
  - id: google-python-style-guide
    resource: https://google.github.io/styleguide/pyguide.html#lambdas
    title: 'Google Python Style Guide: Lambda Functions'
x-knowledge-provenance:
  section:
    - Google Python Style Guide
    - 2 Python Language Rules
    - 2.10 Lambda Functions
  digest: e3272396795d2fee9f9f0fd586b40c49963433815423e43ea01aea2e5a956766
  text: 3de3aa9dccaac8af12fe0d7213914e12b13fbc22caf01b02f7c2dd2093345359
  links: 3313fb881fe57a8085d9c1bfb74ab6ce919d453dc70f22c60525e98f01cea892
  body: 3c1b557bb8a942f673463e189547b0c77fd72d82d8b4ac66b9d209a3f587b480
  extractor: anthropic/claude-sonnet-5-5|prompt-2|tdefault
  quotes: {found: 8, missing: 0}
---

Lambdas are okay for one-liners. Prefer generator expressions over `map()` or `filter()` with a `lambda`.[^google-python-style-guide]

## Definition

Lambdas define anonymous functions in an expression, as opposed to a statement.

## Pros

- Convenient.

## Cons

- Harder to read and debug than local functions.
- The lack of names means stack traces are more difficult to understand.
- Expressiveness is limited because the function may only contain an expression.

## Decision

Lambdas are allowed.

- If the code inside the lambda spans multiple lines or is longer than 60-80 chars, it might be better to define it as a regular nested function (see lexical scoping).
- For common operations like multiplication, use the functions from the `operator` module instead of lambda functions. For example, prefer `operator.mul` to `lambda x, y: x * y`.

[^google-python-style-guide]: Google Python Style Guide, section "Lambda Functions"
