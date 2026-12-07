---
type: Reference
title: Getters and Setters
description: Getter and setter functions (also called accessors and mutators) should be used when they provide a meaningful role or behavior for getting or setting a variable's value.
tags:
  - python style rules
generated: {by: knowledge/0.2.0, at: "2026-12-07T00:00:00Z"}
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
  body: d5d1a5939a9f074c982672dec2e0344ceca94a8f721f9ba5c42a6253433af683
  extractor: knowledge/0.2.0
  quotes: {found: 5, missing: 0}
---

Getter and setter functions (also called accessors and mutators) should be used
when they provide a meaningful role or behavior for getting or setting a
variable's value.[^google-python-style-guide]

In particular, they should be used when getting or setting the variable is
complex or the cost is significant, either currently or in a reasonable future.

If, for example, a pair of getters/setters simply read and write an internal
attribute, the internal attribute should be made public instead. By comparison,
if setting a variable means some state is invalidated or rebuilt, it should be a
setter function. The function invocation hints that a potentially non-trivial
operation is occurring. Alternatively, [properties](../python-language-rules/properties.md) may be an
option when simple logic is needed, or refactoring to no longer need getters and
setters.

Getters and setters should follow the [Naming](naming.md) guidelines, such
as `get_foo()` and `set_foo()`.

If the past behavior allowed access through a property, do not bind the new
getter/setter functions to the property. Any code still attempting to access the
variable by the old method should break visibly so they are made aware of the
change in complexity.

[^google-python-style-guide]: Google Python Style Guide, section "Getters and Setters"
