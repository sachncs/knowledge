"""Conformance tests for SPEC.md §5: provenance, trust, and lifecycle.

Also covers per-claim footnote attribution (§4.2, §5.1) and reproduces the
Appendix A results table.
"""

from __future__ import annotations

import datetime as dt

import pytest

from knowledge.okf import Bundle, Concept, Linter, Status, Timestamp, TrustTier

from .conftest import NOW, BundleFactory, codes, lint

INDEX = '---\nokf_version: "0.3"\n---\n'


def concept(make_bundle: BundleFactory, frontmatter: str, body: str = "") -> Concept:
    """Builds a one-concept bundle and returns the concept ``c``.

    Args:
        make_bundle: The bundle factory fixture.
        frontmatter: YAML lines without the ``---`` fences.
        body: Markdown body.

    Returns:
        The concept at ``c.md``.
    """
    text = "---\n" + frontmatter.strip("\n") + "\n---\n" + body
    bundle = make_bundle({"index.md": INDEX, "c.md": text})
    found = bundle.concept("c")
    assert found is not None
    return found


def concept_codes(make_bundle: BundleFactory, frontmatter: str, body: str = "") -> list[str]:
    """Lints a one-concept bundle and returns the finding codes for ``c.md``.

    Args:
        make_bundle: The bundle factory fixture.
        frontmatter: YAML lines without the ``---`` fences.
        body: Markdown body.

    Returns:
        Finding codes reported for ``c.md``.
    """
    item = concept(make_bundle, frontmatter, body)
    return codes(lint(item.bundle), "c.md")


# --- §5 Timestamps -----------------------------------------------------------


@pytest.mark.clause("OKF-5-accept-timestamp-forms")
@pytest.mark.parametrize(
    ("written", "expected"),
    [
        ('"2026-06-30T14:00:00Z"', dt.datetime(2026, 6, 30, 14, tzinfo=dt.UTC)),
        ('"2026-06-30T16:00:00+02:00"', dt.datetime(2026, 6, 30, 14, tzinfo=dt.UTC)),
        ('"2026-06-30T14:00:00.5Z"', dt.datetime(2026, 6, 30, 14, 0, 0, 500000, tzinfo=dt.UTC)),
        ('"2026-06-30"', dt.datetime(2026, 6, 30, tzinfo=dt.UTC)),
        ("2026-06-30T14:00:00Z", dt.datetime(2026, 6, 30, 14, tzinfo=dt.UTC)),
        ("2026-06-30T16:00:00+02:00", dt.datetime(2026, 6, 30, 14, tzinfo=dt.UTC)),
        ("2026-06-30", dt.datetime(2026, 6, 30, tzinfo=dt.UTC)),
    ],
)
def test_timestamp_forms_quoted_and_native(
    make_bundle: BundleFactory, written: str, expected: dt.datetime
) -> None:
    """§5: "Consumers MUST accept a quoted string and a YAML-native timestamp.

    A YAML-native date value means the start of that day in UTC."
    """
    item = concept(make_bundle, f"type: Metric\ngenerated: {{ by: 'human:a', at: {written} }}")
    assert item.generated_at == expected
    assert "W101" not in codes(lint(item.bundle), "c.md")


@pytest.mark.clause("OKF-5-accept-timestamp-forms")
def test_date_only_means_start_of_day_utc() -> None:
    """§5: Date only "2026-06-30" means "The start of that day in UTC"."""
    assert Timestamp.parse("2026-06-30") == dt.datetime(2026, 6, 30, 0, 0, tzinfo=dt.UTC)
    assert Timestamp.parse(dt.date(2026, 6, 30)) == dt.datetime(2026, 6, 30, tzinfo=dt.UTC)


@pytest.mark.clause("OKF-5-accept-timestamp-forms")
def test_every_timestamp_key_accepts_both_forms(make_bundle: BundleFactory) -> None:
    """§5: The timestamp keys are generated.at, verified[].at, stale_after,
    sources[].last_modified, usage_window.from, and usage_window.to; each takes
    the date-time or date-only form."""
    found = concept_codes(
        make_bundle,
        """
type: Metric
generated: { by: "human:a", at: "2026-06-01T00:00:00Z" }
verified: { by: "human:a", at: "2026-06-02T00:00:00Z" }
stale_after: "2027-01-01"
sources:
  - id: s
    resource: https://example.com/s
    usage_count: 3
    last_modified: "2026-05-30"
usage_window: { from: "2026-06-01", to: "2026-06-30T00:00:00Z" }
""",
    )
    assert "W101" not in found


