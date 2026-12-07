---
layout: ../../../layouts/DocsLayout.astro
---

# Tutorials

Each tutorial does one job from start to finish with the `knowledge` 0.2.0
CLI. They use the Google Python Style Guide as the source. Read them in
order, or start with the one you need.

## Available tutorials

| Tutorial | What you do |
|----------|-------------|
| [Build a bundle from a URL](/knowledge/docs/tutorials/build-from-url/) | Compile the Google Python Style Guide into an OKF v0.3 bundle, lint it, and read its status. |
| [Build a bundle from a local file](/knowledge/docs/tutorials/local-files/) | Build from a local Markdown or HTML file, and record the public URL with `--source-url`. |
| [Keep a bundle in step with its source](/knowledge/docs/tutorials/update-bundle/) | Run `update` and `update --check`, and see what happens to hand edits and removed sections. |
| [Review and retire concepts](/knowledge/docs/tutorials/curate-bundle/) | Record human review, deprecate or delete concepts, and migrate a knowledge 0.1 bundle. |

## Before you start

1. Install `knowledge` (`pip install knowledge`). It needs Python 3.12 or
   later.
2. Check the version:

   ```console
   $ knowledge --version
   knowledge 0.2.0
   ```

3. Save a copy of the guide's Markdown source as `pyguide.md`. It is
   `pyguide.md` in the [google/styleguide](https://github.com/google/styleguide)
   repository.

The builds whose output the tutorials show run with `--offline`, which
copies each section verbatim and needs no API key or network access. To have a model draft each concept
instead, drop `--offline` and set your provider's key in the environment,
for example `export ANTHROPIC_API_KEY=...`. The default model is
`anthropic/claude-sonnet-5-5`; see [Configuration](/knowledge/docs/configuration/)
for other providers.

If you have not installed the package yet, start at
[Getting started](/knowledge/docs/getting-started/).
