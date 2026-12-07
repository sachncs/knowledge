"""Conformance tests for links, paths (SPEC.md §6) and actors (SPEC.md §7)."""

from __future__ import annotations

import datetime as dt
from pathlib import Path

import pytest

from knowledge.compiler import Compiler
from knowledge.curate import Curator
from knowledge.exceptions import BundleError
from knowledge.extract import VerbatimExtractor
from knowledge.okf import Actor, Bundle, TrustTier
from knowledge.okf.markdown import Body
from knowledge.sources import Fetcher, Source
from tests.conformance.conftest import BundleFactory, codes, lint

V03_INDEX = '---\nokf_version: "0.3"\n---\n# Index\n'
V02_INDEX = '---\nokf_version: "0.2"\n---\n# Index\n'
CONCEPT = "---\ntype: note\ntitle: A note\n---\nBody.\n"


def concept_with(frontmatter: str, body: str = "Body.") -> str:
    """Returns concept text with extra frontmatter lines and a body."""
    return f"---\ntype: note\ntitle: A note\n{frontmatter}---\n{body}\n"


# -- §6 resolution: both forms ---------------------------------------------


@pytest.mark.clause("OKF-6-resolve-both-forms")
def test_root_relative_value_resolves_from_bundle_root(make_bundle: BundleFactory) -> None:
    """§6 rule 2: "A value that starts with / resolves from the bundle root"."""
    bundle = make_bundle(
        {"index.md": V03_INDEX, "tables/customers.md": CONCEPT, "deep/dir/a.md": CONCEPT}
    )
    source = bundle.root / "deep/dir/a.md"
    resolution = bundle.resolve(source, "/tables/customers.md", field=False)
    assert resolution.kind == "found"
    assert resolution.path == bundle.root / "tables/customers.md"


@pytest.mark.clause("OKF-6-resolve-both-forms")
def test_file_relative_value_resolves_from_containing_directory(
    make_bundle: BundleFactory,
) -> None:
    """§6 rule 3: "Any other value resolves from the directory of the file"."""
    bundle = make_bundle(
        {
            "index.md": V03_INDEX,
            "tables/a.md": CONCEPT,
            "tables/other.md": CONCEPT,
            "metrics/m.md": CONCEPT,
        }
    )
    source = bundle.root / "tables/a.md"
    assert bundle.resolve(source, "./other.md", field=False).path == (
        bundle.root / "tables/other.md"
    )
    assert bundle.resolve(source, "other.md", field=False).path == (bundle.root / "tables/other.md")
    assert bundle.resolve(source, "../metrics/m.md", field=False).path == (
        bundle.root / "metrics/m.md"
    )


@pytest.mark.clause("OKF-6-resolve-both-forms")
def test_file_relative_value_does_not_resolve_from_root_in_v03(
    make_bundle: BundleFactory,
) -> None:
    """§6 rule 3: a bare value is relative to its file, not to the root."""
    bundle = make_bundle({"index.md": V03_INDEX, "tables/a.md": CONCEPT, "other.md": CONCEPT})
    resolution = bundle.resolve(bundle.root / "tables/a.md", "other.md", field=False)
    assert resolution.kind == "missing"
    assert resolution.path is None


@pytest.mark.clause("OKF-6-resolve-both-forms")
def test_linter_accepts_both_forms_for_path_fields(make_bundle: BundleFactory) -> None:
    """§6: "Both in-bundle forms (rules 2 and 3) are valid".

    The W116 codes are linter policy (mirrors upstream validate.py): a path
    field that resolves in either form gets no W116, one that resolves in
    neither does. The spec only requires that both forms resolve.
    """
    bundle = make_bundle(
        {
            "index.md": V03_INDEX,
            "tables/t.md": CONCEPT,
            "tables/root.md": concept_with("resource: /tables/t.md\n"),
            "tables/rel.md": concept_with("resource: t.md\n"),
            "tables/broken.md": concept_with("resource: nowhere.md\n"),
        }
    )
    report = lint(bundle)
    assert "W116" not in codes(report, "tables/root.md")
    assert "W116" not in codes(report, "tables/rel.md")
    assert "W116" in codes(report, "tables/broken.md")


