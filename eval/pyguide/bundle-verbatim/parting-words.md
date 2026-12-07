---
type: Reference
title: Parting Words
description: BE CONSISTENT.
tags: []
generated: {by: knowledge/0.2.0, at: "2026-12-07T00:00:00Z"}
verified:
  - {by: process:knowledge-quotecheck, at: "2026-12-07T00:00:00Z"}
sources:
  - id: google-python-style-guide
    resource: https://google.github.io/styleguide/pyguide.html#consistency
    title: 'Google Python Style Guide: Parting Words'
x-knowledge-provenance:
  section:
    - Google Python Style Guide
    - 4 Parting Words
  digest: 97661a15c9d62b66ff4d5e4b09a898319cce83c9ad6ef38d4d1417e5971dc27a
  text: 3996c5254fc942cef43cd63667fd7565490c8e3d8a0b2e1cf4a0f087444ecfb4
  links: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855
  body: 24abcb5ecd912a14e0282a4f9e3f4b73af1c5c272f0138397cc5129e1fcbef62
  extractor: knowledge/0.2.0
  quotes: {found: 4, missing: 0}
---

*BE CONSISTENT*.[^google-python-style-guide]

If you're editing code, take a few minutes to look at the code around you and
determine its style. If they use `_idx` suffixes in index variable names, you
should too. If their comments have little boxes of hash marks around them, make
your comments have little boxes of hash marks around them too.

The point of having style guidelines is to have a common vocabulary of coding so
people can concentrate on what you're saying rather than on how you're saying
it. We present global style rules here so people know the vocabulary, but local
style is also important. If code you add to a file looks drastically different
from the existing code around it, it throws readers out of their rhythm when
they go to read it.

However, there are limits to consistency. It applies more heavily locally and on
choices unspecified by the global style. Consistency should not generally be
used as a justification to do things in an old style without considering the
benefits of the new style, or the tendency of the codebase to converge on newer
styles over time.

[^google-python-style-guide]: Google Python Style Guide, section "Parting Words"
