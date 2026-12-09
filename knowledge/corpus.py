"""Corpora: many source documents compiled into one bundle.

A :class:`Corpus` is an ordered set of documents, each with a *prefix*: the
bundle directory its concepts live under, made from its path relative to the
corpus root (``reports/2026/q3.pdf`` becomes ``reports/2026/q3``). A single
document is a corpus of one with an empty prefix, which compiles exactly as
before corpora existed.

The bundle keeps a :class:`Manifest` of what each document was when last
compiled (its bytes' digest, the reader, and the concepts it produced), so an
update can skip documents that did not change without parsing them, and can
recognise a document that was moved or renamed by its unchanged bytes.
"""

from __future__ import annotations

import glob
import json
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Any

from knowledge.database import is_database
from knowledge.exceptions import FetchError
from knowledge.isolate import DEFAULT_LIMITS
from knowledge.okf.files import write_atomic
from knowledge.sources import Fetcher, Source, slugify
from knowledge.stores import ObjectStore, is_store

SUPPORTED = frozenset({".md", ".markdown", ".html", ".htm", ".pdf"})
MANIFEST = Path(".knowledge") / "manifest.json"
MANIFEST_VERSION = 1
GLOB = frozenset("*?[")


@dataclass
class Member:
    """One document of a corpus.

    Its bytes are read on first use of :attr:`source`, so an update can skip
    an unchanged object in a store without downloading it.

    Attributes:
        prefix: Bundle directory for its concepts; empty for a lone source.
        relpath: Path relative to the corpus root, with ``/`` separators.
        load: Reads and opens the document.
        etag: The store's content tag, when the listing reports one.
        reader: The reader fingerprint its format will be read with, known
            without reading it.
    """

    prefix: str
    relpath: str
    load: Callable[[], Source] = field(repr=False)
    etag: str | None = None
    reader: str | None = None
    loaded: Source | None = field(default=None, repr=False, compare=False)

    @classmethod
    def of(cls, prefix: str, relpath: str, source: Source) -> Member:
        """A member for a document that is already open."""
        return cls(prefix, relpath, lambda: source, reader=source.reader, loaded=source)

    @property
    def source(self) -> Source:
        """The opened document, read on first use.

        Raises:
            FetchError: If it cannot be read.
        """
        if self.loaded is None:
            self.loaded = self.load()
        return self.loaded