@pytest.mark.clause("OKF-6-resolve-both-forms")
def test_fragment_is_ignored_when_resolving(make_bundle: BundleFactory) -> None:
    """§6 and §6.1: a link target resolves to a concept "without a #fragment".

    ``b.md#joins`` resolves to ``b.md``; the fragment does not take part in
    resolution.
    """
    bundle = make_bundle({"index.md": V03_INDEX, "a.md": CONCEPT, "b.md": CONCEPT})
    resolution = bundle.resolve(bundle.root / "a.md", "b.md#joins", field=False)
    assert resolution.kind == "found"
    assert resolution.path == bundle.root / "b.md"


# -- §6 rule 1: URI scheme ---------------------------------------------------


@pytest.mark.clause("OKF-6-scheme-is-external")
@pytest.mark.parametrize(
    "target",
    [
        "https://example.com/a.md",
        "http://example.com",
        "mailto:someone@example.com",
        "s3://bucket/key.parquet",
        "bigquery:project.dataset.table",
    ],
)
def test_value_with_scheme_is_external(make_bundle: BundleFactory, target: str) -> None:
    """§6 rule 1: "A value with a URI scheme ... is an absolute URL"."""
    bundle = make_bundle({"index.md": V03_INDEX, "a.md": CONCEPT})
    resolution = bundle.resolve(bundle.root / "a.md", target, field=True)
    assert resolution.kind == "external"
    assert resolution.path is None


@pytest.mark.clause("OKF-6-scheme-is-external")
def test_scheme_wins_even_when_a_same_named_file_exists(make_bundle: BundleFactory) -> None:
    """§6 rule 1 is checked first: a scheme value is never a bundle file."""
    bundle = make_bundle({"index.md": V03_INDEX, "a.md": CONCEPT, "https:/x.md": CONCEPT})
    assert bundle.resolve(bundle.root / "a.md", "https:/x.md", field=False).kind == "external"


@pytest.mark.clause("OKF-6-scheme-is-external")
def test_linter_does_not_report_url_links_or_fields(make_bundle: BundleFactory) -> None:
    """§6 rule 1: URL targets are not bundle files, so they are never "not in the bundle".

    W115 and W116 are linter policy (mirrors upstream validate.py); the check
    serves §6 rule 1 by never classifying a URL as a missing bundle file.
    """
    bundle = make_bundle(
        {
            "index.md": V03_INDEX,
            "a.md": concept_with(
                "resource: https://example.com/table\n",
                "See [docs](https://example.com/docs) for more.",
            ),
        }
    )
    report = lint(bundle)
    assert "W115" not in codes(report, "a.md")
    assert "W116" not in codes(report, "a.md")


# -- §6: never read outside the root ----------------------------------------


@pytest.mark.clause("OKF-6-no-read-outside-root")
@pytest.mark.parametrize("target", ["../outside.md", "/../outside.md", "sub/../../outside.md"])
def test_dot_dot_escape_is_external(make_bundle: BundleFactory, target: str) -> None:
    """§6: "A value that resolves to a location outside the bundle root is external"."""
    bundle = make_bundle({"index.md": V03_INDEX, "a.md": CONCEPT})
    (bundle.root.parent / "outside.md").write_text(CONCEPT, encoding="utf-8")
    resolution = bundle.resolve(bundle.root / "a.md", target, field=True)
    assert resolution.kind == "external"
    assert resolution.path is None


@pytest.mark.clause("OKF-6-no-read-outside-root")
def test_percent_encoded_dot_dot_escape_is_external(make_bundle: BundleFactory) -> None:
    """§6: a percent-encoded ``..`` decodes to ``..`` and still resolves outside the root.

    A consumer that decoded ``%2E%2E`` after the containment check could read
    ``outside.md``; it must classify the value as external instead.
    """
    bundle = make_bundle({"index.md": V03_INDEX, "a.md": CONCEPT})
    (bundle.root.parent / "outside.md").write_text(CONCEPT, encoding="utf-8")
    resolution = bundle.resolve(bundle.root / "a.md", "%2E%2E/outside.md", field=False)
    assert resolution.kind == "external"
    assert resolution.path is None


