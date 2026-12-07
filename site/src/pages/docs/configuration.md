---
layout: ../../layouts/DocsLayout.astro
---

# Configuration

`knowledge` is configured with command-line options (or the matching
`Knowledge(...)` arguments) and a few environment variables. There is no
configuration file.

## Model and API keys

Without `--offline`, each section is drafted by a model through
[litellm](https://docs.litellm.ai/). Choose the model with:

1. `--model ID` on `build` or `update`, else
2. `$KNOWLEDGE_MODEL`, else
3. the default, `anthropic/claude-sonnet-5-5`.

In Python, pass `Knowledge(model="...")`. The SDK does not read
`$KNOWLEDGE_MODEL`.

The API key is read from the environment by litellm. Set the variable your
provider uses:

| Provider | Variable | Model id example |
|---|---|---|
| Anthropic (default) | `ANTHROPIC_API_KEY` | `anthropic/claude-sonnet-5-5` |
| OpenAI | `OPENAI_API_KEY` | `openai/<model>` |
| Ollama (local) | none; optional `OLLAMA_API_BASE` | `ollama/llama3` |
| Others | see the litellm provider docs | |

```bash
export ANTHROPIC_API_KEY=...      # in your shell or your CI secret store
knowledge build https://example.com/guide.html guide/
```

Never write API keys into files in the repository, including `.env` files
that might be committed. In GitHub Actions, map a repository secret to the
environment variable.

`--offline` uses no model and no key. `update --check`, `lint`, `status`,
`verify`, `deprecate`, and `migrate` never call a model.

Only the Anthropic default and the offline extractor are covered by the
project's evaluation. Other litellm models should work but are not tested.

## Environment variables

| Variable | Read by | Effect |
|---|---|---|
| `KNOWLEDGE_MODEL` | CLI | Default for `--model`. |
| `ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, ... | litellm | Provider credentials. |
| `LITELLM_LOCAL_MODEL_COST_MAP` | litellm | `knowledge` sets it to `True` (unless already set) before it imports litellm, so litellm uses its bundled price list instead of downloading one. |

The 0.1 variables `KNOWLEDGE_DEFAULT_MODEL`, `KNOWLEDGE_MAX_BODY_SIZE`,
`KNOWLEDGE_REQUEST_TIMEOUT`, and `KNOWLEDGE_MAX_RETRIES` are no longer read.

## Fetching

For URL sources, `Fetcher` uses a 30 s timeout per request, 3 attempts with
exponential backoff (1 s, 2 s) on network errors, 429, and 5xx responses, and
a 50 MiB size limit. It sends `User-Agent: knowledge/0.2.0`. To change these,
pass a custom fetcher in Python:

```python
from knowledge import Knowledge
from knowledge.sources import Fetcher

k = Knowledge(fetcher=Fetcher(timeout=60, retries=5, max_bytes=10 * 1024 * 1024))
```

## Build options that shape the output

| Option | Effect |
|---|---|
| `--depth N` | Heading levels that become concepts (default 2). Changing it changes concept ids, so pick one and keep it. |
| `--source-url URL` | Recorded as the source in `sources[].resource`, and used to make relative links absolute. Use the same value on every run and in `update --check`. |
| `--license`, `--title`, `--description` | Root `index.md` metadata, added only when absent. Edit `index.md` directly to change an existing value. |
| `--review-every DAYS` | Sets `stale_after`. Off by default. |
| `--now T` | Fixes the recorded time. Use it for reproducible builds. |

## Draft cache

Drafts are cached in `BUNDLE/.knowledge/cache/`, or `--cache DIR`. Commit
the cache if you want others (or CI) to reproduce a model build without an
API key. Delete it to force fresh drafts. The cache key includes the model id
and prompt version, so changing `--model` drafts again.

## CI

### GitHub Action

`action.yml` at the repository root is a composite action. It installs
`knowledge`, writes a SARIF report, runs `lint`, and, when `source` is set,
runs `update --check`.

| Input | Default | Meaning |
|---|---|---|
| `bundle` | required | Bundle directory. |
| `source` | `""` | Source URL or path. When set, fails if the bundle is out of date. |
| `source-url` | `""` | Must match the `--source-url` used for the build. |
| `strict` | `"false"` | Fail on warnings too. |
| `sarif` | `knowledge.sarif` | Path for the SARIF report; empty to skip. |
| `version` | `git+https://github.com/sachncs/knowledge@master` | pip requirement to install, for example `knowledge==0.2.0`. |

```yaml
name: bundle
on: [push, pull_request]
jobs:
  check:
    runs-on: ubuntu-latest
    permissions:
      contents: read
      security-events: write
    steps:
      - uses: actions/checkout@v4
      - uses: sachncs/knowledge@master
        with:
          bundle: pyguide
          source: docs/pyguide.md
          source-url: https://google.github.io/styleguide/pyguide.html
          strict: "true"
          version: knowledge==0.2.0
      - uses: github/codeql-action/upload-sarif@v3
        if: always()
        with:
          sarif_file: knowledge.sarif
```

The SARIF report is written even when lint fails, so code scanning can
annotate the findings on the pull request.

### pre-commit

```yaml
repos:
  - repo: https://github.com/sachncs/knowledge
    rev: master
    hooks:
      - id: knowledge-lint          # or knowledge-lint-strict
        args: [pyguide]
```

The hooks run when a `.md` file changes and lint the directory given in
`args`.

### Any other CI

```bash
knowledge lint pyguide --strict
knowledge update docs/pyguide.md pyguide --check \
  --source-url https://google.github.io/styleguide/pyguide.html
```

Both exit 1 when there is something to fix.
