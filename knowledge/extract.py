"""Turning a source section into a concept draft, with checkable evidence.

Every :class:`Extractor` returns a :class:`Draft`: the concept body plus the
claims it makes, each tied to a quote that should appear verbatim in the
section. :class:`QuoteCheck` then confirms the quotes mechanically. Only a
draft whose quotes are all found earns a ``process:`` verification, which
makes "machine-confirmed" mean something a reader can re-run.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, override

from knowledge.exceptions import ExtractionError
from knowledge.okf.files import write_atomic
from knowledge.sources import Section, normalize_text, rendered_text
from knowledge.version import __version__

PROMPT_VERSION = "2"
SENTENCE_END = re.compile(r"(?<=[.!?])\s+(?=[A-Z`\[(])")
FENCE = re.compile(r"^\s*```[^\n]*$")
MARKDOWN_LINK = re.compile(r"\[([^\]]*)\]\([^)]*\)")

PROMPT = """\
You turn one section of a technical document into a knowledge concept for \
an AI agent. Be faithful: add nothing the section does not say.

Document: {document}
Section path: {path}

Section content:
<<<
{content}
>>>

Return only a JSON object with these keys:
- "description": one sentence, at most 30 words, saying what this concept \
tells the reader. It is used to route questions to the concept.
- "type": a short concept type, such as "Rule", "Guideline", "Definition", \
"Procedure", "Reference".
- "tags": 1 to 4 lowercase tags.
- "body": the concept in clean Markdown. Keep every rule, exception, number, \
and code example from the section; you may tighten wording and structure. \
Use "##" or lower headings only. Do not add a title heading.
- "claims": up to 8 objects {{"statement": ..., "quote": ...}}. Each \
statement is one factual claim the body makes. Each quote is copied \
character for character from the section content (5 to 40 words, within \
one sentence or list item) and supports the statement.
"""


@dataclass(frozen=True)
class Claim:
    """A statement the concept makes and the source text that supports it."""

    statement: str
    quote: str


@dataclass
class Draft:
    """What an extractor proposes for one concept.

    Attributes:
        description: One-sentence routing summary.
        type: Concept type.
        tags: Category tags.
        body: Markdown body, without a title heading.
        claims: Claims with supporting quotes.
    """

    description: str
    type: str
    tags: list[str]
    body: str
    claims: list[Claim] = field(default_factory=list)

    def as_json(self) -> dict[str, Any]:
        """Returns the draft as JSON-ready data."""
        return asdict(self)

    @classmethod
    def from_json(cls, data: dict[str, Any]) -> Draft:
        """Builds a draft from model output, tolerating loose shapes.

        Args:
            data: Parsed JSON.

        Returns:
            A draft.

        Raises:
            ExtractionError: When the body is missing.
        """
        body = data.get("body")
        if not isinstance(body, str) or not body.strip():
            raise ExtractionError("extraction returned no body")
        claims = [
            Claim(str(item.get("statement", "")), str(item.get("quote", "")))
            for item in data.get("claims") or []
            if isinstance(item, dict) and item.get("quote")
        ]
        tags = data.get("tags") or []
        if isinstance(tags, str):
            tags = [part for part in re.split(r"[,;]", tags)]
        return cls(
            description=str(data.get("description") or "").strip(),
            type=str(data.get("type") or "Reference").strip() or "Reference",
            tags=[str(tag).strip().lower() for tag in tags if str(tag).strip()][:4],
            body=body.strip() + "\n",
            claims=claims,
        )


@dataclass(frozen=True)
class QuoteResult:
    """Outcome of checking a draft's quotes against its section."""

    found: list[str]
    missing: list[str]

    @property
    def passed(self) -> bool:
        """True when there is at least one quote and none is missing."""
        return bool(self.found) and not self.missing


class QuoteCheck:
    """Confirms that every quote appears in the section text."""

    actor = "process:knowledge-quotecheck"

    @staticmethod
    def run(draft: Draft, section: Section) -> QuoteResult:
        """Checks each quote after normalizing both sides to rendered text.

        Args:
            draft: The extractor's draft.
            section: The section the draft came from.

        Returns:
            Which quotes were found and which were not.
        """
        haystack = rendered_text(section.text)
        found: list[str] = []
        missing: list[str] = []
        for claim in draft.claims:
            needle = rendered_text(claim.quote)
            (found if needle and needle in haystack else missing).append(claim.quote)
        return QuoteResult(found, missing)


class Extractor:
    """Produces a :class:`Draft` for a section. Subclasses choose how."""

    @property
    def actor(self) -> str:
        """The ``generated.by`` actor for concepts this extractor writes."""
        return f"knowledge/{__version__}"

    @property
    def fingerprint(self) -> str:
        """Identifies the extractor configuration, for caching."""
        return self.actor

    def extract(self, section: Section, document: str) -> Draft:
        """Drafts a concept.

        Args:
            section: The (merged) section to turn into a concept.
            document: Title of the source document, for context.

        Returns:
            The draft.
        """
        raise NotImplementedError


class VerbatimExtractor(Extractor):
    """Copies the section as the body. Offline, deterministic, free.

    Each paragraph becomes a claim quoting itself, so the quote check
    confirms that the body is the source text.
    """

    @override
    def extract(self, section: Section, document: str) -> Draft:
        del document
        body = section.text.strip() + "\n"
        paragraphs = [p for p in re.split(r"\n\s*\n", section.text) if normalize_text(p)]
        prose = [
            p
            for p in paragraphs
            if not FENCE.match(p.splitlines()[0]) and not p.lstrip().startswith(("#", "|"))
        ]
        claims = [Claim(normalize_text(p)[:200], p) for p in paragraphs]
        first = plain_sentence(prose[0]) if prose else section.title
        sentence = SENTENCE_END.split(first, maxsplit=1)[0]
        description = sentence if len(sentence) <= 200 else sentence[:197].rstrip() + "..."
        groups = [Section((part,), 1, "").title.lower() for part in section.path[1:-1]]
        tags = [group for group in groups if group][:2]
        return Draft(description, "Reference", tags, body, claims)


