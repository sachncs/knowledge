---
type: Rule
title: Mutable Global State
description: Rule to avoid mutable global state, covering its definition, drawbacks, how to declare and access it in rare justified cases, and the permitted naming of module-level constants.
tags:
  - global-state
  - encapsulation
  - constants
  - naming
generated: {by: knowledge/0.2.0+anthropic/claude-sonnet-5-5, at: "2026-12-07T00:00:00Z"}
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
  body: 1a3dc56ef82b928d5f80c5ca1560c4b47d311fa9ef657a96af0f63b036c655a5
  extractor: anthropic/claude-sonnet-5-5|prompt-2|tdefault
  quotes: {found: 8, missing: 0}
---

Avoid mutable global state.[^google-python-style-guide]

## Definition

Module-level values or class attributes that can get mutated during program execution.

## Pros

- Occasionally useful.

## Cons

- **Breaks encapsulation.** The design can make it hard to achieve valid objectives. For example, if global state manages a database connection, connecting to two different databases at the same time (such as for computing differences during a migration) becomes difficult. Similar problems easily arise with global registries.
- **Can change module behavior during import.** Assignments to global variables are done when the module is first imported.

## Decision

Avoid mutable global state.

In those rare cases where global state is warranted:

- Declare mutable global entities at the module level or as a class attribute.
- Make them internal by prepending an `_` to the name.
- If necessary, external access must be done through public functions or class methods (see the Naming section).
- Explain the design reasons for using mutable global state in a comment, or in a doc linked from a comment.

## Constants

Module-level constants are permitted and encouraged. Name constants using all caps with underscores (see the Naming section). Examples:

```python
_MAX_HOLY_HANDGRENADE_COUNT = 3  # internal use constant
SIR_LANCELOTS_FAVORITE_COLOR = "blue"  # public API constant
```

[^google-python-style-guide]: Google Python Style Guide, section "Mutable Global State"
