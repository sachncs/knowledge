---
layout: ../../../layouts/DocsLayout.astro
---

# ADR-003: Target OKF v0.3 as a compiler and linter, not a second generator

**Status:** Accepted

**Date:** 2026-12-08

**Supersedes:** ADR-002

## Context

OKF v0.3 (upstream commit `527e81a`, pinned in `spec/okf-v0.3/`) makes
provenance, trust, freshness, and lifecycle first-class frontmatter
families. The upstream repository already ships an `okf-generate` agent
skill, an `okf-consume` skill, a `reference_agent`, and a `validate.py`
checker. An agent skill is the right tool for open-ended authoring. It is a
poor fit for three jobs that teams need in CI:

1. **Reproducible output.** A skill run is not replayable byte for byte.
2. **Safe updates.** Regenerating a bundle must not erase human
   verifications or hand edits, and must retire knowledge instead of deleting
   it (§5.3, §5.4).
3. **Checkable provenance.** "Machine-confirmed" should mean that a
   deterministic process confirmed the content against its source, not that
   a model said so.

The v0.1 implementation had none of these. It wrote YAML by hand and parsed
it line by line, overwrote the bundle on every update, and let the model
choose concept IDs.

## Options considered

| Option | Verdict |
|--------|---------|
| Patch v0.1 output to add v0.3 fields | Rejected. The hand-written YAML cannot round-trip nested families or keep unknown keys (§4.1 MUST). |
| Become a thin wrapper over `okf-generate` | Rejected. It inherits the non-determinism the product exists to remove. |
| **Compiler + linter with verified provenance** | **Chosen.** |

## Decision

`knowledge` is an OKF v0.3 compiler and linter:

- **I/O** uses a YAML 1.2 round-trip parser that keeps unknown keys,
  key order, and untouched values byte for byte.
- **`knowledge lint`** checks bundles against `spec/clauses.yaml`, every
  clause with a test, and is differentially tested against upstream
  `validate.py`.
- **`knowledge build` / `update`** split sources deterministically, give
  concepts IDs from the heading path, record `sources`, `generated`, and a
  `process:` verification only when every supporting quote is found in the
  source snapshot.
- **`update`** merges by section content hash. Unchanged concepts stay
  byte-identical, edited concepts are reported as conflicts, removed
  sections are deprecated.

## Out of scope

Following §12.2, `knowledge` does not implement typed relationships, the
attestation runtime protocol, or a `refuted` event. It also does not run
attested computations. Experiments use `x-knowledge-*` extension keys.

## Consequences

- Breaking change to the Python API (0.1 → 0.2). `knowledge migrate`
  upgrades v0.1 bundles.
- Quote checking can reject faithful paraphrases. Such concepts are still
  written; they are just unverified.
- The upstream spec can change before 1.0. Tests are tagged by clause ID so
  a spec diff points at the affected tests.
