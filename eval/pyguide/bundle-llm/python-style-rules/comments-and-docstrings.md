---
type: Rule
title: Comments and Docstrings
description: Google Python style rules for docstrings (modules, test modules, functions, overridden methods, classes) and for block/inline comments, punctuation and grammar, including required sections, formats, and good/bad examples.
tags:
  - python
  - docstrings
  - comments
  - style
generated: {by: knowledge/0.2.0+anthropic/claude-sonnet-5-5, at: "2026-12-07T00:00:00Z"}
verified:
  - {by: process:knowledge-quotecheck, at: "2026-12-07T00:00:00Z"}
sources:
  - id: google-python-style-guide
    resource: https://google.github.io/styleguide/pyguide.html#documentation
    title: 'Google Python Style Guide: Comments and Docstrings'
x-knowledge-provenance:
  section:
    - Google Python Style Guide
    - 3 Python Style Rules
    - 3.8 Comments and Docstrings
  digest: be1d885b5aa525472bf6f61812afab294d4aadc1623cd88ea0fad216c75ab84b
  text: d0eaa4133a7e202cdb47faea5db9f6a04f57068294e5bfd4b2242007362f4d1e
  links: f8bfa3a8a3ab286e0ef3f1bebed66ebbfd109c378b6871ab7f355b0f3c53c714
  body: 356d64f30b6ddd2eaabf8cca9f118df9d073acc1e885e43e97ba3429c3bf465c
  extractor: anthropic/claude-sonnet-5-5|prompt-2|tdefault
  quotes: {found: 8, missing: 0}
---

Use the right style for module, function and method docstrings and for inline comments.[^google-python-style-guide]

## Docstrings in general

- A docstring is a string that is the first statement in a package, module, class or function. It can be extracted through `__doc__` and is used by `pydoc`.
- Always use the three-double-quote `"""` format (per PEP 257).
- Organize it as a summary line (one physical line, at most 80 characters) ending with a period, question mark, or exclamation point.
- If writing more (encouraged), follow the summary line with a blank line. The rest of the docstring starts at the same cursor position as the first quote of the first line.

## Modules

- Every file should contain license boilerplate appropriate to the project's license (e.g., Apache 2.0, BSD, LGPL, GPL).
- Files should start with a docstring describing the contents and usage of the module.

```python
"""A one-line summary of the module or program, terminated by a period.

Leave one blank line.  The rest of this docstring should contain an
overall description of the module or program.  Optionally, it may also
contain a brief description of exported classes and functions and/or usage
examples.

Typical usage example:

  foo = ClassFoo()
  bar = foo.function_bar()
"""
```

### Test modules

- Test modules do not require module-level docstrings.
- Class docstrings are not required on subclasses of `unittest.TestCase`. Method docstrings are not required on `test_` methods in those subclasses.
- A docstring that only repeats the class or method name should be omitted.
- Include docstrings when they add information, e.g., how the test should be run, an unusual setup pattern, or an external dependency.

Good:

