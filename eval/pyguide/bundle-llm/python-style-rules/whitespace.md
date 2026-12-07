---
type: Rule
title: Whitespace
description: 'Python whitespace rules: spacing inside brackets, around punctuation and operators, in keyword arguments and default values, trailing whitespace, and why not to vertically align tokens.'
tags:
  - python
  - whitespace
  - formatting
  - style
generated: {by: knowledge/0.2.0+anthropic/claude-sonnet-5-5, at: "2026-12-07T00:00:00Z"}
verified:
  - {by: process:knowledge-quotecheck, at: "2026-12-07T00:00:00Z"}
sources:
  - id: google-python-style-guide
    resource: https://google.github.io/styleguide/pyguide.html#whitespace
    title: 'Google Python Style Guide: Whitespace'
x-knowledge-provenance:
  section:
    - Google Python Style Guide
    - 3 Python Style Rules
    - 3.6 Whitespace
  digest: 52be11525d6fb2fec1c738009e4b013ff6286f897f4c198d8c3017f754cabac8
  text: 25355ab7446ffe2870b6549105a02bbe8c7c0f6d89b150f39932e122b50c9c4f
  links: f4fd89290daf4d7b227648d10df66d8ade2058f8434ab1976a35823387c17417
  body: 938018c51931f08ca4dfd2190f2e4211a1184643e8705e8d55781c428b16796e
  extractor: anthropic/claude-sonnet-5-5|prompt-2|tdefault
  quotes: {found: 7, missing: 0}
---

Follow standard typographic rules for the use of spaces around punctuation.[^google-python-style-guide]

## Brackets

No whitespace inside parentheses, brackets or braces.

```python
Yes: spam(ham[1], {'eggs': 2}, [])
No:  spam( ham[ 1 ], { 'eggs': 2 }, [ ] )
```

## Commas, semicolons, colons

No whitespace before a comma, semicolon, or colon. Do use whitespace after a comma, semicolon, or colon, except at the end of the line.

```python
Yes: if x == 4:
         print(x, y)
     x, y = y, x
No:  if x == 4 :
         print(x , y)
     x , y = y , x
```

## Before opening parens/brackets

No whitespace before the open paren/bracket that starts an argument list, indexing or slicing.

```python
Yes: spam(1)
No:  spam (1)

Yes: dict['key'] = list[index]
No:  dict ['key'] = list [index]
```

## Trailing whitespace

No trailing whitespace.

## Binary operators

Surround binary operators with a single space on either side for:

- assignment (`=`)
- comparisons (`==, <, >, !=, <>, <=, >=, in, not in, is, is not`)
- Booleans (`and, or, not`)

Use your better judgment for the insertion of spaces around arithmetic operators (`+`, `-`, `*`, `/`, `//`, `%`, `**`, `@`).

```python
Yes: x == 1
No:  x<1
```

## Keyword arguments and default parameter values

Never use spaces around `=` when passing keyword arguments or defining a default parameter value. The exception: when a type annotation is present, do use spaces around the `=` for the default parameter value.

```python
Yes: def complex(real, imag=0.0): return Magic(r=real, i=imag)
Yes: def complex(real, imag: float = 0.0): return Magic(r=real, i=imag)
No:  def complex(real, imag = 0.0): return Magic(r = real, i = imag)
No:  def complex(real, imag: float=0.0): return Magic(r = real, i = imag)
```

## Vertical alignment

Don't use spaces to vertically align tokens on consecutive lines, since it becomes a maintenance burden (applies to `:`, `#`, `=`, etc.).

```python
Yes:
  foo = 1000  # comment
  long_name = 2  # comment that should not be aligned

  dictionary = {
      'foo': 1,
      'long_name': 2,
  }

No:
  foo       = 1000  # comment
  long_name = 2     # comment that should not be aligned

  dictionary = {
      'foo'      : 1,
      'long_name': 2,
  }
```

[^google-python-style-guide]: Google Python Style Guide, section "Whitespace"