@pytest.mark.clause("OKF-6-no-read-outside-root")
def test_symlink_out_of_root_is_not_resolved_to_a_file(
    make_bundle: BundleFactory, tmp_path_factory: pytest.TempPathFactory
) -> None:
    """§6 "MUST NOT read it from the local file system"; §3.2 rule 5 symlinks."""
    outside = tmp_path_factory.mktemp("outside") / "secret.md"
    outside.write_text(CONCEPT, encoding="utf-8")
    bundle = make_bundle({"index.md": V03_INDEX, "a.md": CONCEPT})
    (bundle.root / "link.md").symlink_to(outside)
    resolution = bundle.resolve(bundle.root / "a.md", "link.md", field=True)
    assert resolution.kind not in ("found", "fallback")
    assert resolution.path is None
    assert all(item.path.name != "link.md" for item in bundle.files)


@pytest.mark.clause("OKF-6-no-read-outside-root")
@pytest.mark.clause("OKF-6.2-v02-root-fallback")
def test_root_fallback_does_not_follow_symlink_out_of_root(
    make_bundle: BundleFactory, tmp_path_factory: pytest.TempPathFactory
) -> None:
    """§6 MUST NOT read outside the root, also through the §6.2 v0.2 fallback."""
    outside = tmp_path_factory.mktemp("outside") / "secret.md"
    outside.write_text(CONCEPT, encoding="utf-8")
    bundle = make_bundle({"index.md": V02_INDEX, "sub/a.md": CONCEPT})
    (bundle.root / "link.md").symlink_to(outside)
    resolution = bundle.resolve(bundle.root / "sub/a.md", "link.md", field=True)
    assert resolution.kind not in ("found", "fallback")
    assert resolution.path is None


@pytest.mark.clause("OKF-6-no-read-outside-root")
def test_linter_treats_escaping_path_field_as_external(make_bundle: BundleFactory) -> None:
    """§6: an outside value is external, not a missing bundle file.

    The absent W116 is linter policy (mirrors upstream validate.py); the
    check serves §6 by never probing the file system outside the root.
    """
    bundle = make_bundle(
        {"index.md": V03_INDEX, "a.md": concept_with("resource: ../../etc/passwd\n")}
    )
    report = lint(bundle)
    assert "W116" not in codes(report, "a.md")
    assert report.is_conformant


# -- §6 identifiers: percent-encoding ---------------------------------------
#
# OKF-6-percent-encoding is a producer MUST. The resolution tests below check
# the consumer side (an encoded value resolves to its decoded file name), so
# they cite the consumer resolution clause; the K301 tests check the linter
# that enforces the producer rule.


@pytest.mark.clause("OKF-6-resolve-both-forms")
def test_percent_encoded_space_resolves_to_file_with_space(make_bundle: BundleFactory) -> None:
    """§6: "percent-encoded, for example my%20concept.md" resolves to ``my concept.md``."""
    bundle = make_bundle({"index.md": V03_INDEX, "a.md": CONCEPT, "my concept.md": CONCEPT})
    resolution = bundle.resolve(bundle.root / "a.md", "my%20concept.md", field=False)
    assert resolution.kind == "found"
    assert resolution.path == bundle.root / "my concept.md"
    rooted = bundle.resolve(bundle.root / "a.md", "/my%20concept.md", field=True)
    assert rooted.path == bundle.root / "my concept.md"


@pytest.mark.clause("OKF-6-resolve-both-forms")
def test_percent_encoded_hash_is_part_of_the_name(make_bundle: BundleFactory) -> None:
    """§6: an encoded reserved character (``%23``) is data, not a fragment."""
    bundle = make_bundle({"index.md": V03_INDEX, "a.md": CONCEPT, "c#.md": CONCEPT})
    resolution = bundle.resolve(bundle.root / "a.md", "c%23.md", field=False)
    assert resolution.kind == "found"
    assert resolution.path == bundle.root / "c#.md"


