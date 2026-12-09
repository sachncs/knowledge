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
| `AWS_*`, `GOOGLE_APPLICATION_CREDENTIALS`, `AZURE_STORAGE_*` | fsspec backends | Bucket credentials, from each provider's standard chain. See [Sources](/knowledge/docs/sources/#buckets). |
| any name you pass as `env:NAME` | `build`, `update` | A database URL, read from the environment so the password stays off the command line. |
| `LITELLM_LOCAL_MODEL_COST_MAP` | litellm | `knowledge` sets it to `True` (unless already set) before it imports litellm, so litellm uses its bundled price list instead of downloading one. |

The 0.1 variables `KNOWLEDGE_DEFAULT_MODEL`, `KNOWLEDGE_MAX_BODY_SIZE`,
`KNOWLEDGE_REQUEST_TIMEOUT`, and `KNOWLEDGE_MAX_RETRIES` are no longer read.

## Fetching

For URL sources, `Fetcher` uses a 30 s timeout per request, 3 attempts with
exponential backoff (1 s, 2 s) on network errors, 429, and 5xx responses, and
the `--max-size` limit (default 200 MiB), which also applies to local files
and bucket objects. It sends `User-Agent: knowledge/0.3.0`. To change these,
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

## Limits and failure handling

| Option | Default | Effect |
|---|---|---|
| `--doc-timeout SECONDS` | `120` | Time to parse one PDF, in a worker process; also the connect and statement timeout for databases and the network timeout for buckets. |
| `--doc-memory MIB` | `2048` | Memory to parse one PDF. Enforced on Linux; elsewhere only the time limit applies. |
| `--max-size MIB` | `200` | Largest document read. |
| `--ocr-budget PAGES` | `500` | Most pages one build sends for OCR; `0` for no limit. |
| `--strict` | off | Exit 1 if any document was skipped (after writing what could be read). |
| `--report FILE` | none | Write the [build report](/knowledge/docs/build-report/) as JSON. |

`--doc-timeout 0 --doc-memory 0` parses in-process with no limits; use it
only for trusted documents. In Python, pass
`Knowledge(limits=Limits(timeout=..., memory=...))` and
`Knowledge(ocr_budget=...)`.

## Sources that need options

| Option | Applies to | Effect |
|---|---|---|
| `--storage-option KEY=VALUE` | `s3://`, `gs://`, `az://` | fsspec setting, repeatable; for example `endpoint_url=http://127.0.0.1:9000` for an S3-compatible server. Python: `Knowledge(storage_options={...})`. |
| `--sample N` | databases | Read row counts and up to `N` distinct values per column. Off by default. |
| `--ocr` | PDFs | Transcribe pages with no text layer using the `--model` vision model. Python: `Knowledge(ocr=True)` or `Knowledge(ocr="MODEL")`. |

## Draft cache

Drafts are cached in `BUNDLE/.knowledge/cache/`, or `--cache DIR`. Commit
the cache if you want others (or CI) to reproduce a model build without an
API key. Delete it to force fresh drafts. The cache key includes the model id
and prompt version, so changing `--model` drafts again. OCR transcriptions
are cached in its `ocr/` folder, keyed by model and page image.

The bundle also keeps `.knowledge/manifest.json`, a record of each document
of a multi-document source (its digest, reader, and concepts), which lets
`update` skip documents that did not change. Commit it with the bundle.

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
| `version` | `git+https://github.com/sachncs/knowledge@master` | pip requirement to install, for example `knowledge==0.3.0`. |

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
          version: knowledge==0.3.0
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
