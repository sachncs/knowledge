---
type: Reference
title: Background
description: "Introduces the Google Python Style Guide as a list of dos and don'ts for Python at Google, and points to formatting tools: a Vim settings file, Emacs defaults, and the Black and Pyink auto-formatters."
tags:
  - python
  - style-guide
  - formatting
  - tooling
generated: {by: knowledge/0.2.0+anthropic/claude-sonnet-5-5, at: "2026-12-07T00:00:00Z"}
verified:
  - {by: process:knowledge-quotecheck, at: "2026-12-07T00:00:00Z"}
sources:
  - id: google-python-style-guide
    resource: https://google.github.io/styleguide/pyguide.html#background
    title: 'Google Python Style Guide: Background'
x-knowledge-provenance:
  section:
    - Google Python Style Guide
    - 1 Background
  digest: 358f883658b210282d3dde61e1f34ef8f258880388fe0d54586cc82d2eab2aef
  text: 97d94ceb4057a4384c64b8642b42c661a2f7b4809c580b45c8d5694bc14fc644
  links: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855
  body: 092fa8df46ef7a6b6fbc946f07a6ea46e5b280d082b253aa39161d37c6ca008b
  extractor: anthropic/claude-sonnet-5-5|prompt-2|tdefault
  quotes: {found: 5, missing: 0}
---

Python is the main dynamic language used at Google. This style guide is a list of *dos and don'ts* for Python programs.[^google-python-style-guide]

## Formatting help

- **Vim:** a [settings file for Vim](https://google.github.io/styleguide/google_python_style.vim) has been created to help format code correctly.
- **Emacs:** the default settings should be fine.
- **Auto-formatters:** many teams use [Black](https://github.com/psf/black) or [Pyink](https://github.com/google/pyink) to avoid arguing over formatting.

[^google-python-style-guide]: Google Python Style Guide, section "Background"