@pytest.mark.clause("OKF-6-percent-encoding")
@pytest.mark.parametrize("field", ["resource", "superseded_by"])
def test_unencoded_space_in_path_field_is_k301(make_bundle: BundleFactory, field: str) -> None:
    """§6: "A value that contains a space ... MUST be percent-encoded".

    The linter flags a producer that broke this rule with K301.
    """
    status = "status: deprecated\n" if field == "superseded_by" else ""
    bundle = make_bundle(
        {
            "index.md": V03_INDEX,
            "my concept.md": CONCEPT,
            "a.md": concept_with(f"{status}{field}: my concept.md\n"),
        }
    )
    assert "K301" in codes(lint(bundle), "a.md")


@pytest.mark.clause("OKF-6-percent-encoding")
def test_encoded_space_in_path_field_is_not_k301(make_bundle: BundleFactory) -> None:
    """§6: the percent-encoded form is the conforming spelling, so no K301.

    The absent W116 is linter policy (mirrors upstream validate.py): the
    encoded value resolves to the file with a space.
    """
    bundle = make_bundle(
        {
            "index.md": V03_INDEX,
            "my concept.md": CONCEPT,
            "a.md": concept_with("resource: my%20concept.md\n"),
        }
    )
    found = codes(lint(bundle), "a.md")
    assert "K301" not in found
    assert "W116" not in found


# -- §6.1 links ---------------------------------------------------------------


@pytest.mark.clause("OKF-6.1-only-markdown-links")
def test_inline_links_are_links() -> None:
    """§6.1: "[text](target)" links are links."""
    body = Body("See the [other](./other.md) and [customers](/tables/customers.md).\n")
    assert [link.target for link in body.links] == ["./other.md", "/tables/customers.md"]


@pytest.mark.clause("OKF-6.1-only-markdown-links")
def test_reference_style_links_are_links() -> None:
    """§6.1: "Only [text](target) links (and reference-style links) are links"."""
    body = Body(
        "See [full][ref], [collapsed][] and [shortcut].\n\n"
        "[ref]: a.md\n[collapsed]: b.md\n[shortcut]: c.md\n"
    )
    assert [link.target for link in body.links] == ["a.md", "b.md", "c.md"]


@pytest.mark.clause("OKF-6.1-only-markdown-links")
def test_wikilinks_are_not_links() -> None:
    """§6.1: "[[wikilinks]], are not links in OKF"."""
    body = Body("See [[other]] and [[tables/customers|customers]].\n")
    assert body.links == []


@pytest.mark.clause("OKF-6.1-only-markdown-links")
def test_linter_does_not_report_wikilink_targets(make_bundle: BundleFactory) -> None:
    """§6.1: a wikilink is not a link, so it cannot be a broken link.

    W115 is linter policy (mirrors upstream validate.py); it is never raised
    for wikilink text.
    """
    bundle = make_bundle({"index.md": V03_INDEX, "a.md": concept_with("", "See [[nowhere]].")})
    assert "W115" not in codes(lint(bundle), "a.md")


@pytest.mark.clause("OKF-6.1-accept-broken-links")
def test_broken_link_is_not_an_error(make_bundle: BundleFactory) -> None:
    """§6.1: "Consumers MUST accept broken links ... not malformed"."""
    bundle = make_bundle(
        {
            "index.md": V03_INDEX,
            "a.md": concept_with("", "See [later](not-written-yet.md) and [x](/gone.md#top)."),
        }
    )
    report = lint(bundle)
    assert report.is_conformant
    assert all(
        finding.severity.value != "error" for finding in report.findings if finding.path == "a.md"
    )


@pytest.mark.clause("OKF-6.1-accept-broken-links")
def test_broken_link_resolves_to_missing_without_raising(make_bundle: BundleFactory) -> None:
    """§6.1: a target not in the bundle is a normal, representable outcome."""
    bundle = make_bundle({"index.md": V03_INDEX, "a.md": CONCEPT})
    resolution = bundle.resolve(bundle.root / "a.md", "missing/dir/x.md", field=False)
    assert resolution.kind == "missing"
    assert resolution.path is None


