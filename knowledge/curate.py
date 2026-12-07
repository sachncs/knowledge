"""Human curation of a bundle: verify, deprecate, migrate, and inspect.

These operations change lifecycle and trust fields only. They never touch
a concept body or ``generated``, so a human verification stays current
until the content really changes (SPEC.md §5.2, §5.3).
"""

from __future__ import annotations

import datetime as dt
import os
from dataclasses import dataclass
from pathlib import Path

from ruamel.yaml.comments import CommentedMap

from knowledge.exceptions import BundleError
from knowledge.okf import (
    OKF_VERSION,
    Actor,
    Bundle,
    Concept,
    Document,
    Status,
    Timestamp,
)
from knowledge.okf.files import IndexFile, LogFile


def flow_event(by: str, at: dt.datetime) -> CommentedMap:
    """Returns a ``{ by, at }`` event in flow style."""
    event = CommentedMap({"by": by, "at": Timestamp.format(at)})
    event.fa.set_flow_style()
    return event


@dataclass(frozen=True)
class ConceptStatus:
    """What a consumer should know about one concept (SPEC.md §5, §10).

    Attributes:
        concept_id: Bundle path without ``.md``.
        type: Concept type.
        tier: Trust tier label.
        freshness: ``fresh``, ``stale``, ``malformed``, or ``unknown``.
        status: Lifecycle status as written (``stable`` when absent).
        current_id: The current concept: where ``superseded_by`` leads, or the
            concept itself; None when the chain ends in a deprecated concept,
            which has no current version (§5.4).
        attestable: Whether values may be shown as attested.
    """

    concept_id: str
    type: str
    tier: str
    freshness: str
    status: str
    current_id: str | None
    attestable: bool

    def as_dict(self) -> dict[str, object]:
        """Returns JSON-ready data."""
        return dict(self.__dict__)


