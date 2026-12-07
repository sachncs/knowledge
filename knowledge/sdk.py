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

from knowledge.compiler import BuildResult, BundleMetadata, Change, Compiler, Outline, utc_now
from knowledge.curate import ConceptStatus, Curator, Migrator
from knowledge.extract import CachedExtractor, Extractor, LlmExtractor, VerbatimExtractor
from knowledge.okf import Bundle, Concept, Linter, Report
from knowledge.sources import Fetcher, Source
from knowledge.version import DEFAULT_MODEL

PathLike = str | os.PathLike[str]


class Knowledge:
    """Entry point for the SDK."""

    def __init__(
        self,
        model: str = DEFAULT_MODEL,
        offline: bool = False,
        depth: int = 2,
        workers: int = 4,
        review_every: dt.timedelta | None = None,
        fetcher: Fetcher | None = None,
        extractor: Extractor | None = None,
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
        """
        self.model = model
        self.offline = offline
        self.depth = depth
        self.workers = workers
        self.review_every = review_every
        self.fetcher = fetcher or Fetcher()
        self.extractor = extractor

    def compiler(
        self,
        bundle: PathLike,
        license: str | None = None,
        title: str | None = None,
        description: str | None = None,
        source_url: str | None = None,
        now: dt.datetime | None = None,
    ) -> Compiler:
        """Returns a compiler configured for one bundle."""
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

        Args:
            source: URL or file path.
            bundle: Bundle directory.
            license: SPDX license to add when the root index has none.
            title: Bundle title to add when absent.
            description: Bundle description to add when absent.
            source_url: Canonical URL to record for a local source.
            now: Instant to record, for reproducible builds.

        Returns:
            What changed.
        """
        compiler = self.compiler(bundle, license, title, description, source_url, now)
        return compiler.build(Source.open(self.fetcher.fetch(source)), bundle)

    update = build

    def check(self, source: str, bundle: PathLike, source_url: str | None = None) -> list[Change]:
        """Lists the changes an update would make, writing nothing.

        Args:
            source: URL or file path.
            bundle: Bundle directory.
            source_url: Canonical URL recorded for a local source.

        Returns:
            Pending changes (everything except unchanged concepts).
        """
        compiler = self.compiler(bundle, source_url=source_url)
        changes = compiler.plan(Source.open(self.fetcher.fetch(source)), bundle)
        return [change for change in changes if change.verb != "unchanged"]

    @staticmethod
    def lint(bundle: PathLike, now: dt.datetime | None = None) -> Report:
        """Checks a bundle against OKF v0.3."""
        return Linter(Bundle(bundle), now).run()

    @staticmethod
    def status(bundle: PathLike, current_only: bool = False) -> list[ConceptStatus]:
        """Reports trust, freshness, lifecycle, and attestability per concept."""
        return Curator(bundle).status(current_only)

    @staticmethod
    def verify(bundle: PathLike, concept_id: str, by: str) -> Concept:
        """Records a verification event for a concept."""
        return Curator(bundle).verify(concept_id, by)

    @staticmethod
    def deprecate(bundle: PathLike, concept_id: str, superseded_by: str | None = None) -> Concept:
        """Retires a concept without deleting it."""
        return Curator(bundle).deprecate(concept_id, superseded_by)

    @staticmethod
    def migrate(bundle: PathLike) -> list[str]:
        """Upgrades a knowledge 0.1 bundle to OKF v0.3."""
        return Migrator(bundle).run()
