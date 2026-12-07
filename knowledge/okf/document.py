"""A Markdown file with YAML 1.2 frontmatter, read and written losslessly.

SPEC.md §4 asks producers to keep keys they do not know (§4.1) and not to
re-serialize values they did not change. :class:`Document` meets both by
keeping the original text and emitting it verbatim until a caller changes
something, and by using ruamel's round-trip mode, which keeps key order,
quoting, flow style, and comments of untouched values when it must re-emit.
"""

from __future__ import annotations

import enum
import io
import re
from typing import Any

from ruamel.yaml import YAML
from ruamel.yaml.comments import CommentedMap, CommentedSeq
from ruamel.yaml.constructor import DuplicateKeyError, RoundTripConstructor
from ruamel.yaml.error import YAMLError
from ruamel.yaml.nodes import ScalarNode
from ruamel.yaml.scalarstring import DoubleQuotedScalarString

DELIMITER = "---"
BOM = "﻿"

# Strings that a YAML 1.1 reader (or a careless human) would take for another
# type. §4 says producers SHOULD quote them; YAML 1.2 alone would not.
AMBIGUOUS_SCALAR = re.compile(
    r"^(?:[-+]?[\d.][\d._]*(?:[eE][-+]?\d+)?|0x[0-9a-fA-F]+|0o[0-7]+"
    r"|y|Y|yes|Yes|YES|n|N|no|No|NO|true|True|TRUE|false|False|FALSE"
    r"|on|On|ON|off|Off|OFF|null|Null|NULL|~"
    r"|\d{4}-\d{2}-\d{2}(?:[Tt ].*)?)$"
)


CORE_INT = re.compile(r"^(?:[-+]?[0-9]+|0o[0-7]+|0x[0-9a-fA-F]+)$")
CORE_FLOAT = re.compile(
    r"^(?:[-+]?(?:\.[0-9]+|[0-9]+(?:\.[0-9]*)?)(?:[eE][-+]?[0-9]+)?"
    r"|[-+]?\.(?:inf|Inf|INF)|\.(?:nan|NaN|NAN))$"
)


class CoreSchemaConstructor(RoundTripConstructor):
    """Builds values by the YAML 1.2 core schema, which SPEC.md §4 requires.

    ruamel's round-trip loader goes beyond the core schema: it builds
    timestamps and accepts ``1_000`` as an integer. Under the core schema
    both are plain strings, so a title such as ``2026-05-22`` stays text.
    """

    def construct_core_timestamp(self, node: ScalarNode) -> Any:
        """Keeps an implicit timestamp as the string it was written as."""
        return self.construct_scalar(node)

    def construct_core_int(self, node: ScalarNode) -> Any:
        """Builds an int only for core-schema integer forms."""
        text = str(self.construct_scalar(node))
        if CORE_INT.match(text):
            return super().construct_yaml_int(node)
        return text

    def construct_core_float(self, node: ScalarNode) -> Any:
        """Builds a float only for core-schema float forms."""
        text = str(self.construct_scalar(node))
        if CORE_FLOAT.match(text):
            return super().construct_yaml_float(node)
        return text


CoreSchemaConstructor.add_constructor(
    "tag:yaml.org,2002:timestamp", CoreSchemaConstructor.construct_core_timestamp
)
CoreSchemaConstructor.add_constructor(
    "tag:yaml.org,2002:int", CoreSchemaConstructor.construct_core_int
)
CoreSchemaConstructor.add_constructor(
    "tag:yaml.org,2002:float", CoreSchemaConstructor.construct_core_float
)


class FrontmatterState(enum.Enum):
    """How a file's frontmatter block parsed."""

    ABSENT = "absent"
    OK = "ok"
    INVALID = "invalid"
    DUPLICATE_KEY = "duplicate-key"
    NOT_MAPPING = "not-mapping"
    UNTERMINATED = "unterminated"


def yaml_engine() -> YAML:
    """Returns a ruamel engine configured for OKF frontmatter."""
    engine = YAML(typ="rt")
    engine.Constructor = CoreSchemaConstructor
    engine.version = (1, 2)
    engine.preserve_quotes = True
    engine.allow_duplicate_keys = False
    engine.width = 4096
    engine.indent(mapping=2, sequence=4, offset=2)
    return engine


