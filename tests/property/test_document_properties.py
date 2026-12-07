"""Property-based tests for frontmatter I/O and trust values.

These tests check invariants that SPEC.md §4, §4.1, §5 and §5.3 imply for
every input, not only for hand-picked examples.
"""

from __future__ import annotations

import datetime as dt
import re
from pathlib import Path
from typing import Any

import pytest
from hypothesis import HealthCheck, example, given, settings
from hypothesis import strategies as st

from knowledge.okf.document import Document
from knowledge.okf.values import Actor, Timestamp, TrustTier, Verification

BUNDLES = Path(__file__).resolve().parents[1] / "fixtures" / "upstream" / "bundles"
FIXTURE_FILES = sorted(BUNDLES.rglob("*.md"))
FRONTMATTER_FILES = [
    path for path in FIXTURE_FILES if Document(path.read_text("utf-8")).is_readable
]
TOP_LEVEL_KEY = re.compile(r"^[^\s#\-][^:]*:")

PROPERTY_SETTINGS = settings(
    max_examples=150,
    deadline=None,
    suppress_health_check=[HealthCheck.too_slow],
)

TRICKY_STRINGS = st.sampled_from(
    [
        "yes",
        "no",
        "on",
        "off",
        "true",
        "null",
        "~",
        "0.3",
        "1e3",
        "0x1F",
        "007",
        "2026-01-01",
        "2026-06-30T14:00:00Z",
        "a: b",
        "key: value: more",
        "# not a comment",
        "trailing #hash",
        "it's",
        'say "hi"',
        "'single'",
        "---",
        "- dash",
        "[not, a, list]",
        "{not: a map}",
        "&anchor",
        "*alias",
        "!tag",
        "@at",
        "%percent",
        "|pipe",
        ">fold",
        " leading space",
        "trailing space ",
        "",
        "Ünïcödé ✓ 日本語 🚀",
        "line one\nline two",
        "tab\there",
    ]
)
TEXT = st.text(
    alphabet=st.characters(
        codec="utf-8",
        exclude_categories=["Cs", "Cc", "Zl", "Zp"],
    ),
    max_size=20,
)
STRINGS = st.one_of(TRICKY_STRINGS, TEXT)
KEYS = st.one_of(
    st.sampled_from(["type", "title", "description", "tags", "resource", "generated", "verified"]),
    st.from_regex(r"x-[a-z]{1,8}-[a-z]{1,8}", fullmatch=True),
    st.from_regex(r"[a-z][a-z_]{0,10}", fullmatch=True),
)
VALUES = st.recursive(
    STRINGS,
    lambda children: st.one_of(
        st.lists(children, max_size=4),
        st.dictionaries(KEYS, children, max_size=4),
    ),
    max_leaves=12,
)
FRONTMATTER = st.dictionaries(KEYS, VALUES, min_size=1, max_size=6)
BODY = st.one_of(
    st.just(""),
    st.just("# Title\n\nSome text with --- inside.\n\n---\n\nAfter a rule.\n"),
    st.text(alphabet=st.characters(codec="utf-8", exclude_categories=["Cs"]), max_size=80),
)