@pytest.mark.clause("OKF-5-reject-offsetless-datetime")
@pytest.mark.parametrize(
    "written",
    [
        '"2026-06-30T14:00:00"',
        "2026-06-30T14:00:00",
        '"2026-06-30T14:00:00+0200"',
        '"30/06/2026"',
        '"yesterday"',
    ],
)
def test_offsetless_or_foreign_datetime_is_invalid(
    make_bundle: BundleFactory, written: str
) -> None:
    """§5: Each value has one of two RFC 3339 forms. "No other form is valid."

    A date-time without an offset is neither a ``date-time`` nor a
    ``full-date``.
    """
    item = concept(
        make_bundle,
        f"type: Metric\nsources:\n  - resource: https://e.com\n    last_modified: {written}",
    )
    assert "W101" in codes(lint(item.bundle), "c.md")


@pytest.mark.clause("OKF-5-reject-offsetless-datetime")
def test_offsetless_verified_at_is_ignored(make_bundle: BundleFactory) -> None:
    """§5 and §5.2: an offsetless ``at`` is not a timestamp, so the event lacks
    a valid ``at`` and gives no trust."""
    item = concept(
        make_bundle, 'type: Metric\nverified: { by: "human:a", at: "2026-06-25T09:00:00" }'
    )
    assert item.verifications == []
    assert item.trust_tier is TrustTier.UNVERIFIED


@pytest.mark.clause("OKF-5-reject-offsetless-datetime")
def test_offsetless_parse_returns_none() -> None:
    """§5: "No other form is valid." Both string and native offsetless forms."""
    assert Timestamp.parse("2026-06-30T14:00:00") is None
    assert Timestamp.parse(dt.datetime(2026, 6, 30, 14)) is None


@pytest.mark.clause("OKF-5-datetime-for-trust")
def test_date_only_generated_at_warns(make_bundle: BundleFactory) -> None:
    """§5: "Producers SHOULD use the date-time form for generated.at and
    verified[].at, because consumers compare these two values (§5.3)"."""
    found = concept_codes(
        make_bundle, 'type: Metric\ngenerated: { by: "human:a", at: "2026-06-20" }'
    )
    assert "W122" in found


@pytest.mark.clause("OKF-5-datetime-for-trust")
def test_date_only_verified_at_warns(make_bundle: BundleFactory) -> None:
    """§5: verified[].at SHOULD be a date-time."""
    found = concept_codes(make_bundle, 'type: Metric\nverified: { by: "human:a", at: 2026-06-20 }')
    assert "W122" in found


@pytest.mark.clause("OKF-5-datetime-for-trust")
def test_date_only_elsewhere_does_not_warn(make_bundle: BundleFactory) -> None:
    """§5: the SHOULD covers only generated.at and verified[].at; date-time
    trust values and date-only stale_after raise no W122."""
    found = concept_codes(
        make_bundle,
        """
type: Metric
generated: { by: "human:a", at: "2026-06-20T10:00:00Z" }
verified: [{ by: "human:a", at: "2026-06-21T10:00:00Z" }]
stale_after: "2027-01-01"
""",
    )
    assert "W122" not in found


# --- §5.1 Provenance ---------------------------------------------------------


@pytest.mark.clause("OKF-5.1-source-needs-resource")
def test_source_without_resource_is_ignored(make_bundle: BundleFactory) -> None:
    """§5.1: "`resource`: REQUIRED in an entry." An entry without it is
    ignored by consumers and reported."""
    item = concept(
        make_bundle,
        """
type: Metric
sources:
  - id: kept
    resource: https://example.com/a
  - id: dropped
    title: No resource here
  - id: blank
    resource: ""
""",
    )
    assert [entry["id"] for entry in item.sources] == ["kept"]
    assert codes(lint(item.bundle), "c.md").count("W106") == 2


@pytest.mark.clause("OKF-5.1-source-needs-resource")
def test_scope_descriptor_resource_is_valid(make_bundle: BundleFactory) -> None:
    """§5.1: resource may be "A population or scope descriptor that a consumer
    cannot follow".

    The absent W106 and W116 are linter policy (mirrors upstream validate.py):
    a sources resource is not a path field, so it is not resolved.
    """
    item = concept(
        make_bundle,
        "type: Metric\nsources:\n  - resource: all queries in BigQuery project X",
    )
    assert len(item.sources) == 1
    found = codes(lint(item.bundle), "c.md")
    assert "W106" not in found
    assert "W116" not in found


@pytest.mark.clause("OKF-5.1-source-needs-resource")
def test_single_source_mapping_is_one_entry(make_bundle: BundleFactory) -> None:
    """§5.1 with §11.2: a single sources mapping reads as a one-item list."""
    item = concept(make_bundle, "type: Metric\nsources: { resource: https://example.com/a }")
    assert len(item.sources) == 1


