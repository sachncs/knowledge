---
type: Reference
title: Default Iterators and Operators
description: Use default iterators and operators for types that support them, like lists, dictionaries, and files.
tags:
  - python language rules
generated: {by: knowledge/0.2.0, at: "2026-12-07T00:00:00Z"}
verified:
  - {by: process:knowledge-quotecheck, at: "2026-12-07T00:00:00Z"}
sources:
  - id: google-python-style-guide
    resource: https://google.github.io/styleguide/pyguide.html#default-iterators-operators
    title: 'Google Python Style Guide: Default Iterators and Operators'
x-knowledge-provenance:
  section:
    - Google Python Style Guide
    - 2 Python Language Rules
    - 2.8 Default Iterators and Operators
  digest: d8d95f5d20de92075deb326ab60bcff8fb25628621f5d869e9b695c715666252
  text: d9caaf46eeb880e22492987543be96a821978dcab5cf061052cbf58c4ef73904
  links: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855
  body: 294b795ba4a84aca91f2386cf3828cdc836eccaef85156143206d195118a713f
  extractor: knowledge/0.2.0
  quotes: {found: 13, missing: 0}
---

Use default iterators and operators for types that support them, like lists,
dictionaries, and files.[^google-python-style-guide]

## Definition

Container types, like dictionaries and lists, define default iterators and
membership test operators ("in" and "not in").

## Pros

The default iterators and operators are simple and efficient. They express the
operation directly, without extra method calls. A function that uses default
operators is generic. It can be used with any type that supports the operation.

## Cons

You can't tell the type of objects by reading the method names (unless the
variable has type annotations). This is also an advantage.

## Decision

Use default iterators and operators for types that support them, like lists,
dictionaries, and files. The built-in types define iterator methods, too. Prefer
these methods to methods that return lists, except that you should not mutate a
container while iterating over it.

<div class='goodcode'></div>

```python
Yes:  for key in adict: ...
      if obj in alist: ...
      for line in afile: ...
      for k, v in adict.items(): ...
```

<div class='badcode'></div>

```python
No:   for key in adict.keys(): ...
      for line in afile.readlines(): ...
```

[^google-python-style-guide]: Google Python Style Guide, section "Default Iterators and Operators"