@dataclass
class Corpus:
    """Documents compiled together into one bundle.

    Attributes:
        members: Documents in a stable order (sorted by relative path).
        title: A title for the whole corpus (the root directory's name).
        location: The directory, glob, or document it was opened from.
    """

    members: list[Member]
    title: str
    location: str

    @property
    def is_single(self) -> bool:
        """Whether this is one document compiled at the bundle root."""
        return len(self.members) == 1 and self.members[0].prefix == ""

    @classmethod
    def single(cls, source: Source) -> Corpus:
        """Wraps one document; its concepts go at the bundle root."""
        return cls(
            [Member.of("", Path(source.location).name, source)], source.title, source.location
        )

    @classmethod
    def open(
        cls,
        location: str,
        fetcher: Fetcher | None = None,
        storage_options: dict[str, Any] | None = None,
        sample: int = 0,
        ocr: Any = None,
        limits: Any = None,
    ) -> Corpus:
        """Opens a document, a directory of documents, or a glob.

        A directory includes every supported file below it (``.md``,
        ``.markdown``, ``.html``, ``.htm``, ``.pdf``), skipping hidden files
        and directories. A glob such as ``docs/**/*.pdf`` includes what it
        matches. An object store location (``s3://``, ``gs://``, ``az://``)
        includes the supported objects below it (see
        :mod:`knowledge.stores`). Anything else is a single document.

        Documents are read lazily; one that cannot be read surfaces as a
        :class:`FetchError` when compiled, not here.

        Args:
            location: A URL, file, directory, glob, or store location.
            fetcher: Reads the files; a default one when omitted.
            storage_options: Options for an object store's fsspec backend.
            sample: For a database, distinct values to read per column (0
                reads no row data).
            ocr: :class:`~knowledge.ocr.Ocr` settings for PDF pages with no
                text layer; None leaves such pages unread.
            limits: :class:`~knowledge.isolate.Limits` for reading each
                document: the PDF parse time and memory, and the database
                and store network timeouts. None uses the defaults.

        Returns:
            The corpus.

        Raises:
            FetchError: For a single document that cannot be read, or a
                directory or glob that matches no supported file.
        """
        fetcher = fetcher or Fetcher()
        if is_database(location):
            from knowledge.database import DatabaseSource

            timeout = limits.timeout if limits is not None else DEFAULT_LIMITS.timeout
            return cls.single(DatabaseSource.connect(location, sample, timeout))
        if is_store(location):
            timeout = limits.timeout if limits is not None else DEFAULT_LIMITS.timeout
            store = ObjectStore(
                location, storage_options, max_object_bytes=fetcher.max_bytes, timeout=timeout
            )
            return cls.from_store(store, ocr, limits)
        is_glob = any(char in location for char in GLOB) and "://" not in location
        if not is_glob and not Path(location).is_dir():
            return cls.single(Source.open(fetcher.fetch(location), ocr, limits))
        root = Path(location) if not is_glob else glob_root(location)
        paths = discover(location, is_glob)
        if not paths:
            raise FetchError(f"no supported documents in {location}", "empty")
        members: list[Member] = []
        used: set[str] = set()
        for path in paths:
            relpath = path.relative_to(root).as_posix()

            def load(path: Path = path) -> Source:
                return Source.open(fetcher.fetch(str(path)), ocr, limits)

            prefix = unique_prefix(relpath, used)
            members.append(Member(prefix, relpath, load, reader=reader_for(relpath, ocr)))
        return cls(members, corpus_title(root.resolve().name), location)

    @classmethod
    def from_store(cls, store: ObjectStore, ocr: Any = None, limits: Any = None) -> Corpus:
        """A corpus of the supported objects below a store location."""
        entries = store.entries(SUPPORTED)
        if not entries:
            raise FetchError(f"no supported documents in {store.location}", "empty")
        members: list[Member] = []
        used: set[str] = set()
        for entry in entries:

            def load(entry: Any = entry) -> Source:
                return Source.open(store.fetch(entry), ocr, limits)

            prefix = unique_prefix(entry.relpath, used)
            reader = reader_for(entry.relpath, ocr)
            members.append(Member(prefix, entry.relpath, load, entry.etag, reader))
        name = PurePosixPath(store.base).name or store.base
        return cls(members, corpus_title(name), store.location)


def corpus_title(name: str) -> str:
    """A title from a directory or bucket name."""
    title = name.replace("-", " ").replace("_", " ").strip() or "Corpus"
    return title[:1].upper() + title[1:]


def reader_for(relpath: str, ocr: Any = None) -> str | None:
    """The reader fingerprint a document's format will use, without reading it."""
    if PurePosixPath(relpath).suffix.lower() == ".pdf":
        from knowledge.pdf import reader_fingerprint

        try:
            return reader_fingerprint(ocr)
        except FetchError:
            return None
    return None


def glob_root(pattern: str) -> Path:
    """The directory part of a glob before its first wildcard."""
    parts: list[str] = []
    for part in Path(pattern).parts:
        if any(char in part for char in GLOB):
            break
        parts.append(part)
    return Path(*parts) if parts else Path(".")


def discover(location: str, is_glob: bool) -> list[Path]:
    """Supported, non-hidden files under a directory or matching a glob, sorted."""
    if is_glob:
        found = [Path(match) for match in glob.glob(location, recursive=True)]
        base = glob_root(location)
    else:
        base = Path(location)
        found = [path for path in base.rglob("*")]
    chosen = []
    for path in found:
        if not path.is_file() or path.suffix.lower() not in SUPPORTED:
            continue
        relative = path.relative_to(base) if path.is_relative_to(base) else path
        if any(part.startswith(".") for part in relative.parts):
            continue
        chosen.append(path)
    return sorted(chosen, key=lambda path: path.as_posix())


