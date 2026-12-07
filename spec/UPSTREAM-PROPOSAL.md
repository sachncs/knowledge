# Proposed contribution to open-knowledge-format

What this project offers upstream
(https://github.com/open-knowledge-format/open-knowledge-format, pinned at
`527e81a`). Everything is prepared; nothing has been sent.

## How to send it

Upstream's CONTRIBUTING.md asks for two things first: a signed Google
Contributor License Agreement (https://cla.developers.google.com/), and an
issue before any pull request that changes SPEC.md. So:

1. **Pull request (tooling, ready):** `spec/upstream/0001-validate-yaml-1.2-core-scalars.patch`
   fixes section 2 below in `validate.py` and adds six test cases to
   `tests/test_skills.py`. It applies cleanly to `527e81a`; upstream's 21
   validate tests pass with it, and the three new YAML 1.2 cases fail
   without it. To send: fork upstream, then
   `git apply spec/upstream/0001-validate-yaml-1.2-core-scalars.patch`,
   commit under your own name, push, and open the PR.
2. **Issue (format, ready):** `spec/upstream/ISSUE-clause-register.md` is
   the text for section 1 below. Open it as an issue; a PR adding
   `clauses.yaml` follows only if the maintainers agree.

## 1. A machine-readable clause register

`spec/clauses.yaml` lists 65 normative statements of SPEC.md v0.3, each
with an id (`OKF-<section>-<slug>`), section, level (MUST, MUST NOT, SHOULD,
SHOULD NOT, MAY, or RULE for unqualified "is"/"are" requirements), role
(producer, consumer, bundle, validator), and the sentence it comes from.

Why upstream might want it: validators, producers and consumers can cite a
stable id instead of a section number, and a test suite can show which
clauses it covers. Here, every in-scope clause is cited by at least one
test, and a test fails when one is not.

Proposed change: add `clauses.yaml` next to SPEC.md, and a short note in
SPEC.md that ids are stable across patch releases.

## 2. Three YAML 1.1 readings in `validate.py`

SPEC.md section 4 requires the YAML 1.2 core schema. `validate.py` uses
PyYAML, which implements YAML 1.1, so it reads three plain scalars
differently from the spec. Each was found by the differential test in
`tests/differential/test_against_upstream.py`, which runs both validators
over the upstream example bundles and 50 single-fault mutations.

| Plain scalar | YAML 1.2 core (spec) | PyYAML (validate.py) | Effect |
|---|---|---|---|
| `okf_version: yes` | the string `yes` | boolean `true` | extra W117 |
| `okf_version: 0o17` | the integer 15 | the string `0o17` | missing W117 |
| `okf_version: 1_000` | the string `1_000` | the integer 1000 | extra W117 |

Proposed change: either parse with a YAML 1.2 loader (for example
`ruamel.yaml` with `typ="safe"` and version 1.2), or document that the
reference validator approximates section 4 with YAML 1.1. The mutations
above can be added to upstream's own tests.

## 3. A clarification on footnotes

`validate.py` reports W108 for a footnote reference with no definition.
Under GFM, `[^x]` without a definition is literal text, not a footnote, so
a consumer following section 5.1 would see no citation at all. This project
follows GFM and does not report it. A sentence in section 5.1 saying which
reading is intended would remove the ambiguity.

## 4. Conformance fixtures

The conformance tests in `tests/conformance/` build small bundles in
temporary directories, one or more per clause. They could be exported as a
language-neutral fixture set (a directory per case plus the expected
finding codes) so any validator can run them. This needs agreement on a
fixture layout first, so it is listed last.
