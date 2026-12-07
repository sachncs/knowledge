"""knowledge: compile, lint, and curate OKF v0.3 knowledge bundles.

* :class:`Knowledge` is the Python API (build, update, check, lint, status,
  verify, deprecate, migrate).
* :mod:`knowledge.okf` reads, writes, and checks bundles.
* :mod:`knowledge.compiler` turns a source document into concepts.
"""

from knowledge.sdk import Knowledge
from knowledge.version import DEFAULT_MODEL, __version__

__all__ = [
    "DEFAULT_MODEL",
    "Knowledge",
    "__version__",
]