@pytest.mark.clause("OKF-5.1-source-id-when-cited")
@pytest.mark.clause("OKF-4.2-footnote-attribution")
def test_footnote_without_matching_source_id_warns(make_bundle: BundleFactory) -> None:
    """§5.1: "To attribute a specific claim, use a Markdown footnote whose
    label is a sources[].id". `id` SHOULD be present when the body cites the
    source.

    W108 is linter policy (mirrors upstream validate.py); the check serves
    these producer rules by reporting a label with no matching id.
    """
    found = concept_codes(
        make_bundle,
        "type: Metric\nsources:\n  - resource: https://example.com/a",
        "A claim.[^ga4-schema]\n\n[^ga4-schema]: GA4 BigQuery Export schema\n",
    )
    assert "W108" in found


@pytest.mark.clause("OKF-5.1-source-id-when-cited")
@pytest.mark.clause("OKF-4.2-footnote-attribution")
def test_footnote_with_matching_source_id_is_clean(make_bundle: BundleFactory) -> None:
    """§5.1: "The footnote label is the join key into `sources`."

    The absent W108 is linter policy (mirrors upstream validate.py).
    """
    found = concept_codes(
        make_bundle,
        "type: Metric\nsources:\n  - id: ga4-schema\n    resource: https://example.com/a",
        "A claim.[^ga4-schema]\n\n[^ga4-schema]: GA4 BigQuery Export schema\n",
    )
    assert "W108" not in found


@pytest.mark.clause("OKF-5.1-source-id-when-cited")
@pytest.mark.clause("OKF-4.2-footnote-attribution")
def test_footnote_matching_ignored_source_warns(make_bundle: BundleFactory) -> None:
    """§5.1: an entry without resource is ignored, so its id cannot be the
    join key for a footnote.

    W108 is linter policy (mirrors upstream validate.py).
    """
    found = concept_codes(
        make_bundle,
        "type: Metric\nsources:\n  - id: ghost\n    title: no resource",
        "A claim.[^ghost]\n\n[^ghost]: Ghost\n",
    )
    assert "W108" in found


@pytest.mark.clause("OKF-4.2-footnote-attribution")
def test_footnote_label_in_code_is_not_a_citation(make_bundle: BundleFactory) -> None:
    """§4.2: the body is CommonMark; text inside code is not a footnote
    reference, so it needs no sources entry.

    The body defines both footnotes, so ``[^label]`` and ``[^other]`` would
    be real references outside code. The control case shows that the same
    body with one reference outside code does draw W108 (linter policy,
    mirrors upstream validate.py), so the first assertion is not vacuous.
    """
    definitions = "\n\n[^label]: A label\n[^other]: Another\n"
    in_code = "Write `[^label]` to cite.\n\n```\n[^other]\n```\n"
    assert "W108" not in concept_codes(make_bundle, "type: Metric", in_code + definitions)
    in_prose = in_code + "A claim.[^label]\n"
    assert "W108" in concept_codes(make_bundle, "type: Metric", in_prose + definitions)


# --- §5.2 Trust fields --------------------------------------------------------


@pytest.mark.clause("OKF-5.2-generated-by-required")
@pytest.mark.parametrize(
    "generated",
    [
        'generated: { at: "2026-06-20T22:53:05Z" }',
        'generated: { by: "", at: "2026-06-20T22:53:05Z" }',
        "generated: reference_agent/gemini-2.5-pro",
    ],
)
def test_generated_without_by_warns(make_bundle: BundleFactory, generated: str) -> None:
    """§5.2: "`generated.by`: REQUIRED in `generated`. An actor (§7)." """
    item = concept(make_bundle, f"type: Metric\n{generated}")
    assert item.generated_by is None
    assert "W102" in codes(lint(item.bundle), "c.md")


@pytest.mark.clause("OKF-5.2-generated-by-required")
def test_generated_with_by_only_is_valid(make_bundle: BundleFactory) -> None:
    """§5.2: only `by` is required in `generated`; `at` is optional."""
    item = concept(make_bundle, "type: Metric\ngenerated: { by: reference_agent/gemini-2.5-pro }")
    assert str(item.generated_by) == "reference_agent/gemini-2.5-pro"
    assert item.generated_at is None
    assert "W102" not in codes(lint(item.bundle), "c.md")


@pytest.mark.clause("OKF-5.2-verified-needs-by-and-at")
@pytest.mark.parametrize(
    "event",
    [
        '{ by: "human:a" }',
        '{ at: "2026-06-25T09:00:00Z" }',
        '{ by: "", at: "2026-06-25T09:00:00Z" }',
        '"human:a"',
    ],
)
def test_incomplete_verified_event_is_ignored(make_bundle: BundleFactory, event: str) -> None:
    """§5.2: "Both keys are REQUIRED in an event. Consumers ignore an event
    that does not have both."
    """
    item = concept(make_bundle, f"type: Metric\nverified: [{event}]")
    assert item.verifications == []
    assert item.trust_tier is TrustTier.UNVERIFIED
    assert "W104" in codes(lint(item.bundle), "c.md")


