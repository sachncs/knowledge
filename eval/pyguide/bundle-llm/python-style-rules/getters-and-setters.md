---
type: Guideline
title: Getters and Setters
description: Explains when to use getter/setter functions in Python (only when they add meaningful behavior or cost), when to use public attributes or properties instead, naming, and how to handle legacy property access.
tags:
  - getters-setters
  - python
  - naming
  - properties
generated: {by: knowledge/0.2.0+anthropic/claude-sonnet-5-5, at: "2026-12-07T00:00:00Z"}
verified:
  - {by: process:knowledge-quotecheck, at: "2026-12-07T00:00:00Z"}
sources:
  - id: google-python-style-guide
    resource: https://google.github.io/styleguide/pyguide.html#getters-and-setters
    title: 'Google Python Style Guide: Getters and Setters'
x-knowledge-provenance:
  section:
    - Google Python Style Guide
    - 3 Python Style Rules
    - 3.15 Getters and Setters
  digest: 3b7d3f3bb576282f76604ad985d268c55fceae0a804e9fcfab1af3a37c17392a
  text: 171bd96f4a6dd93a0b6f5fdfa6350f09eeeeb60c4acedcb196aa92ce41e48d85
  links: 937198f150956d171c1ba2139a59a2e7a609029c761d63cb668462881fd17e42
  body: dccb28c33b21f97028b42030463eab5fc0c0a95f7c570ff38f1458a334493af0
  extractor: anthropic/claude-sonnet-5-5|prompt-2|tdefault
  quotes: {found: 8, missing: 0}
---

## When to use getters and setters

Getter and setter functions (also called accessors and mutators) should be used when they provide a meaningful role or behavior for getting or setting a variable's value.[^google-python-style-guide]

In particular, use them when getting or setting the variable is complex or the cost is significant, either currently or in a reasonable future.

## When not to use them

If a pair of getters/setters simply reads and writes an internal attribute, make the internal attribute public instead.

By comparison, if setting a variable means some state is invalidated or rebuilt, it should be a setter function. The function invocation hints that a potentially non-trivial operation is occurring.

## Alternatives

- [Properties](../python-language-rules/properties.md) may be an option when simple logic is needed.
- Refactor so getters and setters are no longer needed.

## Naming

Getters and setters should follow the [Naming](naming.md) guidelines, such as `get_foo()` and `set_foo()`.

## Backward compatibility

If past behavior allowed access through a property, do not bind the new getter/setter functions to the property. Any code still accessing the variable by the old method should break visibly, so its authors are made aware of the change in complexity.

[^google-python-style-guide]: Google Python Style Guide, section "Getters and Setters"
