"""Tests for knowledge.extract: drafts, quote checks, caching, and LLM parsing."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from knowledge.exceptions import ExtractionError
from knowledge.extract import (
    CachedExtractor,
    Claim,
    Draft,
    Extractor,
    LlmExtractor,
    QuoteCheck,
    VerbatimExtractor,
    strip_fence,
)
from knowledge.sources import Section

LINT = Section(
    ("Guide", "Checks", "2.1 Lint"),
    3,
    "Run the [linter](https://example.com/ruff) before every commit. It catches bugs early.\n\n"
    "```sh\nruff check .\n```\n\n"
    "Fix every **warning** it reports.",
    ("lint",),
)

GOOD_JSON = json.dumps(
    {
        "description": "How to lint.",
        "type": "Rule",
        "tags": ["Quality"],
        "body": "Run the linter.",
        "claims": [{"statement": "Lint first.", "quote": "Run the linter"}],
    }
)


def draft_with(*quotes: str) -> Draft:
    """Builds a draft whose claims carry the given quotes."""
    return Draft("d", "Reference", [], "body\n", [Claim("s", quote) for quote in quotes])


class CountingExtractor(Extractor):
    """A fake extractor that records calls and has a settable fingerprint."""

    def __init__(self, fingerprint: str = "fake-1") -> None:
        """Starts with no calls."""
        self.calls = 0
        self.print = fingerprint

    @property
    def fingerprint(self) -> str:
        return self.print

    def extract(self, section: Section, document: str) -> Draft:
        self.calls += 1
        return Draft("Desc.", "Rule", ["x"], section.text + "\n", [Claim("s", section.text)])


class CannedLlm(LlmExtractor):
    """An LLM extractor whose model replies come from a list."""

    def __init__(self, replies: list[str]) -> None:
        """Queues canned replies."""
        super().__init__("fake/model")
        self.replies = replies
        self.prompts: list[str] = []

    def complete(self, prompt: str) -> str:
        self.prompts.append(prompt)
        return self.replies.pop(0)


# VerbatimExtractor


def test_verbatim_body_is_section_text() -> None:
    draft = VerbatimExtractor().extract(LINT, "Guide")
    assert draft.body == LINT.text + "\n"


def test_verbatim_claims_quote_each_paragraph_and_pass_check() -> None:
    draft = VerbatimExtractor().extract(LINT, "Guide")
    assert [claim.quote for claim in draft.claims] == LINT.text.split("\n\n")
    assert QuoteCheck.run(draft, LINT).passed


def test_verbatim_description_is_first_sentence_without_links() -> None:
    draft = VerbatimExtractor().extract(LINT, "Guide")
    assert draft.description == "Run the linter before every commit."


def test_verbatim_description_skips_headings_and_code() -> None:
    section = Section(
        ("Doc", "Merged"),
        2,
        "```py\nx = 1\n```\n\n## Sub heading\n\nThe real prose. More text.",
    )
    assert VerbatimExtractor().extract(section, "Doc").description == "The real prose."


def test_verbatim_description_never_a_heading_when_no_prose() -> None:
    section = Section(("Doc", "2. Only Code"), 2, "### Example\n\n```sh\nls\n```")
    description = VerbatimExtractor().extract(section, "Doc").description
    assert description == "Only Code"
    assert not description.startswith("#")


def test_verbatim_long_description_is_truncated() -> None:
    section = Section(("Doc",), 1, "word " * 100)
    description = VerbatimExtractor().extract(section, "Doc").description
    assert len(description) <= 200
    assert description.endswith("...")


def test_verbatim_tags_from_intermediate_path() -> None:
    assert VerbatimExtractor().extract(LINT, "Guide").tags == ["checks"]


# QuoteCheck


def test_quote_check_passes_when_all_quotes_found() -> None:
    result = QuoteCheck.run(draft_with("before every commit", "Fix every warning"), LINT)
    assert result.passed
    assert result.missing == []


def test_quote_check_fails_on_missing_quote() -> None:
    result = QuoteCheck.run(draft_with("before every commit", "after every push"), LINT)
    assert not result.passed
    assert result.missing == ["after every push"]
    assert result.found == ["before every commit"]


def test_quote_check_fails_without_claims() -> None:
    assert not QuoteCheck.run(draft_with(), LINT).passed


def test_quote_check_normalizes_curly_quotes_backticks_and_whitespace() -> None:
    section = Section(("Doc",), 1, 'Set "strict" to `true` in the\nconfig file.')
    assert QuoteCheck.run(draft_with("Set “strict” to true in the config file."), section).passed
    assert QuoteCheck.run(draft_with('Set "strict" to `true`  in the config'), section).passed


def test_quote_check_normalizes_curly_single_quotes() -> None:
    section = Section(("Doc",), 1, "Don't commit secrets.")
    assert QuoteCheck.run(draft_with("Don’t commit secrets"), section).passed


def test_quote_check_empty_quote_is_missing() -> None:
    result = QuoteCheck.run(draft_with("   "), LINT)
    assert not result.passed


# Draft.from_json and strip_fence


def test_draft_from_json_full_shape() -> None:
    draft = Draft.from_json(json.loads(GOOD_JSON))
    assert draft.description == "How to lint."
    assert draft.type == "Rule"
    assert draft.tags == ["quality"]
    assert draft.body == "Run the linter.\n"
    assert draft.claims == [Claim("Lint first.", "Run the linter")]


def test_draft_from_json_tolerates_loose_shapes() -> None:
    draft = Draft.from_json(
        {
            "body": "  Text.  ",
            "type": "",
            "tags": ["A", " ", "B", "c", "d", "e", 7],
            "claims": ["not a dict", {"statement": "no quote"}, {"quote": "Text"}, None],
        }
    )
    assert draft.description == ""
    assert draft.type == "Reference"
    assert draft.tags == ["a", "b", "c", "d"]
    assert draft.body == "Text.\n"
    assert draft.claims == [Claim("", "Text")]


def test_draft_from_json_null_fields() -> None:
    draft = Draft.from_json({"body": "x", "tags": None, "claims": None, "description": None})
    assert (draft.tags, draft.claims, draft.description) == ([], [], "")


def test_draft_from_json_string_tags() -> None:
    assert Draft.from_json({"body": "x", "tags": "python"}).tags == ["python"]


@pytest.mark.parametrize("data", [{}, {"body": ""}, {"body": "   "}, {"body": 3}, {"body": None}])
def test_draft_from_json_missing_body_raises(data: dict[str, object]) -> None:
    with pytest.raises(ExtractionError):
        Draft.from_json(data)


def test_draft_round_trips_through_json() -> None:
    draft = Draft.from_json(json.loads(GOOD_JSON))
    assert Draft.from_json(json.loads(json.dumps(draft.as_json()))) == draft


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ('```json\n{"a": 1}\n```', '{"a": 1}'),
        ('```JSON\n{"a": 1}\n```', '{"a": 1}'),
        ('```\n{"a": 1}\n```', '{"a": 1}'),
        ('  {"a": 1}  ', '{"a": 1}'),
        ('Here you go: {"a": {"b": 2}} Hope it helps.', '{"a": {"b": 2}}'),
        ("no json here", "no json here"),
    ],
)
def test_strip_fence(text: str, expected: str) -> None:
    assert strip_fence(text) == expected


# CachedExtractor


def test_cache_miss_then_hit(tmp_path: Path) -> None:
    inner = CountingExtractor()
    cached = CachedExtractor(inner, tmp_path / "cache")
    first = cached.extract(LINT, "Guide")
    second = cached.extract(LINT, "Guide")
    assert inner.calls == 1
    assert (cached.misses, cached.hits) == (1, 1)
    assert second == first
    assert len(list((tmp_path / "cache").glob("*.json"))) == 1


def test_cache_persists_across_instances(tmp_path: Path) -> None:
    CachedExtractor(CountingExtractor(), tmp_path).extract(LINT, "Guide")
    inner = CountingExtractor()
    cached = CachedExtractor(inner, tmp_path)
    cached.extract(LINT, "Guide")
    assert inner.calls == 0
    assert cached.hits == 1


def test_cache_ignores_whitespace_only_section_changes(tmp_path: Path) -> None:
    inner = CountingExtractor()
    cached = CachedExtractor(inner, tmp_path)
    cached.extract(LINT, "Guide")
    reflowed = Section(LINT.path, LINT.level, LINT.text.replace(" ", "  "), LINT.anchors)
    assert cached.key(reflowed) == cached.key(LINT)


def test_cache_key_changes_with_section_digest(tmp_path: Path) -> None:
    inner = CountingExtractor()
    cached = CachedExtractor(inner, tmp_path)
    edited = Section(LINT.path, LINT.level, LINT.text + "\n\nNew rule.", LINT.anchors)
    assert cached.key(edited) != cached.key(LINT)
    cached.extract(LINT, "Guide")
    cached.extract(edited, "Guide")
    assert inner.calls == 2
    assert cached.misses == 2


def test_cache_key_changes_with_inner_fingerprint(tmp_path: Path) -> None:
    first = CachedExtractor(CountingExtractor("model-a"), tmp_path)
    inner_b = CountingExtractor("model-b")
    second = CachedExtractor(inner_b, tmp_path)
    assert first.key(LINT) != second.key(LINT)
    first.extract(LINT, "Guide")
    second.extract(LINT, "Guide")
    assert inner_b.calls == 1


def test_cache_delegates_actor_and_fingerprint(tmp_path: Path) -> None:
    inner = CountingExtractor("fp")
    cached = CachedExtractor(inner, tmp_path)
    assert cached.fingerprint == "fp"
    assert cached.actor == inner.actor


def test_llm_fingerprint_covers_model_and_temperature() -> None:
    assert LlmExtractor("a/x").fingerprint != LlmExtractor("a/y").fingerprint
    assert LlmExtractor("a/x").fingerprint != LlmExtractor("a/x", temperature=0.5).fingerprint
    assert LlmExtractor("a/x").actor.endswith("+a/x")


# LlmExtractor with canned replies


def test_llm_parses_fenced_reply() -> None:
    llm = CannedLlm([f"```json\n{GOOD_JSON}\n```"])
    draft = llm.extract(LINT, "Guide")
    assert draft.type == "Rule"
    assert len(llm.prompts) == 1
    assert "Guide > Checks > 2.1 Lint" in llm.prompts[0]
    assert LINT.text in llm.prompts[0]


def test_llm_retries_once_on_bad_json() -> None:
    llm = CannedLlm(["not json at all", GOOD_JSON])
    assert llm.extract(LINT, "Guide").body == "Run the linter.\n"
    assert len(llm.prompts) == 2


def test_llm_retries_on_missing_body_and_non_object() -> None:
    llm = CannedLlm(['["a list"]', '{"description": "no body"}'])
    with pytest.raises(ExtractionError):
        llm.extract(LINT, "Guide")
    assert len(llm.prompts) == 2


def test_llm_bad_json_twice_raises_after_two_calls() -> None:
    llm = CannedLlm(["{broken", "{still broken", GOOD_JSON])
    with pytest.raises(ExtractionError):
        llm.extract(LINT, "Guide")
    assert len(llm.prompts) == 2


def test_verbatim_description_keeps_space_before_punctuated_code() -> None:
    section = Section(("Guide", "Shebang"), 2, "Most `.py` files do not need a `#!` line.")
    assert VerbatimExtractor().extract(section, "Guide").description == (
        "Most .py files do not need a #! line."
    )


def test_verbatim_description_keeps_underscores_in_names() -> None:
    section = Section(("Guide", "Naming"), 2, "Use `module_name` and _not_ CamelCase.")
    assert VerbatimExtractor().extract(section, "Guide").description == (
        "Use module_name and not CamelCase."
    )
