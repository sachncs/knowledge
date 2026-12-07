"""Compiles a source document into an OKF v0.3 bundle, and keeps it current.

The compiler never overwrites what it cannot regenerate safely:

* An :class:`Outline` gives every concept a stable id from its heading path.
* :meth:`Compiler.plan` compares the outline with the bundle on disk and
  returns one :class:`Change` per concept. Each change kind knows how to
  apply itself, so the merge policy is the set of change classes.
* Unchanged sections are not touched, so their files stay byte-identical.
* A concept whose body a person edited is reported as a :class:`Conflict`
  instead of being overwritten.
* A section that disappears is retired with ``status: deprecated`` (and
  ``superseded_by`` when it moved), never deleted (SPEC.md §5.4).
"""

from __future__ import annotations

import datetime as dt
import difflib
import hashlib
import os
import posixpath
import re
import urllib.parse
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, ClassVar

from ruamel.yaml.comments import CommentedMap

from knowledge.exceptions import BundleError
from knowledge.extract import Draft, Extractor, QuoteCheck, QuoteResult
from knowledge.okf import OKF_VERSION, Bundle, Concept, Document, Status, Timestamp
from knowledge.okf.files import RootIndex
from knowledge.okf.markdown import Body
from knowledge.sources import Section, Source, normalize_text, slugify

PROVENANCE = "x-knowledge-provenance"
MOVE_SIMILARITY = 0.9

Clock = Callable[[], dt.datetime]


def utc_now() -> dt.datetime:
    """Returns the current UTC time, truncated to seconds."""
    return dt.datetime.now(dt.UTC).replace(microsecond=0)


def body_digest(body: str) -> str:
    """Returns the SHA-256 of a concept body as written."""
    return hashlib.sha256(body.encode("utf-8")).hexdigest()


def flow(mapping: dict[str, Any]) -> CommentedMap:
    """Returns a mapping that YAML renders in flow style, like ``{ by, at }``."""
    result = CommentedMap(mapping)
    result.fa.set_flow_style()
    return result


@dataclass(frozen=True)
class Planned:
    """A concept the source implies.

    Attributes:
        concept_id: Bundle path without ``.md``.
        section: The section, with deeper subsections merged into its text.
    """

    concept_id: str
    section: Section

    @property
    def filename(self) -> str:
        """Bundle-relative file path."""
        return f"{self.concept_id}.md"


class Outline:
    """Maps sections to concept ids.

    Headings deeper than ``depth`` levels below the document root are merged
    into their ancestor as subheadings, so a rule with Definition / Pros /
    Cons / Decision subsections becomes one concept, not four fragments.
    """

    def __init__(self, depth: int = 2) -> None:
        """Configures the outline.

        Args:
            depth: Heading levels, below the document title, that become
                directories and concepts.
        """
        if depth < 1:
            raise ValueError("depth must be at least 1")
        self.depth = depth

    def plan(self, source: Source) -> tuple[list[Planned], dict[str, str]]:
        """Builds the concept plan for a source.

        Args:
            source: The source document.

        Returns:
            Planned concepts in document order, and a map from each
            directory path to the heading title it came from.
        """
        sections = source.sections()
        top_level = min((s.level for s in sections if s.level > 0), default=1)
        titled = sum(1 for s in sections if s.level == top_level)
        skip = 1 if titled == 1 else 0
        groups: list[tuple[tuple[str, ...], list[Section]]] = []
        for section in sections:
            relative = section.path[skip:]
            if not relative:
                continue
            key = relative[: self.depth]
            if groups and groups[-1][0] == key:
                groups[-1][1].append(section)
            else:
                groups.append((key, [section]))
        planned: list[Planned] = []
        directories: dict[str, str] = {}
        used: set[str] = set()
        for key, members in groups:
            merged = self.merge(members, len(key) + skip)
            if merged.is_empty:
                continue
            slugs = [slugify(part) for part in key]
            for index in range(1, len(slugs)):
                directories.setdefault("/".join(slugs[:index]), key[index - 1])
            concept_id = self.unique("/".join(slugs), used)
            used.add(concept_id)
            planned.append(Planned(concept_id, merged))
        return planned, directories

    @staticmethod
    def merge(members: list[Section], depth: int) -> Section:
        """Merges a section with its deeper descendants.

        Args:
            members: The head section followed by its descendants.
            depth: Path length of the head section.

        Returns:
            One section whose text includes the descendants as headings.
        """
        head = members[0]
        parts = [head.text] if len(head.path) == depth and head.text.strip() else []
        for member in members:
            if len(member.path) == depth:
                continue
            level = min(6, len(member.path) - depth + 1)
            parts.append(f"{'#' * level} {member.title}\n\n{member.text}".rstrip())
        path = head.path[:depth]
        inner = tuple(anchor for member in members[1:] for anchor in member.anchors)
        return Section(path, head.level, "\n\n".join(parts).strip(), head.anchors, inner)

    @staticmethod
    def unique(concept_id: str, used: set[str]) -> str:
        """Appends ``-2``, ``-3``... until the id is unused or not reserved."""
        candidate = concept_id
        number = 2
        reserved = ("index", "log")
        while candidate in used or candidate.rsplit("/", 1)[-1] in reserved:
            candidate = f"{concept_id}-{number}"
            number += 1
        return candidate


