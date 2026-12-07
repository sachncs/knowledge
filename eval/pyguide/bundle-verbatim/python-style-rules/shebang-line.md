---
type: Reference
title: Shebang Line
description: 'Most .py files do not need to start with a #! line.'
tags:
  - python style rules
generated: {by: knowledge/0.2.0, at: "2026-12-07T00:00:00Z"}
verified:
  - {by: process:knowledge-quotecheck, at: "2026-12-07T00:00:00Z"}
sources:
  - id: google-python-style-guide
    resource: https://google.github.io/styleguide/pyguide.html#shebang-line
    title: 'Google Python Style Guide: Shebang Line'
x-knowledge-provenance:
  section:
    - Google Python Style Guide
    - 3 Python Style Rules
    - 3.7 Shebang Line
  digest: 8e1acf9eb5e8ac631658a58e3fc30471566296bca6f2360d81d6f51457a55375
  text: d2a7d6de547d2a4537146e277e67464263a3ba895ae2be95849ba3cb538739da
  links: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855
  body: 63e3f003731387c310645de7d53224ca1983028f3d2a9b9944a3d1912ff8a736
  extractor: knowledge/0.2.0
  quotes: {found: 2, missing: 0}
---

Most `.py` files do not need to start with a `#!` line. Start the main file of a
program with `#!/usr/bin/env python3` (to support virtualenvs) or
`#!/usr/bin/python3` per [PEP-394](https://peps.python.org/pep-0394/).[^google-python-style-guide]

This line is used by the kernel to find the Python interpreter, but is ignored
by Python when importing modules. It is only necessary on a file intended to be
executed directly.

[^google-python-style-guide]: Google Python Style Guide, section "Shebang Line"
