"""The kinds of file a bundle holds, each knowing how to check itself.

SPEC.md §3 sorts every file under a bundle root into one kind: a concept, an
Attested Computation (a concept with extra contract fields), a root or
subdirectory ``index.md``, a ``log.md``, a Markdown file that is not a
concept, or an asset. :meth:`BundleFile.load` picks the class; callers then
use the shared interface (:meth:`BundleFile.check`, :attr:`BundleFile.is_concept`)
without caring which kind they hold.
"""

from __future__ import annotations

import datetime as dt
import os
import re
import threading
from functools import cached_property
from pathlib import Path
from typing import TYPE_CHECKING, Any, override

from knowledge.okf.document import Document
from knowledge.okf.findings import FindingList
from knowledge.okf.markdown import Body
from knowledge.okf.values import (
    Actor,
    Status,
    Timestamp,
    TrustTier,
    Verification,
    as_list,
    has_keys,
    is_blank,
)

if TYPE_CHECKING:
    from knowledge.okf.bundle import Bundle

ATTESTED_COMPUTATION = "Attested Computation"
SPDX_PATTERN = re.compile(r"^[A-Za-z0-9.+-]+( (AND|OR|WITH) [A-Za-z0-9.+-]+)*$")
LOG_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def is_calendar_date(text: str) -> bool:
    """Whether text is a real ``YYYY-MM-DD`` date (§9)."""
    if not LOG_DATE.match(text):
        return False
    try:
        dt.date.fromisoformat(text)
    except ValueError:
        return False
    return True


KNOWN_KEYS = frozenset(
    {
        "type",
        "title",
        "description",
        "resource",
        "tags",
        "sources",
        "usage_window",
        "generated",
        "verified",
        "status",
        "superseded_by",
        "stale_after",
        "runtime",
        "parameters",
        "computation",
        "executor",
        "attester",
        "timestamp",
    }
)


#: Temporary files :func:`write_atomic` leaves only if killed mid-write.
LEFTOVER = re.compile(r"^\..+\.\d+\.\d+\.tmp$")


def remove_leftovers(root: Path) -> list[Path]:
    """Deletes temporary files a killed :func:`write_atomic` left behind.

    Args:
        root: The bundle directory.

    Returns:
        The files removed.
    """
    removed = []
    for path in root.rglob(".*.tmp"):
        if path.is_file() and LEFTOVER.match(path.name):
            path.unlink(missing_ok=True)
            removed.append(path)
    return removed