def unique_prefix(relpath: str, used: set[str]) -> str:
    """A bundle directory for a document, unique within the corpus.

    ``guide.md`` and ``guide.pdf`` would both be ``guide``; the second one
    gets its extension appended (``guide-pdf``).
    """
    path = Path(relpath)
    parts = [slugify(part) for part in path.with_suffix("").parts]
    prefix = "/".join(parts)
    if prefix in used:
        prefix = f"{prefix}-{path.suffix.lstrip('.').lower()}"
    number = 2
    candidate = prefix
    while candidate in used:
        candidate = f"{prefix}-{number}"
        number += 1
    used.add(candidate)
    return candidate


@dataclass
class Record:
    """What one document was when it was last compiled.

    Attributes:
        relpath: Its path relative to the corpus root.
        digest: SHA-256 of its bytes.
        reader: The reader fingerprint, for parsed formats.
        depth: The outline depth it was compiled with.
        concepts: The concept ids it produced.
        directories: Directory titles it contributed to the indexes.
        etag: The store's content tag when it was compiled, if any.
    """

    relpath: str
    digest: str
    reader: str | None
    depth: int
    concepts: list[str]
    directories: dict[str, str]
    etag: str | None = None

    def matches(self, member: Member, depth: int) -> bool:
        """Whether the document is what was compiled, read the same way.

        When the store reports content tags, equal tags decide without
        downloading the object; otherwise the bytes' digest decides.

        Raises:
            FetchError: If the document has to be read and cannot be.
        """
        if self.depth != depth or self.reader != member.reader:
            return False
        if member.etag is not None and self.etag is not None:
            return member.etag == self.etag
        return self.digest == member.source.digest


@dataclass
class Manifest:
    """The per-document records a corpus bundle keeps in ``.knowledge/``."""

    records: dict[str, Record] = field(default_factory=dict)

    @classmethod
    def load(cls, root: Path) -> Manifest:
        """Reads the manifest, or returns an empty one if it is missing or unreadable."""
        path = root / MANIFEST
        try:
            data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return cls()
        if data.get("version") != MANIFEST_VERSION:
            return cls()
        records: dict[str, Record] = {}
        for prefix, item in (data.get("documents") or {}).items():
            try:
                records[prefix] = Record(**item)
            except TypeError:
                continue
        return cls(records)

    def save(self, root: Path) -> bool:
        """Writes the manifest; returns whether the file changed."""
        path = root / MANIFEST
        documents = {
            prefix: {
                "relpath": record.relpath,
                "digest": record.digest,
                "reader": record.reader,
                "depth": record.depth,
                "concepts": record.concepts,
                "directories": dict(sorted(record.directories.items())),
                "etag": record.etag,
            }
            for prefix, record in sorted(self.records.items())
        }
        text = json.dumps({"version": MANIFEST_VERSION, "documents": documents}, indent=1) + "\n"
        if path.is_file() and path.read_text(encoding="utf-8") == text:
            return False
        path.parent.mkdir(parents=True, exist_ok=True)
        write_atomic(path, text)
        return True

    def renames(self, corpus: Corpus) -> dict[str, str]:
        """Maps a new document's prefix to the prefix it had before a move.

        A document counts as moved when a prefix in the manifest is no
        longer in the corpus, and a prefix that is new to the manifest has
        exactly the same bytes. Ambiguous matches (several candidates with
        the same bytes) are not treated as moves.
        """
        current = {member.prefix for member in corpus.members}
        gone: dict[str, list[str]] = {}
        for prefix, record in self.records.items():
            if prefix not in current:
                gone.setdefault(record.digest, []).append(prefix)
        moves: dict[str, str] = {}
        if not gone:
            return {}
        fresh = [member for member in corpus.members if member.prefix not in self.records]
        by_digest: dict[str, list[Member]] = {}
        for member in fresh:
            try:
                digest = member.source.digest
            except FetchError:
                continue
            by_digest.setdefault(digest, []).append(member)
        for digest, members in by_digest.items():
            old = gone.get(digest, [])
            if len(old) == 1 and len(members) == 1:
                moves[members[0].prefix] = old[0]
        return moves
