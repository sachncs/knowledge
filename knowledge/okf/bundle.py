"""A knowledge bundle on disk: its files, its version, and path resolution."""

from __future__ import annotations

import os
import re
import urllib.parse
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path

from knowledge.okf.files import BundleFile, Concept, RootIndex

SCHEME = re.compile(r"^[a-zA-Z][a-zA-Z0-9+.-]*:")
SUPPORTED_VERSION = (0, 3)


@dataclass(frozen=True)
class Resolution:
    """Where a link target or path field points (SPEC.md §6).

    Attributes:
        kind: ``"external"`` (URL or outside the root), ``"found"``,
            ``"fallback"`` (found only through the v0.2 root fallback), or
            ``"missing"``.
        path: The resolved file for ``found`` and ``fallback``.
    """

    kind: str
    path: Path | None = None


class Bundle:
    """A directory tree of OKF files."""

    def __init__(self, root: str | os.PathLike[str]) -> None:
        """Opens a bundle.

        Args:
            root: The bundle root directory.

        Raises:
            NotADirectoryError: If ``root`` is not a directory.
        """
        self.root = Path(root).resolve()
        if not self.root.is_dir():
            raise NotADirectoryError(f"{root} is not a directory")

    def __repr__(self) -> str:
        return f"Bundle({str(self.root)!r})"

    # -- membership (§3.2) -------------------------------------------------

    def contains(self, path: Path) -> bool:
        """Whether a resolved path is inside the bundle root.

        Args:
            path: An absolute path.

        Returns:
            True when the path is the root or below it.
        """
        return path == self.root or self.root in path.parents

    def member_paths(self) -> list[Path]:
        """Files that belong to the bundle, sorted.

        Dot-paths are excluded and symbolic links that leave the root are
        not followed (§3.2).

        Returns:
            Absolute paths.
        """
        found: list[Path] = []
        for directory, folders, names in os.walk(self.root, followlinks=False):
            folders[:] = sorted(f for f in folders if not f.startswith("."))
            for name in sorted(names):
                if name.startswith("."):
                    continue
                path = Path(directory) / name
                if self.contains(path.resolve()):
                    found.append(path)
        return sorted(found)

    @cached_property
    def files(self) -> list[BundleFile]:
        """Every file, loaded as its kind."""
        return [BundleFile.load(self, path) for path in self.member_paths()]

    @property
    def concepts(self) -> list[Concept]:
        """Every concept file."""
        return [item for item in self.files if isinstance(item, Concept)]

    @property
    def root_index(self) -> RootIndex | None:
        """The bundle-root ``index.md``, if any."""
        for item in self.files:
            if isinstance(item, RootIndex):
                return item
        return None

    def concept(self, concept_id: str) -> Concept | None:
        """Finds a concept by id.

        Args:
            concept_id: Bundle-relative path without ``.md``.

        Returns:
            The concept, or None.
        """
        for item in self.concepts:
            if item.concept_id == concept_id:
                return item
        return None

    # -- version (§12) -----------------------------------------------------

    @property
    def okf_version(self) -> str | None:
        """The declared ``okf_version`` as text, or None."""
        index = self.root_index
        version = index.okf_version if index else None
        return None if version is None else str(version)

    @property
    def version_tuple(self) -> tuple[int, ...] | None:
        """The declared version as integers, or None when absent or unparseable."""
        if self.okf_version is None:
            return None
        try:
            return tuple(int(part) for part in self.okf_version.split("."))
        except ValueError:
            return None

    @property
    def allows_root_fallback(self) -> bool:
        """Whether pre-v0.3 fallbacks apply (§12.1).

        They are the v0.2 root fallback (§6.2) and the v0.1 ``timestamp``
        (Appendix B), and apply to bundles declaring 0.2 or earlier, or nothing.
        """
        declared = self.version_tuple
        return declared is None or declared <= (0, 2)

    # -- resolution (§6) ---------------------------------------------------

    def resolve(self, source: Path, target: str, field: bool) -> Resolution:
        """Resolves a link target or path field value.

        Args:
            source: Absolute path of the file that holds the value.
            target: The value as written.
            field: True for a path field (enables the v0.2 fallback).

        Returns:
            The resolution.
        """
        if SCHEME.match(target) or target.startswith("//"):
            return Resolution("external")
        clean = urllib.parse.unquote(target.split("#", 1)[0].split("?", 1)[0])
        if not clean:
            return Resolution("found", source)
        base = self.root if clean.startswith("/") else source.parent
        candidate = Path(os.path.normpath(base / clean.lstrip("/")))
        if not self.contains(candidate):
            return Resolution("external")
        if candidate.exists() and self.contains(candidate.resolve()):
            return Resolution("found", candidate)
        if field and self.allows_root_fallback and not clean.startswith("/"):
            alternative = Path(os.path.normpath(self.root / clean))
            if (
                self.contains(alternative)
                and alternative.exists()
                and self.contains(alternative.resolve())
            ):
                return Resolution("fallback", alternative)
        return Resolution("missing")

    def current(self, concept: Concept) -> Concept:
        """Follows ``superseded_by`` to the current concept (§5.4).

        Args:
            concept: Any concept in this bundle.

        Returns:
            The last concept in the chain; the input when it is current or
            the chain is broken or cyclic.
        """
        seen = {concept.concept_id}
        here = concept
        while here.superseded_by:
            resolution = self.resolve(here.path, here.superseded_by, field=True)
            if resolution.path is None:
                return here
            following = next((c for c in self.concepts if c.path == resolution.path), None)
            if following is None or following.concept_id in seen:
                return here
            seen.add(following.concept_id)
            here = following
        return here
