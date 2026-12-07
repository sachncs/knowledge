---
type: Rule
title: Type Annotations
description: 'Google Python style rules for type annotations: what to annotate, line breaking, forward references, None, aliases, type variables, typing imports, circular dependencies and generics.'
tags:
  - python
  - type-annotations
  - style-guide
  - typing
generated: {by: knowledge/0.2.0+anthropic/claude-sonnet-5-5, at: "2026-12-07T00:00:00Z"}
verified:
  - {by: process:knowledge-quotecheck, at: "2026-12-07T00:00:00Z"}
sources:
  - id: google-python-style-guide
    resource: https://google.github.io/styleguide/pyguide.html#type-annotations
    title: 'Google Python Style Guide: Type Annotations'
x-knowledge-provenance:
  section:
    - Google Python Style Guide
    - 3 Python Style Rules
    - 3.19 Type Annotations
  digest: 7ec86fb797fd4843aac1c5f4ade8b119343246af86b3b7167d99b800fb81f0f3
  text: bc6b99140bf680608f171724be36a7eee3be9f0210aff5934110d00a02c462ab
  links: ec1a1cd7293c7f94542553599401d4af05888bb606f59a66f4ee2b7ee4b727bd
  body: 55e3677af3de27e8a600a91b474a9365dca2bd5e0647bf4ae0fec67020d15c12
  extractor: anthropic/claude-sonnet-5-5|prompt-2|tdefault
  quotes: {found: 8, missing: 0}
---

## General Rules

