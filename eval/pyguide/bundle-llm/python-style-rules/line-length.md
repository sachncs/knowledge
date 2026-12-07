---
type: Rule
title: Line length
description: Sets the 80-character maximum line length for Python code, its exceptions, how to wrap long lines (implicit joining, not backslashes), and when auto-formatters may leave longer lines.
tags:
  - python
  - line-length
  - formatting
  - style
generated: {by: knowledge/0.2.0+anthropic/claude-sonnet-5-5, at: "2026-12-07T00:00:00Z"}
verified:
  - {by: process:knowledge-quotecheck, at: "2026-12-07T00:00:00Z"}
sources:
  - id: google-python-style-guide
    resource: https://google.github.io/styleguide/pyguide.html#line-length
    title: 'Google Python Style Guide: Line length'
x-knowledge-provenance:
  section:
    - Google Python Style Guide
    - 3 Python Style Rules
    - 3.2 Line length
  digest: db19af294c8dc631e5075f4ad3bac683926545fa9488d5cf50b963a45dd19896
  text: 2307e27afc0484827d002f39103dc0dc468acaf3e565f6685dfa70c1070afb48
  links: 1c4a2427c7a54fe42b37e13677f88181298e41beaff8ccf4ef8414ff16d0ef6c
  body: 1251a2ee6e44242eeec1b229cc34c14d9074d7933c72e6b4e7cbb0fb44c2871b
  extractor: anthropic/claude-sonnet-5-5|prompt-2|tdefault
  quotes: {found: 8, missing: 0}
---

## Limit

Maximum line length is **80 characters**.[^google-python-style-guide]

### Explicit exceptions to the 80 character limit

- Long import statements.
- URLs, pathnames, or long flags in comments.
- Long string module-level constants not containing whitespace that would be inconvenient to split across lines, such as URLs or pathnames.
- Pylint disable comments (e.g. `# pylint: disable=invalid-name`).

## Line continuation

Do not use a backslash for explicit line continuation. Instead, use Python's implicit line joining inside parentheses, brackets and braces. If necessary, you can add an extra pair of parentheses around an expression.

This rule does not prohibit backslash-escaped newlines within strings (see the strings section).

Note the indentation of the continuation elements in the examples; see the indentation section for explanation.

Good:

```python
Yes: foo_bar(self, width, height, color='black', design=None, x='foo',
             emphasis=None, highlight=0)
```

```python
Yes: if (width == 0 and height == 0 and
         color == 'red' and emphasis == 'strong'):

     (bridge_questions.clarification_on
      .average_airspeed_of.unladen_swallow) = 'African or European?'

     with (
         very_long_first_expression_function() as spam,
         very_long_second_expression_function() as beans,
         third_thing() as eggs,
     ):
       place_order(eggs, beans, spam, beans)
```

Bad (backslash continuation):

```python
No:  if width == 0 and height == 0 and \
         color == 'red' and emphasis == 'strong':

     bridge_questions.clarification_on \
         .average_airspeed_of.unladen_swallow = 'African or European?'

     with very_long_first_expression_function() as spam, \
           very_long_second_expression_function() as beans, \
           third_thing() as eggs:
       place_order(eggs, beans, spam, beans)
```

## Long literal strings

When a literal string won't fit on a single line, use parentheses for implicit line joining.

```python
x = ('This will build a very long long '
     'long long long long long long string')
```

## Where to break

Prefer to break lines at the highest possible syntactic level. If you must break a line twice, break it at the same syntactic level both times.

Good:

```python
Yes: bridgekeeper.answer(
         name="Arthur", quest=questlib.find(owner="Arthur", perilous=True))

     answer = (a_long_line().of_chained_methods()
               .that_eventually_provides().an_answer())

     if (
         config is None
         or 'editor.language' not in config
         or config['editor.language'].use_spaces is False
     ):
       use_tabs()
```

Bad:

```python
No: bridgekeeper.answer(name="Arthur", quest=questlib.find(
        owner="Arthur", perilous=True))

    answer = a_long_line().of_chained_methods().that_eventually_provides(
        ).an_answer()

    if (config is None or 'editor.language' not in config or config[
        'editor.language'].use_spaces is False):
      use_tabs()
```

## Long URLs in comments

Within comments, put long URLs on their own line if necessary. Do not split them with a backslash.

```python
Yes:  # See details at
      # http://www.example.com/us/developer/documentation/api/content/v2.0/csv_file_name_extension_full_specification.html
```

```python
No:  # See details at
     # http://www.example.com/us/developer/documentation/api/content/\
     # v2.0/csv_file_name_extension_full_specification.html
```

## Docstrings and other cases

- Docstring summary lines must remain within the 80 character limit.
- In all other cases where a line exceeds 80 characters, and the Black or Pyink auto-formatter does not help bring the line below the limit, the line is allowed to exceed this maximum. Authors are encouraged to manually break the line up per the notes above when it is sensible.

[^google-python-style-guide]: Google Python Style Guide, section "Line length"