```python
"""This blaze test uses golden files.

You can update those files by running
`blaze run //foo/bar:foo_test -- --update_golden_files` from the `google3`
directory.
"""
```

Docstrings that provide no new information should not be used. Bad:

```python
"""Tests for foo.bar."""
```

or

```python
  def test_foo_is_barred(self):
    """Tests that bar is applied to foo."""
```

## Functions and methods

"Function" here means a method, function, generator, or property.

A docstring is mandatory for every function that has one or more of:

- being part of the public API
- nontrivial size
- non-obvious logic

Content rules:

- A docstring should give enough information to write a call to the function without reading its code. Describe calling syntax and semantics, generally not implementation details, unless they matter to how the function is used (e.g., a function that mutates an argument as a side effect should say so).
- Subtle implementation details not relevant to the caller are better expressed as comments alongside the code.
- The style may be descriptive (`"""Fetches rows from a Bigtable."""`) or imperative (`"""Fetch rows from a Bigtable."""`), but must be consistent within a file.
- A `@property` docstring uses the same style as for an attribute or function argument (`"""The Bigtable path."""`, not `"""Returns the Bigtable path."""`).

Special sections: each begins with a heading line ending with a colon. All lines other than the heading keep a hanging indent of two or four spaces (be consistent within a file). Sections can be omitted when the name and signature are informative enough for a one-line docstring.

### Args:

- List each parameter by name, followed by a description, separated by a colon and then a space or newline.
- If the description does not fit on one 80-character line, use a hanging indent of 2 or 4 spaces more than the parameter name (consistent with the rest of the file).
- Include required type(s) in the description if the code has no corresponding type annotation.
- List `*foo` (variable-length arguments) and `**bar` (arbitrary keyword arguments) as `*foo` and `**bar`.

### Returns: (or Yields: for generators)

- Describe the semantics of the return value, including type information the annotation does not provide.
- Not required if the function only returns None.
- May be omitted if the docstring starts with "Return", "Returns", "Yield", or "Yields" (e.g. `"""Returns row from Bigtable as a tuple of strings."""`) and the opening sentence sufficiently describes the return value.
- Do not imitate older 'NumPy style', which documented a tuple return as if it were multiple named return values. Instead write: "Returns: A tuple (mat_a, mat_b), where mat_a is ..., and ...". The auxiliary names need not match internal names in the function body (those are not part of the API).
- For a generator (uses `yield`), `Yields:` documents the object returned by `next()`, not the generator object itself.

### Raises:

- List all exceptions relevant to the interface, each followed by a description, using the same name + colon + space or newline and hanging-indent style as `Args:`.
- Do not document exceptions raised when the API specified in the docstring is violated, because that would make behavior under violation part of the API.

```python
def fetch_smalltable_rows(
    table_handle: smalltable.Table,
    keys: Sequence[bytes | str],
    require_all_keys: bool = False,
) -> Mapping[bytes, tuple[str, ...]]:
    """Fetches rows from a Smalltable.

    Retrieves rows pertaining to the given keys from the Table instance
    represented by table_handle.  String keys will be UTF-8 encoded.

    Args:
        table_handle: An open smalltable.Table instance.
        keys: A sequence of strings representing the key of each table
          row to fetch.  String keys will be UTF-8 encoded.
        require_all_keys: If True only rows with values set for all keys will be
          returned.

    Returns:
        A dict mapping keys to the corresponding table row data
        fetched. Each row is represented as a tuple of strings. For
        example:

        {b'Serak': ('Rigel VII', 'Preparer'),
         b'Zim': ('Irk', 'Invader'),
         b'Lrrr': ('Omicron Persei 8', 'Emperor')}

        Returned keys are always bytes.  If a key from the keys argument is
        missing from the dictionary, then that row was not found in the
        table (and require_all_keys must have been False).

    Raises:
        IOError: An error occurred accessing the smalltable.
    """
```

This variation of `Args:` with a line break is also allowed:

```python
def fetch_smalltable_rows(
    table_handle: smalltable.Table,
    keys: Sequence[bytes | str],
    require_all_keys: bool = False,
) -> Mapping[bytes, tuple[str, ...]]:
    """Fetches rows from a Smalltable.

    Retrieves rows pertaining to the given keys from the Table instance
    represented by table_handle.  String keys will be UTF-8 encoded.

    Args:
      table_handle:
        An open smalltable.Table instance.
      keys:
        A sequence of strings representing the key of each table row to
        fetch.  String keys will be UTF-8 encoded.
      require_all_keys:
        If True only rows with values set for all keys will be returned.

    Returns:
      A dict mapping keys to the corresponding table row data
      fetched. Each row is represented as a tuple of strings. For
      example:

      {b'Serak': ('Rigel VII', 'Preparer'),
       b'Zim': ('Irk', 'Invader'),
       b'Lrrr': ('Omicron Persei 8', 'Emperor')}

      Returned keys are always bytes.  If a key from the keys argument is
      missing from the dictionary, then that row was not found in the
      table (and require_all_keys must have been False).

    Raises:
      IOError: An error occurred accessing the smalltable.
    """
```

A decorated function's docstring must specify the function's behavior after the decorator is applied, since that is what callers observe.

```python
@contextlib.contextmanager
def read_from_remote_filesystem(url: str) -> Iterator[RemoteFile]:
    """Open a file for reading from a remote filesystem.

    Args:
      url: The address of the remote file.

    Returns:
      A context manager providing a reference to a remote file.
    """
    reader = remote_file_reader(url)
    try:
        yield reader
    finally:
        reader.close()
```

### Overridden methods

A method overriding a base-class method does not need a docstring if it is explicitly decorated with `@override`. Exception: if the override's behavior materially refines the base method's contract, or details need to be provided (e.g., additional side effects), a docstring with at least those differences is required.

Good:

```python
from typing import override

class Parent:
  def do_something(self):
    """Parent method, includes docstring."""

# Child class, method annotated with override.
class Child(Parent):
  @override
  def do_something(self):
    pass
```

Bad:

```python
# Child class, but without @override decorator, a docstring is required.
class Child(Parent):
  def do_something(self):
    pass

# Docstring is trivial, @override is sufficient to indicate that docs can be
# found in the base class.
class Child(Parent):
  @override
  def do_something(self):
    """See base class."""
```

## Classes

- A class has a docstring below the class definition describing the class.
- Public attributes, excluding properties, are documented in the class docstring in an `Attributes` section, formatted like a function's `Args` section.

```python
class SampleClass:
    """Summary of class here.

    Longer class information...
    Longer class information...

    Attributes:
        likes_spam: A boolean indicating if we like SPAM or not.
        eggs: An integer count of the eggs we have laid.
    """

    def __init__(self, likes_spam: bool = False):
        """Initializes the instance based on spam preference.

        Args:
          likes_spam: Defines if instance exhibits this preference.
        """
        self.likes_spam = likes_spam
        self.eggs = 0

    @property
    def butter_sticks(self) -> int:
        """The number of butter sticks we have."""
```

- All class docstrings start with a one-line summary describing what the class instance represents. So `Exception` subclasses describe what the exception represents, not the context in which it might occur.
- Do not repeat unnecessary information, such as that the class is a class.
- If a class is decorated, its docstrings must specify the class's behavior after the decorator has been applied.

```python
# Yes:
class CheeseShopAddress:
  """The address of a cheese shop.

  ...
  """

class OutOfCheeseError(Exception):
  """No more cheese is available."""
```

```python
# No:
class CheeseShopAddress:
  """Class that describes the address of a cheese shop.

  ...
  """

class OutOfCheeseError(Exception):
  """Raised when no more cheese is available."""
```

## Block and inline comments

- Comment tricky parts of the code. If you would have to explain it at the next code review, comment it now.
- Complicated operations get a few lines of comments before they begin. Non-obvious ones get comments at the end of the line.

```python
# We use a weighted dictionary search to find out where i is in
# the array.  We extrapolate position based on the largest num
# in the array and the array size and then do binary search to
# get the exact number.

if i & (i-1) == 0:  # True if i is 0 or a power of 2.
```

- For legibility, comments start at least 2 spaces away from the code with the comment character `#`, followed by at least one space before the comment text.
- Never describe the code. Assume the reader knows Python (though not what you are trying to do) better than you do.

Bad:

```python
# BAD COMMENT: Now go through the b array and make sure whenever i occurs
# the next element is i+1
```

## Punctuation, spelling, and grammar

- Pay attention to punctuation, spelling, and grammar; well-written comments are easier to read.
- Comments should be as readable as narrative text, with proper capitalization and punctuation. Complete sentences are often more readable than fragments.
- Shorter comments, such as end-of-line comments, can sometimes be less formal, but be consistent in style.
- Proper punctuation, spelling, and grammar help keep source code clear and readable.

[^google-python-style-guide]: Google Python Style Guide, section "Comments and Docstrings"
