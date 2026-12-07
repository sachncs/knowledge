---
type: Rule
title: Main
description: Explains that executable Python files should put their main functionality in a main() function guarded by an __main__ check, with absl's app.run when using absl, and avoid side effects at module top level.
tags:
  - main
  - modules
  - pydoc
  - absl
generated: {by: knowledge/0.2.0+anthropic/claude-sonnet-5-5, at: "2026-12-07T00:00:00Z"}
verified:
  - {by: process:knowledge-quotecheck, at: "2026-12-07T00:00:00Z"}
sources:
  - id: google-python-style-guide
    resource: https://google.github.io/styleguide/pyguide.html#main
    title: 'Google Python Style Guide: Main'
x-knowledge-provenance:
  section:
    - Google Python Style Guide
    - 3 Python Style Rules
    - 3.17 Main
  digest: 7d9383547dd6842893c1981be9ae3c1edbefcb41ad0d762e895f5f00cfa85a27
  text: af61267cfa540a96ad807fa63d608d8ae7e2b0ad469d226f7ab44dc09e425b13
  links: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855
  body: d86e93b0da9cc8efe0a4adbc869953eca8b3539348184d7ceaeff2f20d999d66
  extractor: anthropic/claude-sonnet-5-5|prompt-2|tdefault
  quotes: {found: 6, missing: 0}
---

## Why

`pydoc` and unit tests require modules to be importable. All code at the top level is executed when the module is imported, so a module must not run its main program on import.[^google-python-style-guide]

## Rule

If a file is meant to be used as an executable:

- Put its main functionality in a `main()` function.
- Always check `if __name__ == '__main__'` before executing the main program, so it is not executed when the module is imported.

## With absl

When using [absl](https://github.com/abseil/abseil-py), use `app.run`:

```python
from absl import app
...

def main(argv: Sequence[str]):
    # process non-flag arguments
    ...

if __name__ == '__main__':
    app.run(main)
```

## Without absl

Otherwise, use:

```python
def main():
    ...

if __name__ == '__main__':
    main()
```

## Top-level code caution

Be careful not to call functions, create objects, or perform other operations at the top level that should not be executed when the file is being `pydoc`ed.

[^google-python-style-guide]: Google Python Style Guide, section "Main"