@pytest.mark.clause("OKF-6.1-accept-broken-links")
def test_concept_with_broken_link_is_still_a_concept(make_bundle: BundleFactory) -> None:
    """§6.1: a broken link does not make the concept unreadable."""
    bundle = make_bundle(
        {"index.md": V03_INDEX, "a.md": concept_with("", "See [b](b.md) and [c](c.md).")}
    )
    concept = bundle.concept("a")
    assert concept is not None
    assert [link.target for link in concept.body.links] == ["b.md", "c.md"]


@pytest.mark.clause("OKF-6.1-accept-broken-links")
def test_link_to_asset_or_directory_is_not_broken(make_bundle: BundleFactory) -> None:
    """§6.1: "A link to an asset, a directory ... is valid".

    W115 (a link target not in the bundle) is linter policy (mirrors upstream
    validate.py); it is not raised for asset or directory targets.
    """
    bundle = make_bundle(
        {
            "index.md": V03_INDEX,
            "data/rows.csv": "a,b\n",
            "a.md": concept_with("", "See [rows](data/rows.csv) and [dir](data/)."),
        }
    )
    assert "W115" not in codes(lint(bundle), "a.md")


# -- §6.2 v0.2 root fallback --------------------------------------------------


@pytest.mark.clause("OKF-6.2-v02-root-fallback")
@pytest.mark.parametrize("index", [V02_INDEX, '---\nokf_version: "0.1"\n---\n', None])
def test_fallback_applies_for_v02_or_earlier_or_no_version(
    make_bundle: BundleFactory, index: str | None
) -> None:
    """§6.2: fallback when the bundle "declares okf_version 0.2 or earlier or ... no version"."""
    files = {"sub/a.md": CONCEPT, "other.md": CONCEPT}
    if index is not None:
        files["index.md"] = index
    bundle = make_bundle(files)
    resolution = bundle.resolve(bundle.root / "sub/a.md", "other.md", field=True)
    assert resolution.kind == "fallback"
    assert resolution.path == bundle.root / "other.md"


@pytest.mark.clause("OKF-6.2-v02-root-fallback")
@pytest.mark.parametrize("version", ["0.3", "1.0"])
def test_no_fallback_for_later_versions(make_bundle: BundleFactory, version: str) -> None:
    """§6.2: the fallback is only for 0.2 or earlier; v0.3 bundles get missing."""
    bundle = make_bundle(
        {
            "index.md": f'---\nokf_version: "{version}"\n---\n',
            "sub/a.md": CONCEPT,
            "other.md": CONCEPT,
        }
    )
    resolution = bundle.resolve(bundle.root / "sub/a.md", "other.md", field=True)
    assert resolution.kind == "missing"
    assert resolution.path is None


@pytest.mark.clause("OKF-6.2-v02-root-fallback")
def test_fallback_is_for_path_fields_not_links(make_bundle: BundleFactory) -> None:
    """§6.2: the compatibility rule covers "a path field value", not body links."""
    bundle = make_bundle({"index.md": V02_INDEX, "sub/a.md": CONCEPT, "other.md": CONCEPT})
    assert bundle.resolve(bundle.root / "sub/a.md", "other.md", field=False).kind == "missing"


@pytest.mark.clause("OKF-6.2-v02-root-fallback")
def test_fallback_prefers_file_relative_match(make_bundle: BundleFactory) -> None:
    """§6.2: the fallback is tried only if the value "does not resolve" from its file."""
    bundle = make_bundle(
        {"index.md": V02_INDEX, "sub/a.md": CONCEPT, "sub/other.md": CONCEPT, "other.md": CONCEPT}
    )
    resolution = bundle.resolve(bundle.root / "sub/a.md", "other.md", field=True)
    assert resolution.kind == "found"
    assert resolution.path == bundle.root / "sub/other.md"


