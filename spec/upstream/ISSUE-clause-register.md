Title: Proposal: a machine-readable register of SPEC.md's normative clauses

**Problem.** Validators, producers and consumers refer to SPEC.md by section
number. A section holds several requirements, so "section 5.2" cannot say
which one a finding is about, and a test suite cannot show which
requirements it covers.

**Proposal.** Add `clauses.yaml` next to SPEC.md: one entry per normative
statement, with

- `id`: stable, `OKF-<section>-<slug>` (for example `OKF-5.3-current-only`)
- `section`, `level` (MUST, MUST NOT, SHOULD, SHOULD NOT, MAY, or RULE for
  an unqualified "is"/"are" requirement), `role` (producer, consumer, bundle,
  validator)
- `text`: the sentence it comes from

and one sentence in SPEC.md saying that ids are stable across patch
releases.

**Evidence it is useful.** A register of 65 clauses for v0.3 exists at
https://github.com/sachncs/knowledge/blob/master/spec/clauses.yaml. Each
in-scope clause is cited by at least one test in that project, and a test
fails if a clause loses coverage. Its linter's findings carry the clause id
next to the validate.py code (for example `W104 OKF-5.2-verified-needs-by-and-at`).

**Open questions.** Whether RULE should be its own level; whether ids
should drop the section number so that renumbering does not change them.

Per CONTRIBUTING.md, this is an issue first because it touches the format.
