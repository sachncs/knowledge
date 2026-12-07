---
type: Reference
title: Whitespace
description: Follow standard typographic rules for the use of spaces around punctuation.
tags:
  - python style rules
generated: {by: knowledge/0.2.0, at: "2026-12-07T00:00:00Z"}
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
  body: b7482c90b4cb26d40c24584509dfd71a4962dbc95bef8fac6e424550f64b48b8
  extractor: knowledge/0.2.0
  quotes: {found: 38, missing: 0}
---

Follow standard typographic rules for the use of spaces around punctuation.[^google-python-style-guide]

No whitespace inside parentheses, brackets or braces.

<div class='goodcode'></div>

```python
Yes: spam(ham[1], {'eggs': 2}, [])
```

<div class='badcode'></div>

```python
No:  spam( ham[ 1 ], { 'eggs': 2 }, [ ] )
```

No whitespace before a comma, semicolon, or colon. Do use whitespace after a
comma, semicolon, or colon, except at the end of the line.

<div class='goodcode'></div>

```python
Yes: if x == 4:
         print(x, y)
     x, y = y, x
```

<div class='badcode'></div>

```python
No:  if x == 4 :
         print(x , y)
     x , y = y , x
```

No whitespace before the open paren/bracket that starts an argument list,
indexing or slicing.

<div class='goodcode'></div>

```python
Yes: spam(1)
```

<div class='badcode'></div>

```python
No:  spam (1)
```

<div class='goodcode'></div>

```python
Yes: dict['key'] = list[index]
```

<div class='badcode'></div>

```python
No:  dict ['key'] = list [index]
```

No trailing whitespace.

Surround binary operators with a single space on either side for assignment
(`=`), comparisons (`==, <, >, !=, <>, <=, >=, in, not in, is, is not`), and
Booleans (`and, or, not`). Use your better judgment for the insertion of spaces
around arithmetic operators (`+`, `-`, `*`, `/`, `//`, `%`, `**`, `@`).

<div class='goodcode'></div>

```python
Yes: x == 1
```

<div class='badcode'></div>

```python
No:  x<1
```

Never use spaces around `=` when passing keyword arguments or defining a default
parameter value, with one exception:
[when a type annotation is present](type-annotations.md), *do* use spaces
around the `=` for the default parameter value.

<div class='goodcode'></div>

```python
Yes: def complex(real, imag=0.0): return Magic(r=real, i=imag)
Yes: def complex(real, imag: float = 0.0): return Magic(r=real, i=imag)
```

<div class='badcode'></div>

```python
No:  def complex(real, imag = 0.0): return Magic(r = real, i = imag)
No:  def complex(real, imag: float=0.0): return Magic(r = real, i = imag)
```

Don't use spaces to vertically align tokens on consecutive lines, since it
becomes a maintenance burden (applies to `:`, `#`, `=`, etc.):

<div class='goodcode'></div>

```python
Yes:
  foo = 1000  # comment
  long_name = 2  # comment that should not be aligned

  dictionary = {
      'foo': 1,
      'long_name': 2,
  }
```

<div class='badcode'></div>

```python
No:
  foo       = 1000  # comment
  long_name = 2     # comment that should not be aligned

  dictionary = {
      'foo'      : 1,
      'long_name': 2,
  }
```

[^google-python-style-guide]: Google Python Style Guide, section "Whitespace"
