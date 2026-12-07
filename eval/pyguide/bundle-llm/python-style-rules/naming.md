---
type: Rule
title: Naming
description: 'Python naming rules: descriptive names, avoided names, case conventions per entity type, file naming, internal-name prefixes, exemptions, and mathematical-notation exceptions.'
tags:
  - python
  - naming
  - style
  - conventions
generated: {by: knowledge/0.2.0+anthropic/claude-sonnet-5-5, at: "2026-12-07T00:00:00Z"}
verified:
  - {by: process:knowledge-quotecheck, at: "2026-12-07T00:00:00Z"}
sources:
  - id: google-python-style-guide
    resource: https://google.github.io/styleguide/pyguide.html#naming
    title: 'Google Python Style Guide: Naming'
x-knowledge-provenance:
  section:
    - Google Python Style Guide
    - 3 Python Style Rules
    - 3.16 Naming
  digest: 5d438984263ca324bf4781624aaf972978061c6022f42fbc05ea4785e312e7eb
  text: a1bf827cf071759bbef16c0d612f646553bf9859feeda8ee17823a5341ce91f7
  links: 356d3c9207e1c77e0bc8d34eefb811f88e2aed908f43a4df2945e134848cbf30
  body: 0b9f740aba827025f4927845603dab359b33678724cf33215670d2b48a8ccc72
  extractor: anthropic/claude-sonnet-5-5|prompt-2|tdefault
  quotes: {found: 8, missing: 0}
---

## General principles

- Names should be descriptive. This covers functions, classes, variables, attributes, files and any other named entity.
- Avoid abbreviation. Do not use abbreviations that are ambiguous or unfamiliar to readers outside your project, and do not abbreviate by deleting letters within a word.
- Examples of the accepted styles: `module_name`, `package_name`, `ClassName`, `method_name`, `ExceptionName`, `function_name`, `GLOBAL_CONSTANT_NAME`, `global_var_name`, `instance_var_name`, `function_parameter_name`, `local_var_name`, `query_proper_noun_for_thing`, `send_acronym_via_https`.[^google-python-style-guide]

## Names to avoid

- Single-character names, except these allowed cases:
  - counters or iterators (e.g. `i`, `j`, `k`, `v`, et al.)
  - `e` as an exception identifier in `try/except` statements
  - `f` as a file handle in `with` statements
  - private type variables with no constraints (e.g. `_T = TypeVar("_T")`, `_P = ParamSpec("_P")`)
  - names that match established notation in a reference paper or algorithm (see Mathematical notation)
- Do not abuse single-character names. Descriptiveness should be proportional to the name's scope of visibility. `i` may be fine for a 5-line block but is likely too vague within multiple nested scopes.
- Dashes (`-`) in any package or module name.
- `__double_leading_and_trailing_underscore__` names (reserved by Python).
- Offensive terms.
- Names that needlessly include the type of the variable (for example: `id_to_name_dict`).

## Naming conventions

- In general, follow PEP 8 naming conventions.
- "Internal" means internal to a module, or protected or private within a class.
- A single leading underscore (`_`) has some support for protecting module variables and functions; linters flag protected member access. Unit tests may access protected constants of the modules under test.
- A double leading underscore (`__`, "dunder") on an instance variable or method makes it private to its class via name mangling. This is discouraged because it hurts readability and testability and isn't really private. Prefer a single underscore.
- Place related classes and top-level functions together in a module. Unlike Java, there is no need to limit yourself to one class per module.
- Use CapWords for class names, but lower_with_under.py for module names. Older modules named CapWords.py exist, but this is discouraged because it is confusing when a module is named after a class (e.g. `import StringIO` vs `from StringIO import StringIO`).
  - PEP 8: when using acronyms in CapWords, capitalize all letters of the acronym. `HTTPServerError` is better than `HttpServerError`.
- New unit test files follow PEP 8 lower_with_under method names, for example `test_<method_under_test>_<state>`. For consistency with legacy modules that use CapWords function names, underscores may appear in method names starting with `test` to separate logical components. One possible pattern is `test<MethodUnderTest>_<state>`.

### Exemptions

- When Python code is tightly coupled with an external or non-Python codebase, such as FFIs to C++, consistency with that codebase may warrant a different convention.

## File naming

- Always use a `.py` extension. Never use dashes (`-`). This allows files to be imported and unit-tested.
- To make an executable accessible without the extension, use a symbolic link or a simple bash wrapper containing `exec "$0.py" "$@"`.

## Conventions by type (from Guido's recommendations)

| Type | Public | Internal |
|---|---|---|
| Packages | `lower_with_under` | |
| Modules | `lower_with_under` | `_lower_with_under` |
| Classes | `CapWords` | `_CapWords` |
| Exceptions | `CapWords` | |
| Functions | `lower_with_under()` | `_lower_with_under()` |
| Global/Class Constants | `CAPS_WITH_UNDER` | `_CAPS_WITH_UNDER` |
| Global/Class Variables | `lower_with_under` | `_lower_with_under` |
| Instance Variables | `lower_with_under` | `_lower_with_under` (protected) |
| Method Names | `lower_with_under()` | `_lower_with_under()` (protected) |
| Function/Method Parameters | `lower_with_under` | |
| Local Variables | `lower_with_under` | |

## Mathematical notation

In mathematically heavy code, short variable names that would otherwise violate the style guide are preferred when they match established notation in a reference paper or algorithm. When using such names:

1. Cite the source of all naming conventions, preferably with a hyperlink to the academic resource, in a comment or docstring. If the source is not accessible, clearly document the naming conventions.
2. Prefer PEP 8-compliant `descriptive_names` for public APIs, which are more likely to be encountered out of context.
3. Use a narrowly-scoped `pylint: disable=invalid-name` directive to silence warnings. For a few variables, use it as an endline comment on each one; for more, apply it at the beginning of a block.

[^google-python-style-guide]: Google Python Style Guide, section "Naming"
