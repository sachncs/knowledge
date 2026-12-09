"""knowledge: compile, lint, and curate OKF v0.3 knowledge bundles.

* :class:`Knowledge` is the Python API (build, update, check, lint, status,
  verify, deprecate, migrate).
* :mod:`knowledge.okf` reads, writes, and checks bundles.
* :mod:`knowledge.compiler` turns a source document into concepts.
* :mod:`knowledge.corpus` opens a source: a document, a folder or glob, an
  object store prefix (:mod:`knowledge.stores`), or a database schema
  (:mod:`knowledge.database`). PDFs are read by :mod:`knowledge.pdf`, with
  :mod:`knowledge.ocr` for scanned pages.
* :class:`Limits` bounds the time and memory spent on each untrusted
  document (:mod:`knowledge.isolate`).
* :mod:`knowledge.report` is the machine-readable build report.
"""

from knowledge.exceptions import (
    FETCH_REASONS,
    BundleError,
    ExtractionError,
    FetchError,
    KnowledgeError,
)
from knowledge.isolate import Limits
from knowledge.sdk import Knowledge
from knowledge.version import DEFAULT_MODEL, __version__

__all__ = [
    "DEFAULT_MODEL",
    "FETCH_REASONS",
    "BundleError",
    "ExtractionError",
    "FetchError",
    "Knowledge",
    "KnowledgeError",
    "Limits",
    "__version__",
]
