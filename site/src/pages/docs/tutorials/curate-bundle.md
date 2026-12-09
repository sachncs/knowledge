---
layout: ../../../layouts/DocsLayout.astro
---

# Review and retire concepts

<!-- tutorial: run -->

<!-- setup
cp "$REPO/eval/pyguide/source.md" pyguide.md
-->

The compiler records where each concept came from and whether its quotes
were found in the source. It cannot record that a person read a concept and
agrees with it, or that a concept should no longer be used. This tutorial
covers the commands for those decisions: `verify`, `deprecate`, `status`,
and `migrate` for bundles written by knowledge 0.1.

## Before you start

- You have built `./pyguide` as in
  [Build a bundle from a URL](/knowledge/docs/tutorials/build-from-url/):

  ```console
  $ knowledge build pyguide.md ./pyguide --offline --license CC-BY-3.0 \
      --source-url https://google.github.io/styleguide/pyguide.html \
      --now 2026-12-07T20:06:38Z
  ...
  40 added, 0 regenerated, 0 retired, 0 conflict, 0 unchanged; 44 file(s) written
  ```

- Commands take concept ids: the path inside the bundle without `.md`, such
  as `python-style-rules/naming`.
- Absolute paths in the output below are shown as `/home/ana/pyguide`.

## 1. Record a human review

After reading a concept and checking it against its source, record that:

```console
$ knowledge verify ./pyguide python-style-rules/naming python-style-rules/strings \
    --by human:ana --now 2026-12-07T20:06:46Z
verified python-style-rules/naming: human-reviewed
verified python-style-rules/strings: human-reviewed
```

`verify` appends an event to `verified` and changes nothing else:

```console
$ grep -n -A3 '^verified:' ./pyguide/python-style-rules/naming.md
8:verified:
9-  - {by: process:knowledge-quotecheck, at: "2026-12-07T20:06:38Z"}
10-  - {by: human:ana, at: "2026-12-07T20:06:46Z"}
11-sources:
```

`--by` is an actor in one of the two SPEC.md §7 forms, `<scheme>:<id>` or
`<producer>/<version>`. Only a `human:` actor gives the `human-reviewed`
tier; any other actor gives `machine-confirmed`:

```console
$ knowledge verify ./pyguide python-style-rules/whitespace --by team:docs
verified python-style-rules/whitespace: machine-confirmed
```

A malformed actor or an unknown concept id is an error, with exit status 2:

```console
$ knowledge verify ./pyguide python-style-rules/naming --by ana
knowledge: 'ana' is not an actor such as human:<id> (SPEC.md section 7)

$ knowledge verify ./pyguide python-style-rules/nameing --by human:ana
knowledge: no concept 'python-style-rules/nameing' in /home/ana/pyguide
```

Use `human:` only when a person read the current content.

## 2. Trust tiers

`status` shows the tier of each concept:

```console
$ knowledge status ./pyguide
CONCEPT                                                          TIER               FRESHNESS  STATUS      ATTESTABLE
background                                                       machine-confirmed  unknown    stable      no
parting-words                                                    machine-confirmed  unknown    stable      no
...
python-style-rules/naming                                        human-reviewed     unknown    stable      no
...
python-style-rules/strings                                       human-reviewed     unknown    stable      no
...
```

The tier comes from **current** `verified` events only: events whose `at` is
not earlier than the concept's `generated.at` (SPEC.md §5.3).

| Tier | When |
|---|---|
| `human-reviewed` | A current event by a `human:` actor. |
| `machine-confirmed` | A current event by any other actor, such as `process:knowledge-quotecheck`. |
| `unverified` | No current event. |

A review is about the text the reviewer read. When the source section
changes and `update` regenerates the concept, `generated.at` moves forward
and the review stops counting. Here, the Naming section gained a sentence:

<!-- run
python - <<'EOF'
from pathlib import Path
path = Path("pyguide.md")
text = path.read_text()
old = "`send_acronym_via_https`.\n"
assert text.count(old) == 1
path.write_text(text.replace(old, old + "Names should be descriptive.\n"))
EOF
-->

```console
$ knowledge update pyguide.md ./pyguide --offline \
    --source-url https://google.github.io/styleguide/pyguide.html --now 2026-12-07T20:06:50Z
regenerated python-style-rules/naming
0 added, 1 regenerated, 0 retired, 0 conflict, 39 unchanged; 2 file(s) written

$ grep -n -A4 '^generated:' ./pyguide/python-style-rules/naming.md
7:generated: {by: knowledge/0.3.0, at: "2026-12-07T20:06:50Z"}
8-verified:
9-  - {by: process:knowledge-quotecheck, at: "2026-12-07T20:06:38Z"}
10-  - {by: human:ana, at: "2026-12-07T20:06:46Z"}
11-  - {by: process:knowledge-quotecheck, at: "2026-12-07T20:06:50Z"}

$ knowledge status ./pyguide --json
[
  ...
  {
    "concept_id": "python-style-rules/naming",
    "type": "Reference",
    "tier": "machine-confirmed",
    "freshness": "unknown",
    "status": "stable",
    "current_id": "python-style-rules/naming",
    "attestable": false
  },
  ...
]
```

