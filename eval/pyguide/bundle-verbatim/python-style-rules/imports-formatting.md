---
type: Reference
title: Imports formatting
description: Imports should be on separate lines; there are exceptions for typing and collections.abc imports.
tags:
  - python style rules
generated: {by: knowledge/0.2.0, at: "2026-12-07T00:00:00Z"}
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
  body: 82908e14509c8a6c15f5eae12597dbb86a402de625f26c5d12d74d69a51a4486
  extractor: knowledge/0.2.0
  quotes: {found: 30, missing: 0}
---

Imports should be on separate lines; there are
[exceptions for `typing` and `collections.abc` imports](type-annotations.md).[^google-python-style-guide]

E.g.:

<div class='goodcode'></div>

```python
Yes: from collections.abc import Mapping, Sequence
     import os
     import sys
     from typing import Any, NewType
```

<div class='badcode'></div>

```python
No:  import os, sys
```

Imports are always put at the top of the file, just after any module comments
and docstrings and before module globals and constants. Imports should be
grouped from most generic to least generic:

1.  Python future import statements. For example:

    <div class='goodcode'></div>

    ```python
    from __future__ import annotations
    ```

    See [above](../python-language-rules/modern-python-from-future-imports.md) for more information about those.

2.  Python standard library imports. For example:

    <div class='goodcode'></div>

    ```python
    import sys
    ```

3.  [third-party](https://pypi.org/) module or package imports. For example:

    <div class='goodcode'></div>

    ```python
    import tensorflow as tf
    ```

4.  Code repository sub-package imports. For example:

    <div class='goodcode'></div>

    ```python
    from otherproject.ai import mind
    ```

5.  **Deprecated:** application-specific imports that are part of the same
    top-level sub-package as this file. For example:

    <div class='goodcode'></div>

    ```python
    from myproject.backend.hgwells import time_machine
    ```

    You may find older Google Python Style code doing this, but it is no longer
    required. **New code is encouraged not to bother with this.** Simply treat
    application-specific sub-package imports the same as other sub-package
    imports.

Within each grouping, imports should be sorted lexicographically, ignoring case,
according to each module's full package path (the `path` in
`from path import ...`). Code may optionally place a blank line between import
sections.

<div class='goodcode'></div>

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
