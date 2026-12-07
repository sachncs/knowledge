---
type: Rule
title: Indentation
description: 'Python indentation rules: 4 spaces, no tabs, how to align or hang-indent wrapped lines and closing brackets, and when to use trailing commas in multi-line containers.'
tags:
  - python
  - indentation
  - formatting
  - style
generated: {by: knowledge/0.2.0+anthropic/claude-sonnet-5-5, at: "2026-12-07T00:00:00Z"}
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
  body: e1553c39c711493f570890ebe2b8d321e61af17bdf773d4a25ade72eef2d6615
  extractor: anthropic/claude-sonnet-5-5|prompt-2|tdefault
  quotes: {found: 7, missing: 0}
---

## Basic indentation

- Indent code blocks with **4 spaces**.
- Never use tabs.[^google-python-style-guide]

## Line continuation

Implied line continuation should either:

- align wrapped elements vertically (see the line length examples in section 3.2), or
- use a hanging 4-space indent.

Closing round, square or curly brackets can be placed at the end of the expression, or on separate lines. If on a separate line, they should be indented the same as the line with the corresponding opening bracket.

### Correct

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

### Incorrect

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

## Trailing commas in sequences of items

Trailing commas are recommended only when the closing container token `]`, `)`, or `}` does not appear on the same line as the final element, and for tuples with a single element.

A trailing comma is also a hint to the auto-formatters [Black](https://github.com/psf/black) and [Pyink](https://github.com/google/pyink): when the `,` after the final element is present, they format the container one item per line.

```python
Yes:   golomb3 = [0, 1, 3]
       golomb4 = [
           0,
           1,
           4,
           6,
       ]
```

```python
No:    golomb4 = [
           0,
           1,
           4,
           6,]
```

[^google-python-style-guide]: Google Python Style Guide, section "Indentation"