@pytest.mark.clause("OKF-6.2-v02-root-fallback")
def test_linter_flags_fallback_in_v02_and_missing_in_v03(
    make_bundle: BundleFactory, tmp_path_factory: pytest.TempPathFactory
) -> None:
    """§6.2: a v0.2 bundle may use the root fallback; a v0.3 bundle may not.

    W119 (resolved only through the fallback) and W116 (does not resolve) are
    linter policy (mirrors upstream validate.py); the check serves §6.2 by
    telling the two versions apart.
    """
    files = {"sub/a.md": concept_with("resource: other.md\n"), "other.md": CONCEPT}
    old = make_bundle({"index.md": V02_INDEX, **files})
    assert "W119" in codes(lint(old), "sub/a.md")
    assert "W116" not in codes(lint(old), "sub/a.md")
    new_root = tmp_path_factory.mktemp("v03")
    for relative, text in {"index.md": V03_INDEX, **files}.items():
        (new_root / relative).parent.mkdir(parents=True, exist_ok=True)
        (new_root / relative).write_text(text, encoding="utf-8")
    new_codes = codes(lint(Bundle(new_root)), "sub/a.md")
    assert "W116" in new_codes
    assert "W119" not in new_codes


# -- §7 actors ----------------------------------------------------------------


@pytest.mark.clause("OKF-7-actor-forms")
@pytest.mark.parametrize(
    "text",
    [
        "reference_agent/gemini-2.5-pro",
        "human:ahormati",
        "team:finance-fpa",
        "process:finance-nightly",
        "bot:x",
    ],
)
def test_well_formed_actors(text: str) -> None:
    """§7: "<producer>/<version>" or "<scheme>:<id>"."""
    assert Actor(text).is_well_formed


@pytest.mark.clause("OKF-7-actor-forms")
@pytest.mark.parametrize("text", ["ahormati", "", "human:", "/v1", "agent/"])
def test_malformed_actors(text: str) -> None:
    """§7: a value in neither form is not an actor."""
    assert not Actor(text).is_well_formed


@pytest.mark.clause("OKF-7-actor-forms")
def test_linter_warns_on_bare_name_actor(make_bundle: BundleFactory) -> None:
    """§7: generated.by is an actor; a bare name is neither form.

    W103 is linter policy (mirrors upstream validate.py); the check serves
    §7 by reporting values that are not actors.
    """
    bundle = make_bundle(
        {
            "index.md": V03_INDEX,
            "bad.md": concept_with('generated: { by: ahormati, at: "2026-06-20T22:53:05Z" }\n'),
            "good.md": concept_with(
                'generated: { by: agent/v1, at: "2026-06-20T22:53:05Z" }\n'
                'verified: [{ by: "human:ahormati", at: "2026-06-25T09:00:00Z" }]\n'
            ),
        }
    )
    report = lint(bundle)
    assert "W103" in codes(report, "bad.md")
    assert "W103" not in codes(report, "good.md")


@pytest.mark.clause("OKF-7-unknown-scheme-non-human")
@pytest.mark.parametrize("text", ["bot:x", "robot:alice", "service-account:ci", "team:finance"])
def test_unknown_or_group_schemes_are_non_human(text: str) -> None:
    """§7: "Consumers MUST accept other schemes and treat them as non-human"."""
    actor = Actor(text)
    assert actor.is_well_formed
    assert not actor.is_human


@pytest.mark.clause("OKF-7-unknown-scheme-non-human")
def test_linter_accepts_unknown_scheme(make_bundle: BundleFactory) -> None:
    """§7: "Producers MAY use other schemes" so the linter does not flag them."""
    bundle = make_bundle(
        {
            "index.md": V03_INDEX,
            "a.md": concept_with('verified: [{ by: "bot:checker", at: "2026-06-25T09:00:00Z" }]\n'),
        }
    )
    report = lint(bundle)
    assert "W103" not in codes(report, "a.md")
    assert report.is_conformant


@pytest.mark.clause("OKF-7-unknown-scheme-non-human")
def test_unknown_scheme_verification_gives_machine_confirmed(
    make_bundle: BundleFactory,
) -> None:
    """§7 non-human + §5.3: non-human actors only give machine-confirmed."""
    bundle = make_bundle(
        {
            "index.md": V03_INDEX,
            "a.md": concept_with('verified: [{ by: "bot:checker", at: "2026-06-25T09:00:00Z" }]\n'),
        }
    )
    concept = bundle.concept("a")
    assert concept is not None
    assert concept.trust_tier is TrustTier.MACHINE_CONFIRMED


