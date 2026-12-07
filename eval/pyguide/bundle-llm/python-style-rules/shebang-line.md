---
type: Rule
title: Shebang Line
description: Explains when a Python file needs a shebang line, which two forms to use for a program's main file, and what the line does.
tags:
  - shebang
  - python
  - executables
generated: {by: knowledge/0.2.0+anthropic/claude-sonnet-5-5, at: "2026-12-07T00:00:00Z"}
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
  body: e21c969e6a39ee7c1c9c9c1c5a5ba1fc7c1b9f4fa225353ebaf3352630a80021
  extractor: anthropic/claude-sonnet-5-5|prompt-2|tdefault
  quotes: {found: 6, missing: 0}
---

## When to use a shebang

Most `.py` files do not need to start with a `#!` line. Only a file intended to be executed directly needs one.[^google-python-style-guide]

Start the main file of a program with one of:

- `#!/usr/bin/env python3` (to support virtualenvs)
- `#!/usr/bin/python3`, per [PEP-394](https://peps.python.org/pep-0394/)

## What the line does

The kernel uses this line to find the Python interpreter. Python ignores it when importing modules.

[^google-python-style-guide]: Google Python Style Guide, section "Shebang Line"