@dataclass
class Change:
    """One concept-level effect of compiling. Subclasses apply themselves.

    Attributes:
        concept_id: The affected concept.
    """

    concept_id: str

    verb: ClassVar[str] = "unchanged"
    log_word: ClassVar[str | None] = None

    @property
    def needs_draft(self) -> bool:
        """Whether applying needs an extractor call."""
        return False

    @property
    def is_change(self) -> bool:
        """Whether the bundle differs after applying."""
        return self.log_word is not None

    def describe(self) -> str:
        """One line for the CLI."""
        return f"{self.verb:<11} {self.concept_id}"

    def apply(self, compiler: Compiler, draft: Draft | None) -> None:
        """Writes the change to the bundle.

        Args:
            compiler: The compiler, which owns rendering and the bundle.
            draft: The extractor's draft when :attr:`needs_draft` is True.
        """
        del compiler, draft


@dataclass
class Unchanged(Change):
    """The section is the same; the file is left alone."""


@dataclass
class Added(Change):
    """A new section becomes a new concept."""

    planned: Planned | None = None
    verb = "added"
    log_word = "Creation"

    @property
    def needs_draft(self) -> bool:
        return True

    def apply(self, compiler: Compiler, draft: Draft | None) -> None:
        assert self.planned is not None and draft is not None
        compiler.write_new(self.planned, draft)


@dataclass
class Regenerated(Change):
    """The section changed and nobody edited the concept: rewrite it.

    Unknown keys, ``verified`` history, and lifecycle fields set by people
    are kept; only fields the compiler owns are replaced.
    """

    planned: Planned | None = None
    existing: Concept | None = None
    verb = "regenerated"
    log_word = "Update"

    @property
    def needs_draft(self) -> bool:
        return True

    def apply(self, compiler: Compiler, draft: Draft | None) -> None:
        assert self.planned is not None and self.existing is not None and draft is not None
        compiler.rewrite(self.existing, self.planned, draft)


@dataclass
class Conflict(Change):
    """The section changed and a person edited the concept: do not write."""

    existing: Concept | None = None
    reason: str = "edited by hand while the source changed"
    verb = "conflict"

    def describe(self) -> str:
        return f"{super().describe()} ({self.reason}; not overwritten)"


@dataclass
class Retired(Change):
    """The section is gone: deprecate the concept instead of deleting it."""

    existing: Concept | None = None
    superseded_by: str | None = None
    verb = "retired"
    log_word = "Deprecation"

    def describe(self) -> str:
        moved = f" -> {self.superseded_by}" if self.superseded_by else ""
        return f"{super().describe()}{moved}"

    def apply(self, compiler: Compiler, draft: Draft | None) -> None:
        del draft
        assert self.existing is not None
        compiler.retire(self.existing, self.superseded_by)


