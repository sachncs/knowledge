# Python Language Rules

* [Lint](lint.md) - Run pylint over your code using this pylintrc.
* [Imports](imports.md) - Use import statements for packages and modules only, not for individual types, classes, or functions.
* [Packages](packages.md) - Import each module using the full pathname location of the module.
* [Exceptions](exceptions.md) - Exceptions are allowed but must be used carefully.
* [Mutable Global State](mutable-global-state.md) - Avoid mutable global state.
* [Nested/Local/Inner Classes and Functions](nested-local-inner-classes-and-functions.md) - Nested local functions or classes are fine when used to close over a local variable.
* [Comprehensions & Generator Expressions](comprehensions-generator-expressions.md) - Okay to use for simple cases.
* [Default Iterators and Operators](default-iterators-and-operators.md) - Use default iterators and operators for types that support them, like lists, dictionaries, and files.
* [Generators](generators.md) - Use generators as needed.
* [Lambda Functions](lambda-functions.md) - Okay for one-liners.
* [Conditional Expressions](conditional-expressions.md) - Okay for simple cases.
* [Default Argument Values](default-argument-values.md) - Okay in most cases.
* [Properties](properties.md) - Properties may be used to control getting or setting attributes that require trivial computations or logic.
* [True/False Evaluations](true-false-evaluations.md) - Use the "implicit" false if at all possible (with a few caveats).
* [Lexical Scoping](lexical-scoping.md) - Okay to use.
* [Function and Method Decorators](function-and-method-decorators.md) - Use decorators judiciously when there is a clear advantage.
* [Threading](threading.md) - Do not rely on the atomicity of built-in types.
* [Power Features](power-features.md) - Avoid these features.
* [Modern Python: from \_\_future\_\_ imports](modern-python-from-future-imports.md) - New language version semantic changes may be gated behind a special future import to enable them on a per-file basis within earlier runtimes.
* [Type Annotated Code](type-annotated-code.md) - You can annotate Python code with type hints.