@pytest.mark.clause("OKF-5.2-verified-needs-by-and-at")
def test_incomplete_event_does_not_hide_valid_ones(make_bundle: BundleFactory) -> None:
    """§5.2: an incomplete event is ignored, not the whole list; the most
    recent check is the event with the latest `at`."""
    item = concept(
        make_bundle,
        """
type: Metric
verified:
  - { by: "human:a" }
  - { by: "process:nightly", at: "2026-06-26T02:00:00Z" }
  - { by: "process:hourly", at: "2026-06-27T02:00:00Z" }
""",
    )
    assert [str(e.by) for e in item.verifications] == ["process:nightly", "process:hourly"]
    latest = max(item.verifications, key=lambda e: e.at)
    assert str(latest.by) == "process:hourly"
    assert item.trust_tier is TrustTier.MACHINE_CONFIRMED


@pytest.mark.clause("OKF-5.2-verified-bare-mapping")
def test_bare_verified_mapping_is_one_event(make_bundle: BundleFactory) -> None:
    """§5.2: "Consumers MUST treat a bare mapping as a list with one item." """
    item = concept(
        make_bundle, 'type: Metric\nverified: { by: "human:ahormati", at: "2026-06-25T09:00:00Z" }'
    )
    assert len(item.verifications) == 1
    assert str(item.verifications[0].by) == "human:ahormati"
    assert item.verifications[0].at == dt.datetime(2026, 6, 25, 9, tzinfo=dt.UTC)
    assert item.trust_tier is TrustTier.HUMAN_REVIEWED


@pytest.mark.clause("OKF-5.2-verified-bare-mapping")
def test_bare_mapping_equals_one_item_list(make_bundle: BundleFactory) -> None:
    """§5.2: the bare form and the one-item list form mean the same."""
    bare = concept(
        make_bundle, 'type: M\nverified: { by: "process:p", at: "2026-06-25T09:00:00Z" }'
    )
    bare_events = [(str(e.by), e.at) for e in bare.verifications]
    listed = concept(
        make_bundle, 'type: M\nverified: [{ by: "process:p", at: "2026-06-25T09:00:00Z" }]'
    )
    assert [(str(e.by), e.at) for e in listed.verifications] == bare_events


@pytest.mark.clause("OKF-5.2-verified-bare-mapping")
@pytest.mark.clause("OKF-5.2-verified-needs-by-and-at")
def test_incomplete_bare_mapping_is_ignored(make_bundle: BundleFactory) -> None:
    """§5.2: a bare mapping is one event, and an event without `at` is ignored."""
    item = concept(make_bundle, 'type: Metric\nverified: { by: "human:a" }')
    assert item.verifications == []
    assert "W104" in codes(lint(item.bundle), "c.md")


# --- §5.3 Trust tiers ---------------------------------------------------------


@pytest.mark.clause("OKF-5.3-current-events-only")
def test_event_at_generated_at_is_current(make_bundle: BundleFactory) -> None:
    """§5.3: an event is current "when its `at` is equal to or later than
    `generated.at`"."""
    item = concept(
        make_bundle,
        """
type: Metric
generated: { by: agent/v1, at: "2026-06-20T10:00:00Z" }
verified: { by: "human:a", at: "2026-06-20T10:00:00Z" }
""",
    )
    assert item.trust_tier is TrustTier.HUMAN_REVIEWED


@pytest.mark.clause("OKF-5.3-current-events-only")
def test_human_review_before_rewrite_does_not_count(make_bundle: BundleFactory) -> None:
    """§5.3: "When an agent rewrites a concept after a human review, the human
    did not read the new text. Thus the concept is not human-reviewed until a
    human confirms it again." Older events stay as history."""
    item = concept(
        make_bundle,
        """
type: Metric
generated: { by: agent/v1, at: "2026-06-20T10:00:00Z" }
verified:
  - { by: "human:a", at: "2026-06-19T10:00:00Z" }
  - { by: "process:nightly", at: "2026-06-21T02:00:00Z" }
""",
    )
    assert len(item.verifications) == 2
    assert item.trust_tier is TrustTier.MACHINE_CONFIRMED


@pytest.mark.clause("OKF-5.3-current-events-only")
def test_all_events_older_is_unverified(make_bundle: BundleFactory) -> None:
    """§5.3: "Consumers MUST calculate the trust tier only from current
    events." Offsets are compared as instants: 23:00+02:00 is 21:00Z."""
    item = concept(
        make_bundle,
        """
type: Metric
generated: { by: agent/v1, at: "2026-06-20T22:00:00Z" }
verified:
  - { by: "human:a", at: "2026-06-20T23:00:00+02:00" }
  - { by: "human:b", at: "2026-06-20" }
""",
    )
    assert item.trust_tier is TrustTier.UNVERIFIED
    assert "I204" in codes(lint(item.bundle), "c.md")


