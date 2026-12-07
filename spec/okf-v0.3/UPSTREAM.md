# Upstream pin

- Repository: https://github.com/open-knowledge-format/open-knowledge-format
- Commit: `527e81aff55992be21507e97004286789126f88c` (2026-11-18)
- Files: `SPEC.md` (OKF v0.3), licensed Apache-2.0 (see `LICENSE.md`).

The test fixtures under `tests/fixtures/upstream/` (sample bundles and
`validate.py`) come from the same commit. `viz.html` files were dropped
because they are generated viewers, not bundle content.

To move the pin, replace these files from a newer commit, update this note,
and run `pytest tests/conformance` to see which clauses changed.
