---
type: Rule
title: Lexical Scoping
description: Python lexical scoping for nested functions is okay to use. It covers how names are resolved, the get_adder example, the benefits, and the PEP-0227-based bug where a later assignment makes a name local.
tags:
  - python
  - scoping
  - nested-functions
  - closures
generated: {by: knowledge/0.2.0+anthropic/claude-sonnet-5-5, at: "2026-12-07T00:00:00Z"}
verified:
  - {by: process:knowledge-quotecheck, at: "2026-12-07T00:00:00Z"}
sources:
  - id: google-python-style-guide
    resource: https://google.github.io/styleguide/pyguide.html#lexical-scoping
    title: 'Google Python Style Guide: Lexical Scoping'
x-knowledge-provenance:
  section:
    - Google Python Style Guide
    - 2 Python Language Rules
    - 2.16 Lexical Scoping
  digest: 5080bbe9c31139e2fb8a225342d82097cae15ee9d24781a2c29901af1e5a3425
  text: e3e92a4f61c643719f9af7ce75b19a2f2c9ed2cc81933a82f419f326c1d91af2
  links: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855
  body: be101f45e04ef3654f71a696f35fea2adb0964e58a4195834fc83d061594b4c2
  extractor: anthropic/claude-sonnet-5-5|prompt-2|tdefault
  quotes: {found: 7, missing: 0}
---

**Decision: okay to use.**[^google-python-style-guide]

## Definition

- A nested Python function can refer to variables defined in enclosing functions, but cannot assign to them.
- Variable bindings are resolved using lexical scoping, that is, based on the static program text.
- Any assignment to a name in a block makes Python treat all references to that name as a local variable, even if the use precedes the assignment.
- If a `global` declaration occurs, the name is treated as a global variable.

Example of good use:

```python
def get_adder(summand1: float) -> Callable[[float], float]:
    """Returns a function that adds numbers to a given number."""
    def adder(summand2: float) -> float:
        return summand1 + summand2

    return adder
```

## Pros

- Often results in clearer, more elegant code.
- Especially comforting to experienced Lisp and Scheme (and Haskell and ML and ...) programmers.

## Cons

Can lead to confusing bugs, such as this example based on [PEP-0227](https://peps.python.org/pep-0227/):

```python
i = 4
def foo(x: Iterable[int]):
    def bar():
        print(i, end='')
    # ...
    # A bunch of code here
    # ...
    for i in x:  # Ah, i *is* local to foo, so this is what bar sees
        print(i, end='')
    bar()
```

So `foo([1, 2, 3])` will print `1 2 3 3`, not `1 2 3 4`.

[^google-python-style-guide]: Google Python Style Guide, section "Lexical Scoping"
