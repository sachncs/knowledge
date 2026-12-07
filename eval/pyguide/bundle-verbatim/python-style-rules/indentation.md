---
type: Reference
title: Indentation
description: Indent your code blocks with 4 spaces.
tags:
  - python style rules
generated: {by: knowledge/0.2.0, at: "2026-12-07T00:00:00Z"}
verified:
  - {by: process:knowledge-quotecheck, at: "2026-12-07T00:00:00Z"}
sources:
  - id: google-python-style-guide
    resource: https://google.github.io/styleguide/pyguide.html#indentation
    title: 'Google Python Style Guide: Indentation'
x-knowledge-provenance:
  section:
    - Google Python Style Guide
    - 3 Python Style Rules
    - 3.4 Indentation
  digest: 6dd6dda8bf21e8c8f6d5a9365a4c61321fb3f9d0ff1c230fb634fdf94f9f5ec5
  text: cbd960c9804e08216460cb5ce94871b72af69200b36883b440dfd5aec31fff5f
  links: 807cb4403f179f652026960029d0b6930acd1945760701cd72915dc30a59c03a
  body: 9772fcc0792bac45cbcb59090a8a2cdc9f4c8db81f5bf64194dec7b885e79572
  extractor: knowledge/0.2.0
  quotes: {found: 18, missing: 0}
---

Indent your code blocks with *4 spaces*.[^google-python-style-guide]

Never use tabs. Implied line continuation should align wrapped elements
vertically (see [line length examples](line-length.md)), or use a hanging
4-space indent. Closing (round, square or curly) brackets can be placed at the
end of the expression, or on separate lines, but then should be indented the
same as the line with the corresponding opening bracket.

<div class='goodcode'></div>

```python
Yes:   # Aligned with opening delimiter.
       foo = long_function_name(var_one, var_two,
                                var_three, var_four)
       meal = (spam,
               beans)

       # Aligned with opening delimiter in a dictionary.
       foo = {
           'long_dictionary_key': value1 +
                                  value2,
           ...
       }

       # 4-space hanging indent; nothing on first line.
       foo = long_function_name(
           var_one, var_two, var_three,
           var_four)
       meal = (
           spam,
           beans)

       # 4-space hanging indent; nothing on first line,
       # closing parenthesis on a new line.
       foo = long_function_name(
           var_one, var_two, var_three,
           var_four
       )
       meal = (
           spam,
           beans,
       )

       # 4-space hanging indent in a dictionary.
       foo = {
           'long_dictionary_key':
               long_dictionary_value,
           ...
       }
```

<div class='badcode'></div>

```python
No:    # Stuff on first line forbidden.
       foo = long_function_name(var_one, var_two,
           var_three, var_four)
       meal = (spam,
           beans)

       # 2-space hanging indent forbidden.
       foo = long_function_name(
         var_one, var_two, var_three,
         var_four)

       # No hanging indent in a dictionary.
       foo = {
           'long_dictionary_key':
           long_dictionary_value,
           ...
       }
```

## Trailing commas in sequences of items?

Trailing commas in sequences of items are recommended only when the closing
container token `]`, `)`, or `}` does not appear on the same line as the final
element, as well as for tuples with a single element. The presence of a trailing
comma is also used as a hint to our Python code auto-formatter
[Black](https://github.com/psf/black) or
[Pyink](https://github.com/google/pyink) to direct it to auto-format the
container of items to one item per line when the `,` after the final element is
present.

<div class='goodcode'></div>

```python
Yes:   golomb3 = [0, 1, 3]
       golomb4 = [
           0,
           1,
           4,
           6,
       ]
```

<div class='badcode'></div>

```python
No:    golomb4 = [
           0,
           1,
           4,
           6,]
```

[^google-python-style-guide]: Google Python Style Guide, section "Indentation"