@pytest.mark.clause("OKF-5.3-current-events-only")
def test_absent_generated_makes_every_event_current(make_bundle: BundleFactory) -> None:
    """§5.3: an event is current "when `generated` is absent"."""
    item = concept(make_bundle, 'type: Metric\nverified: { by: "human:a", at: "2000-01-01" }')
    assert item.trust_tier is TrustTier.HUMAN_REVIEWED


@pytest.mark.clause("OKF-5.3-tier-order")
def test_tier_order_lowest_to_highest() -> None:
    """§5.3: tiers "from lowest to highest": unverified, machine-confirmed,
    human-reviewed."""
    assert TrustTier.UNVERIFIED < TrustTier.MACHINE_CONFIRMED < TrustTier.HUMAN_REVIEWED
    assert [t.label for t in sorted(TrustTier)] == [
        "unverified",
        "machine-confirmed",
        "human-reviewed",
    ]


@pytest.mark.clause("OKF-5.3-tier-order")
@pytest.mark.parametrize(
    ("verified", "tier"),
    [
        ("", TrustTier.UNVERIFIED),
        (
            'verified: { by: "process:nightly", at: "2026-06-26T02:00:00Z" }',
            TrustTier.MACHINE_CONFIRMED,
        ),
        (
            'verified: { by: "team:finance", at: "2026-06-26T02:00:00Z" }',
            TrustTier.MACHINE_CONFIRMED,
        ),
        ('verified: { by: agent/v2, at: "2026-06-26T02:00:00Z" }', TrustTier.MACHINE_CONFIRMED),
        ('verified: { by: "human:a", at: "2026-06-26T02:00:00Z" }', TrustTier.HUMAN_REVIEWED),
    ],
)
def test_tier_from_actor_kind(make_bundle: BundleFactory, verified: str, tier: TrustTier) -> None:
    """§5.3: no current event is unverified; only non-`human:` current events
    is machine-confirmed; a current `human:<id>` event is human-reviewed."""
    item = concept(make_bundle, f"type: Metric\n{verified}")
    assert item.trust_tier is tier


@pytest.mark.clause("OKF-5.3-tier-order")
def test_one_human_event_among_machines_is_human_reviewed(make_bundle: BundleFactory) -> None:
    """§5.3: "A current event from a `human:<id>` actor ⇒ human-reviewed"."""
    item = concept(
        make_bundle,
        """
type: Metric
verified:
  - { by: "process:nightly", at: "2026-06-26T02:00:00Z" }
  - { by: "human:a", at: "2026-06-25T09:00:00Z" }
  - { by: "process:hourly", at: "2026-06-27T02:00:00Z" }
""",
    )
    assert item.trust_tier is TrustTier.HUMAN_REVIEWED


# --- §5.4 Lifecycle -------------------------------------------------------------


@pytest.mark.clause("OKF-5.4-absent-status-stable")
@pytest.mark.parametrize("status", ["", 'status: ""', "status: null", "status: stable"])
def test_absent_or_empty_status_is_stable(make_bundle: BundleFactory, status: str) -> None:
    """§5.4: "When `status` is absent, the value is `stable`." Empty and null
    count as absent (§11.2)."""
    item = concept(make_bundle, f"type: Metric\n{status}")
    assert item.status is Status.STABLE
    assert item.is_current
    assert "W105" not in codes(lint(item.bundle), "c.md")


@pytest.mark.clause("OKF-5.4-absent-status-stable")
@pytest.mark.parametrize("status", ["Stable", "active", "archived"])
def test_unknown_status_is_not_stable(make_bundle: BundleFactory, status: str) -> None:
    """§5.4: "A value that is not in this list is not `stable`. Consumers that
    filter to current knowledge exclude the concept."
    """
    item = concept(make_bundle, f"type: Metric\nstatus: {status}")
    assert item.status is not Status.STABLE
    assert not item.is_current
    assert "W105" in codes(lint(item.bundle), "c.md")


@pytest.mark.clause("OKF-5.4-absent-status-stable")
def test_deprecated_is_not_current(make_bundle: BundleFactory) -> None:
    """§5.4: `deprecated`: "Kept for links and history. Not current." """
    item = concept(make_bundle, "type: Metric\nstatus: deprecated")
    assert item.status is Status.DEPRECATED
    assert not item.is_current


