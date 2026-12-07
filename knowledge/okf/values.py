"""Value types shared by every OKF frontmatter family.

OKF values arrive in loose shapes: a list may be a single item, a timestamp
may be a quoted string or a native YAML date, and any value may be null.
SPEC.md §11.2 tells consumers how to read them. The helpers here apply those
rules once so the rest of the package reads clean values.
"""

from __future__ import annotations

import datetime as dt
import enum
import re
from typing import Any

DATE_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")
DATETIME_PATTERN = re.compile(
    r"^\d{4}-\d{2}-\d{2}[Tt]\d{2}:\d{2}:\d{2}(\.\d+)?([Zz]|[+-]\d{2}:\d{2})$"
)
ACTOR_PATTERN = re.compile(r"^([^\s/:]+/\S+|[A-Za-z][A-Za-z0-9+.-]*:\S+)$")


def is_blank(value: Any) -> bool:
    """Returns whether a value counts as absent (SPEC.md §11.2 rule 1).

    Args:
        value: Any frontmatter value.

    Returns:
        True for None, an empty or whitespace-only string, or an empty list.
    """
    if value is None:
        return True
    if isinstance(value, str):
        return not value.strip()
    return isinstance(value, list) and not value


def has_keys(entry: Any, *keys: str) -> bool:
    """Returns whether a value is a mapping with every key present and non-blank.

    Args:
        entry: A frontmatter value.
        *keys: Required keys.

    Returns:
        True when ``entry`` is a dict and no listed key is blank.
    """
    return isinstance(entry, dict) and not any(is_blank(entry.get(key)) for key in keys)


def as_list(value: Any) -> list[Any]:
    """Reads a list field, accepting one item as a one-item list (§11.2 rule 2).

    A scalar is never split at commas: ``tags: a, b`` is the single tag
    ``"a, b"``.

    Args:
        value: A frontmatter value that the spec defines as a list.

    Returns:
        A new list. Empty when the value is blank.
    """
    if is_blank(value):
        return []
    if isinstance(value, list):
        return list(value)
    return [value]


class Timestamp:
    """Parses the two RFC 3339 forms that SPEC.md §5 allows.

    A date-time needs an offset. A date alone means the start of that day in
    UTC. Native YAML dates and datetimes are accepted as well (§5), but a
    native datetime without a timezone is rejected like its string form.
    """

    @staticmethod
    def parse(value: Any) -> dt.datetime | None:
        """Parses a timestamp value.

        Args:
            value: A string, ``datetime.date``, or ``datetime.datetime``.

        Returns:
            An aware datetime, or None when the value is not a valid
            timestamp.
        """
        if isinstance(value, dt.datetime):
            return value if value.tzinfo is not None else None
        if isinstance(value, dt.date):
            return dt.datetime(value.year, value.month, value.day, tzinfo=dt.UTC)
        if not isinstance(value, str):
            return None
        text = value.strip()
        try:
            if DATE_PATTERN.match(text):
                return dt.datetime.fromisoformat(text + "T00:00:00+00:00")
            if DATETIME_PATTERN.match(text):
                return dt.datetime.fromisoformat(text.upper().replace("Z", "+00:00"))
        except ValueError:
            return None
        return None

    @staticmethod
    def is_date_only(value: Any) -> bool:
        """Returns whether a value uses the date-only form.

        Args:
            value: A timestamp value as written in frontmatter.

        Returns:
            True for ``"2026-06-30"`` or a native ``datetime.date``.
        """
        if isinstance(value, dt.datetime):
            return False
        if isinstance(value, dt.date):
            return True
        return isinstance(value, str) and bool(DATE_PATTERN.match(value.strip()))

    @staticmethod
    def format(moment: dt.datetime) -> str:
        """Formats an aware datetime as a UTC RFC 3339 string.

        Args:
            moment: An aware datetime.

        Returns:
            A string such as ``"2026-06-30T14:00:00Z"``.
        """
        utc = moment.astimezone(dt.UTC).replace(microsecond=0)
        return utc.strftime("%Y-%m-%dT%H:%M:%SZ")


