---
type: Reference
title: Mutable Global State
description: Avoid mutable global state.
tags:
  - python language rules
generated: {by: knowledge/0.2.0, at: "2026-12-07T00:00:00Z"}
verified:
  - {by: process:knowledge-quotecheck, at: "2026-12-07T00:00:00Z"}
sources:
  - id: google-python-style-guide
    resource: https://google.github.io/styleguide/pyguide.html#global-variables
    title: 'Google Python Style Guide: Mutable Global State'
x-knowledge-provenance:
  section:
    - Google Python Style Guide
    - 2 Python Language Rules
    - 2.5 Mutable Global State
  digest: 73fdf7191a943003dc80b45b141915a58699f3f322af0559d22908be2ca2553a
  text: ff24c55fec545de24b59ab84ffb74ae152c9a7a64bd5e04f011d333fe89fef1d
  links: 947b070c2f12d14ecf7316833bec5ac73f6bbdabd179a95e8f6cfa28ab44da77
  body: 4b2c910f6ca8fa61892d6a5f5c8690384f738a80457a08f93f852df4ae070c92
  extractor: knowledge/0.2.0
  quotes: {found: 12, missing: 0}
---

Avoid mutable global state.[^google-python-style-guide]

## Definition

Module-level values or class attributes that can get mutated during program
execution.

## Pros

Occasionally useful.

## Cons

*   Breaks encapsulation: Such design can make it hard to achieve valid
    objectives. For example, if global state is used to manage a database
    connection, then connecting to two different databases at the same time
    (such as for computing differences during a migration) becomes difficult.
    Similar problems easily arise with global registries.

*   Has the potential to change module behavior during the import, because
    assignments to global variables are done when the module is first imported.

## Decision

Avoid mutable global state.

In those rare cases where using global state is warranted, mutable global
entities should be declared at the module level or as a class attribute and made
internal by prepending an `_` to the name. If necessary, external access to
mutable global state must be done through public functions or class methods. See
[Naming](../python-style-rules/naming.md) below. Please explain the design reasons why mutable
global state is being used in a comment or a doc linked to from a comment.

Module-level constants are permitted and encouraged. For example:
`_MAX_HOLY_HANDGRENADE_COUNT = 3` for an internal use constant or
`SIR_LANCELOTS_FAVORITE_COLOR = "blue"` for a public API constant. Constants
must be named using all caps with underscores. See [Naming](../python-style-rules/naming.md)
below.

[^google-python-style-guide]: Google Python Style Guide, section "Mutable Global State"
