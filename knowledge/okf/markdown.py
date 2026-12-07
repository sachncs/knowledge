"""Reads the parts of a CommonMark body that OKF gives meaning to.

SPEC.md §4.2 fixes the dialect: CommonMark with GFM tables and ``[^label]``
footnotes. A real parser (markdown-it) is used rather than regular
expressions so that links inside code spans and fenced blocks are ignored,
and reference-style links count as links (§6.1).
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import cached_property

from markdown_it import MarkdownIt
from markdown_it.token import Token
from mdit_py_plugins.footnote import footnote_plugin


def parser() -> MarkdownIt:
    """Returns a parser for the OKF body dialect."""
    return MarkdownIt("commonmark").enable("table").use(footnote_plugin)


@dataclass(frozen=True)
class Link:
    """A Markdown link in a body.

    Attributes:
        target: The link destination as written (percent-encoded form).
        line: 0-based line within the body.
    """

    target: str
    line: int


@dataclass(frozen=True)
class Heading:
    """An ATX or setext heading.

    Attributes:
        level: 1 to 6.
        text: Inline text of the heading.
        line: 0-based line within the body.
    """

    level: int
    text: str
    line: int


class Body:
    """A parsed Markdown body."""

    def __init__(self, text: str) -> None:
        """Parses a body.

        Args:
            text: Markdown text after the frontmatter.
        """
        self.text = text
        self.tokens: list[Token] = parser().parse(text)

    @cached_property
    def links(self) -> list[Link]:
        """Every ``[text](target)`` and reference-style link, in order."""
        found: list[Link] = []
        for token in self.tokens:
            if token.type != "inline" or token.children is None:
                continue
            line = token.map[0] if token.map else 0
            for child in token.children:
                if child.type == "link_open":
                    href = str(child.attrs.get("href", ""))
                    found.append(Link(href, line))
        return found

    @cached_property
    def footnote_labels(self) -> list[tuple[str, int]]:
        """Labels of ``[^label]`` references with their 0-based lines."""
        found: list[tuple[str, int]] = []
        for token in self.tokens:
            if token.type != "inline" or token.children is None:
                continue
            line = token.map[0] if token.map else 0
            for child in token.children:
                if child.type == "footnote_ref":
                    found.append((str(child.meta.get("label", "")), line))
        return found

    @cached_property
    def headings(self) -> list[Heading]:
        """All headings in order."""
        found: list[Heading] = []
        for position, token in enumerate(self.tokens):
            if token.type == "heading_open":
                inline = self.tokens[position + 1]
                line = token.map[0] if token.map else 0
                found.append(Heading(int(token.tag[1]), inline.content.strip(), line))
        return found

    def fences_in_section(self, title: str) -> list[str]:
        """Returns the fenced code blocks of the first section with a title.

        The section starts at a heading whose text is ``title`` (case
        ignored) at any level and ends at the next heading of the same or a
        higher level (SPEC.md §10.3).

        Args:
            title: Section heading text, for example ``"Computation"``.

        Returns:
            The content of each fenced block, in order.
        """
        level: int | None = None
        fences: list[str] = []
        for position, token in enumerate(self.tokens):
            if token.type == "heading_open":
                depth = int(token.tag[1])
                if level is not None and depth <= level:
                    break
                text = self.tokens[position + 1].content.strip().lower()
                if level is None and text == title.lower():
                    level = depth
            elif token.type == "fence" and level is not None:
                fences.append(token.content)
        return fences
