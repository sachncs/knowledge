---
type: Rule
title: Exceptions
description: 'Rules for using Python exceptions under the Google style guide: built-in exceptions, limits on assert, custom exception naming, avoiding broad except clauses, minimal try blocks, and finally for cleanup.'
tags:
  - exceptions
  - error-handling
  - assert
  - python
generated: {by: knowledge/0.2.0+anthropic/claude-sonnet-5-5, at: "2026-12-07T00:00:00Z"}
verified:
  - {by: process:knowledge-quotecheck, at: "2026-12-07T00:00:00Z"}
sources:
  - id: google-python-style-guide
    resource: https://google.github.io/styleguide/pyguide.html#exceptions
    title: 'Google Python Style Guide: Exceptions'
x-knowledge-provenance:
  section:
    - Google Python Style Guide
    - 2 Python Language Rules
    - 2.4 Exceptions
  digest: 03878a3d256338997477fd922ee276a5a6ae70c77db5089c4a70c4dccf57e910
  text: 593a0090783e9e7f2251524bb928cc3741a42307a963b5bcf4222ac957ce030c
  links: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855
  body: beb71251d37f807fa9c0dadf78974ae9eee9fe6166ef87a98d5cbf2773fa145d
  extractor: anthropic/claude-sonnet-5-5|prompt-2|tdefault
  quotes: {found: 8, missing: 0}
---

Exceptions are allowed but must be used carefully.[^google-python-style-guide]

## Definition

Exceptions are a means of breaking out of normal control flow to handle errors or other exceptional conditions.

## Pros

- Normal operation code is not cluttered by error-handling code.
- Control flow can skip multiple frames when a certain condition occurs, e.g., returning from N nested functions in one step instead of plumbing error codes through.

## Cons

- May cause the control flow to be confusing.
- Easy to miss error cases when making library calls.

## Decision

Exceptions must follow these conditions:

- **Use built-in exception classes when it makes sense.** For example, raise a `ValueError` to indicate a programming mistake like a violated precondition, such as may happen when validating function arguments.
- **Do not use `assert` in place of conditionals or for validating preconditions.** Asserts must not be critical to the application logic. A litmus test: the `assert` could be removed without breaking the code. `assert` conditionals are [not guaranteed](https://docs.python.org/3/reference/simple_stmts.html#the-assert-statement) to be evaluated. For [pytest](https://pytest.org) based tests, `assert` is okay and expected to verify expectations.
- **Custom exceptions:** Libraries or packages may define their own exceptions. They must inherit from an existing exception class. Exception names should end in `Error` and should not introduce repetition (`foo.FooError`).
- **No catch-all handlers.** Never use catch-all `except:` statements, or catch `Exception` or `StandardError`, unless you are:
  - re-raising the exception, or
  - creating an isolation point in the program where exceptions are not propagated but are recorded and suppressed instead, such as protecting a thread from crashing by guarding its outermost block.

  Python is very tolerant in this regard and `except:` will really catch everything including misspelled names, sys.exit() calls, Ctrl+C interrupts, unittest failures and all kinds of other exceptions that you simply don't want to catch.
- **Keep `try`/`except` blocks small.** The larger the body of the `try`, the more likely that an exception will be raised by a line of code that you didn't expect to raise an exception. In those cases, the `try`/`except` block hides a real error.
- **Use `finally`** to execute code whether or not an exception is raised in the `try` block. This is often useful for cleanup, i.e., closing a file.

## Assert examples

Good:

```python
Yes:
  def connect_to_next_port(self, minimum: int) -> int:
    """Connects to the next available port.

    Args:
      minimum: A port value greater or equal to 1024.

    Returns:
      The new minimum port.

    Raises:
      ConnectionError: If no available port is found.
    """
    if minimum < 1024:
      # Note that this raising of ValueError is not mentioned in the doc
      # string's "Raises:" section because it is not appropriate to
      # guarantee this specific behavioral reaction to API misuse.
      raise ValueError(f'Min. port must be at least 1024, not {minimum}.')
    port = self._find_next_open_port(minimum)
    if port is None:
      raise ConnectionError(
          f'Could not connect to service on port {minimum} or higher.')
    # The code does not depend on the result of this assert.
    assert port >= minimum, (
        f'Unexpected port {port} when minimum was {minimum}.')
    return port
```

Bad:

```python
No:
  def connect_to_next_port(self, minimum: int) -> int:
    """Connects to the next available port.

    Args:
      minimum: A port value greater or equal to 1024.

    Returns:
      The new minimum port.
    """
    assert minimum >= 1024, 'Minimum port must be at least 1024.'
    # The following code depends on the previous assert.
    port = self._find_next_open_port(minimum)
    assert port is not None
    # The type checking of the return statement relies on the assert.
    return port
```

[^google-python-style-guide]: Google Python Style Guide, section "Exceptions"
