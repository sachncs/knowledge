---
type: Reference
title: Main
description: In Python, pydoc as well as unit tests require modules to be importable.
tags:
  - python style rules
generated: {by: knowledge/0.2.0, at: "2026-12-07T00:00:00Z"}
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
  body: cc1c6cd96637a6cd8887c3c5975a674cc3700f9189f9b317854195a6c3257740
  extractor: knowledge/0.2.0
  quotes: {found: 11, missing: 0}
---

In Python, `pydoc` as well as unit tests require modules to be importable. If a
file is meant to be used as an executable, its main functionality should be in a
`main()` function, and your code should always check `if __name__ == '__main__'`
before executing your main program, so that it is not executed when the module
is imported.[^google-python-style-guide]

When using [absl](https://github.com/abseil/abseil-py), use `app.run`:

<div class='goodcode'></div>

```python
from absl import app
...

def main(argv: Sequence[str]):
    # process non-flag arguments
    ...

if __name__ == '__main__':
    app.run(main)
```

Otherwise, use:

<div class='goodcode'></div>

```python
def main():
    ...

if __name__ == '__main__':
    main()
```

All code at the top level will be executed when the module is imported. Be
careful not to call functions, create objects, or perform other operations that
should not be executed when the file is being `pydoc`ed.

[^google-python-style-guide]: Google Python Style Guide, section "Main"