Ana's event is still in the file as history, but it is older than
`generated.at`, so the tier is `machine-confirmed`. After she reads the new
text, she verifies again:

```console
$ knowledge verify ./pyguide python-style-rules/naming --by human:ana
verified python-style-rules/naming: human-reviewed
```

`verify` prints a note on stderr if the new event would already be older
than `generated.at`, for example after a build with a future `--now`.

## 3. Deprecate a concept

To tell readers and agents that a concept should no longer be used, without
breaking links to it, deprecate it. `--superseded-by` names the replacement:

```console
$ knowledge deprecate ./pyguide python-style-rules/getters-and-setters \
    --superseded-by /python-language-rules/properties.md --now 2026-12-07T20:07:00Z
deprecated python-style-rules/getters-and-setters

$ knowledge deprecate ./pyguide python-language-rules/threading --now 2026-12-07T20:07:00Z
deprecated python-language-rules/threading
```

The replacement must be a file in the bundle:

```console
$ knowledge deprecate ./pyguide python-style-rules/main --superseded-by /python-style-rules/mian.md
knowledge: superseded_by '/python-style-rules/mian.md' is not in the bundle
```

`deprecate` sets `status` (and `superseded_by`), marks the entry in the
directory index, and logs the change:

```console
$ grep -n -A2 '^status:' ./pyguide/python-style-rules/getters-and-setters.md
25:status: deprecated
26-superseded_by: /python-language-rules/properties.md
27----

$ grep -n 'deprecated' ./pyguide/python-style-rules/index.md ./pyguide/python-language-rules/index.md
./pyguide/python-style-rules/index.md:16:* [Getters and Setters (deprecated)](getters-and-setters.md) - Getter and setter functions (also called accessors and mutators) should be used when they provide a meaningful role or behavior for getting or setting a variable's value.
./pyguide/python-language-rules/index.md:19:* [Threading (deprecated)](threading.md) - Do not rely on the atomicity of built-in types.

$ head -n 6 ./pyguide/log.md
# Update Log

## 2026-12-07
* **Deprecation**: [python-language-rules/threading](python-language-rules/threading.md)
* **Deprecation**: [python-style-rules/getters-and-setters](python-style-rules/getters-and-setters.md), superseded by /python-language-rules/properties.md
* **Update**: regenerated [python-style-rules/naming](python-style-rules/naming.md)
```

`status` shows where each deprecated concept leads:

```console
$ knowledge status ./pyguide
CONCEPT                                                          TIER               FRESHNESS  STATUS      ATTESTABLE
...
python-language-rules/threading                                  machine-confirmed  unknown    deprecated  no -> (no current version)
...
python-style-rules/getters-and-setters                           machine-confirmed  unknown    deprecated  no -> python-language-rules/properties
...
```

`status --current` lists only concepts whose status is `stable` or `draft`,
which is what an agent should load. Here that is 38 of the 40 concepts.

A deprecation you make by hand survives updates: the sections are still in
the source, but `update` keeps both concepts deprecated:

```console
$ knowledge update pyguide.md ./pyguide --offline \
    --source-url https://google.github.io/styleguide/pyguide.html --check
0 pending change(s)
```

## 4. Delete a concept with `--purge`

`--purge` deletes the file. Prefer deprecation (SPEC.md §5.4): links to a
deleted file break.

```console
$ knowledge deprecate ./pyguide python-language-rules/power-features --purge \
    --now 2026-12-07T20:07:10Z
deleted /home/ana/pyguide/python-language-rules/power-features.md

$ knowledge lint ./pyguide
python-language-rules/properties.md:63: warning W115 link target 'power-features.md' is not in the bundle (section 6.1)
python-language-rules/type-annotated-code.md:55: warning W115 link target 'power-features.md' is not in the bundle (section 6.1)
python-language-rules/type-annotated-code.md:61: warning W115 link target 'power-features.md' is not in the bundle (section 6.1)
43 files checked: 0 errors, 3 warnings, 0 info. The bundle is conformant.

$ head -n 4 ./pyguide/log.md
# Update Log

## 2026-12-07
* **Deletion**: python-language-rules/power-features.md
```

The purge also removed the file's entry from its directory `index.md`, so
the index does not link to a missing file:

