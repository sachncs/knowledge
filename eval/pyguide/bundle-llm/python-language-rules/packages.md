---
type: Rule
title: Packages
description: Rule requiring every module to be imported by its full package path, with pros, cons, and correct and incorrect import examples, including that the main binary's directory must not be assumed to be in sys.path.
tags:
  - python
  - imports
  - packages
  - style
generated: {by: knowledge/0.2.0+anthropic/claude-sonnet-5-5, at: "2026-12-07T00:00:00Z"}
sources:
  - id: google-python-style-guide
    resource: https://google.github.io/styleguide/pyguide.html#packages
    title: 'Google Python Style Guide: Packages'
x-knowledge-provenance:
  section:
    - Google Python Style Guide
    - 2 Python Language Rules
    - 2.3 Packages
  digest: a0e54888e604e65856fffeb3b2100cf5eb782c4ecbb1156248dda9882a068797
  text: 74a1d7b7ce50e7d151f6eea75df7ba2bb1ca77e49af6d708b695c825b72f928d
  links: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855
  body: f834739192ad6a27c51b8f0e99e9293969fc1cb06809758c501120e9eae7a51f
  extractor: anthropic/claude-sonnet-5-5|prompt-2|tdefault
  quotes: {found: 7, missing: 1}
---

Import each module using the full pathname location of the module. All new code should import each module by its full package name.[^google-python-style-guide]

## Pros

- Avoids conflicts in module names or incorrect imports due to the module search path not being what the author expected.
- Makes it easier to find modules.

## Cons

- Makes it harder to deploy code because you have to replicate the package hierarchy. This is not really a problem with modern deployment mechanisms.

## Decision

All new code should import each module by its full package name.

Correct imports:

```python
Yes:
  # Reference absl.flags in code with the complete name (verbose).
  import absl.flags
  from doctor.who import jodie

  _FOO = absl.flags.DEFINE_string(...)
```

```python
Yes:
  # Reference flags in code with just the module name (common).
  from absl import flags
  from doctor.who import jodie

  _FOO = flags.DEFINE_string(...)
```

(Assume this file lives in `doctor/who/` where `jodie.py` also exists.)

Incorrect import:

```python
No:
  # Unclear what module the author wanted and what will be imported.  The actual
  # import behavior depends on external factors controlling sys.path.
  # Which possible jodie module did the author intend to import?
  import jodie
```

## sys.path assumption

The directory the main binary is located in should not be assumed to be in `sys.path`, despite that happening in some environments. Code should therefore assume that `import jodie` refers to a third-party or top-level package named `jodie`, not a local `jodie.py`.

[^google-python-style-guide]: Google Python Style Guide, section "Packages"
