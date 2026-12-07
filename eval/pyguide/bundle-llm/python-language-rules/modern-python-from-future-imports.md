---
type: Rule
title: 'Modern Python: from \_\_future\_\_ imports'
description: Explains that Google's Python style encourages `from __future__` imports to adopt modern language features per file, when to import generator_stop, and when imports may be removed.
tags:
  - python
  - future-imports
  - compatibility
  - language-rules
generated: {by: knowledge/0.2.0+anthropic/claude-sonnet-5-5, at: "2026-12-07T00:00:00Z"}
verified:
  - {by: process:knowledge-quotecheck, at: "2026-12-07T00:00:00Z"}
sources:
  - id: google-python-style-guide
    resource: https://google.github.io/styleguide/pyguide.html#modern-python
    title: 'Google Python Style Guide: Modern Python: from \_\_future\_\_ imports'
x-knowledge-provenance:
  section:
    - Google Python Style Guide
    - 2 Python Language Rules
    - '2.20 Modern Python: from \_\_future\_\_ imports'
  digest: 7a881008629b4ef81289acc78d03ee7a782f3442766e77f2f1c1107745cfacf9
  text: 7b9519ee470b40ecf24d74a10a5cd2d104eb3a96d1bf608e3c6364ffd88d4e91
  links: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855
  body: 5b6ecb3ac8994556f740f510223a703465da6f0c477a0c8721e649681ef4aadc
  extractor: anthropic/claude-sonnet-5-5|prompt-2|tdefault
  quotes: {found: 7, missing: 0}
---

New language version semantic changes may be gated behind a special future import, enabling them on a per-file basis within earlier runtimes.[^google-python-style-guide]

## Definition

`from __future__ import` statements turn on some of the more modern features, allowing early use of features from expected future Python versions.

## Pros

- Makes runtime version upgrades smoother: changes can be made per file while declaring compatibility and preventing regressions within those files.
- Modern code is more maintainable, because it is less likely to accumulate technical debt that is problematic during future runtime upgrades.

## Cons

- Such code may not work on very old interpreter versions prior to the introduction of the needed future statement.
- This need is more common in projects supporting an extremely wide variety of environments.

## Decision

Use of `from __future__ import` statements is encouraged. It lets a source file use more modern Python syntax features today. Once you no longer need to run on a version where the features are hidden behind a `__future__` import, feel free to remove those lines.

In code that may execute on versions as old as 3.5 rather than >= 3.7, import:

```python
from __future__ import generator_stop
```

For more information, read the [Python future statement definitions](https://docs.python.org/3/library/__future__.html) documentation.

### Removing the imports

- Do not remove these imports until you are confident the code is only ever used in a sufficiently modern environment.
- Even if you do not currently use the feature a future import enables, keeping it in the file prevents later modifications from inadvertently depending on the older behavior.

Use other `from __future__` import statements as you see fit.

[^google-python-style-guide]: Google Python Style Guide, section "Modern Python: from \_\_future\_\_ imports"