@pytest.mark.clause("OKF-5.4-superseded-only-deprecated")
@pytest.mark.parametrize("status", ["", "status: stable", "status: draft"])
def test_superseded_by_without_deprecated_has_no_meaning(
    make_bundle: BundleFactory, status: str
) -> None:
    """§5.4: superseded_by "has a meaning only with `status: deprecated`"."""
    bundle = make_bundle(
        {
            "index.md": INDEX,
            "old.md": f"---\ntype: Metric\n{status}\nsuperseded_by: /new.md\n---\n",
            "new.md": "---\ntype: Metric\n---\n",
        }
    )
    old = bundle.concept("old")
    assert old is not None
    assert old.superseded_by is None
    assert bundle.current(old) is old
    assert "W123" in codes(lint(bundle), "old.md")


@pytest.mark.clause("OKF-5.4-superseded-only-deprecated")
def test_superseded_by_with_deprecated_is_clean(make_bundle: BundleFactory) -> None:
    """§5.4: with `status: deprecated`, superseded_by is meaningful."""
    bundle = make_bundle(
        {
            "index.md": INDEX,
            "old.md": "---\ntype: Metric\nstatus: deprecated\nsuperseded_by: /new.md\n---\n",
            "new.md": "---\ntype: Metric\n---\n",
        }
    )
    old = bundle.concept("old")
    assert old is not None
    assert old.superseded_by == "/new.md"
    assert "W123" not in codes(lint(bundle), "old.md")


def chain_bundle(make_bundle: BundleFactory, files: dict[str, str]) -> Bundle:
    """Builds a bundle of concepts from ``name -> frontmatter`` lines.

    Args:
        make_bundle: The bundle factory fixture.
        files: Concept name (without ``.md``) to frontmatter body.

    Returns:
        The bundle.
    """
    written = {f"{name}.md": f"---\ntype: Metric\n{lines}\n---\n" for name, lines in files.items()}
    return make_bundle({"index.md": INDEX, **written})


@pytest.mark.clause("OKF-5.4-follow-superseded")
def test_follow_superseded_chain_to_replacement(make_bundle: BundleFactory) -> None:
    """§5.4: "Consumers that filter results to current knowledge SHOULD follow
    it, and give the replacement concept." Relative and absolute paths."""
    bundle = chain_bundle(
        make_bundle,
        {
            "a": "status: deprecated\nsuperseded_by: b.md",
            "b": "status: deprecated\nsuperseded_by: /metrics/c.md",
            "metrics/c": "status: stable",
        },
    )
    start = bundle.concept("a")
    assert start is not None
    assert bundle.current(start).concept_id == "metrics/c"


@pytest.mark.clause("OKF-5.4-follow-superseded")
def test_current_concept_is_its_own_replacement(make_bundle: BundleFactory) -> None:
    """§5.4: a stable concept is already current knowledge."""
    bundle = chain_bundle(make_bundle, {"a": "status: stable"})
    start = bundle.concept("a")
    assert start is not None
    assert bundle.current(start) is start


@pytest.mark.clause("OKF-5.4-follow-superseded")
def test_superseded_cycle_terminates(make_bundle: BundleFactory) -> None:
    """§5.4: following superseded_by must not loop forever on a cycle a -> b -> a.

    The spec is silent on cycles. Terminating, and returning a concept inside
    the cycle, is an implementation choice.
    """
    bundle = chain_bundle(
        make_bundle,
        {
            "a": "status: deprecated\nsuperseded_by: /b.md",
            "b": "status: deprecated\nsuperseded_by: /a.md",
        },
    )
    start = bundle.concept("a")
    assert start is not None
    assert bundle.current(start).concept_id in {"a", "b"}


@pytest.mark.clause("OKF-5.4-follow-superseded")
def test_broken_superseded_by_stops_at_last_concept(make_bundle: BundleFactory) -> None:
    """§5.4: a missing replacement cannot be given.

    The spec is silent on a broken superseded_by. Stopping at the last
    concept that exists is an implementation choice.
    """
    bundle = chain_bundle(
        make_bundle,
        {
            "a": "status: deprecated\nsuperseded_by: /b.md",
            "b": "status: deprecated\nsuperseded_by: /gone.md",
        },
    )
    start = bundle.concept("a")
    assert start is not None
    assert bundle.current(start).concept_id == "b"


# --- §5.5 stale_after -------------------------------------------------------------


@pytest.mark.clause("OKF-5.5-stale-comparison")
def test_stale_exactly_at_stale_after(make_bundle: BundleFactory) -> None:
    """§5.5: "A concept is stale when `now >= stale_after`" (equality is stale)."""
    item = concept(make_bundle, 'type: Metric\nstale_after: "2026-09-23T00:00:00Z"')
    moment = dt.datetime(2026, 9, 23, tzinfo=dt.UTC)
    assert item.freshness(moment) == "stale"
    assert item.freshness(moment - dt.timedelta(seconds=1)) == "fresh"