def write_atomic(path: Path, text: str) -> None:
    """Replaces a file's text so that a reader never sees it half-written.

    The text goes to a temporary file in the same directory, is flushed to
    disk, and is renamed over the target (an atomic step on POSIX and
    Windows). A process killed at any moment leaves the old file or the new
    one, never a truncated one.

    Args:
        path: The file to write; its directory must exist.
        text: The new content, written as UTF-8.
    """
    temporary = path.with_name(f".{path.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    try:
        with open(temporary, "w", encoding="utf-8", newline="") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    finally:
        if temporary.exists():
            temporary.unlink()


class BundleFile:
    """A file under a bundle root.

    Subclasses override :meth:`check` and the ``is_concept`` flag; the base
    class supplies location and the factory.
    """

    is_concept = False

    def __init__(self, bundle: Bundle, path: Path) -> None:
        """Creates a file record.

        Args:
            bundle: The bundle that holds the file.
            path: Absolute path of the file.
        """
        self.bundle = bundle
        self.path = path

    def __repr__(self) -> str:
        return f"{type(self).__name__}({self.rel!r})"

    @property
    def rel(self) -> str:
        """Bundle-relative POSIX path."""
        return self.path.relative_to(self.bundle.root).as_posix()

    def check(self, now: dt.datetime) -> FindingList:
        """Checks the file against the spec.

        Args:
            now: The instant used for staleness.

        Returns:
            Findings about this file. Empty for kinds with no rules.
        """
        del now
        return FindingList(self.rel)

    @staticmethod
    def load(bundle: Bundle, path: Path) -> BundleFile:
        """Reads a file and returns the class that matches its kind (§3).

        Args:
            bundle: The holding bundle.
            path: Absolute path under the bundle root.

        Returns:
            An instance of the matching subclass.
        """
        if path.suffix != ".md":
            return Asset(bundle, path)
        document = Document(path.read_text(encoding="utf-8"))
        if path.name == "index.md":
            if path.parent == bundle.root:
                return RootIndex(bundle, path, document)
            return IndexFile(bundle, path, document)
        if path.name == "log.md":
            return LogFile(bundle, path, document)
        concept_type = document.get("type") if document.is_readable else None
        if not isinstance(concept_type, str) or is_blank(concept_type):
            return NotAConcept(bundle, path, document)
        if concept_type == ATTESTED_COMPUTATION:
            return AttestedComputation(bundle, path, document)
        return Concept(bundle, path, document)


class Asset(BundleFile):
    """A non-Markdown file. It may be a link target; it is never a concept."""


class MarkdownFile(BundleFile):
    """A ``.md`` file with its parsed document."""

    def __init__(self, bundle: Bundle, path: Path, document: Document) -> None:
        """Creates a Markdown file record.

        Args:
            bundle: The holding bundle.
            path: Absolute path.
            document: The parsed content.
        """
        super().__init__(bundle, path)
        self.document = document

    def save(self) -> bool:
        """Writes the document back if it changed.

        Returns:
            Whether the file was written.
        """
        if not self.document.is_dirty:
            return False
        write_atomic(self.path, self.document.render())
        return True

    def check_frontmatter_parses(self, findings: FindingList) -> None:
        """Reports the two conformance failures any block can have (§4)."""
        state = self.document.state.value
        if state == "duplicate-key":
            findings.error(
                "E007",
                "OKF-4-no-duplicate-keys",
                f"frontmatter repeats a key: {self.document.problem} (section 4)",
                self.document.problem_line,
            )
        elif state not in ("ok", "absent"):
            findings.error(
                "E002",
                "OKF-4-yaml-1.2-mapping",
                f"frontmatter does not parse as a YAML mapping: {self.document.problem} "
                "(section 4)",
            )


class NotAConcept(MarkdownFile):
    """A ``.md`` file without frontmatter or without a ``type`` (§3.2)."""

    @override
    def check(self, now: dt.datetime) -> FindingList:
        findings = super().check(now)
        self.check_frontmatter_parses(findings)
        if not self.document.has_frontmatter:
            findings.warn(
                "W120",
                "OKF-3.2-warn-non-concept-md",
                "not a concept: the file has no frontmatter (section 3.2)",
            )
        elif self.document.is_readable:
            findings.warn(
                "W120",
                "OKF-3.2-warn-non-concept-md",
                "not a concept: the frontmatter has no non-empty type (section 3.2)",
            )
        return findings


class IndexFile(MarkdownFile):
    """An ``index.md`` below the bundle root. It has no frontmatter (§8)."""

    @override
    def check(self, now: dt.datetime) -> FindingList:
        findings = super().check(now)
        if self.document.has_frontmatter:
            findings.error(
                "E004",
                "OKF-8-subdir-index-no-frontmatter",
                "an index.md below the bundle root has no frontmatter (section 8)",
            )
        return findings


class RootIndex(MarkdownFile):
    """The bundle-root ``index.md``, which carries bundle metadata (§8.1)."""

    @property
    def okf_version(self) -> Any:
        """The declared ``okf_version``, or None."""
        return self.document.get("okf_version") if self.document.is_readable else None

    @override
    def check(self, now: dt.datetime) -> FindingList:
        findings = super().check(now)
        self.check_frontmatter_parses(findings)
        if not self.document.has_frontmatter:
            findings.warn(
                "W125",
                "OKF-8.1-declare-version",
                'give the root index.md frontmatter with okf_version: "0.3" (section 8.1)',
            )
            return findings
        if not self.document.is_readable:
            return findings
        version = self.okf_version
        if is_blank(version):
            findings.warn(
                "W125",
                "OKF-8.1-declare-version",
                'add okf_version: "0.3" to the root index.md (section 8.1)',
            )
        elif not isinstance(version, str):
            findings.warn(
                "W117",
                "OKF-4-quote-ambiguous-scalars",
                'quote okf_version as a string, for example "0.3" (section 8.1); '
                f"found {version!r}",
            )
        license_value = self.document.get("license")
        if (
            isinstance(license_value, str)
            and not SPDX_PATTERN.match(license_value)
            and self.bundle.resolve(self.path, license_value, field=True).kind == "missing"
        ):
            findings.warn(
                "W116",
                "OKF-6-resolve-both-forms",
                f"license {license_value!r} is not an SPDX expression or a file in the bundle "
                "(section 8.1)",
            )
        return findings


class LogFile(MarkdownFile):
    """A ``log.md`` history file (§9)."""

    @staticmethod
    def with_entries(text: str | None, day: dt.date, entries: list[str]) -> str:
        """Returns log text with entries added under a date heading.

        The heading for ``day`` is created when missing, before older dates,
        so the newest date stays first (§9). An entry already listed under
        that day is not added again, so writing the same entries twice (as
        a build resumed after a crash does) leaves one copy.

        Args:
            text: The current ``log.md`` text, or None when there is none.
            day: The date of the entries.
            entries: Markdown list items.

        Returns:
            The new text.
        """
        lines = text.splitlines() if text else ["# Update Log"]
        heading = f"## {day.isoformat()}"
        if heading in lines:
            position = lines.index(heading) + 1
            end = next(
                (i for i in range(position, len(lines)) if lines[i].startswith("## ")),
                len(lines),
            )
            listed = set(lines[position:end])
            fresh = [entry for entry in dict.fromkeys(entries) if entry not in listed]
            if not fresh:
                return "\n".join(lines) + "\n"
            lines[position:position] = fresh
        else:
            position = next(
                (i for i, line in enumerate(lines) if line.startswith("## ")), len(lines)
            )
            block = [heading, *entries, ""]
            if position == len(lines):
                block = ["", *block[:-1]]
            lines[position:position] = block
        return "\n".join(lines) + "\n"

    @override
    def check(self, now: dt.datetime) -> FindingList:
        findings = super().check(now)
        if self.document.has_frontmatter:
            findings.error("E006", "OKF-9-no-frontmatter", "log.md has no frontmatter (section 9)")
        dates: list[tuple[int, str]] = []
        offset = self.document.body_line
        for heading in Body(self.document.body).headings:
            if heading.level != 2:
                continue
            number = heading.line + offset
            if is_calendar_date(heading.text):
                dates.append((number, heading.text))
            else:
                findings.error(
                    "E005",
                    "OKF-9-date-headings",
                    f"a log.md date heading must be YYYY-MM-DD (section 9); found {heading.text!r}",
                    number,
                )
        for (_, newer), (number, older) in zip(dates, dates[1:], strict=False):
            if older > newer:
                findings.warn(
                    "W118",
                    "OKF-9-date-headings",
                    f"log.md puts the newest date first (section 9); {older} follows {newer}",
                    number,
                )
        return findings


class Concept(MarkdownFile):
    """A concept document (§4) with its provenance, trust, and lifecycle."""

    is_concept = True

    # -- identity ---------------------------------------------------------

    @property
    def concept_id(self) -> str:
        """The bundle-relative path without ``.md`` (§2)."""
        return self.rel[: -len(".md")]

    @property
    def type(self) -> str:
        """The ``type`` value."""
        return str(self.document.get("type"))

    @property
    def title(self) -> str:
        """The ``title``, or a title made from the filename."""
        title = self.document.get("title")
        if isinstance(title, str) and not is_blank(title):
            return title
        return self.path.stem.replace("-", " ").replace("_", " ").capitalize()

    @property
    def description(self) -> str:
        """The ``description``, or an empty string."""
        value = self.document.get("description")
        return value if isinstance(value, str) else ""

    @property
    def tags(self) -> list[str]:
        """Tags; a scalar is one tag, never split at commas (§11.2)."""
        return [str(tag) for tag in as_list(self.document.get("tags"))]

    @cached_property
    def body(self) -> Body:
        """The parsed Markdown body."""
        return Body(self.document.body)

    # -- trust (§5.2, §5.3) ------------------------------------------------

    @property
    def generated_at(self) -> dt.datetime | None:
        """The concept's ``generated.at`` time.

        In bundles declaring 0.2 or earlier (or nothing), the legacy v0.1
        ``timestamp`` stands in when ``generated`` is absent (§12.1).
        """
        generated = self.document.get("generated")
        if isinstance(generated, dict) and not is_blank(generated.get("by")):
            return Timestamp.parse(generated.get("at"))
        if is_blank(generated) and self.bundle.allows_root_fallback:
            return Timestamp.parse(self.document.get("timestamp"))
        return None

    @property
    def generated_by(self) -> Actor | None:
        """``generated.by``, or None."""
        generated = self.document.get("generated")
        if isinstance(generated, dict) and not is_blank(generated.get("by")):
            return Actor(str(generated["by"]))
        return None

    @property
    def verifications(self) -> list[Verification]:
        """Well-formed ``verified`` events; others are ignored (§5.2)."""
        events: list[Verification] = []
        for event in as_list(self.document.get("verified")):
            if not isinstance(event, dict):
                continue
            moment = Timestamp.parse(event.get("at"))
            if is_blank(event.get("by")) or moment is None:
                continue
            events.append(Verification(Actor(str(event["by"])), moment))
        return events

    @property
    def trust_tier(self) -> TrustTier:
        """The tier from current events only (§5.3)."""
        return Verification.tier_of(self.verifications, self.generated_at)

    # -- lifecycle (§5.4, §5.5) --------------------------------------------

    @property
    def status(self) -> Status:
        """The lifecycle status; absent is stable, unknown is OTHER."""
        return Status.read(self.document.get("status"))

    @property
    def is_current(self) -> bool:
        """Whether a filter to current knowledge keeps the concept."""
        return self.status in (Status.STABLE, Status.DRAFT)

    @property
    def superseded_by(self) -> str | None:
        """The replacement path, meaningful only when deprecated (§5.4)."""
        value = self.document.get("superseded_by")
        if self.status is not Status.DEPRECATED or not isinstance(value, str):
            return None
        return None if is_blank(value) else value

    def freshness(self, now: dt.datetime) -> str:
        """Classifies freshness from ``stale_after`` only (§5.5).

        Args:
            now: The current instant.

        Returns:
            ``"fresh"``, ``"stale"``, ``"malformed"`` (never fresh), or
            ``"unknown"`` when no review date is set.
        """
        value = self.document.get("stale_after")
        if is_blank(value):
            return "unknown"
        moment = Timestamp.parse(value)
        if moment is None:
            return "malformed"
        return "stale" if now >= moment else "fresh"

    @property
    def is_attestable(self) -> bool:
        """Whether values can be shown as attested. Plain concepts never are."""
        return False

    # -- provenance (§5.1) -------------------------------------------------

    @property
    def sources(self) -> list[dict[str, Any]]:
        """``sources`` entries that have a ``resource``; others are ignored."""
        return [
            entry
            for entry in as_list(self.document.get("sources"))
            if isinstance(entry, dict) and not is_blank(entry.get("resource"))
        ]

    # -- checks ------------------------------------------------------------

    @override
    def check(self, now: dt.datetime) -> FindingList:
        findings = super().check(now)
        self.check_strings(findings)
        self.check_tags(findings)
        self.check_lifecycle(findings)
        generated_at = self.check_generated(findings)
        self.check_verified(findings, generated_at)
        source_ids = self.check_sources(findings)
        self.check_stale_after(findings, now)
        resource = self.document.get("resource")
        if not is_blank(resource):
            self.check_path_field(findings, "resource", resource)
        self.check_body(findings, source_ids)
        self.check_extension_keys(findings)
        return findings

    def check_strings(self, findings: FindingList) -> None:
        """Warns about defined string keys that parsed as another type."""
        for key in ("type", "title", "description", "status"):
            value = self.document.get(key)
            if not is_blank(value) and not isinstance(value, str):
                findings.warn(
                    "W117",
                    "OKF-4-quote-ambiguous-scalars",
                    f"quote {key}: it parses as {type(value).__name__}, not a string (section 4)",
                    self.document.line_of(key),
                )

    def check_tags(self, findings: FindingList) -> None:
        """Warns about tags written as a scalar or another non-list shape."""
        tags = self.document.get("tags")
        line = self.document.line_of("tags")
        if isinstance(tags, str) and tags.strip():
            hint = f"; consumers read it as the single tag {tags!r}" if "," in tags else ""
            findings.warn(
                "W110",
                "OKF-11.2-single-item-list",
                f"write tags as a YAML list (sections 4.1 and 11.2){hint}",
                line,
            )
        elif tags is not None and not isinstance(tags, list | str):
            findings.warn(
                "W110",
                "OKF-11.2-single-item-list",
                "write tags as a YAML list of strings (section 4.1)",
                line,
            )

    def check_lifecycle(self, findings: FindingList) -> None:
        """Checks ``status`` vocabulary and ``superseded_by`` (§5.4)."""
        status = self.document.get("status")
        if self.status is Status.OTHER:
            findings.warn(
                "W105",
                "OKF-5.4-absent-status-stable",
                f"status is draft, stable, or deprecated; consumers treat {status!r} as not "
                "current (section 5.4)",
                self.document.line_of("status"),
            )
        superseded_by = self.document.get("superseded_by")
        if is_blank(superseded_by):
            return
        if status != "deprecated":
            findings.warn(
                "W123",
                "OKF-5.4-superseded-only-deprecated",
                "superseded_by has a meaning only with status: deprecated (section 5.4)",
                self.document.line_of("superseded_by"),
            )
        self.check_path_field(findings, "superseded_by", superseded_by)

    def check_generated(self, findings: FindingList) -> dt.datetime | None:
        """Checks ``generated`` and returns its parsed ``at``."""
        generated = self.document.get("generated")
        line = self.document.line_of("generated")
        if is_blank(generated):
            return None
        if not isinstance(generated, dict) or is_blank(generated.get("by")):
            findings.warn(
                "W102",
                "OKF-5.2-generated-by-required",
                "generated is a mapping with a by field (section 5.2)",
                line,
            )
            return None
        self.check_actor(findings, "generated.by", generated.get("by"), line)
        if is_blank(generated.get("at")):
            return None
        moment = self.check_timestamp(findings, "generated.at", generated.get("at"), line)
        if moment is not None and Timestamp.is_date_only(generated.get("at")):
            findings.warn(
                "W122",
                "OKF-5-datetime-for-trust",
                "write generated.at as a date-time, because consumers compare it with "
                "verified[].at (section 5)",
                line,
            )
        return moment

    def check_verified(self, findings: FindingList, generated_at: dt.datetime | None) -> None:
        """Checks each ``verified`` event and reports stale verifications."""
        line = self.document.line_of("verified")
        moments: list[dt.datetime] = []
        for index, event in enumerate(as_list(self.document.get("verified"))):
            field = f"verified[{index}]"
            if not has_keys(event, "by", "at"):
                findings.warn(
                    "W104",
                    "OKF-5.2-verified-needs-by-and-at",
                    f"{field} needs by and at; consumers ignore it (section 5.2)",
                    line,
                )
                continue
            self.check_actor(findings, f"{field}.by", event.get("by"), line)
            moment = self.check_timestamp(findings, f"{field}.at", event.get("at"), line)
            if moment is None:
                continue
            moments.append(moment)
            if Timestamp.is_date_only(event.get("at")):
                findings.warn(
                    "W122",
                    "OKF-5-datetime-for-trust",
                    f"write {field}.at as a date-time, because consumers compare it with "
                    "generated.at (section 5)",
                    line,
                )
        if moments and generated_at is not None and all(m < generated_at for m in moments):
            findings.info(
                "I204",
                "OKF-5.3-current-events-only",
                "no verification is current: each verified event is older than generated.at, "
                "so consumers read the concept as unverified (section 5.3)",
                line,
            )

    def check_sources(self, findings: FindingList) -> set[str]:
        """Checks ``sources`` and ``usage_window``; returns the source ids."""
        ids: set[str] = set()
        line = self.document.line_of("sources")
        shared_window = self.document.get("usage_window")
        if not is_blank(shared_window):
            self.check_window(findings, "usage_window", shared_window)
        for index, entry in enumerate(as_list(self.document.get("sources"))):
            field = f"sources[{index}]"
            if not has_keys(entry, "resource"):
                findings.warn(
                    "W106",
                    "OKF-5.1-source-needs-resource",
                    f"{field} needs a resource; consumers ignore it (section 5.1)",
                    line,
                )
                continue
            source_id = entry.get("id")
            if not is_blank(source_id):
                if str(source_id) in ids:
                    findings.warn(
                        "W107",
                        "OKF-5.1-source-id-when-cited",
                        f"{field}.id {str(source_id)!r} is not unique (section 5.1)",
                        line,
                    )
                ids.add(str(source_id))
            if not is_blank(entry.get("author")):
                self.check_actor(findings, f"{field}.author", entry.get("author"), line)
            if not is_blank(entry.get("last_modified")):
                self.check_timestamp(
                    findings, f"{field}.last_modified", entry.get("last_modified"), line
                )
            if not is_blank(entry.get("usage_window")):
                self.check_window(findings, f"{field}.usage_window", entry.get("usage_window"))
            if (
                not is_blank(entry.get("usage_count"))
                and is_blank(shared_window)
                and is_blank(entry.get("usage_window"))
            ):
                findings.warn(
                    "W109",
                    "OKF-5.1-source-needs-resource",
                    f"{field}.usage_count needs a usage_window that gives its period (section 5.1)",
                    line,
                )
            resource = entry.get("resource")
            if isinstance(resource, str) and not re.search(r"\s", resource):
                self.check_path_field(findings, f"{field}.resource", resource)
        return ids

    def check_window(self, findings: FindingList, field: str, window: Any) -> None:
        """Checks a ``{ from, to }`` usage window."""
        line = self.document.line_of(field.split(".")[0].split("[")[0])
        if not has_keys(window, "from", "to"):
            findings.warn(
                "W101",
                "OKF-5-accept-timestamp-forms",
                f"{field} is a {{ from, to }} mapping of timestamps (section 5.1)",
                line,
            )
            return
        self.check_timestamp(findings, f"{field}.from", window.get("from"), line)
        self.check_timestamp(findings, f"{field}.to", window.get("to"), line)

    def check_stale_after(self, findings: FindingList, now: dt.datetime) -> None:
        """Reports malformed or passed ``stale_after`` values (§5.5)."""
        state = self.freshness(now)
        line = self.document.line_of("stale_after")
        value = self.document.get("stale_after")
        if state == "malformed":
            findings.warn(
                "W101",
                "OKF-5.5-unparseable-not-fresh",
                "stale_after does not parse, so consumers never treat the concept as fresh "
                f"(section 5.5); found {value!r}",
                line,
            )
        elif state == "stale":
            findings.info(
                "I201",
                "OKF-5.5-stale-comparison",
                f"the concept is stale: stale_after {value} has passed (section 5.5)",
                line,
            )

    def check_body(self, findings: FindingList, source_ids: set[str]) -> None:
        """Checks footnote labels against sources and link targets (§5.1, §6.1)."""
        offset = self.document.body_line
        reported: set[str] = set()
        for label, line in self.body.footnote_labels:
            if label not in source_ids and label not in reported:
                reported.add(label)
                findings.warn(
                    "W108",
                    "OKF-4.2-footnote-attribution",
                    f"footnote [^{label}] has no sources entry with that id (section 5.1)",
                    offset + line,
                )
        for link in self.body.links:
            if link.target.startswith("#") or not link.target:
                continue
            if self.bundle.resolve(self.path, link.target, field=False).kind == "missing":
                findings.warn(
                    "W115",
                    "OKF-6.1-accept-broken-links",
                    f"link target {link.target!r} is not in the bundle (section 6.1)",
                    offset + link.line,
                )

    def check_extension_keys(self, findings: FindingList) -> None:
        """Notes extension keys that do not use the ``x-`` prefix (§4.1)."""
        unknown = sorted(
            str(key)
            for key in self.document.frontmatter
            if str(key) not in KNOWN_KEYS and not str(key).startswith("x-")
        )
        if unknown:
            findings.info(
                "I203",
                "OKF-4.1-extension-prefix",
                f"extension keys without the x- prefix: {', '.join(unknown)} (section 4.1)",
            )

    def check_actor(self, findings: FindingList, field: str, value: Any, line: int) -> None:
        """Warns when a value is not a §7 actor."""
        if not isinstance(value, str) or not Actor(value).is_well_formed:
            findings.warn(
                "W103",
                "OKF-7-actor-forms",
                f"{field} is an actor: <producer>/<version> or <scheme>:<id>, such as "
                f"human:<id> (section 7); found {value!r}",
                line,
            )

    def check_timestamp(
        self, findings: FindingList, field: str, value: Any, line: int
    ) -> dt.datetime | None:
        """Warns when a value is not a §5 timestamp; returns the parsed value."""
        moment = Timestamp.parse(value)
        if moment is None:
            findings.warn(
                "W101",
                "OKF-5-reject-offsetless-datetime",
                f"{field} is an RFC 3339 date-time with an offset, such as 2026-06-30T14:00:00Z, "
                f"or a date such as 2026-06-30 (section 5); found {value!r}",
                line,
            )
        return moment

    def check_path_field(self, findings: FindingList, field: str, value: Any) -> None:
        """Checks that a path field resolves (§6.2)."""
        if not isinstance(value, str):
            return
        line = self.document.line_of(field.split(".")[0].split("[")[0])
        resolution = self.bundle.resolve(self.path, value, field=True)
        if resolution.kind == "missing":
            findings.warn(
                "W116",
                "OKF-6-resolve-both-forms",
                f"{field} {value!r} does not resolve to a file in the bundle (section 6.2)",
                line,
            )
        elif resolution.kind == "fallback":
            findings.warn(
                "W119",
                "OKF-6.2-v02-root-fallback",
                f"{field} {value!r} resolves only from the bundle root, through the v0.2 "
                f"fallback; write it as /{value} (section 6.2)",
                line,
            )
        if " " in value and resolution.kind != "external":
            findings.warn(
                "K301",
                "OKF-6-percent-encoding",
                f"{field} {value!r} contains a space; percent-encode it as %20 (section 6)",
                line,
            )


class AttestedComputation(Concept):
    """A concept with a sanctioned computation contract (§10)."""

    @property
    def runtime(self) -> str | None:
        """The ``runtime``, or None."""
        value = self.document.get("runtime")
        return None if is_blank(value) else str(value)

    @property
    def computation(self) -> str | None:
        """The located computation text, or None when missing (§10.3)."""
        field = self.document.get("computation")
        if not is_blank(field):
            resolution = self.bundle.resolve(self.path, str(field), field=True)
            if resolution.kind in ("found", "fallback") and resolution.path is not None:
                return resolution.path.read_text(encoding="utf-8")
            return None
        fences = self.body.fences_in_section("Computation")
        return fences[0] if fences else None

    @property
    def is_attestable(self) -> bool:
        """Needs a runtime, an attester, and a locatable computation (§10.2)."""
        attester = self.document.get("attester")
        has_attester = isinstance(attester, dict) and not is_blank(attester.get("resource"))
        return self.runtime is not None and has_attester and self.computation is not None

    @override
    def check(self, now: dt.datetime) -> FindingList:
        findings = super().check(now)
        if self.runtime is None:
            findings.warn(
                "W111",
                "OKF-10.2-runtime-required",
                "an Attested Computation needs runtime (section 10.2)",
            )
        fences = self.body.fences_in_section("Computation")
        computation = self.document.get("computation")
        if not is_blank(computation):
            self.check_path_field(findings, "computation", computation)
            if fences:
                findings.warn(
                    "W112",
                    "OKF-10.3-locate-computation",
                    "with a computation field, do not also put a fenced block in the "
                    "Computation section (section 10.3)",
                )
        elif not fences:
            findings.warn(
                "W112",
                "OKF-10.3-locate-computation",
                "no computation: no computation field and no fenced block in a Computation "
                "section, so the concept is not attestable (section 10.3)",
            )
        elif len(fences) > 1:
            findings.warn(
                "W126",
                "OKF-10.3-locate-computation",
                "put exactly one fenced block in the Computation section; consumers use the "
                f"first of {len(fences)} (section 10.3)",
            )
        for index, entry in enumerate(as_list(self.document.get("parameters"))):
            if not has_keys(entry, "name", "type"):
                findings.warn(
                    "W113",
                    "OKF-10.2-runtime-required",
                    f"parameters[{index}] needs name and type (section 10.2)",
                )
        for key in ("executor", "attester"):
            value = self.document.get(key)
            if is_blank(value):
                continue
            if not isinstance(value, dict) or is_blank(value.get("resource")):
                findings.warn(
                    "W114",
                    "OKF-10.2-runtime-required",
                    f"{key} is a mapping with a resource field (section 10.2)",
                )
                continue
            if key == "executor" and not isinstance(value.get("receipt"), list):
                findings.warn(
                    "W114",
                    "OKF-10.2-runtime-required",
                    "executor.receipt lists the fields that a run returns (section 10.2)",
                )
            self.check_path_field(findings, f"{key}.resource", value.get("resource"))
        if is_blank(self.document.get("attester")):
            findings.info(
                "I205",
                "OKF-10.2-no-attested-without-runtime-attester",
                "without an attester, consumers cannot show values from this computation as "
                "attested (section 10.2)",
            )
        return findings