class LlmExtractor(Extractor):
    """Asks a model (through litellm) for a faithful rewrite with quotes."""

    def __init__(
        self, model: str, temperature: float | None = None, max_tokens: int = 16000
    ) -> None:
        """Configures the model call.

        Args:
            model: A litellm model id, for example ``"anthropic/claude-sonnet-5-5"``.
            temperature: Sampling temperature; None uses the provider default
                (some models accept only their default).
            max_tokens: Output limit per section.
        """
        self.model = model
        self.temperature = temperature
        self.max_tokens = max_tokens

    @property
    @override
    def actor(self) -> str:
        return f"knowledge/{__version__}+{self.model}"

    @property
    @override
    def fingerprint(self) -> str:
        temperature = "default" if self.temperature is None else self.temperature
        return f"{self.model}|prompt-{PROMPT_VERSION}|t{temperature}"

    @override
    def extract(self, section: Section, document: str) -> Draft:
        prompt = PROMPT.format(
            document=document, path=" > ".join(section.path), content=section.text
        )
        last_error: Exception | None = None
        for _ in range(2):
            text = self.complete(prompt)
            try:
                return Draft.from_json(json.loads(strip_fence(text)))
            except (json.JSONDecodeError, ExtractionError, AttributeError) as error:
                last_error = error
        raise ExtractionError(f"model output was not a usable draft: {last_error}")

    def complete(self, prompt: str) -> str:
        """Sends one prompt and returns the reply text.

        Args:
            prompt: The user message.

        Returns:
            The model's text reply.

        Raises:
            ExtractionError: When the call fails.
        """
        os.environ.setdefault("LITELLM_LOCAL_MODEL_COST_MAP", "True")
        import litellm

        options: dict[str, Any] = {"max_tokens": self.max_tokens, "timeout": 300}
        if self.temperature is not None:
            options["temperature"] = self.temperature
        try:
            response = litellm.completion(
                model=self.model, messages=[{"role": "user", "content": prompt}], **options
            )
        except Exception as error:  # litellm raises many provider-specific types.
            raise ExtractionError(f"model call failed: {error}") from error
        return str(response.choices[0].message.content or "")


class CachedExtractor(Extractor):
    """Wraps another extractor and stores its drafts on disk.

    The cache key covers the extractor fingerprint, the prompt version, and
    the section digest, so an unchanged section never costs a model call and
    a committed cache makes a build replayable byte for byte.
    """

    def __init__(self, inner: Extractor, directory: str | os.PathLike[str]) -> None:
        """Creates the cache.

        Args:
            inner: The extractor to call on a miss.
            directory: Where cached drafts live.
        """
        self.inner = inner
        self.directory = Path(directory)
        self.hits = 0
        self.misses = 0

    @property
    @override
    def actor(self) -> str:
        return self.inner.actor

    @property
    @override
    def fingerprint(self) -> str:
        return self.inner.fingerprint

    def key(self, section: Section) -> str:
        """Returns the cache key for a section."""
        material = f"{self.inner.fingerprint}\x1f{section.digest}"
        return hashlib.sha256(material.encode("utf-8")).hexdigest()

    @override
    def extract(self, section: Section, document: str) -> Draft:
        path = self.directory / f"{self.key(section)}.json"
        if path.is_file():
            try:
                cached = Draft.from_json(json.loads(path.read_text(encoding="utf-8")))
            except (ValueError, KeyError, TypeError):
                pass  # a damaged entry (from an older, non-atomic write) is a miss
            else:
                self.hits += 1
                return cached
        self.misses += 1
        draft = self.inner.extract(section, document)
        self.directory.mkdir(parents=True, exist_ok=True)
        write_atomic(path, json.dumps(draft.as_json(), indent=2, sort_keys=True))
        return draft


def plain_sentence(text: str) -> str:
    """Turns a Markdown paragraph into plain prose for a description.

    Unlike :func:`normalize_text`, underscores inside words survive, so
    names such as ``module_name`` stay readable.

    Args:
        text: A Markdown paragraph.

    Returns:
        One line of plain text.
    """
    text = MARKDOWN_LINK.sub(r"\1", text)
    text = re.sub(r"<!--.*?-->|<a\s[^>]*>\s*</a>", "", text, flags=re.DOTALL)
    text = text.replace("`", "")
    text = re.sub(r"(?<!\w)(\*{1,2}|_{1,2})(?=\S)(.+?)(?<=\S)\1(?!\w)", r"\2", text)
    return re.sub(r"\s+([.,;:!?])(?=\s|$)", r"\1", " ".join(text.split()))


def strip_fence(text: str) -> str:
    """Removes a surrounding Markdown code fence from model output.

    Args:
        text: Model reply.

    Returns:
        The JSON text inside the fence, or the input stripped.
    """
    text = text.strip()
    match = re.match(r"^```(?:json)?\s*\n(.*)\n```$", text, re.DOTALL | re.IGNORECASE)
    if match:
        return match.group(1)
    start, end = text.find("{"), text.rfind("}")
    return text[start : end + 1] if start != -1 and end > start else text
