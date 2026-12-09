"""The machine-readable build report (``knowledge build --report FILE``).

The report records what happened to every document of a source, so a CI job
or an operator can audit a build without parsing log lines. Its shape is
fixed by :data:`SCHEMA` (JSON Schema, draft 2020-12) and versioned by its
``format`` field; fields are only ever added within a format version.

Exit codes follow the same contract:

* 0: the build or update succeeded (with ``--strict``, no document was
  skipped).
* 1: conflicts were left unresolved, ``--check`` found pending changes, or
  ``--strict`` was set and a document was skipped.
* 2: the run failed as a whole: bad arguments, or the source itself (a
  single document, a database, a listing) could not be read.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from knowledge.compiler import BuildResult, Change, DocumentOutcome
from knowledge.exceptions import FETCH_REASONS, FetchError, KnowledgeError
from knowledge.okf.files import write_atomic
from knowledge.version import __version__

FORMAT = "knowledge-build-report/1"

SCHEMA: dict[str, Any] = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "title": "knowledge build report",
    "type": "object",
    "required": ["format", "knowledge", "command", "source", "exit_code", "documents", "summary"],
    "properties": {
        "format": {"const": FORMAT},
        "knowledge": {"type": "string"},
        "command": {"enum": ["build", "update", "check"]},
        "source": {"type": "string"},
        "exit_code": {"enum": [0, 1, 2]},
        "error": {
            "type": "object",
            "required": ["message", "reason"],
            "properties": {
                "message": {"type": "string"},
                "reason": {"enum": [*FETCH_REASONS, "error"]},
            },
        },
        "documents": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["path", "status", "seconds"],
                "properties": {
                    "path": {"type": "string"},
                    "status": {"enum": ["read", "unchanged", "skipped"]},
                    "reason": {"enum": list(FETCH_REASONS)},
                    "detail": {"type": "string"},
                    "seconds": {"type": "number", "minimum": 0},
                    "pages": {"type": "integer", "minimum": 0},
                    "ocr_pages": {"type": "integer", "minimum": 0},
                },
                "additionalProperties": False,
            },
        },
        "summary": {
            "type": "object",
            "required": ["documents", "changes"],
            "properties": {
                "documents": {
                    "type": "object",
                    "properties": {
                        "read": {"type": "integer"},
                        "unchanged": {"type": "integer"},
                        "skipped": {"type": "integer"},
                    },
                },
                "changes": {"type": "object", "additionalProperties": {"type": "integer"}},
                "files_written": {"type": "integer"},
            },
        },
        "ocr": {
            "type": "object",
            "properties": {
                "pages": {"type": "integer", "minimum": 0},
                "cached": {"type": "integer", "minimum": 0},
                "budget": {"type": "integer", "minimum": 0},
            },
        },
    },
}


def summarize(
    documents: list[DocumentOutcome], changes: list[Change], result: BuildResult | None
) -> dict[str, Any]:
    """Counts documents by status and changes by verb.

    Args:
        documents: Per-document outcomes.
        changes: Planned or applied changes.
        result: The applied build, when files were written.

    Returns:
        The report's ``summary`` object.
    """
    by_status = {"read": 0, "unchanged": 0, "skipped": 0}
    for document in documents:
        by_status[document.status] += 1
    verbs: dict[str, int] = {}
    for change in changes:
        verbs[change.verb] = verbs.get(change.verb, 0) + 1
    summary: dict[str, Any] = {"documents": by_status, "changes": dict(sorted(verbs.items()))}
    if result is not None:
        summary["files_written"] = len(result.files_written)
    return summary


def report(
    command: str,
    source: str,
    exit_code: int,
    documents: list[DocumentOutcome],
    changes: list[Change],
    result: BuildResult | None = None,
    ocr: dict[str, int] | None = None,
    error: KnowledgeError | None = None,
) -> dict[str, Any]:
    """Assembles a report.

    Args:
        command: ``build``, ``update``, or ``check``.
        source: The source location, with any credentials removed.
        exit_code: What the command exits with.
        documents: Per-document outcomes (empty when the run failed early).
        changes: Planned or applied changes.
        result: The applied build, if any.
        ocr: OCR counters (pages, cached, budget), when OCR was on.
        error: The error that failed the whole run, if any.

    Returns:
        Data matching :data:`SCHEMA`.
    """
    data: dict[str, Any] = {
        "format": FORMAT,
        "knowledge": __version__,
        "command": command,
        "source": source,
        "exit_code": exit_code,
        "documents": [document.as_dict() for document in documents],
        "summary": summarize(documents, changes, result),
    }
    if ocr is not None:
        data["ocr"] = ocr
    if error is not None:
        reason = error.reason if isinstance(error, FetchError) else "error"
        data["error"] = {"message": str(error), "reason": reason}
    return data


def write(path: str | os.PathLike[str], data: dict[str, Any]) -> None:
    """Writes a report atomically (a partial report is never left behind).

    Args:
        path: The report file.
        data: The report.
    """
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    write_atomic(target, json.dumps(data, indent=2, sort_keys=True) + "\n")