@pytest.mark.clause("OKF-5.5-stale-comparison")
def test_stale_compares_instants_across_offsets(make_bundle: BundleFactory) -> None:
    """§5.5: stale_after is "An absolute instant"; 02:00+02:00 is 00:00Z."""
    item = concept(make_bundle, 'type: Metric\nstale_after: "2026-09-23T02:00:00+02:00"')
    assert item.freshness(dt.datetime(2026, 9, 23, tzinfo=dt.UTC)) == "stale"
    assert item.freshness(dt.datetime(2026, 9, 22, 23, 59, tzinfo=dt.UTC)) == "fresh"


@pytest.mark.clause("OKF-5.5-stale-comparison")
def test_stale_concept_is_reported_by_lint(make_bundle: BundleFactory) -> None:
    """§5.5: at the lint instant NOW, a passed stale_after is stale; a future
    one is not."""
    passed = concept_codes(make_bundle, "type: Metric\nstale_after: 2026-06-15")
    assert "I201" in passed
    future = concept_codes(make_bundle, "type: Metric\nstale_after: 2027-06-15")
    assert "I201" not in future


@pytest.mark.clause("OKF-5.5-stale-comparison")
@pytest.mark.parametrize("value", ["", "stale_after: null", 'stale_after: ""'])
def test_absent_stale_after_is_not_stale(make_bundle: BundleFactory, value: str) -> None:
    """§5.5: "An empty or null `stale_after` is the same as an absent key"; with
    no review date, the concept is neither stale nor malformed."""
    item = concept(make_bundle, f"type: Metric\n{value}")
    assert item.freshness(NOW) not in {"stale", "malformed"}
    assert "W101" not in codes(lint(item.bundle), "c.md")


@pytest.mark.clause("OKF-5.5-unparseable-not-fresh")
@pytest.mark.parametrize(
    "value", ['"next quarter"', '"2026-12-31T00:00:00"', "90d", "[2026-12-31]", "2099"]
)
def test_unparseable_stale_after_is_not_fresh(make_bundle: BundleFactory, value: str) -> None:
    """§5.5: "A consumer MUST NOT treat a `stale_after` value that it cannot
    parse as fresh. It SHOULD show the value as malformed."
    """
    item = concept(make_bundle, f"type: Metric\nstale_after: {value}")
    early = dt.datetime(2000, 1, 1, tzinfo=dt.UTC)
    assert item.freshness(early) != "fresh"
    assert item.freshness(NOW) != "fresh"
    assert "W101" in codes(lint(item.bundle), "c.md")


# --- Appendix A -------------------------------------------------------------------

INCOME_STATEMENT = """
---
type: Metric
title: Income statement (fiscal year)
description: Headline income-statement figures for a fiscal year.
tags: [finance, income-statement]
status: stable
generated: { by: reference_agent/gemini-2.5-pro, at: "2026-06-20T22:53:05Z" }
verified: { by: "human:ahormati", at: "2026-06-25T09:00:00Z" }
stale_after: "2026-12-31T00:00:00Z"
sources:
  - id: fpa-handbook
    resource: https://wiki.acme/finance/fpa-handbook
    title: FP&A reporting handbook
---

# Definition
The income statement reports [revenue](../computations/revenue.md) and
[gross profit](../computations/profit.md) for a fiscal year, per the FP&A
reporting handbook.[^fpa-handbook] Each figure is produced by a sanctioned,
attestable computation; this concept only narrates them.

[^fpa-handbook]: FP&A reporting handbook
"""

REVENUE = """
---
type: Attested Computation
title: Revenue for fiscal year
description: Recognized revenue for a fiscal year, per Finance's definition.
tags: [finance, revenue]
status: stable
runtime: bigquery
parameters:
  - { name: year, type: integer, required: true }
executor:
  resource: /references/skills/run-on-bq.md
  receipt: [job_id, executed_sql, result]
attester:
  resource: /references/attesters/sql-equality.py
generated: { by: reference_agent/gemini-2.5-pro, at: "2026-06-20T14:00:00Z" }
verified: { by: "human:ahormati", at: "2026-06-25T09:00:00Z" }
stale_after: "2026-12-31T00:00:00Z"
sources:
  - id: rev-policy
    resource: https://wiki.acme/finance/revenue-recognition
    title: Revenue recognition policy
    author: "team:finance-fpa"
    last_modified: "2026-04-02T00:00:00Z"
  - id: exec-rev-dash
    resource: https://bi.acme.example/dashboards/exec-revenue
    title: Executive revenue dashboard
    author: "team:finance-fpa"
    usage_count: 5000
    last_modified: "2026-06-18T00:00:00Z"
usage_window: { from: "2026-06-01T00:00:00Z", to: "2026-06-30T00:00:00Z" }
---

# Computation

```sql
SELECT SUM(amount) AS revenue
FROM finance.recognized_revenue
WHERE fiscal_year = @year
```

Recognized revenue per the recognition policy,[^rev-policy] corroborated by
the executive revenue dashboard.[^exec-rev-dash]

[^rev-policy]: Revenue recognition policy
[^exec-rev-dash]: Executive revenue dashboard
"""

