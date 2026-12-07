---
type: Rule
title: Imports formatting
description: 'Rules for formatting Python imports: one import per line (with typing and collections.abc exceptions), placement at top of file, grouping from generic to specific, and lexicographic sorting within groups.'
tags:
  - python
  - imports
  - formatting
  - style
generated: {by: knowledge/0.2.0+anthropic/claude-sonnet-5-5, at: "2026-12-07T00:00:00Z"}
verified:
  - {by: process:knowledge-quotecheck, at: "2026-12-07T00:00:00Z"}
sources:
  - id: google-python-style-guide
    resource: https://google.github.io/styleguide/pyguide.html#imports-formatting
    title: 'Google Python Style Guide: Imports formatting'
x-knowledge-provenance:
  section:
    - Google Python Style Guide
    - 3 Python Style Rules
    - 3.13 Imports formatting
  digest: 5cfee36710e3af707514c319c0fc17a6f67925e39c7f82a2b8ee21ed71ea9d5d
  text: 3fea04b31e461fa62d5a69848ebcf8eb12d3cd7222a9fc20357ac08f07cf3f5f
  links: 7183e936b87abd4e3209f6b833b53ecb6e172e0be7a1871ab195416a6f8ee6b8
  body: a39fa91b91abe419ee0000a2ef10641389d5afeefbbe87fcd9ef431cff367816
  extractor: anthropic/claude-sonnet-5-5|prompt-2|tdefault
  quotes: {found: 8, missing: 0}
---

## Separate lines

Imports should be on separate lines. There are exceptions for `typing` and `collections.abc` imports.[^google-python-style-guide]

```python
Yes: from collections.abc import Mapping, Sequence
     import os
     import sys
     from typing import Any, NewType
```

```python
No:  import os, sys
```

## Placement

Imports always go at the top of the file, just after any module comments and docstrings and before module globals and constants.

## Grouping

Group imports from most generic to least generic:

1. Python future import statements, e.g. `from __future__ import annotations`.
2. Python standard library imports, e.g. `import sys`.
3. Third-party module or package imports, e.g. `import tensorflow as tf`.
4. Code repository sub-package imports, e.g. `from otherproject.ai import mind`.
5. **Deprecated:** application-specific imports that are part of the same top-level sub-package as this file, e.g. `from myproject.backend.hgwells import time_machine`. Older Google Python Style code may do this, but it is no longer required. New code is encouraged not to bother with this; treat application-specific sub-package imports the same as other sub-package imports.

## Sorting

Within each grouping, sort imports lexicographically, ignoring case, according to each module's full package path (the `path` in `from path import ...`). Code may optionally place a blank line between import sections.

```python
import collections
import queue
import sys

from absl import app
from absl import flags
import bs4
import cryptography
import tensorflow as tf

from book.genres import scifi
from myproject.backend import huxley
from myproject.backend.hgwells import time_machine
from myproject.backend.state_machine import main_loop
from otherproject.ai import body
from otherproject.ai import mind
from otherproject.ai import soul

# Older style code may have these imports down here instead:
#from myproject.backend.hgwells import time_machine
#from myproject.backend.state_machine import main_loop
```

[^google-python-style-guide]: Google Python Style Guide, section "Imports formatting"
