---
type: Rule
title: Strings
description: 'Google Python style rules for strings: formatting methods, avoiding + accumulation in loops, quote consistency, multi-line strings, logging with pattern strings, and error message guidelines.'
tags:
  - python
  - strings
  - logging
  - error-messages
generated: {by: knowledge/0.2.0+anthropic/claude-sonnet-5-5, at: "2026-12-07T00:00:00Z"}
verified:
  - {by: process:knowledge-quotecheck, at: "2026-12-07T00:00:00Z"}
sources:
  - id: google-python-style-guide
    resource: https://google.github.io/styleguide/pyguide.html#strings
    title: 'Google Python Style Guide: Strings'
x-knowledge-provenance:
  section:
    - Google Python Style Guide
    - 3 Python Style Rules
    - 3.10 Strings
  digest: 73836fb77135c97bd56fa2e5681b40daeaab636c986e84d763b92719ac04dc8e
  text: e5c3b094312ad9f4bb3fe3a8277ff19560e05b5d71d92f0a7165e46f6428c974
  links: a71c998cddcb625bf6c48d0d4929f25ea2738e56c3eeae33c8afadf1623b5130
  body: 86c0b3ca52aa2e4ab19e9b880553e9d30ecbc830deb1d34eeab029f294288aa2
  extractor: anthropic/claude-sonnet-5-5|prompt-2|tdefault
  quotes: {found: 8, missing: 0}
---

## Formatting strings

Use an f-string, the `%` operator, or the `format` method for formatting strings, even when the parameters are all strings. Use your best judgment to decide between these options. A single join with `+` is okay, but do not format with `+`.[^google-python-style-guide]

Yes:
```python
x = f'name: {name}; score: {n}'
x = '%s, %s!' % (imperative, expletive)
x = '{}, {}'.format(first, second)
x = 'name: %s; score: %d' % (name, n)
x = 'name: %(name)s; score: %(score)d' % {'name':name, 'score':n}
x = 'name: {}; score: {}'.format(name, n)
x = a + b
```

No:
```python
x = first + ', ' + second
x = 'name: ' + name + '; score: ' + str(n)
```

## Accumulating strings in loops

Avoid using `+` and `+=` to accumulate a string within a loop. Accumulating with addition can lead to quadratic rather than linear running time in some conditions. Common accumulations may be optimized on CPython, but that is an implementation detail; the conditions for the optimization are not easy to predict and may change.

Instead, add each substring to a list and `''.join` the list after the loop terminates, or write each substring to an `io.StringIO` buffer. These techniques consistently have amortized-linear run-time complexity.

Yes:
```python
items = ['<table>']
for last_name, first_name in employee_list:
    items.append('<tr><td>%s, %s</td></tr>' % (last_name, first_name))
items.append('</table>')
employee_table = ''.join(items)
```

No:
```python
employee_table = '<table>'
for last_name, first_name in employee_list:
    employee_table += '<tr><td>%s, %s</td></tr>' % (last_name, first_name)
employee_table += '</table>'
```

## Quote characters

Be consistent with your choice of string quote character within a file. Pick `'` or `"` and stick with it. It is okay to use the other quote character on a string to avoid backslash-escaping quote characters within the string.

Yes:
```python
Python('Why are you hiding your eyes?')
Gollum("I'm scared of lint errors.")
Narrator('"Good!" thought a happy Python reviewer.')
```

No:
```python
Python("Why are you hiding your eyes?")
Gollum('The lint. It burns. It burns us.')
Gollum("Always the great lint. Watching. Watching.")
```

## Multi-line strings

Prefer `"""` for multi-line strings rather than `'''`. Projects may choose to use `'''` for all non-docstring multi-line strings if and only if they also use `'` for regular strings. Docstrings must use `"""` regardless.

Multi-line strings do not flow with the indentation of the rest of the program. If you need to avoid embedding extra space in the string, use either concatenated single-line strings or a multi-line string with `textwrap.dedent()` to remove the initial space on each line.

No:
```python
long_string = """This is pretty ugly.
Don't do this.
"""
```

Yes (if your use case can accept extraneous leading spaces):
```python
long_string = """This is fine if your use case can accept
    extraneous leading spaces."""
```

Yes (if you cannot accept extraneous leading spaces):
```python
long_string = ("And this is fine if you cannot accept\n" +
               "extraneous leading spaces.")
```

```python
long_string = ("And this too is fine if you cannot accept\n"
               "extraneous leading spaces.")
```

```python
import textwrap

long_string = textwrap.dedent("""\
    This is also fine, because textwrap.dedent()
    will collapse common leading spaces in each line.""")
```

A backslash here does not violate the prohibition against explicit line continuation; it is escaping a newline in a string literal.

## Logging

For logging functions that expect a pattern-string (with %-placeholders) as their first argument: always call them with a string literal (not an f-string!) as the first argument, with pattern-parameters as subsequent arguments. Some logging implementations collect the unexpanded pattern-string as a queryable field. It also prevents spending time rendering a message that no logger is configured to output.

Yes:
```python
import tensorflow as tf
logger = tf.get_logger()
logger.info('TensorFlow Version is: %s', tf.__version__)
```

```python
import os
from absl import logging

logging.info('Current $PAGER is: %s', os.getenv('PAGER', default=''))

homedir = os.getenv('HOME')
if homedir is None or not os.access(homedir, os.W_OK):
  logging.error('Cannot write to home directory, $HOME=%r', homedir)
```

No:
```python
import os
from absl import logging

logging.info('Current $PAGER is:')
logging.info(os.getenv('PAGER', default=''))

homedir = os.getenv('HOME')
if homedir is None or not os.access(homedir, os.W_OK):
  logging.error(f'Cannot write to home directory, $HOME={homedir!r}')
```

## Error messages

Error messages (such as message strings on exceptions like `ValueError`, or messages shown to the user) should follow three guidelines:

1. The message needs to precisely match the actual error condition.
2. Interpolated pieces need to always be clearly identifiable as such.
3. They should allow simple automated processing (e.g. grepping).

Yes:
```python
if not 0 <= p <= 1:
  raise ValueError(f'Not a probability: {p=}')

try:
  os.rmdir(workdir)
except OSError as error:
  logging.warning('Could not remove directory (reason: %r): %r',
                  error, workdir)
```

No:
```python
if p < 0 or p > 1:  # PROBLEM: also false for float('nan')!
  raise ValueError(f'Not a probability: {p=}')

try:
  os.rmdir(workdir)
except OSError:
  # PROBLEM: Message makes an assumption that might not be true:
  # Deletion might have failed for some other reason, misleading
  # whoever has to debug this.
  logging.warning('Directory already was deleted: %s', workdir)

try:
  os.rmdir(workdir)
except OSError:
  # PROBLEM: The message is harder to grep for than necessary, and
  # not universally non-confusing for all possible values of `workdir`.
  # Imagine someone calling a library function with such code
  # using a name such as workdir = 'deleted'. The warning would read:
  # "The deleted directory could not be deleted."
  logging.warning('The %s directory could not be deleted.', workdir)
```

[^google-python-style-guide]: Google Python Style Guide, section "Strings"
