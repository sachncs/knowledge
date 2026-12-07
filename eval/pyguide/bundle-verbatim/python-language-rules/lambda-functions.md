---
type: Reference
title: Lambda Functions
description: Okay for one-liners.
tags:
  - python language rules
generated: {by: knowledge/0.2.0, at: "2026-12-07T00:00:00Z"}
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
  body: 0189bbbb9fa0ca7b8414269f1aaccce7805ebe6cf55570c3a16c1c8dd6203026
  extractor: knowledge/0.2.0
  quotes: {found: 10, missing: 0}
---

Okay for one-liners. Prefer generator expressions over `map()` or `filter()`
with a `lambda`.[^google-python-style-guide]

## Definition

Lambdas define anonymous functions in an expression, as opposed to a statement.

## Pros

Convenient.

## Cons

Harder to read and debug than local functions. The lack of names means stack
traces are more difficult to understand. Expressiveness is limited because the
function may only contain an expression.

## Decision

Lambdas are allowed. If the code inside the lambda function spans multiple lines
or is longer than 60-80 chars, it might be better to define it as a regular
[nested function](lexical-scoping.md).

For common operations like multiplication, use the functions from the `operator`
module instead of lambda functions. For example, prefer `operator.mul` to
`lambda x, y: x * y`.

[^google-python-style-guide]: Google Python Style Guide, section "Lambda Functions"
