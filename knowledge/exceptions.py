"""Structured exception hierarchy for the knowledge SDK.

Every SDK operation that can fail raises a subclass of `KnowledgeError`.
Callers may catch the base type for a broad catch, or specific subtypes
to handle distinct failure modes separately.

Exception hierarchy::

    KnowledgeError
    ├── FetchError       — source cannot be fetched or read
    ├── ExtractionError  — a section could not become a draft
    └── BundleError      — an unsafe or impossible bundle operation
"""

from __future__ import annotations


class KnowledgeError(Exception):
    """Base exception for all SDK errors.

    Catch this type when you want to handle any SDK-originated failure
    uniformly.  For finer-grained handling catch ``FetchError`` instead.
    """


#: Why a source or document could not be read, as recorded in build reports.
#: Each value is documented in the troubleshooting guide.
FETCH_REASONS = (
    "unreadable",  # I/O, network, listing, or connection failure
    "missing-extra",  # the optional dependency for this source is not installed
    "config",  # a bad URL, or an unset environment variable
    "empty",  # a folder, glob, or prefix holds no supported document
    "too-large",  # over a size, page, or document-count limit
    "encrypted",  # a PDF that needs a password
    "parse",  # the parser rejected the bytes
    "no-text",  # a PDF with no text layer (scanned) and OCR off or empty
    "timeout",  # reading took longer than the per-document time limit
    "memory",  # reading needed more than the per-document memory limit
    "crash",  # the reader process died
    "ocr",  # the vision model call failed or was cut off
    "budget",  # transcribing would exceed the OCR page budget
)


class FetchError(KnowledgeError):
    """The source document could not be fetched or read.

    Raised, for example, when:

    * A URL returns a non-retryable HTTP error (4xx except 429), or all
      retries for network errors are exhausted.
    * A file, object, or response exceeds a size limit.
    * A local path, object, or database cannot be read.
    * A PDF is encrypted, unparseable, scanned without OCR, or too slow or
      large to read within the per-document limits.

    The message names the location and the problem; :attr:`reason` is a
    stable code from :data:`FETCH_REASONS` for programs and reports.

    Attributes:
        reason: Why reading failed (one of :data:`FETCH_REASONS`).
    """

    def __init__(self, message: str, reason: str = "unreadable") -> None:
        """Records the message and reason.

        Args:
            message: What failed, naming the location.
            reason: One of :data:`FETCH_REASONS`.

        Raises:
            ValueError: If ``reason`` is not a known code.
        """
        if reason not in FETCH_REASONS:
            raise ValueError(f"unknown fetch reason {reason!r}")
        super().__init__(message)
        self.reason = reason

    def __reduce__(self) -> tuple[type[FetchError], tuple[str, str]]:
        """Keeps the reason when the error crosses a process boundary."""
        return (type(self), (str(self), self.reason))


class ExtractionError(KnowledgeError):
    """A section could not be turned into a concept draft."""


class BundleError(KnowledgeError):
    """A bundle operation was asked to do something unsafe or impossible."""
