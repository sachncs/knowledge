"""Findings that checks report about a bundle.

Codes that match a check in the upstream ``validate.py`` reuse its code
(``E0xx``, ``W1xx``, ``I2xx``) so the two tools can be compared finding by
finding. Checks that upstream does not have use ``K3xx``.
"""

from __future__ import annotations

import enum
from dataclasses import dataclass


class Severity(enum.Enum):
    """How much a finding matters.

    Only ``ERROR`` makes a bundle non-conformant (SPEC.md §11.1). Warnings
    flag values that other sections ask for; info needs no fix.
    """

    ERROR = "error"
    WARNING = "warning"
    INFO = "info"


@dataclass(frozen=True)
class Finding:
    """One problem or observation about one file.

    Attributes:
        path: Bundle-relative POSIX path, or ``"."`` for the bundle itself.
        line: 1-based line in the file, or None.
        severity: How much it matters.
        code: Stable finding code, for example ``"W115"``.
        clause: The ``spec/clauses.yaml`` id the check enforces.
        message: Human-readable explanation.
    """

    path: str
    line: int | None
    severity: Severity
    code: str
    clause: str
    message: str

    def as_dict(self) -> dict[str, object]:
        """Returns the finding as JSON-ready data."""
        return {
            "path": self.path,
            "line": self.line,
            "level": self.severity.value,
            "code": self.code,
            "clause": self.clause,
            "message": self.message,
        }


class FindingList(list[Finding]):
    """Collects findings for one file with short helpers per severity."""

    def __init__(self, path: str) -> None:
        """Creates an empty list for one file.

        Args:
            path: Bundle-relative path that every finding refers to.
        """
        super().__init__()
        self.path = path

    def error(self, code: str, clause: str, message: str, line: int | None = 1) -> None:
        """Adds an error."""
        self.append(Finding(self.path, line, Severity.ERROR, code, clause, message))

    def warn(self, code: str, clause: str, message: str, line: int | None = 1) -> None:
        """Adds a warning."""
        self.append(Finding(self.path, line, Severity.WARNING, code, clause, message))

    def info(self, code: str, clause: str, message: str, line: int | None = 1) -> None:
        """Adds an info finding."""
        self.append(Finding(self.path, line, Severity.INFO, code, clause, message))