- Familiarize yourself with [type hints](https://docs.python.org/3/library/typing.html).
- Annotating `self` or `cls` is generally not necessary. [`Self`](https://docs.python.org/3/library/typing.html#typing.Self) can be used if it is necessary for proper type information:[^google-python-style-guide]

```python
from typing import Self

class BaseClass:
  @classmethod
  def create(cls) -> Self:
    ...

  def difference(self, other: Self) -> float:
    ...
```

- Don't feel compelled to annotate the return value of `__init__` (where `None` is the only valid option).
- If any other variable or a returned type should not be expressed, use `Any`.
- You are not required to annotate all the functions in a module.
  - At least annotate your public APIs.
  - Use judgment to get a good balance between safety and clarity on the one hand, and flexibility on the other.
  - Annotate code that is prone to type-related errors (previous bugs or complexity).
  - Annotate code that is hard to understand.
  - Annotate code as it becomes stable from a types perspective. In many cases, you can annotate all the functions in mature code without losing too much flexibility.

## Line Breaking

Try to follow the existing indentation rules.

After annotating, many function signatures become "one parameter per line". To ensure the return type is also given its own line, a comma can be placed after the last parameter.

```python
def my_method(
    self,
    first_var: int,
    second_var: Foo,
    third_var: Bar | None,
) -> int:
  ...
```

Always prefer breaking between variables, and not, for example, between variable names and type annotations. However, if everything fits on the same line, go for it.

```python
def my_method(self, first_var: int) -> int:
  ...
```

If the combination of the function name, the last parameter, and the return type is too long, indent by 4 in a new line. When using line breaks, prefer putting each parameter and the return type on their own lines and aligning the closing parenthesis with the `def`:

```python
Yes:
def my_method(
    self,
    other_arg: MyLongType | None,
) -> tuple[MyLongType1, MyLongType1]:
  ...
```

Optionally, the return type may be put on the same line as the last parameter:

```python
Okay:
def my_method(
    self,
    first_var: int,
    second_var: int) -> dict[OtherLongType, MyLongType]:
  ...
```

`pylint` allows you to move the closing parenthesis to a new line and align with the opening one, but this is less readable:

```python
No:
def my_method(self,
              other_arg: MyLongType | None,
             ) -> dict[OtherLongType, MyLongType]:
  ...
```

Prefer not to break types. If they are too long for a single line, try to keep sub-types unbroken:

```python
def my_method(
    self,
    first_var: tuple[list[MyLongType1],
                     list[MyLongType2]],
    second_var: list[dict[
        MyLongType3, MyLongType4]],
) -> None:
  ...
```

If a single name and type is too long, consider using an alias for the type. The last resort is to break after the colon and indent by 4.

```python
Yes:
def my_function(
    long_variable_name:
        long_module_name.LongTypeName,
) -> None:
  ...
```

```python
No:
def my_function(
    long_variable_name: long_module_name.
        LongTypeName,
) -> None:
  ...
```

## Forward Declarations

If you need a class name from the same module that is not yet defined (for example inside that class's own declaration, or a class defined later), either use `from __future__ import annotations` or use a string for the class name.

```python
Yes:
from __future__ import annotations

class MyClass:
  def __init__(self, stack: Sequence[MyClass], item: OtherClass) -> None:

class OtherClass:
  ...
```

```python
Yes:
class MyClass:
  def __init__(self, stack: Sequence['MyClass'], item: 'OtherClass') -> None:

class OtherClass:
  ...
```

## Default Values

As per PEP-008, use spaces around the `=` *only* for arguments that have both a type annotation and a default value.

```python
Yes:
def func(a: int = 0) -> int:
  ...
```

```python
No:
def func(a:int=0) -> int:
  ...
```

## NoneType

In the Python type system, `NoneType` is a "first class" type, and for typing purposes `None` is an alias for `NoneType`. If an argument can be `None`, it has to be declared. You can use `|` union type expressions (recommended in new Python 3.10+ code), or the older `Optional` and `Union` syntaxes.

Use explicit `X | None` instead of implicit. Earlier type checkers allowed `a: str = None` to be interpreted as `a: str | None = None`, but that is no longer the preferred behavior.

```python
Yes:
def modern_or_union(a: str | int | None, b: str | None = None) -> str:
  ...
def union_optional(a: Union[str, int, None], b: Optional[str] = None) -> str:
  ...
```

```python
No:
def nullable_union(a: Union[None, str]) -> str:
  ...
def implicit_optional(a: str = None) -> str:
  ...
```

## Type Aliases

You can declare aliases of complex types.

- The name of an alias should be CapWorded. If the alias is used only in this module, it should be \_Private.
- Declare aliases with a `type` statement (`type _Name = ...`) or `typing.TypeAlias` (`_Name: TypeAlias = ...`).
- Prefer `type` in new code. It needs no import, evaluates lazily for forward references, and scopes type parameters (`type Matrix[T] = ...`).
- To use a type alias defined with a `type` statement in an `isinstance` check, use the alias' `__value__` attribute.
- Do not use type aliases as a substitute for the `from module import symbol` idiom, which is not allowed.

```python
Yes:
type _LossAndGradient = tuple[tf.Tensor, tf.Tensor]
type ComplexMap[K] = Mapping[K, _LossAndGradient]
```

```python
Yes:
# Legacy explicit TypeAlias (prefer `type` in new code).
from typing import TypeAlias

_LossAndGradient: TypeAlias = tuple[tf.Tensor, tf.Tensor]
ComplexTFMap: TypeAlias = Mapping[str, _LossAndGradient]
```

```python
No:
import immutabledict

immutabledict = immutabledict.immutabledict

# Bare assignments look like ordinary variables to readers and type checkers.
_LossAndGradient = tuple[tf.Tensor, tf.Tensor]
```

```python
# Acceptable for convenience (provided the alias is not used in a public API,
# such as a public function's signature, of this module).
type _ShortName = other_module.SignificantlyInconvenientlyLongName
```

## Ignoring Types

You can disable type checking on a line with the special comment `# type: ignore`.

`pyrefly` has a disable option for specific errors (similar to lint):

```python
# pyrefly: ignore[attribute-error]
```

## Typing Variables

**Annotated assignments.** If an internal variable has a type that is hard or impossible to infer, specify its type with an annotated assignment: a colon and type between the variable name and value (the same as for function arguments with a default value).

```python
a: Foo = SomeUndecoratedFunction()
```

**Type comments.** You may see them remaining in the codebase (they were necessary before Python 3.6), but do not add any more uses of a `# type: <type name>` comment on the end of the line:

```python
a = SomeUndecoratedFunction()  # type: Foo
```

## Tuples vs Lists

Typed lists can only contain objects of a single type. Typed tuples can either have a single repeated type or a set number of elements with different types. The latter is commonly used as the return type from a function.

```python
a: list[int] = [1, 2, 3]
b: tuple[int, ...] = (1, 2, 3)
c: tuple[int, str, float] = (1, "2", 3.5)
```

## Type Variables

The Python type system has generics. A type variable, such as `TypeVar` and `ParamSpec`, is a common way to use them.

```python
from collections.abc import Callable
from typing import ParamSpec, TypeVar
_P = ParamSpec("_P")
_T = TypeVar("_T")
...
def next(l: list[_T]) -> _T:
  return l.pop()

def print_when_called(f: Callable[_P, _T]) -> Callable[_P, _T]:
  def inner(*args: _P.args, **kwargs: _P.kwargs) -> _T:
    print("Function was called")
    return f(*args, **kwargs)
  return inner
```

A `TypeVar` can be constrained:

```python
AddableType = TypeVar("AddableType", int, float, str)
def add(a: AddableType, b: AddableType) -> AddableType:
  return a + b
```

A common predefined type variable in `typing` is `AnyStr`. Use it for multiple annotations that can be `bytes` or `str` and must all be the same type.

```python
from typing import AnyStr
def check_length(x: AnyStr) -> AnyStr:
  if len(x) <= 42:
    return x
  raise ValueError()
```

A type variable must have a descriptive name, unless it meets all of the following criteria:

- not externally visible
- not constrained

```python
Yes:
  _T = TypeVar("_T")
  _P = ParamSpec("_P")
  AddableType = TypeVar("AddableType", int, float, str)
  AnyFunction = TypeVar("AnyFunction", bound=Callable)
```

```python
No:
  T = TypeVar("T")
  P = ParamSpec("P")
  _T = TypeVar("_T", int, float, str)
  _F = TypeVar("_F", bound=Callable)
```

## String Types

Do not use `typing.Text` in new code. It's only for Python 2/3 compatibility.

Use `str` for string/text data. For code that deals with binary data, use `bytes`.

```python
def deals_with_text_data(x: str) -> str:
  ...
def deals_with_binary_data(x: bytes) -> bytes:
  ...
```

If all the string types of a function are always the same (for example the return type is the same as the argument type), use `AnyStr`.

## Imports For Typing

For symbols (types, functions, constants) from `typing` or `collections.abc` used to support static analysis and type checking, always import the symbol itself. This keeps common annotations concise and matches typing practices used around the world. You are explicitly allowed to import multiple specific symbols on one line from these modules.

```python
from collections.abc import Mapping, Sequence
from typing import Any, Generic, cast, TYPE_CHECKING
```

Because this adds items to the local namespace, names in `typing` or `collections.abc` should be treated like keywords and not be defined in your Python code, typed or not. If there is a collision between a type and an existing name in a module, import it using `import x as y`.

```python
from typing import Any as AnyType
```

When annotating function signatures, prefer abstract container types like `collections.abc.Sequence` over concrete types like `list`. If you need a concrete type (for example, a `tuple` of typed elements), prefer built-in types like `tuple` over the parametric aliases from `typing` (e.g., `typing.Tuple`).

```python
from typing import List, Tuple

def transform_coordinates(original: List[Tuple[float, float]]) ->
    List[Tuple[float, float]]:
  ...
```

```python
from collections.abc import Sequence

def transform_coordinates(original: Sequence[tuple[float, float]]) ->
    Sequence[tuple[float, float]]:
  ...
```

## Conditional Imports

Use conditional imports only in exceptional cases where the additional imports needed for type checking must be avoided at runtime. This pattern is discouraged; alternatives such as refactoring the code to allow top-level imports should be preferred.

Imports needed only for type annotations can be placed within an `if TYPE_CHECKING:` block.

- Conditionally imported types need to be referenced as strings, to be forward compatible with Python 3.6 where annotation expressions are actually evaluated.
- Only entities used solely for typing (including aliases) should be defined here. Otherwise it will be a runtime error, as the module will not be imported at runtime.
- The block should be right after all the normal imports.
- There should be no empty lines in the typing imports list.
- Sort this list as if it were a regular imports list.

```python
import typing
if typing.TYPE_CHECKING:
  import sketch
def f(x: "sketch.Sketch"): ...
```

## Circular Dependencies

Circular dependencies caused by typing are code smells and good candidates for refactoring. Although technically possible to keep, various build systems will not allow them because each module has to depend on the other.

Replace modules that create circular dependency imports with `Any`. Set an alias with a meaningful name, and use the real type name from this module (any attribute of `Any` is `Any`). Alias definitions should be separated from the last import by one line.

```python
from typing import Any

some_mod = Any  # some_mod.py imports this module.
...

def my_method(self, var: "some_mod.SomeType") -> None:
  ...
```

## Generics

When annotating, prefer to specify type parameters for generic types; otherwise the parameters are assumed to be `Any`.

```python
# Yes:
def get_names(employee_ids: Sequence[int]) -> Mapping[int, str]:
  ...
```

```python
# No:
# This is interpreted as get_names(employee_ids: Sequence[Any]) -> Mapping[Any, Any]
def get_names(employee_ids: Sequence) -> Mapping:
  ...
```

If the best type parameter for a generic is `Any`, make it explicit, but remember that in many cases `TypeVar` might be more appropriate:

```python
# No:
def get_names(employee_ids: Sequence[Any]) -> Mapping[Any, str]:
  """Returns a mapping from employee ID to employee name for given IDs."""
```

```python
# Yes:
_T = TypeVar('_T')
def get_names(employee_ids: Sequence[_T]) -> Mapping[_T, str]:
  """Returns a mapping from employee ID to employee name for given IDs."""
```

[^google-python-style-guide]: Google Python Style Guide, section "Type Annotations"