@pytest.mark.clause("OKF-7-unknown-scheme-non-human")
def test_human_scheme_is_human() -> None:
    """§7: "human:" means "A person"; it is the one scheme consumers treat as human."""
    assert Actor("human:x").is_human
    assert Actor("human:ahormati").is_human


@pytest.mark.clause("OKF-7-unknown-scheme-non-human")
@pytest.mark.parametrize(
    "text", ["team:x", "humanoid:x", "human:", "process:human", "human/1.0", "xhuman:x"]
)
def test_only_human_scheme_with_id_is_human(text: str) -> None:
    """§7: "Only the human: scheme gives the human-reviewed trust tier".

    Look-alike schemes and malformed ``human`` values are classified as
    non-human by the consumer.
    """
    assert not Actor(text).is_human


@pytest.mark.clause("OKF-7-unknown-scheme-non-human")
@pytest.mark.parametrize(
    ("actor", "tier"),
    [
        ("human:ahormati", TrustTier.HUMAN_REVIEWED),
        ("team:finance-fpa", TrustTier.MACHINE_CONFIRMED),
    ],
)
def test_team_verification_is_not_human_reviewed(
    make_bundle: BundleFactory, actor: str, tier: TrustTier
) -> None:
    """§7: "A team: actor in verified gives the machine-confirmed tier".

    The consumer classifies ``team:`` as non-human, so only ``human:`` reaches
    human-reviewed.
    """
    bundle = make_bundle(
        {
            "index.md": V03_INDEX,
            "a.md": concept_with(f'verified: [{{ by: "{actor}", at: "2026-06-25T09:00:00Z" }}]\n'),
        }
    )
    concept = bundle.concept("a")
    assert concept is not None
    assert concept.trust_tier is tier


# -- §7 producer side: human: only for people ---------------------------------


@pytest.mark.clause("OKF-7-human-scheme-for-people")
def test_compiler_never_writes_a_human_actor(tmp_path: Path) -> None:
    """§7: producers use ``human:<id>`` only for content a person wrote or confirmed.

    A machine build has no person in the loop, so every actor it writes in
    ``generated.by`` and ``verified[].by`` is non-human, and the compiled
    concepts are never human-reviewed.
    """
    source_path = tmp_path / "source.md"
    source_path.write_text("# Guide\n\n## Revenue\n\nRevenue is income.\n", encoding="utf-8")
    source = Source.open(Fetcher().read_file(str(source_path)))
    when = dt.datetime(2026, 11, 1, tzinfo=dt.UTC)
    compiler = Compiler(
        VerbatimExtractor(), clock=lambda: when, source_url="https://example.com/guide.md"
    )
    compiler.build(source, tmp_path / "bundle")
    concepts = Bundle(tmp_path / "bundle").concepts
    assert concepts
    for item in concepts:
        assert item.generated_by is not None
        assert not item.generated_by.is_human
        assert not any(event.by.is_human for event in item.verifications)
        assert item.trust_tier is not TrustTier.HUMAN_REVIEWED


@pytest.mark.clause("OKF-7-human-scheme-for-people")
def test_curator_records_the_confirming_person_as_given(make_bundle: BundleFactory) -> None:
    """§7: a person's confirmation is recorded as ``human:<id>``, and only then.

    ``Curator.verify`` writes the actor it is given: ``human:ana`` gives
    human-reviewed, a ``process:`` actor gives machine-confirmed, and a bare
    name that is not an actor is refused rather than written.
    """
    bundle = make_bundle({"index.md": V03_INDEX, "a.md": CONCEPT, "b.md": CONCEPT})
    when = dt.datetime(2026, 11, 1, tzinfo=dt.UTC)
    curator = Curator(bundle.root, now=when)
    assert curator.verify("a", "human:ana").trust_tier is TrustTier.HUMAN_REVIEWED
    assert curator.verify("b", "process:nightly").trust_tier is TrustTier.MACHINE_CONFIRMED
    with pytest.raises(BundleError):
        curator.verify("b", "ana")
    reread = Bundle(bundle.root).concept("a")
    assert reread is not None
    assert [str(event.by) for event in reread.verifications] == ["human:ana"]