@dataclass
class BuildResult:
    """What a build or update did.

    Attributes:
        changes: One entry per concept considered.
        files_written: Bundle-relative paths written, sorted.
    """

    changes: list[Change] = field(default_factory=list)
    files_written: list[str] = field(default_factory=list)

    def count(self, kind: type[Change]) -> int:
        """Counts changes of one kind."""
        return sum(1 for change in self.changes if type(change) is kind)

    @property
    def conflicts(self) -> list[Change]:
        """Changes that were not applied because of hand edits."""
        return [change for change in self.changes if isinstance(change, Conflict)]

    @property
    def is_noop(self) -> bool:
        """Whether nothing changed."""
        return not self.files_written

    def summary(self) -> str:
        """One-line counts per change kind."""
        kinds = (Added, Regenerated, Retired, Conflict, Unchanged)
        return ", ".join(f"{self.count(kind)} {kind.verb}" for kind in kinds)


@dataclass
class BundleMetadata:
    """Bundle-root metadata to add when absent (never overwritten, §8.1)."""

    title: str | None = None
    description: str | None = None
    license: str | None = None


class Compiler:
    """Builds and updates a bundle from one source document."""

    def __init__(
        self,
        extractor: Extractor,
        outline: Outline | None = None,
        clock: Clock = utc_now,
        metadata: BundleMetadata | None = None,
        source_url: str | None = None,
        source_modified: dt.datetime | None = None,
        workers: int = 4,
        review_every: dt.timedelta | None = None,
    ) -> None:
        """Configures compilation.

        Args:
            extractor: Produces concept drafts.
            outline: Maps sections to concept ids. Defaults to depth 2.
            clock: Returns "now"; injected so builds are reproducible.
            metadata: Root index metadata to add when absent.
            source_url: Canonical URL to record as the source resource.
            source_modified: When the source last changed, if known.
            workers: Concurrent extractor calls.
            review_every: Review policy. When set, each concept written gets
                ``stale_after = generated.at + review_every``. When None the
                compiler never writes ``stale_after`` (SPEC.md section 5.5:
                do not invent one) and keeps any value a person set.
        """
        self.extractor = extractor
        self.review_every = review_every
        self.outline = outline or Outline()
        self.clock = clock
        self.metadata = metadata or BundleMetadata()
        self.source_url = source_url
        self.source_modified = source_modified
        self.workers = max(1, workers)
        self.now = clock()
        self.root = Path()
        self.source: Source | None = None
        self.directories: dict[str, str] = {}
        self.order: list[str] = []
        self.anchors: dict[str, str] = {}
        self.written: set[str] = set()

    # -- planning ----------------------------------------------------------

    def plan(self, source: Source, root: str | os.PathLike[str]) -> list[Change]:
        """Compares the source outline with the bundle on disk.

        Args:
            source: The source document.
            root: The bundle directory (it may not exist yet).

        Returns:
            One change per planned or previously compiled concept.
        """
        self.source = source
        self.root = Path(root)
        planned, self.directories = self.outline.plan(source)
        self.order = [item.concept_id for item in planned]
        self.anchors = {
            anchor: item.concept_id
            for item in reversed(planned)
            for anchor in (*item.section.inner_anchors, *item.section.anchors)
        }
        existing = self.compiled_concepts()
        changes: list[Change] = []
        added: list[Added] = []
        for item in planned:
            concept = existing.pop(item.concept_id, None)
            if concept is None and (self.root / item.filename).exists():
                changes.append(Conflict(item.concept_id, reason="a file this tool did not write"))
            elif concept is None:
                change = Added(item.concept_id, planned=item)
                added.append(change)
                changes.append(change)
            else:
                changes.append(self.compare(item, concept))
        for concept_id, concept in sorted(existing.items()):
            if concept.status is Status.DEPRECATED:
                changes.append(Unchanged(concept_id))
                continue
            changes.append(Retired(concept_id, existing=concept, superseded_by=None))
        self.detect_moves(changes, added)
        return changes

    def compiled_concepts(self) -> dict[str, Concept]:
        """Concepts on disk that this compiler wrote (they carry provenance)."""
        if not self.root.is_dir():
            return {}
        bundle = Bundle(self.root)
        return {
            concept.concept_id: concept
            for concept in bundle.concepts
            if isinstance(concept.document.get(PROVENANCE), dict)
        }

    def compare(self, item: Planned, concept: Concept) -> Change:
        """Decides what to do with a concept that is still in the source."""
        provenance = concept.document.get(PROVENANCE)
        links = self.links_digest(item)
        same_source = (
            provenance.get("digest") == item.section.digest
            and provenance.get("links", links) == links
        )
        edited = provenance.get("body") != self.owned_digest(concept.document)
        if provenance.get("retired"):
            return Regenerated(item.concept_id, planned=item, existing=concept)
        if same_source:
            return Unchanged(item.concept_id)
        if edited:
            return Conflict(item.concept_id, existing=concept)
        return Regenerated(item.concept_id, planned=item, existing=concept)

    def detect_moves(self, changes: list[Change], added: list[Added]) -> None:
        """Links a retired concept to a new one with near-identical text."""
        for change in changes:
            if not isinstance(change, Retired) or change.existing is None:
                continue
            provenance = change.existing.document.get(PROVENANCE)
            old_digest = provenance.get("text") if isinstance(provenance, dict) else None
            old_text = self.source_text_of(change.existing.document.body)
            for candidate in added:
                assert candidate.planned is not None
                section = candidate.planned.section
                if old_digest is not None and old_digest == self.text_digest(section):
                    change.superseded_by = f"/{candidate.planned.filename}"
                    break
                ratio = difflib.SequenceMatcher(
                    None, old_text, normalize_text(section.text), autojunk=False
                ).quick_ratio()
                if ratio >= MOVE_SIMILARITY:
                    change.superseded_by = f"/{candidate.planned.filename}"
                    break

    def source_text_of(self, body: str) -> str:
        """A concept body without the footnote this compiler adds, normalized."""
        label = f"[^{self.source_id}]"
        lines = [line for line in body.splitlines() if not line.startswith(f"{label}:")]
        return normalize_text("\n".join(lines).replace(label, ""))

    @staticmethod
    def text_digest(section: Section) -> str:
        """Digest of a section's text alone, which survives a rename or move."""
        return body_digest(normalize_text(section.text))

    def links_digest(self, item: Planned) -> str:
        """Digest of where the section's fragment links point in the bundle.

        A heading anchor added elsewhere can change a link in a section whose
        own text did not change; this digest makes that a change.
        """
        targets = sorted({link.target for link in Body(item.section.text).links})
        pairs = [
            f"{target}>{self.rewrite_link(target, item.concept_id)}"
            for target in targets
            if target.startswith("#")
        ]
        return body_digest("\n".join(pairs))

    # -- applying ----------------------------------------------------------

    def apply(self, changes: list[Change]) -> BuildResult:
        """Applies a plan, then regenerates indexes and the log.

        Args:
            changes: The output of :meth:`plan`.

        Returns:
            What was written.
        """
        if self.source is None:
            raise BundleError("plan() must run before apply()")
        self.root.mkdir(parents=True, exist_ok=True)
        drafts = self.draft_all(changes)
        for change in changes:
            change.apply(self, drafts.get(change.concept_id))
        self.write_indexes()
        self.write_log(changes)
        return BuildResult(changes, sorted(self.written))

    def draft_all(self, changes: list[Change]) -> dict[str, Draft]:
        """Calls the extractor for every change that needs a draft."""
        jobs = [
            change.planned
            for change in changes
            if change.needs_draft and isinstance(change, Added | Regenerated)
        ]
        title = self.source.title if self.source else ""
        with ThreadPoolExecutor(max_workers=self.workers) as pool:
            drafts = list(
                pool.map(lambda p: self.extractor.extract(p.section, title), filter(None, jobs))
            )
        return {p.concept_id: d for p, d in zip(filter(None, jobs), drafts, strict=True)}

    def build(self, source: Source, root: str | os.PathLike[str]) -> BuildResult:
        """Plans and applies in one step.

        Args:
            source: The source document.
            root: The bundle directory.

        Returns:
            What was written.
        """
        return self.apply(self.plan(source, root))

    # -- concept rendering -------------------------------------------------

    @property
    def source_id(self) -> str:
        """The ``sources[].id`` and footnote label for the source."""
        return slugify(self.source.title)[:32] if self.source else "source"

    def source_entry(self, planned: Planned) -> CommentedMap:
        """The ``sources`` entry for a planned concept."""
        assert self.source is not None
        section = planned.section
        location = self.source_url or self.portable_location(planned.filename)
        resource = f"{location}#{section.anchor}" if section.anchor else location
        entry = CommentedMap()
        entry["id"] = self.source_id
        entry["resource"] = resource
        entry["title"] = f"{self.source.title}: {section.title}"
        modified = self.source_modified or (
            self.source.fetched.last_modified
            if self.source_url is None and "://" in location
            else None
        )
        if modified is not None:
            entry["last_modified"] = Timestamp.format(modified)
        return entry

    def portable_location(self, filename: str) -> str:
        """The source location; for a local file, relative to the concept (§6).

        Args:
            filename: Bundle-relative path of the concept that cites it.
        """
        assert self.source is not None
        location = self.source.location
        if "://" in location:
            return location
        directory = (self.root / filename).parent.resolve()
        relative = os.path.relpath(Path(location).resolve(), directory)
        return Path(relative).as_posix()

    @property
    def link_base(self) -> str | None:
        """Absolute URL that relative source links resolve against."""
        if self.source_url:
            return self.source_url
        if self.source and "://" in self.source.location:
            return self.source.location
        return None

    def rewrite_link(self, target: str, concept_id: str) -> str:
        """Maps a source link to its place in the bundle (§6).

        Fragment links to a heading that became a concept turn into relative
        concept links, which adds the edge to the bundle graph (§6.4). Other
        relative links become absolute URLs against the source.

        Args:
            target: Link target as written in the source.
            concept_id: The concept the link appears in.

        Returns:
            The target to write.
        """
        if target.startswith("#") and target[1:] in self.anchors:
            destination = self.anchors[target[1:]]
            if destination == concept_id:
                return target
            here = posixpath.dirname(concept_id) or "."
            return posixpath.relpath(f"{destination}.md", here)
        if re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*:", target) or target.startswith("/"):
            return target
        base = self.link_base
        if base:
            return urllib.parse.urljoin(base, target)
        if self.source is None:
            return target
        relative_target, _, fragment = target.partition("#")
        local = Path(self.source.location).resolve().parent / relative_target
        folder = (self.root / f"{concept_id}.md").parent.resolve()
        relative = Path(os.path.relpath(local, folder)).as_posix()
        return f"{relative}#{fragment}" if fragment else relative

    def rewrite_links(self, body: str, concept_id: str) -> str:
        """Rewrites every Markdown link target in a body."""
        targets = sorted({link.target for link in Body(body).links}, key=len, reverse=True)
        for target in targets:
            replacement = self.rewrite_link(target, concept_id)
            if replacement == target:
                continue
            escaped = re.escape(target)
            body = re.sub(rf"\]\({escaped}(?=[\s)])", "](" + replacement.replace("\\", r"\\"), body)
            body = re.sub(
                rf"^(\s*\[[^\]]+\]:\s*){escaped}\s*$",
                r"\g<1>" + replacement.replace("\\", r"\\"),
                body,
                flags=re.MULTILINE,
            )
        return body

    def render_body(self, draft: Draft, planned: Planned) -> str:
        """Rewrites links and adds the per-claim footnote (§5.1) to a body."""
        section = planned.section
        label = f"[^{self.source_id}]"
        body = self.rewrite_links(draft.body.rstrip("\n"), planned.concept_id)
        if label not in body:
            blocks = body.split("\n\n")
            for index, block in enumerate(blocks):
                first = block.lstrip()
                if first and not first.startswith(("#", "```", "|", "    ", "<")):
                    blocks[index] = block.rstrip() + label
                    break
            else:
                blocks.append(f"Source.{label}")
            body = "\n\n".join(blocks)
        assert self.source is not None
        return f'\n{body}\n\n{label}: {self.source.title}, section "{section.title}"\n'

    def owned_digest(self, document: Document) -> str:
        """Digest of the fields a person might edit: title, description, body."""
        material = "\x1f".join(
            [str(document.get("title", "")), str(document.get("description", "")), document.body]
        )
        return body_digest(material)

    def verification(self, result: QuoteResult) -> CommentedMap | None:
        """A quote-check event when every quote was found, else None."""
        if not result.passed:
            return None
        return flow({"by": QuoteCheck.actor, "at": Timestamp.format(self.now)})

    def provenance(self, planned: Planned, document: Document, result: QuoteResult) -> CommentedMap:
        """The ``x-knowledge-provenance`` mapping."""
        data = CommentedMap()
        data["section"] = list(planned.section.path)
        data["digest"] = planned.section.digest
        data["text"] = self.text_digest(planned.section)
        data["links"] = self.links_digest(planned)
        data["body"] = self.owned_digest(document)
        data["extractor"] = self.extractor.fingerprint
        data["quotes"] = flow({"found": len(result.found), "missing": len(result.missing)})
        return data

    def fill(self, document: Document, planned: Planned, draft: Draft) -> None:
        """Sets every field the compiler owns on a document."""
        result = QuoteCheck.run(draft, planned.section)
        document.body = self.render_body(draft, planned)
        document.set("type", draft.type)
        document.set("title", planned.section.title)
        document.set("description", draft.description)
        document.set("tags", draft.tags)
        document.set(
            "generated", flow({"by": self.extractor.actor, "at": Timestamp.format(self.now)})
        )
        history = [
            dict(event) for event in document.get("verified") or [] if isinstance(event, dict)
        ]
        event = self.verification(result)
        events = history + ([event] if event is not None else [])
        if events:
            document.set("verified", [flow(item) for item in events])
        else:
            document.remove("verified")
        document.set("sources", [self.source_entry(planned)])
        if self.review_every is not None:
            document.set("stale_after", Timestamp.format(self.now + self.review_every))
        document.set(PROVENANCE, self.provenance(planned, document, result))

    def write_new(self, planned: Planned, draft: Draft) -> None:
        """Writes a new concept file."""
        document = Document.new({}, "")
        self.fill(document, planned, draft)
        self.save(planned.filename, document)

    def rewrite(self, existing: Concept, planned: Planned, draft: Draft) -> None:
        """Regenerates an existing concept, keeping keys it does not own."""
        document = existing.document
        provenance = document.get(PROVENANCE)
        if isinstance(provenance, dict) and provenance.get("retired"):
            document.remove("status")
            document.remove("superseded_by")
        self.fill(document, planned, draft)
        self.save(planned.filename, document)

    def retire(self, existing: Concept, superseded_by: str | None) -> None:
        """Deprecates a concept whose section is gone (§5.4)."""
        document = existing.document
        document.set("status", "deprecated")
        provenance = document.get(PROVENANCE)
        if isinstance(provenance, dict):
            marked = CommentedMap(provenance)
            marked["retired"] = True
            document.set(PROVENANCE, marked)
        if superseded_by:
            document.set("superseded_by", superseded_by)
        self.save(existing.rel, document)

    def save(self, relative: str, document: Document) -> None:
        """Writes a document if its text changed."""
        target = self.root / relative
        text = document.render()
        if target.is_file() and target.read_text(encoding="utf-8") == text:
            return
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
        self.written.add(relative)

    # -- indexes and log (§8, §9) ------------------------------------------

    def write_indexes(self) -> None:
        """Regenerates every ``index.md``, keeping root frontmatter (§8.1)."""
        bundle = Bundle(self.root)
        rank = {concept_id: position for position, concept_id in enumerate(self.order)}
        by_directory: dict[str, list[Concept]] = {}
        for concept in bundle.concepts:
            by_directory.setdefault(self.parent_of(concept.concept_id), []).append(concept)
        directories = {""} | set(self.directories)
        for directory in list(by_directory):
            while directory:
                directories.add(directory)
                directory = self.parent_of(directory)

        def first_rank(directory: str) -> int:
            prefix = directory + "/"
            return min((rank[c] for c in rank if c.startswith(prefix)), default=1 << 30)

        for directory in sorted(directories):
            members = sorted(
                by_directory.get(directory, []),
                key=lambda c: (
                    c.status is Status.DEPRECATED,
                    rank.get(c.concept_id, 1 << 30),
                    c.concept_id,
                ),
            )
            children = sorted(
                (d for d in directories if d and self.parent_of(d) == directory),
                key=lambda d: (first_rank(d), d),
            )
            body = self.index_body(directory, members, children)
            if directory == "":
                self.write_root_index(bundle.root_index, body)
            else:
                self.save(f"{directory}/index.md", Document(body))

    @staticmethod
    def parent_of(directory: str) -> str:
        """The parent directory path ("" for the root)."""
        return directory.rsplit("/", 1)[0] if "/" in directory else ""

    def directory_title(self, directory: str) -> str:
        """Display title for a directory."""
        if directory in self.directories:
            return Section((self.directories[directory],), 1, "").title
        return directory.rsplit("/", 1)[-1].replace("-", " ").capitalize()

    def index_body(self, directory: str, members: list[Concept], children: list[str]) -> str:
        """Renders an index body with concept and subdirectory entries."""
        heading = self.directory_title(directory) if directory else "Concepts"
        lines = [f"# {heading}", ""]
        base = f"{directory}/" if directory else ""
        for concept in members:
            name = concept.rel[len(base) :]
            suffix = " (deprecated)" if concept.status is Status.DEPRECATED else ""
            description = f" - {concept.description}" if concept.description else ""
            lines.append(f"* [{concept.title}{suffix}]({name}){description}")
        if children:
            lines += ["", "# Sections", ""]
            for child in children:
                name = child[len(base) :]
                lines.append(f"* [{self.directory_title(child)}]({name}/)")
        return "\n".join(lines) + "\n"

    def write_root_index(self, existing: RootIndex | None, body: str) -> None:
        """Writes the root index, adding only missing metadata keys."""
        document = existing.document if existing else Document.new({}, "")
        if existing and not document.is_readable:
            raise BundleError("the root index.md frontmatter does not parse; fix it first")
        assert self.source is not None
        defaults = {
            "okf_version": OKF_VERSION,
            "title": self.metadata.title or self.source.title,
            "description": self.metadata.description,
            "license": self.metadata.license,
        }
        for key, value in defaults.items():
            if value and key not in document.frontmatter:
                document.set(key, value)
        document.body = "\n" + body
        self.save("index.md", document)

    def write_log(self, changes: list[Change]) -> None:
        """Adds today's entries to the root ``log.md`` (§9)."""
        entries = [
            f"* **{change.log_word}**: {change.verb} [{change.concept_id}]({change.concept_id}.md)"
            for change in changes
            if change.is_change
        ]
        if not entries:
            return
        path = self.root / "log.md"
        today = self.now.date().isoformat()
        lines = (
            path.read_text(encoding="utf-8").splitlines() if path.is_file() else ["# Update Log"]
        )
        heading = f"## {today}"
        if heading in lines:
            position = lines.index(heading) + 1
            lines[position:position] = entries
        else:
            position = next(
                (i for i, line in enumerate(lines) if line.startswith("## ")), len(lines)
            )
            block = [heading, *entries, ""]
            if position == len(lines):
                block = ["", *block[:-1]]
            lines[position:position] = block
        self.save("log.md", Document("\n".join(lines) + "\n"))
