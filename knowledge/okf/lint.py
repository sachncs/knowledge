"""Runs every check on a bundle and renders the result.

:class:`Linter` asks each file to check itself and adds the few checks that
span the whole bundle. :class:`Reporter` subclasses turn the same
:class:`Report` into text, JSON, or SARIF.
"""

from __future__ import annotations

import datetime as dt
import json
from dataclasses import dataclass, field
from typing import override

from knowledge.okf.bundle import Bundle
from knowledge.okf.files import MarkdownFile
from knowledge.okf.findings import Finding, FindingList, Severity

SPEC_URL = (
    "https://github.com/open-knowledge-format/open-knowledge-format/blob/"
    "527e81aff55992be21507e97004286789126f88c/SPEC.md"
)


@dataclass
class Report:
    """The outcome of linting one bundle.

    Attributes:
        bundle: The bundle that was checked.
        findings: Every finding, in file order.
        files_checked: Number of Markdown files examined.
    """

    bundle: Bundle
    findings: list[Finding] = field(default_factory=list)
    files_checked: int = 0

    def count(self, severity: Severity) -> int:
        """Counts findings of one severity."""
        return sum(1 for item in self.findings if item.severity is severity)

    @property
    def is_conformant(self) -> bool:
        """Whether no finding is an error (§11.1)."""
        return self.count(Severity.ERROR) == 0

    def exit_code(self, strict: bool = False) -> int:
        """Returns the process exit status for the report.

        Args:
            strict: Also fail on warnings.

        Returns:
            0 when clean, 1 otherwise.
        """
        if not self.is_conformant:
            return 1
        return 1 if strict and self.count(Severity.WARNING) else 0


class Linter:
    """Checks a bundle against the clauses in ``spec/clauses.yaml``."""

    def __init__(self, bundle: Bundle, now: dt.datetime | None = None) -> None:
        """Creates a linter.

        Args:
            bundle: The bundle to check.
            now: Instant for staleness; defaults to the current time.
        """
        self.bundle = bundle
        self.now = now or dt.datetime.now(dt.UTC)

    def run(self) -> Report:
        """Checks every file and the bundle as a whole.

        Returns:
            The report.
        """
        report = Report(self.bundle)
        report.findings.extend(self.check_bundle())
        for item in self.bundle.files:
            if isinstance(item, MarkdownFile):
                report.files_checked += 1
            report.findings.extend(item.check(self.now))
        return report

    def check_bundle(self) -> FindingList:
        """Checks that span files: root index presence and case collisions."""
        findings = FindingList(".")
        if self.bundle.root_index is None:
            findings.warn(
                "W125",
                "OKF-8.1-declare-version",
                'add a bundle-root index.md with okf_version: "0.3" (section 8.1)',
                None,
            )
        seen: dict[str, str] = {}
        for item in self.bundle.files:
            folded = item.rel.casefold()
            if folded in seen:
                findings.warn(
                    "K302",
                    "OKF-6-percent-encoding",
                    f"{item.rel!r} and {seen[folded]!r} differ only by case (section 6)",
                    None,
                )
            seen[folded] = item.rel
        return findings


class Reporter:
    """Renders a report. Subclasses choose the format."""

    def render(self, report: Report) -> str:
        """Returns the report as text.

        Args:
            report: The report to render.

        Returns:
            The rendered output.
        """
        raise NotImplementedError


class TextReporter(Reporter):
    """One line per finding, then a verdict, like a compiler."""

    @override
    def render(self, report: Report) -> str:
        lines = []
        for item in report.findings:
            location = f"{item.path}:{item.line}" if item.line else item.path
            lines.append(f"{location}: {item.severity.value} {item.code} {item.message}")
        verdict = "conformant" if report.is_conformant else "not conformant"
        lines.append(
            f"{report.files_checked} files checked: {report.count(Severity.ERROR)} errors, "
            f"{report.count(Severity.WARNING)} warnings, {report.count(Severity.INFO)} info. "
            f"The bundle is {verdict}."
        )
        return "\n".join(lines)


class JsonReporter(Reporter):
    """The same shape as upstream ``validate.py --json``, plus clause ids."""

    @override
    def render(self, report: Report) -> str:
        return json.dumps(
            {
                "bundle": str(report.bundle.root),
                "okf_version": report.bundle.okf_version,
                "files_checked": report.files_checked,
                "errors": report.count(Severity.ERROR),
                "warnings": report.count(Severity.WARNING),
                "info": report.count(Severity.INFO),
                "findings": [item.as_dict() for item in report.findings],
            },
            indent=2,
        )


class SarifReporter(Reporter):
    """SARIF 2.1.0, for GitHub code scanning annotations."""

    LEVELS = {Severity.ERROR: "error", Severity.WARNING: "warning", Severity.INFO: "note"}

    @override
    def render(self, report: Report) -> str:
        from knowledge.version import __version__

        codes = sorted({item.code for item in report.findings})
        rules = [{"id": code, "helpUri": SPEC_URL} for code in codes]
        results = []
        for item in report.findings:
            location: dict[str, object] = {"artifactLocation": {"uri": item.path}}
            if item.line:
                location["region"] = {"startLine": item.line}
            results.append(
                {
                    "ruleId": item.code,
                    "level": self.LEVELS[item.severity],
                    "message": {"text": item.message},
                    "locations": [{"physicalLocation": location}],
                    "properties": {"clause": item.clause},
                }
            )
        document = {
            "$schema": "https://json.schemastore.org/sarif-2.1.0.json",
            "version": "2.1.0",
            "runs": [
                {
                    "tool": {
                        "driver": {
                            "name": "knowledge",
                            "version": __version__,
                            "informationUri": "https://github.com/sachncs/knowledge",
                            "rules": rules,
                        }
                    },
                    "results": results,
                }
            ],
        }
        return json.dumps(document, indent=2)


REPORTERS: dict[str, type[Reporter]] = {
    "text": TextReporter,
    "json": JsonReporter,
    "sarif": SarifReporter,
}