```console
$ grep -c 'power-features' ./pyguide/python-language-rules/index.md
0
```

Links to it from other concepts remain, which is what the `W115` warnings
above report.

And while the section is still in the source, the next `update` adds the
concept back:

```console
$ knowledge update pyguide.md ./pyguide --offline \
    --source-url https://google.github.io/styleguide/pyguide.html --check
added       python-language-rules/power-features
1 pending change(s)
```

To keep a concept out of the bundle while its section remains in the source,
deprecate it instead.

## 5. Do the same from Python

`curate.py`:

<!-- file: curate.py -->
```python
from knowledge import Knowledge

k = Knowledge(offline=True)
concept = k.verify("pyguide", "python-style-rules/strings", by="human:ben")
print(concept.concept_id, concept.trust_tier.label)
k.deprecate("pyguide", "python-style-rules/statements")
current = k.status("pyguide", current_only=True)
print(len(current), "current concepts")
print([row.concept_id for row in k.status("pyguide") if row.status == "deprecated"])
```

```console
$ python curate.py
python-style-rules/strings human-reviewed
36 current concepts
['python-language-rules/threading', 'python-style-rules/getters-and-setters', 'python-style-rules/statements']
```

(36: 40 concepts, minus the purged one, minus three deprecated.)

## 6. Upgrade a bundle from knowledge 0.1

knowledge 0.1 wrote OKF v0.1 bundles. A typical one:

```text
old-bundle/
├── index.md          frontmatter: type: bundle, title: Legacy Notes
└── rules/
    ├── index.md      frontmatter: title: Rules
    └── tabs.md       frontmatter: id, title, description, type: concept, tags
```

<!-- run
mkdir -p old-bundle/rules
printf -- '---\ntype: bundle\ntitle: Legacy Notes\n---\n' > old-bundle/index.md
printf -- '---\ntitle: Rules\n---\n# Rules\n\n* [Tabs](tabs.md) - Use spaces.\n' > old-bundle/rules/index.md
printf -- '---\nid: tabs\ntitle: Tabs\ndescription: Use spaces.\ntype: concept\ntags: [style]\n---\n\nIndent with four spaces, never tabs.\n' > old-bundle/rules/tabs.md
-->

Linting it against OKF v0.3 reports what has changed in the spec:

```console
$ knowledge lint ./old-bundle
index.md:1: warning W125 add okf_version: "0.3" to the root index.md (section 8.1)
rules/index.md:1: error E004 an index.md below the bundle root has no frontmatter (section 8)
rules/tabs.md:1: info I203 extension keys without the x- prefix: id (section 4.1)
3 files checked: 1 errors, 1 warnings, 1 info. The bundle is not conformant.
```

`migrate` fixes the index files:

```console
$ knowledge migrate ./old-bundle
migrated index.md
migrated rules/index.md
2 file(s) changed

$ head -n 5 ./old-bundle/index.md
---
type: bundle
title: Legacy Notes
okf_version: "0.3"
---

$ head -n 3 ./old-bundle/rules/index.md
# Rules

* [Tabs](tabs.md) - Use spaces.

$ knowledge lint ./old-bundle
rules/tabs.md:1: info I203 extension keys without the x- prefix: id (section 4.1)
3 files checked: 0 errors, 0 warnings, 1 info. The bundle is conformant.

$ knowledge migrate ./old-bundle
0 file(s) changed
```

It adds `okf_version: "0.3"` to the root `index.md` (creating the file if
needed) and removes frontmatter from `index.md` files below the root.
Concept files are not changed: v0.1 concepts are valid v0.3 concepts, and the
spec requires unknown keys such as `id` to be kept, so `I203` remains as
information. Running `migrate` again changes nothing.

Migrated concepts have no compiler provenance, so they are `unverified`:

```console
$ knowledge status ./old-bundle
CONCEPT     TIER               FRESHNESS  STATUS      ATTESTABLE
rules/tabs  unverified         unknown    stable      no
```

A later `build` into the same directory treats them as files it did not
write and reports a conflict for any matching id. To recompile a 0.1 bundle
from its source, build into a new directory.

## What you learned

- `verify --by human:<id>` records a review; only `human:` actors give the
  `human-reviewed` tier.
- A review counts only while its `at` is not earlier than `generated.at`, so
  regeneration asks for a new review.
- `deprecate` retires a concept and keeps the file; `--superseded-by` names
  its replacement; `--purge` deletes it.
- `status --current` lists the concepts an agent should use.
- `migrate` upgrades a knowledge 0.1 bundle to OKF v0.3.

## Next steps

- [Concepts](/knowledge/docs/concepts/#trust-tiers) for trust tiers,
  freshness, and lifecycle.
- [CLI reference](/knowledge/docs/cli/#verify).
