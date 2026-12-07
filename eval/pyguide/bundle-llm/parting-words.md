---
type: Guideline
title: Parting Words
description: 'Closing guidance of the Google Python Style Guide: be consistent with the style of the surrounding code when editing, while recognizing that consistency has limits and should not justify outdated styles.'
tags:
  - consistency
  - style
  - code-editing
generated: {by: knowledge/0.2.0+anthropic/claude-sonnet-5-5, at: "2026-12-07T00:00:00Z"}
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
  body: 9a441587a3bdc8526a932832d9901786a690ccede34c9c0e6a254659df13c0de
  extractor: anthropic/claude-sonnet-5-5|prompt-2|tdefault
  quotes: {found: 6, missing: 0}
---

## Be consistent

When editing code, take a few minutes to look at the code around you and determine its style. Match it.[^google-python-style-guide]

- If the code uses `_idx` suffixes in index variable names, use them too.
- If comments have little boxes of hash marks around them, make your comments have little boxes of hash marks around them too.

## Why

Style guidelines provide a common vocabulary of coding, so people can concentrate on what you're saying rather than on how you're saying it. The global style rules present that vocabulary, but local style is also important. Code you add that looks drastically different from the existing code around it throws readers out of their rhythm.

## Limits of consistency

- Consistency applies more heavily locally, and on choices unspecified by the global style.
- Consistency should not generally be used as a justification for doing things in an old style without considering the benefits of the new style.
- Also consider the tendency of the codebase to converge on newer styles over time.

[^google-python-style-guide]: Google Python Style Guide, section "Parting Words"