ACTORS = st.sampled_from(
    [
        "human:jsmith",
        "human:ahormati@acme",
        "process:finance-nightly",
        "reference_agent/gemini-2.5-pro",
        "human:",
        "humanoid:x",
    ]
)
RANDOM_UTC_TIMES = st.datetimes(
    min_value=dt.datetime(2020, 1, 1),
    max_value=dt.datetime(2030, 1, 1),
    timezones=st.just(dt.UTC),
)
# A few instants shared by event and generation times, so that examples with
# ``verified[].at == generated.at`` (the §5.3 "equal to" boundary) are common
# rather than vanishingly rare.
BOUNDARY = dt.datetime(2026, 6, 20, 10, tzinfo=dt.UTC)
SHARED_INSTANTS = st.sampled_from(
    [
        BOUNDARY,
        dt.datetime(2026, 6, 20, 12, tzinfo=dt.UTC),
        dt.datetime(2026, 6, 20, 12, tzinfo=dt.timezone(dt.timedelta(hours=2))),
    ]
)
UTC_TIMES = st.one_of(SHARED_INSTANTS, RANDOM_UTC_TIMES)
EVENTS = st.builds(Verification, st.builds(Actor, ACTORS), UTC_TIMES)
OFFSETS = st.builds(
    dt.timezone,
    st.timedeltas(
        min_value=-dt.timedelta(hours=23, minutes=59), max_value=dt.timedelta(hours=23, minutes=59)
    ).map(lambda delta: dt.timedelta(minutes=int(delta.total_seconds() // 60))),
)


def plain(value: Any) -> Any:
    """Converts parsed ruamel containers and scalar subclasses to plain Python.

    Args:
        value: A value read from frontmatter.

    Returns:
        The same value built from dict, list, and str.
    """
    if isinstance(value, dict):
        return {str(key): plain(item) for key, item in value.items()}
    if isinstance(value, list):
        return [plain(item) for item in value]
    if isinstance(value, str):
        return str(value)
    return value


def key_spans(lines: list[str]) -> dict[str, tuple[int, int]]:
    """Maps each top-level frontmatter key to the line range it occupies.

    Args:
        lines: Frontmatter lines without the delimiters.

    Returns:
        Key to ``(start, end)`` half-open line indexes.
    """
    starts = [
        (index, line.split(":", 1)[0].strip("\"'"))
        for index, line in enumerate(lines)
        if TOP_LEVEL_KEY.match(line)
    ]
    spans: dict[str, tuple[int, int]] = {}
    for position, (start, key) in enumerate(starts):
        end = starts[position + 1][0] if position + 1 < len(starts) else len(lines)
        spans[key] = (start, end)
    return spans


def without_key(frontmatter_text: str, key: str) -> list[str]:
    """Returns the frontmatter lines that do not belong to one top-level key.

    Args:
        frontmatter_text: The frontmatter block without delimiters.
        key: The top-level key whose lines to drop.

    Returns:
        The remaining lines in file order.
    """
    lines = frontmatter_text.splitlines()
    span = key_spans(lines).get(key)
    if span is None:
        return lines
    return lines[: span[0]] + lines[span[1] :]


@pytest.mark.clause("OKF-4-yaml-1.2-mapping")
@PROPERTY_SETTINGS
@given(frontmatter=FRONTMATTER, body=BODY)
def test_new_document_round_trips(frontmatter: dict[str, Any], body: str) -> None:
    """A written document reads back with the same frontmatter and body.

    SPEC.md §4: "The frontmatter MUST parse as a YAML 1.2 mapping with the
    core schema" and "Producers SHOULD quote values that look like numbers or
    booleans", so every string a producer writes must read back as that same
    string.
    """
    text = Document.new(frontmatter, body).render()
    reread = Document(text)

    assert reread.is_readable, reread.problem
    assert plain(reread.frontmatter) == frontmatter
    assert reread.body == body


def test_new_document_with_empty_frontmatter_starts_with_delimiter() -> None:
    """A new document always writes a frontmatter block, even an empty one.

    SPEC.md §4: "The file MUST start with a line that is exactly ``---``."
    """
    text = Document.new({}, "").render()

    assert text.startswith("---\n")
    assert Document(text).is_readable


@PROPERTY_SETTINGS
@given(frontmatter=FRONTMATTER, body=BODY)
def test_untouched_generated_document_renders_identically(
    frontmatter: dict[str, Any], body: str
) -> None:
    """Smoke test: an unmodified document renders byte for byte.

    No value is changed, so this does not exercise SPEC.md §4 minimal
    re-serialization (see ``test_setting_one_key_preserves_the_rest`` for
    that); it guards the precondition that reading and rendering is lossless.
    """
    text = Document.new(frontmatter, body).render()

    assert Document(text).render() == text


@pytest.mark.parametrize("path", FIXTURE_FILES, ids=lambda path: str(path.relative_to(BUNDLES)))
def test_untouched_fixture_renders_identically(path: Path) -> None:
    """Smoke test: every upstream fixture file renders unchanged when nothing is set.

    No value is changed, so this does not exercise SPEC.md §4 minimal
    re-serialization; it guards the precondition that reading and rendering
    real files is lossless.
    """
    text = path.read_text(encoding="utf-8")

    assert Document(text).render() == text


@pytest.mark.clause("OKF-4.1-preserve-unknown-keys")
@pytest.mark.clause("OKF-4-minimal-reserialization")
@PROPERTY_SETTINGS
@given(data=st.data(), value=VALUES)
def test_setting_one_key_preserves_the_rest(data: st.DataObject, value: Any) -> None:
    """Setting one key leaves every other frontmatter line and key alone.

    SPEC.md §4: "A producer that modifies an existing file SHOULD NOT
    re-serialize values that it did not change." SPEC.md §4.1: "A producer
    that modifies an existing file MUST keep the keys that it does not know."
    """
    path = data.draw(st.sampled_from(FRONTMATTER_FILES), label="fixture")
    original = Document(path.read_text(encoding="utf-8"))
    existing = [str(key) for key in original.frontmatter]
    key = data.draw(
        st.one_of(st.sampled_from(existing), st.sampled_from(["x-acme-owner", "title"])),
        label="key",
    )

    document = Document(original.text)
    document.set(key, value)
    reread = Document(document.render())

    assert reread.is_readable, reread.problem
    assert without_key(reread.frontmatter_text, key) == without_key(original.frontmatter_text, key)
    for other in existing:
        if other != key:
            assert plain(reread.frontmatter[other]) == plain(original.frontmatter[other])
    assert plain(reread.frontmatter[key]) == value
    assert reread.body == original.body


@pytest.mark.clause("OKF-5.3-current-events-only")
@PROPERTY_SETTINGS
@given(
    events=st.lists(EVENTS, max_size=5),
    extra=EVENTS,
    generated_at=st.one_of(st.none(), UTC_TIMES),
)
def test_adding_an_event_never_lowers_the_tier(
    events: list[Verification], extra: Verification, generated_at: dt.datetime | None
) -> None:
    """One more verification event can only keep or raise the trust tier.

    SPEC.md §5.3: tiers rank "from lowest to highest" by whether any current
    event exists and whether one is from a ``human:`` actor; an added event
    can only add to the current set.
    """
    before = Verification.tier_of(events, generated_at)
    after = Verification.tier_of([*events, extra], generated_at)

    assert after >= before


@pytest.mark.clause("OKF-5.3-current-events-only")
@PROPERTY_SETTINGS
@given(
    events=st.lists(EVENTS, max_size=5),
    earlier=st.one_of(st.none(), UTC_TIMES),
    delay=st.timedeltas(min_value=dt.timedelta(0), max_value=dt.timedelta(days=3650)),
)
def test_later_generation_never_raises_the_tier(
    events: list[Verification], earlier: dt.datetime | None, delay: dt.timedelta
) -> None:
    """Moving ``generated.at`` later never raises the trust tier.

    SPEC.md §5.3: "A verification event is current when its at is equal to or
    later than generated.at, or when generated is absent. Consumers MUST
    calculate the trust tier only from current events." A later
    ``generated.at`` (or one that appears where there was none) can only
    shrink the current set.
    """
    later = (earlier or dt.datetime(2020, 1, 1, tzinfo=dt.UTC)) + delay

    assert Verification.tier_of(events, later) <= Verification.tier_of(events, earlier)


@pytest.mark.clause("OKF-5.3-current-events-only")
@PROPERTY_SETTINGS
@given(events=st.lists(EVENTS, max_size=5), generated_at=UTC_TIMES)
@example(events=[Verification(Actor("human:jsmith"), BOUNDARY)], generated_at=BOUNDARY)
@example(
    events=[
        Verification(Actor("process:finance-nightly"), BOUNDARY),
        Verification(Actor("human:jsmith"), BOUNDARY - dt.timedelta(seconds=1)),
    ],
    generated_at=BOUNDARY,
)
@example(
    events=[
        Verification(
            Actor("human:jsmith"),
            BOUNDARY.astimezone(dt.timezone(dt.timedelta(hours=-5))),
        )
    ],
    generated_at=BOUNDARY,
)
def test_tier_depends_only_on_current_events(
    events: list[Verification], generated_at: dt.datetime
) -> None:
    """Dropping events older than ``generated.at`` does not change the tier.

    SPEC.md §5.3: "A verification event is current when its at is equal to or
    later than generated.at" and "Consumers MUST calculate the trust tier
    only from current events." The explicit examples and the shared instants
    in ``UTC_TIMES`` cover the boundary: an event at exactly
    ``generated.at`` (also written with another offset) counts as current.
    """
    current = [event for event in events if event.at >= generated_at]
    at_boundary = [event for event in events if event.at == generated_at]

    assert Verification.tier_of(events, generated_at) == Verification.tier_of(current, None)
    if not current:
        assert Verification.tier_of(events, generated_at) is TrustTier.UNVERIFIED
    if at_boundary:
        tier = Verification.tier_of(events, generated_at)
        assert tier > TrustTier.UNVERIFIED
        assert tier >= Verification.tier_of(at_boundary, None)


@PROPERTY_SETTINGS
@given(
    moment=st.datetimes(
        min_value=dt.datetime(1000, 1, 2),
        max_value=dt.datetime(9999, 12, 30),
        timezones=OFFSETS,
    )
)
def test_timestamp_format_parses_back(moment: dt.datetime) -> None:
    """A formatted timestamp parses back to the same instant, to the second.

    SPEC.md §5: each timestamp value "is a date-time with an offset or a date
    only ... in the RFC 3339 profile of ISO 8601". ``Timestamp.format``
    truncates to whole seconds by design (it writes ``...T14:00:00Z``), so the
    round trip is compared after dropping microseconds.
    """
    formatted = Timestamp.format(moment)

    assert Timestamp.parse(formatted) == moment.replace(microsecond=0)