class Curator:
    """Applies curation operations to one bundle."""

    def __init__(self, root: str | os.PathLike[str], now: dt.datetime | None = None) -> None:
        """Opens a bundle for curation.

        Args:
            root: The bundle root.
            now: The instant to record; defaults to the current time.
        """
        self.bundle = Bundle(root)
        self.now = (now or dt.datetime.now(dt.UTC)).replace(microsecond=0)

    def concept(self, concept_id: str) -> Concept:
        """Finds a concept or raises.

        Args:
            concept_id: Bundle path without ``.md``.

        Returns:
            The concept.

        Raises:
            BundleError: When no concept has that id.
        """
        found = self.bundle.concept(concept_id.removesuffix(".md").lstrip("/"))
        if found is None:
            raise BundleError(f"no concept {concept_id!r} in {self.bundle.root}")
        return found

    def verify(self, concept_id: str, actor: str) -> Concept:
        """Records that an actor confirmed a concept now (§5.2).

        Earlier events are kept as history (§5.3). Use ``human:<id>`` only
        when a person read the current content (§7).

        Args:
            concept_id: The concept.
            actor: Who confirmed it, for example ``"human:ana"``.

        Returns:
            The updated concept.

        Raises:
            BundleError: When the actor is not a §7 actor.
        """
        if not Actor(actor).is_well_formed:
            raise BundleError(f"{actor!r} is not an actor such as human:<id> (SPEC.md section 7)")
        concept = self.concept(concept_id)
        document = concept.document
        previous = document.get("verified")
        events = list(previous) if isinstance(previous, list) else ([previous] if previous else [])
        events.append(flow_event(actor, self.now))
        document.set("verified", events)
        concept.save()
        return concept

    def deprecate(self, concept_id: str, superseded_by: str | None = None) -> Concept:
        """Retires a concept without deleting it (§5.4).

        Args:
            concept_id: The concept.
            superseded_by: Path of the replacement, if any.

        Returns:
            The updated concept.

        Raises:
            BundleError: When the replacement is not a concept in the bundle.
        """
        concept = self.concept(concept_id)
        if superseded_by:
            target = self.bundle.resolve(concept.path, superseded_by, field=True)
            if target.kind not in ("found", "fallback"):
                raise BundleError(f"superseded_by {superseded_by!r} is not in the bundle")
        concept.document.set("status", Status.DEPRECATED.value)
        if superseded_by:
            concept.document.set("superseded_by", superseded_by)
        if concept.save():
            moved = f", superseded by {superseded_by}" if superseded_by else ""
            self.log(f"* **Deprecation**: [{concept.concept_id}]({concept.rel}){moved}")
            self.mark_in_index(concept)
        return concept

    def log(self, entry: str) -> None:
        """Adds an entry under today's date in the root ``log.md`` (§9)."""
        path = self.bundle.root / "log.md"
        text = path.read_text(encoding="utf-8") if path.is_file() else None
        path.write_text(LogFile.with_entries(text, self.now.date(), [entry]), encoding="utf-8")

    def mark_in_index(self, concept: Concept) -> None:
        """Marks a concept's entry in its directory index as deprecated."""
        index = concept.path.parent / "index.md"
        if not index.is_file():
            return
        text = index.read_text(encoding="utf-8")
        entry = f"[{concept.title}]({concept.path.name})"
        if entry in text:
            marked = f"[{concept.title} (deprecated)]({concept.path.name})"
            index.write_text(text.replace(entry, marked, 1), encoding="utf-8")

    def purge(self, concept_id: str) -> Path:
        """Deletes a concept file. Prefer :meth:`deprecate` (§5.4).

        Args:
            concept_id: The concept.

        Returns:
            The deleted path.
        """
        concept = self.concept(concept_id)
        concept.path.unlink()
        self.unlist(concept)
        self.log(f"* **Deletion**: {concept.rel}")
        return concept.path

    @staticmethod
    def unlist(concept: Concept) -> None:
        """Removes a deleted concept's entry from its directory index."""
        index = concept.path.parent / "index.md"
        if not index.is_file():
            return
        lines = index.read_text(encoding="utf-8").splitlines(keepends=True)
        target = f"]({concept.path.name})"
        kept = [line for line in lines if not (line.lstrip().startswith("*") and target in line)]
        if len(kept) != len(lines):
            index.write_text("".join(kept), encoding="utf-8")

    def status(self, current_only: bool = False) -> list[ConceptStatus]:
        """Reports trust, freshness, lifecycle, and attestability per concept.

        Args:
            current_only: Skip concepts that are not current (§5.4).

        Returns:
            One row per concept, sorted by id.
        """
        rows: list[ConceptStatus] = []
        for concept in sorted(self.bundle.concepts, key=lambda c: c.concept_id):
            if current_only and not concept.is_current:
                continue
            raw = concept.document.get("status")
            current = self.bundle.current(concept)
            rows.append(
                ConceptStatus(
                    concept_id=concept.concept_id,
                    type=concept.type,
                    tier=concept.trust_tier.label,
                    freshness=concept.freshness(self.now),
                    status=str(raw) if raw not in (None, "") else Status.STABLE.value,
                    current_id=current.concept_id if current.is_current else None,
                    attestable=concept.is_attestable,
                )
            )
        return rows


class Migrator:
    """Upgrades a bundle written by knowledge 0.1 (OKF v0.1) to OKF v0.3."""

    def __init__(self, root: str | os.PathLike[str]) -> None:
        """Opens the bundle.

        Args:
            root: The bundle root.
        """
        self.bundle = Bundle(root)

    def run(self) -> list[str]:
        """Applies the migration.

        * The root ``index.md`` gets ``okf_version: "0.3"``; its other keys
          are kept (§8.1).
        * Subdirectory ``index.md`` files lose their frontmatter, which
          v0.3 forbids (§8).
        * Concepts are left as they are: v0.1 ``type: concept`` files are
          valid v0.3 concepts, and unknown keys such as ``id`` must be kept
          (§4.1).

        Returns:
            Bundle-relative paths that changed.
        """
        changed: list[str] = []
        root_index = self.bundle.root_index
        if root_index is None:
            document = Document.new({"okf_version": OKF_VERSION}, "\n# Concepts\n")
            (self.bundle.root / "index.md").write_text(document.render(), encoding="utf-8")
            changed.append("index.md")
        elif root_index.document.is_readable:
            root_index.document.set("okf_version", OKF_VERSION)
            if root_index.save():
                changed.append(root_index.rel)
        for item in self.bundle.files:
            if isinstance(item, IndexFile) and item.document.has_frontmatter:
                item.path.write_text(item.document.body.lstrip("\n"), encoding="utf-8")
                changed.append(item.rel)
        return changed
