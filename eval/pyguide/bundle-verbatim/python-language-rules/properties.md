---
type: Reference
title: Properties
description: Properties may be used to control getting or setting attributes that require trivial computations or logic.
tags:
  - python language rules
generated: {by: knowledge/0.2.0, at: "2026-12-07T00:00:00Z"}
verified:
  - {by: process:knowledge-quotecheck, at: "2026-12-07T00:00:00Z"}
sources:
  - id: google-python-style-guide
    resource: https://google.github.io/styleguide/pyguide.html#properties
    title: 'Google Python Style Guide: Properties'
x-knowledge-provenance:
  section:
    - Google Python Style Guide
    - 2 Python Language Rules
    - 2.13 Properties
  digest: e5076f7dd09cfc0da6246b66c88de0e0107d368d3a1bae87124dfb116892a207
  text: a48fb065312570020b9224d823e38968b8f19b2a421af31b211807ad8d9cf841
  links: 0c71c5a59d85303462f16606f9c38114de1898806543f6b2b5fdae009e6975f0
  body: eb48a7556d290bb8f7dd1be654af9d58ce19b16884cc384ef9404bb1c30440fd
  extractor: knowledge/0.2.0
  quotes: {found: 12, missing: 0}
---

Properties may be used to control getting or setting attributes that require
trivial computations or logic. Property implementations must match the general
expectations of regular attribute access: that they are cheap, straightforward,
and unsurprising.[^google-python-style-guide]

## Definition

A way to wrap method calls for getting and setting an attribute as a standard
attribute access.

## Pros

*   Allows for an attribute access and assignment API rather than
    [getter and setter](../python-style-rules/getters-and-setters.md) method calls.
*   Can be used to make an attribute read-only.
*   Allows calculations to be lazy.
*   Provides a way to maintain the public interface of a class when the
    internals evolve independently of class users.

## Cons

*   Can hide side-effects much like operator overloading.
*   Can be confusing for subclasses.

## Decision

Properties are allowed, but, like operator overloading, should only be used when
necessary and match the expectations of typical attribute access; follow the
[getters and setters](../python-style-rules/getters-and-setters.md) rules otherwise.

For example, using a property to simply both get and set an internal attribute
isn't allowed: there is no computation occurring, so the property is unnecessary
([make the attribute public instead](../python-style-rules/getters-and-setters.md)). In comparison,
using a property to control attribute access or to calculate a *trivially*
derived value is allowed: the logic is simple and unsurprising.

Properties should be created with the `@property`
[decorator](function-and-method-decorators.md). Manually implementing a
property descriptor is considered a [power feature](power-features.md).

Inheritance with properties can be non-obvious. Do not use properties to
implement computations a subclass may ever want to override and extend.

[^google-python-style-guide]: Google Python Style Guide, section "Properties"
