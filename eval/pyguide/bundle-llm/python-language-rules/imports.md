---
type: Rule
title: Imports
description: Rule that imports should be used only for packages and modules, not individual types, classes, or functions, with conventions for import forms, aliasing, relative imports, and exemptions for typing modules.
tags:
  - python
  - imports
  - namespaces
  - style
generated: {by: knowledge/0.2.0+anthropic/claude-sonnet-5-5, at: "2026-12-07T00:00:00Z"}
verified:
  - {by: process:knowledge-quotecheck, at: "2026-12-07T00:00:00Z"}
sources:
  - id: google-python-style-guide
    resource: https://google.github.io/styleguide/pyguide.html#imports
    title: 'Google Python Style Guide: Imports'
x-knowledge-provenance:
  section:
    - Google Python Style Guide
    - 2 Python Language Rules
    - 2.2 Imports
  digest: 7b5a8c62176853f515f28b2632153aa923c315d959fb018152b107c7d51bbb95
  text: cba985d215dfce616f971adfe7a1f8e54cfba4b342cff88cc6fbe57298010e16
  links: 749fd2f5a43d0382efc17a81d463075cac7bc6e9f6717a3e2fb9cbac5ccb90b4
  body: 56550d514ed4dca22b2dc31aabab9a4e03913fc57858eaaba0682d38f1381529
  extractor: anthropic/claude-sonnet-5-5|prompt-2|tdefault
  quotes: {found: 8, missing: 0}
---

Use `import` statements for packages and modules only, not for individual types, classes, or functions.[^google-python-style-guide]

## Definition

Imports are a reusability mechanism for sharing code from one module to another.

## Pros

The namespace management convention is simple. The source of each identifier is indicated in a consistent way; `x.Obj` says that object `Obj` is defined in module `x`.

## Cons

- Module names can still collide.
- Some module names are inconveniently long.

## Decision

- Use `import x` for importing packages and modules.
- Use `from x import y` where `x` is the package prefix and `y` is the module name with no prefix.
- Use `from x import y as z` in any of the following circumstances:
  - Two modules named `y` are to be imported.
  - `y` conflicts with a top-level name defined in the current module.
  - `y` conflicts with a common parameter name that is part of the public API (e.g., `features`).
  - `y` is an inconveniently long name.
  - `y` is too generic in the context of your code (e.g., `from storage.file_system import options as fs_options`).
- Use `import y as z` only when `z` is a standard abbreviation (e.g., `import numpy as np`).

For example, the module `sound.effects.echo` may be imported as follows (good code):

```python
from sound.effects import echo
...
echo.EchoFilter(input, output, delay=0.7, atten=4)
```

### Relative names

Do not use relative names in imports. Even if the module is in the same package, use the full package name. This helps prevent unintentionally importing a package twice.

### Exemptions

Symbols from the following modules, used to support static analysis and type checking, are exempt from this rule:

- `typing` module
- `collections.abc` module
- `typing_extensions` module

[^google-python-style-guide]: Google Python Style Guide, section "Imports"