def quote_ambiguous(value: Any) -> Any:
    """Quotes strings that look like numbers, booleans, nulls, or dates.

    Args:
        value: A value about to be written to frontmatter.

    Returns:
        The same structure with ambiguous strings double-quoted.
    """
    if isinstance(value, str) and not isinstance(value, DoubleQuotedScalarString):
        return DoubleQuotedScalarString(value) if AMBIGUOUS_SCALAR.match(value) else value
    if isinstance(value, dict):
        mapping = value if isinstance(value, CommentedMap) else CommentedMap()
        for key, item in list(value.items()):
            mapping[key] = quote_ambiguous(item)
        return mapping
    if isinstance(value, list):
        sequence = value if isinstance(value, CommentedSeq) else CommentedSeq()
        items = [quote_ambiguous(item) for item in value]
        sequence[:] = items
        return sequence
    return value


class Document:
    """A Markdown document with optional YAML frontmatter.

    The original text is the source of truth. :meth:`render` returns it
    byte for byte until :meth:`set`, :meth:`remove`, or the ``body`` setter
    changes something.
    """

    def __init__(self, text: str) -> None:
        """Parses a document.

        Args:
            text: The file content. A leading BOM is ignored.
        """
        self.text = text[1:] if text.startswith(BOM) else text
        self.state = FrontmatterState.ABSENT
        self.problem = ""
        self.problem_line = 1
        self.frontmatter: CommentedMap = CommentedMap()
        self.frontmatter_text = ""
        self.body_text = self.text
        self.body_line = 1
        self.dirty_keys: set[str] = set()
        self.original_segments: dict[str, str] = {}
        self.body_dirty = False
        self.parse()

    @classmethod
    def new(cls, frontmatter: dict[str, Any], body: str) -> Document:
        """Builds a document from values rather than text.

        Args:
            frontmatter: Keys in the order they should be written.
            body: The Markdown body.

        Returns:
            A document whose :meth:`render` emits the new content.
        """
        document = cls("")
        document.state = FrontmatterState.OK
        for key, value in frontmatter.items():
            document.set(key, value)
        document.body = body
        document.body_dirty = True
        return document

    def parse(self) -> None:
        """Splits the text and parses the frontmatter block."""
        lines = self.text.splitlines(keepends=True)
        if not lines or lines[0].rstrip("\r\n") != DELIMITER:
            return
        for index in range(1, len(lines)):
            if lines[index].rstrip("\r\n") == DELIMITER:
                self.frontmatter_text = "".join(lines[1:index])
                self.body_text = "".join(lines[index + 1 :])
                self.body_line = index + 2
                self.load_frontmatter()
                return
        self.state = FrontmatterState.UNTERMINATED
        self.problem = "the closing --- line is missing"
        self.body_text = ""

    def load_frontmatter(self) -> None:
        """Parses the frontmatter block and records its state."""
        try:
            data = yaml_engine().load(self.frontmatter_text)
        except DuplicateKeyError as error:
            self.state = FrontmatterState.DUPLICATE_KEY
            mark = error.problem_mark
            self.problem_line = (mark.line + 2) if mark is not None else 1
            self.problem = str(error.problem or "duplicate key")
            return
        except YAMLError as error:
            self.state = FrontmatterState.INVALID
            self.problem = str(error).splitlines()[0]
            return
        if data is None:
            data = CommentedMap()
        if not isinstance(data, CommentedMap):
            self.state = FrontmatterState.NOT_MAPPING
            self.problem = "frontmatter is not a YAML mapping"
            return
        self.frontmatter = data
        self.state = FrontmatterState.OK
        self.original_segments = self.split_segments()

    def split_segments(self) -> dict[str, str]:
        """Maps each top-level key to the exact source lines it occupies.

        A segment runs from the key's line to the line before the next key,
        so trailing comments travel with the key above them.

        Returns:
            Key to original text, in file order.
        """
        lines = self.frontmatter_text.splitlines(keepends=True)
        starts: list[tuple[int, str]] = []
        for key in self.frontmatter:
            try:
                line, _ = self.frontmatter.lc.key(key)
            except (KeyError, AttributeError, TypeError):
                return {}
            starts.append((int(line), str(key)))
        starts.sort()
        segments: dict[str, str] = {}
        for position, (line, key) in enumerate(starts):
            end = starts[position + 1][0] if position + 1 < len(starts) else len(lines)
            segments[key] = "".join(lines[line:end])
        if starts and starts[0][0] > 0:
            first = starts[0][1]
            segments[first] = "".join(lines[: starts[0][0]]) + segments[first]
        return segments

    @property
    def has_frontmatter(self) -> bool:
        """Whether the file starts with a frontmatter delimiter."""
        return self.state is not FrontmatterState.ABSENT

    @property
    def is_readable(self) -> bool:
        """Whether the frontmatter parsed as a mapping."""
        return self.state is FrontmatterState.OK

    @property
    def body(self) -> str:
        """The Markdown body after the frontmatter."""
        return self.body_text

    @body.setter
    def body(self, value: str) -> None:
        if value != self.body_text:
            self.body_text = value
            self.body_dirty = True

    @property
    def frontmatter_dirty(self) -> bool:
        """Whether any frontmatter key was set or removed."""
        return bool(self.dirty_keys)

    @property
    def is_dirty(self) -> bool:
        """Whether :meth:`render` would differ from the original text."""
        return self.frontmatter_dirty or self.body_dirty

    def get(self, key: str, default: Any = None) -> Any:
        """Returns a frontmatter value.

        Args:
            key: A top-level key.
            default: Returned when the key is absent.

        Returns:
            The raw value as parsed.
        """
        return self.frontmatter.get(key, default)

    def line_of(self, key: str) -> int:
        """Returns the 1-based file line of a top-level key, or 1.

        Args:
            key: A top-level key.

        Returns:
            The line number in the file.
        """
        try:
            line, _ = self.frontmatter.lc.key(key)
        except (KeyError, AttributeError, TypeError):
            return 1
        return int(line) + 2

    def set(self, key: str, value: Any) -> None:
        """Sets a frontmatter key, quoting ambiguous strings (§4).

        Setting a key to an equal value is a no-op, so untouched files stay
        byte-identical.

        Args:
            key: A top-level key.
            value: The new value.
        """
        if key in self.frontmatter and self.frontmatter[key] == value:
            return
        self.frontmatter[key] = quote_ambiguous(value)
        self.dirty_keys.add(key)

    def remove(self, key: str) -> None:
        """Removes a frontmatter key if present.

        Args:
            key: A top-level key.
        """
        if key in self.frontmatter:
            del self.frontmatter[key]
            self.dirty_keys.add(key)

    def render(self) -> str:
        """Returns the document text, re-emitting only what changed."""
        if not self.is_dirty:
            return self.text
        if not self.has_frontmatter and not self.frontmatter_dirty:
            return self.body_text
        block = self.render_frontmatter() if self.frontmatter_dirty else self.frontmatter_text
        if block and not block.endswith("\n"):
            block += "\n"
        return f"{DELIMITER}\n{block}{DELIMITER}\n{self.body_text}"

    def render_frontmatter(self) -> str:
        """Emits the frontmatter, reusing the source lines of untouched keys."""
        if not self.original_segments and self.frontmatter_text.strip():
            return self.dump(self.frontmatter)
        parts: list[str] = []
        for key in self.frontmatter:
            original = self.original_segments.get(str(key))
            if original is not None and key not in self.dirty_keys:
                parts.append(original if original.endswith("\n") else original + "\n")
            else:
                single = CommentedMap()
                single[key] = self.frontmatter[key]
                parts.append(self.dump(single))
        return "".join(parts)

    @staticmethod
    def dump(mapping: CommentedMap) -> str:
        """Serializes a mapping with the OKF engine settings.

        Args:
            mapping: The mapping to serialize.

        Returns:
            YAML text without a version directive.
        """
        stream = io.StringIO()
        engine = yaml_engine()
        engine.version = None
        engine.dump(mapping, stream)
        return stream.getvalue()
