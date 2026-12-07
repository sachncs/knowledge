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


class KnowledgeError(Exception):
    """Base exception for all SDK errors.

    Catch this type when you want to handle any SDK-originated failure
    uniformly.  For finer-grained handling catch ``FetchError`` instead.
    """


class FetchError(KnowledgeError):
    """The source document could not be fetched or read.

    Raised by :class:`~knowledge.sources.Fetcher` when:

    * A URL returns a non-retryable HTTP error (4xx except 429).
    * All retry attempts for network/HTTP errors are exhausted.
    * The response body exceeds the fetcher's size limit.
    * The local file path does not exist or cannot be read.

    The exception message includes the URL or file path and the reason
    for the failure.
    """


class ExtractionError(KnowledgeError):
    """A section could not be turned into a concept draft."""


class BundleError(KnowledgeError):
    """A bundle operation was asked to do something unsafe or impossible."""