class Actor:
    """An identity in ``generated.by``, ``verified[].by``, or ``sources[].author``.

    SPEC.md §7 defines two forms: ``<producer>/<version>`` for tools and
    ``<scheme>:<id>`` for everything else. Only the ``human:`` scheme earns
    the human-reviewed trust tier.
    """

    def __init__(self, text: str) -> None:
        """Wraps an actor string.

        Args:
            text: The actor as written, for example ``"human:jsmith"``.
        """
        self.text = text

    def __str__(self) -> str:
        return self.text

    def __repr__(self) -> str:
        return f"Actor({self.text!r})"

    def __eq__(self, other: object) -> bool:
        return isinstance(other, Actor) and other.text == self.text

    def __hash__(self) -> int:
        return hash(self.text)

    @property
    def is_well_formed(self) -> bool:
        """Whether the text matches one of the two §7 forms."""
        return bool(ACTOR_PATTERN.match(self.text))

    @property
    def is_human(self) -> bool:
        """Whether the actor is a person. Unknown schemes are non-human (§7)."""
        return self.text.startswith("human:") and len(self.text) > len("human:")


class Status(enum.Enum):
    """Lifecycle status (SPEC.md §5.4). ``OTHER`` keeps unknown values."""

    DRAFT = "draft"
    STABLE = "stable"
    DEPRECATED = "deprecated"
    OTHER = "other"

    @classmethod
    def read(cls, value: Any) -> Status:
        """Reads a status value. Absent means stable; unknown is not stable.

        Args:
            value: The raw ``status`` value.

        Returns:
            The matching member, ``STABLE`` when blank, ``OTHER`` otherwise.
        """
        if is_blank(value):
            return cls.STABLE
        for member in (cls.DRAFT, cls.STABLE, cls.DEPRECATED):
            if value == member.value:
                return member
        return cls.OTHER


class TrustTier(enum.IntEnum):
    """Trust tiers from lowest to highest (SPEC.md §5.3)."""

    UNVERIFIED = 0
    MACHINE_CONFIRMED = 1
    HUMAN_REVIEWED = 2

    @property
    def label(self) -> str:
        """The spec's name for the tier, for example ``"human-reviewed"``."""
        return self.name.lower().replace("_", "-")


class Verification:
    """One ``verified`` event: who confirmed the content, and when."""

    def __init__(self, by: Actor, at: dt.datetime) -> None:
        """Creates an event.

        Args:
            by: The confirming actor.
            at: When the confirmation happened.
        """
        self.by = by
        self.at = at

    def __repr__(self) -> str:
        return f"Verification({self.by.text!r}, {Timestamp.format(self.at)!r})"

    def is_current(self, generated_at: dt.datetime | None) -> bool:
        """Whether the event counts toward the trust tier (§5.3).

        Args:
            generated_at: The concept's ``generated.at``, or None when absent.

        Returns:
            True when there is no ``generated.at`` or the event is not older.
        """
        return generated_at is None or self.at >= generated_at

    def as_yaml(self) -> dict[str, str]:
        """Returns the event as a frontmatter mapping."""
        return {"by": self.by.text, "at": Timestamp.format(self.at)}

    @staticmethod
    def tier_of(events: list[Verification], generated_at: dt.datetime | None) -> TrustTier:
        """Calculates the trust tier from the current events only (§5.3).

        Args:
            events: All well-formed verification events.
            generated_at: The concept's ``generated.at``, or None.

        Returns:
            The trust tier.
        """
        current = [event for event in events if event.is_current(generated_at)]
        if any(event.by.is_human for event in current):
            return TrustTier.HUMAN_REVIEWED
        if current:
            return TrustTier.MACHINE_CONFIRMED
        return TrustTier.UNVERIFIED
