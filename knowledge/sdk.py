"""The Python API: one object for building, checking, and curating bundles.

Example::

    from knowledge import Knowledge

    k = Knowledge(offline=True)                     # or Knowledge(model="anthropic/...")
    result = k.build("pyguide.md", "bundle/", license="CC-BY-3.0")
    print(result.summary())
    report = k.lint("bundle/")
    assert report.is_conformant
    k.verify("bundle/", "python-style-rules/naming", by="human:ana")
"""

from __future__ import annotations

import datetime as dt
import os
from pathlib import Path
from typing import Any

from knowledge.compiler import BuildResult, BundleMetadata, Change, Compiler, Outline, utc_now
from knowledge.corpus import Corpus
from knowledge.curate import ConceptStatus, Curator, Migrator
from knowledge.extract import CachedExtractor, Extractor, LlmExtractor, VerbatimExtractor
from knowledge.isolate import DEFAULT_LIMITS, Limits
from knowledge.ocr import BUDGET as OCR_BUDGET
from knowledge.okf import Bundle, Concept, Linter, Report
from knowledge.sources import Fetcher
from knowledge.version import DEFAULT_MODEL

PathLike = str | os.PathLike[str]


class Knowledge:
    """Entry point for the SDK: build, check, lint, and curate bundles."""

    def __init__(
        self,
        model: str = DEFAULT_MODEL,
        offline: bool = False,
        depth: int = 2,
        workers: int = 4,
        review_every: dt.timedelta | None = None,
        fetcher: Fetcher | None = None,
        extractor: Extractor | None = None,
        storage_options: dict[str, Any] | None = None,
        sample: int = 0,
        ocr: bool | str = False,
        ocr_budget: int = OCR_BUDGET,
        limits: Limits = DEFAULT_LIMITS,
    ) -> None:
        """Configures the SDK.

        Args:
            model: litellm model id for extraction.
            offline: Copy sections verbatim instead of calling a model.
            depth: Heading levels that become concepts.
            workers: Concurrent model calls.
            review_every: Review policy that sets ``stale_after``; None never sets it.
            fetcher: Custom fetcher (timeouts, retries).
            extractor: Custom extractor; overrides ``model`` and ``offline``.
            storage_options: fsspec options for ``s3://``, ``gs://``, and
                ``az://`` sources, such as ``{"endpoint_url": ...}``.
            sample: For database sources, distinct values to read per
                column; 0 reads no row data.
            ocr: Transcribe PDF pages that have no text layer with a vision
                model: True uses ``model``, a string names another litellm
                model. Transcriptions are cached in the bundle.
            ocr_budget: Most pages one build may send for OCR; 0 for no
                limit.
            limits: Per-document time and memory limits for parsing
                untrusted documents, also the database and store network
                timeout (see :mod:`knowledge.isolate`).
        """
        self.model = model
        self.offline = offline
        self.depth = depth
        self.workers = workers
        self.review_every = review_every
        self.fetcher = fetcher or Fetcher()
        self.extractor = extractor
        self.storage_options = storage_options
        self.sample = sample
        self.ocr = ocr
        self.ocr_budget = ocr_budget
        self.limits = limits

    def compiler(
        self,
        bundle: PathLike,
        license: str | None = None,
        title: str | None = None,
        description: str | None = None,
        source_url: str | None = None,
        now: dt.datetime | None = None,
    ) -> Compiler:
        """Returns a compiler configured for one bundle.

        Args:
            bundle: Bundle directory; drafts are cached under it.
            license: SPDX license to add when the root index has none.
            title: Bundle title to add when absent.
            description: Bundle description to add when absent.
            source_url: Canonical URL to record for a local source.
            now: Instant to record; the current time if None.

        Returns:
            A compiler for :meth:`Compiler.plan` and :meth:`Compiler.apply`.
        """
        inner = self.extractor or (
            VerbatimExtractor() if self.offline else LlmExtractor(self.model)
        )
        return Compiler(
            CachedExtractor(inner, Path(bundle) / ".knowledge" / "cache"),
            outline=Outline(self.depth),
            clock=(lambda: now) if now is not None else utc_now,
            metadata=BundleMetadata(title, description, license),
            source_url=source_url,
            workers=self.workers,
            review_every=self.review_every,
        )

    def build(
        self,
        source: str,
        bundle: PathLike,
        license: str | None = None,
        title: str | None = None,
        description: str | None = None,
        source_url: str | None = None,
        now: dt.datetime | None = None,
    ) -> BuildResult:
        """Compiles a source into a bundle, merging with what exists.

        A document that cannot be read is skipped and its concepts kept as
        they were; see ``BuildResult.documents`` and ``BuildResult.skipped``.

        Args:
            source: What to compile: a Markdown, HTML, or PDF file or
                ``http(s)`` URL; a directory or quoted glob of them; an
                ``s3://``, ``gs://``, or ``az://`` prefix; or a SQLAlchemy
                database URL (``env:NAME`` reads it from the environment).
            bundle: Bundle directory.
            license: SPDX license to add when the root index has none.
            title: Bundle title to add when absent.
            description: Bundle description to add when absent.
            source_url: Canonical URL to record for a local source.
            now: Instant to record, for reproducible builds.

        Returns:
            What changed, and each document's outcome.

        Raises:
            FetchError: The source as a whole cannot be read (a single
                document that is unreadable, or a folder with no documents).
            ExtractionError: A model call failed after retries.
            BundleError: The existing bundle cannot be merged with.
        """
        compiler = self.compiler(bundle, license, title, description, source_url, now)
        return compiler.build(self.corpus(source, bundle), bundle)

    update = build

    def corpus(self, source: str, bundle: PathLike) -> Corpus:
        """Opens a source with this SDK's fetcher, store, sampling, and OCR settings.

        Args:
            source: What to compile: a Markdown, HTML, or PDF file or
                ``http(s)`` URL; a directory or quoted glob of them; an
                ``s3://``, ``gs://``, or ``az://`` prefix; or a SQLAlchemy
                database URL (``env:NAME`` reads it from the environment).
            bundle: Bundle directory; OCR transcriptions are cached in it.

        Returns:
            The documents to compile.
        """
        ocr = None
        if self.ocr:
            from knowledge.ocr import vision_ocr

            model = self.ocr if isinstance(self.ocr, str) else self.model
            cache = Path(bundle) / ".knowledge" / "cache" / "ocr"
            ocr = vision_ocr(model, cache, self.workers, self.ocr_budget)
        return Corpus.open(
            source, self.fetcher, self.storage_options, self.sample, ocr, self.limits
        )

    def check(self, source: str, bundle: PathLike, source_url: str | None = None) -> list[Change]:
        """Lists the changes an update would make, writing nothing.

        No model is called, so no API key is needed.

        Args:
            source: What to compile: a Markdown, HTML, or PDF file or
                ``http(s)`` URL; a directory or quoted glob of them; an
                ``s3://``, ``gs://``, or ``az://`` prefix; or a SQLAlchemy
                database URL (``env:NAME`` reads it from the environment).
            bundle: Bundle directory.
            source_url: Canonical URL recorded for a local source.

        Returns:
            Pending changes (everything except unchanged concepts).
        """
        compiler = self.compiler(bundle, source_url=source_url)
        changes = compiler.plan(self.corpus(source, bundle), bundle)
        return [change for change in changes if change.verb != "unchanged"]

    @staticmethod
    def lint(bundle: PathLike, now: dt.datetime | None = None) -> Report:
        """Checks a bundle against OKF v0.3.

        Args:
            bundle: Bundle directory.
            now: Instant used to decide staleness; the current time if None.

        Returns:
            The findings; ``report.is_conformant`` is True without errors.

        Raises:
            NotADirectoryError: The bundle directory does not exist.
        """
        return Linter(Bundle(bundle), now).run()

    @staticmethod
    def status(bundle: PathLike, current_only: bool = False) -> list[ConceptStatus]:
        """Reports trust, freshness, lifecycle, and attestability per concept.

        Args:
            bundle: Bundle directory.
            current_only: Leave out deprecated and superseded concepts.

        Returns:
            One row per concept, sorted by id.

        Raises:
            NotADirectoryError: The bundle directory does not exist.
        """
        return Curator(bundle).status(current_only)

    @staticmethod
    def verify(bundle: PathLike, concept_id: str, by: str) -> Concept:
        """Records a verification event for a concept, at the current time.

        Args:
            bundle: Bundle directory.
            concept_id: Bundle-relative path without ``.md``.
            by: The verifying actor, such as ``human:ana``.

        Returns:
            The updated concept.

        Raises:
            BundleError: The actor is malformed or the concept does not exist.
        """
        return Curator(bundle).verify(concept_id, by)

    @staticmethod
    def deprecate(bundle: PathLike, concept_id: str, superseded_by: str | None = None) -> Concept:
        """Retires a concept without deleting it.

        Args:
            bundle: Bundle directory.
            concept_id: Bundle-relative path without ``.md``.
            superseded_by: The concept that replaces it, if any.

        Returns:
            The updated concept, with ``status: deprecated``.

        Raises:
            BundleError: The concept, or ``superseded_by``, is not in the bundle.
        """
        return Curator(bundle).deprecate(concept_id, superseded_by)

    @staticmethod
    def migrate(bundle: PathLike) -> list[str]:
        """Upgrades a knowledge 0.1 bundle to OKF v0.3.

        Args:
            bundle: Bundle directory.

        Returns:
            The bundle-relative paths that changed.
        """
        return Migrator(bundle).run()