PROFIT = """
---
type: Attested Computation
title: Gross profit for fiscal year
description: Gross profit by segment for a fiscal year, per the cost-allocation standard.
tags: [finance, profit]
status: stable
runtime: dbt
parameters:
  - { name: year, type: integer, required: true }
  - { name: segment, type: string, required: true }
executor:
  resource: /references/skills/run-dbt.md
  receipt: [run_id, compiled_sql, result]
attester:
  resource: /references/attesters/dbt-binding.py
generated: { by: reference_agent/gemini-2.5-pro, at: "2026-06-10T14:00:00Z" }
verified: { by: "process:finance-nightly", at: "2026-06-12T08:00:00Z" }
stale_after: "2026-06-15T00:00:00Z"
sources:
  - id: cost-alloc
    resource: https://wiki.acme/finance/cost-allocation
    title: Cost allocation standard
---

# Computation

```sql
SELECT gross_profit
FROM {{ ref('fct_income_statement') }}
WHERE fiscal_year = {{ var('year') }}
  AND segment = {{ var('segment') }}
```

Gross profit by segment per the cost-allocation standard.[^cost-alloc]

[^cost-alloc]: Cost allocation standard
"""


@pytest.mark.clause("OKF-5.3-tier-order")
@pytest.mark.clause("OKF-5.3-current-events-only")
@pytest.mark.clause("OKF-5.5-stale-comparison")
@pytest.mark.clause("OKF-5.2-verified-bare-mapping")
@pytest.mark.clause("OKF-4.2-footnote-attribution")
@pytest.mark.parametrize(
    "now",
    [
        dt.datetime(2026, 6, 15, tzinfo=dt.UTC),
        dt.datetime(2026, 9, 1, 12, tzinfo=dt.UTC),
        dt.datetime(2026, 12, 30, 23, 59, 59, tzinfo=dt.UTC),
    ],
)
def test_appendix_a_results_table(make_bundle: BundleFactory, now: dt.datetime) -> None:
    """Appendix A: "A consumer that reads this bundle on or after 2026-06-15
    and before 2026-12-31 gets these results"::

        income-statement  human-reviewed     fresh  not attestable
        revenue           human-reviewed     fresh  attestable
        profit            machine-confirmed  stale  attestable
    """
    bundle = make_bundle(
        {
            "index.md": INDEX,
            "metrics/income-statement.md": INCOME_STATEMENT,
            "computations/revenue.md": REVENUE,
            "computations/profit.md": PROFIT,
            "references/skills/run-on-bq.md": "# Run on BigQuery\n",
            "references/skills/run-dbt.md": "# Run dbt\n",
            "references/attesters/sql-equality.py": "print('ok')\n",
            "references/attesters/dbt-binding.py": "print('ok')\n",
        }
    )
    table = {}
    for concept_id in ("metrics/income-statement", "computations/revenue", "computations/profit"):
        item = bundle.concept(concept_id)
        assert item is not None
        table[concept_id] = (item.trust_tier.label, item.freshness(now), item.is_attestable)
    assert table == {
        "metrics/income-statement": ("human-reviewed", "fresh", False),
        "computations/revenue": ("human-reviewed", "fresh", True),
        "computations/profit": ("machine-confirmed", "stale", True),
    }
    report = Linter(bundle, now).run()
    assert "W108" not in [f.code for f in report.findings]


@pytest.mark.clause("OKF-5.3-current-events-only")
def test_appendix_a_rewrite_after_review_lowers_tier(make_bundle: BundleFactory) -> None:
    """Appendix A with §5.3: the revenue concept is human-reviewed only while
    its review is current.

    Moving ``generated.at`` past the human review (verified.at <
    generated.at) leaves no current event, so the tier drops to unverified.
    """
    rewritten = REVENUE.replace('at: "2026-06-20T14:00:00Z"', 'at: "2026-06-26T00:00:00Z"')
    bundle = make_bundle(
        {
            "index.md": INDEX,
            "computations/revenue.md": REVENUE,
            "computations/rewritten.md": rewritten,
        }
    )
    original = bundle.concept("computations/revenue")
    changed = bundle.concept("computations/rewritten")
    assert original is not None
    assert changed is not None
    assert original.trust_tier is TrustTier.HUMAN_REVIEWED
    assert changed.trust_tier is TrustTier.UNVERIFIED
    assert changed.trust_tier < original.trust_tier
