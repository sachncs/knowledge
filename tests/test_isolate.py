"""Tests for per-document limits and the failure contract.

Covers knowledge.isolate (time, memory, crash containment), the reason codes
on FetchError, per-document outcomes in the compiler, the JSON build report
and its schema, the CLI exit codes, and the size limits.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import pickle
import shutil
import sys
import time
from pathlib import Path
from typing import Any

import jsonschema
import pytest

from knowledge.cli import EXIT_ERROR, EXIT_FAIL, EXIT_OK, main, public_location
from knowledge.compiler import Compiler
from knowledge.corpus import Corpus
from knowledge.database import connect_args
from knowledge.exceptions import FETCH_REASONS, FetchError
from knowledge.extract import VerbatimExtractor
from knowledge.isolate import NO_LIMITS, Limits, run_limited
from knowledge.report import SCHEMA
from knowledge.sources import Fetcher

FIXTURES = Path(__file__).parent / "fixtures" / "pdf"
AT = "2026-12-01T00:00:00Z"
LINUX = sys.platform.startswith("linux")


# Functions run in the child process: module-level, so they can be pickled.


def add(left: int, right: int) -> int:
    return left + right


def sleep_forever() -> None:
    time.sleep(3600)


def refuse() -> None:
    raise FetchError("doc.pdf: the PDF is encrypted", "encrypted")


def die() -> None:
    os._exit(7)


def allocate(mebibytes: int) -> int:
    block = bytearray(mebibytes * 1024 * 1024)
    return len(block)


def explode() -> None:
    raise RecursionError("too deep")


# knowledge.isolate


def test_a_result_comes_back_from_the_child() -> None:
    assert run_limited(add, (2, 3), Limits(timeout=30, memory=0), "doc") == 5


def test_no_limits_runs_in_process() -> None:
    assert not NO_LIMITS.isolated
    assert run_limited(os.getpid, (), NO_LIMITS, "doc") == os.getpid()
    assert run_limited(os.getpid, (), Limits(timeout=30, memory=0), "doc") != os.getpid()


def test_a_hung_parse_is_killed_at_the_time_limit() -> None:
    started = time.monotonic()
    with pytest.raises(FetchError, match="longer than 0.5 s") as caught:
        run_limited(sleep_forever, (), Limits(timeout=0.5, memory=0), "slow.pdf")
    assert caught.value.reason == "timeout"
    assert time.monotonic() - started < 10


def test_the_parsers_own_refusal_keeps_its_reason() -> None:
    with pytest.raises(FetchError, match="encrypted") as caught:
        run_limited(refuse, (), Limits(timeout=30, memory=0), "doc.pdf")
    assert caught.value.reason == "encrypted"


def test_a_dying_child_is_a_crash_not_a_dead_build() -> None:
    with pytest.raises(FetchError, match="exit code 7") as caught:
        run_limited(die, (), Limits(timeout=30, memory=0), "bad.pdf")
    assert caught.value.reason == "crash"


def test_an_unexpected_exception_is_a_crash() -> None:
    with pytest.raises(FetchError, match="RecursionError: too deep") as caught:
        run_limited(explode, (), Limits(timeout=30, memory=0), "bad.pdf")
    assert caught.value.reason == "crash"


@pytest.mark.skipif(not LINUX, reason="only Linux enforces RLIMIT_AS")
def test_memory_over_the_limit_is_refused() -> None:
    with pytest.raises(FetchError, match="more than 256 MiB") as caught:
        run_limited(allocate, (1024,), Limits(timeout=30, memory=256), "big.pdf")
    assert caught.value.reason == "memory"
    assert run_limited(allocate, (16,), Limits(timeout=30, memory=256), "small.pdf") > 0


# FetchError reasons and size limits


def test_reasons_are_validated_and_survive_pickling() -> None:
    with pytest.raises(ValueError, match="unknown fetch reason"):
        FetchError("x", "nonsense")
    error = pickle.loads(pickle.dumps(FetchError("doc.pdf: slow", "timeout")))
    assert (str(error), error.reason) == ("doc.pdf: slow", "timeout")
    assert FetchError("x").reason == "unreadable"
    assert len(set(FETCH_REASONS)) == len(FETCH_REASONS)


def test_a_local_file_over_the_size_limit_is_refused(tmp_path: Path) -> None:
    big = tmp_path / "big.md"
    big.write_bytes(b"# Big\n\n" + b"x" * 2048)
    with pytest.raises(FetchError, match="over the 1024 limit") as caught:
        Fetcher(max_bytes=1024).fetch(str(big))
    assert caught.value.reason == "too-large"


# Outcomes, report, exit codes


def folder(tmp_path: Path) -> Path:
    docs = tmp_path / "docs"
    docs.mkdir()
    (docs / "guide.md").write_text("# Guide\n\n## Use\n\nRun it.\n", encoding="utf-8")
    shutil.copy(FIXTURES / "running-header.pdf", docs / "manual.pdf")
    (docs / "broken.pdf").write_bytes((FIXTURES / "running-header.pdf").read_bytes()[:3000])
    return docs


def test_each_document_has_an_outcome(tmp_path: Path) -> None:
    docs, root = folder(tmp_path), tmp_path / "bundle"
    at = dt.datetime(2026, 12, 1, tzinfo=dt.UTC)
    result = Compiler(VerbatimExtractor(), clock=lambda: at).build(Corpus.open(str(docs)), root)
    outcomes = {document.relpath: document for document in result.documents}
    assert outcomes["guide.md"].status == "read" and outcomes["guide.md"].pages is None
    assert outcomes["manual.pdf"].status == "read" and outcomes["manual.pdf"].pages == 5
    assert outcomes["broken.pdf"].status == "skipped"
    assert outcomes["broken.pdf"].reason == "parse"
    assert [document.relpath for document in result.skipped] == ["broken.pdf"]

    again = Compiler(VerbatimExtractor(), clock=lambda: at).build(Corpus.open(str(docs)), root)
    statuses = {document.relpath: document.status for document in again.documents}
    assert statuses == {
        "broken.pdf": "skipped",
        "guide.md": "unchanged",
        "manual.pdf": "unchanged",
    }


def read_report(path: Path) -> dict[str, Any]:
    data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    jsonschema.validate(data, SCHEMA)
    assert not path.with_name(path.name + ".part").exists()
    return data


def test_report_and_exit_codes(tmp_path: Path) -> None:
    docs, root, out = folder(tmp_path), tmp_path / "bundle", tmp_path / "report.json"
    base = [str(docs), str(root), "--offline", "--now", AT, "--report", str(out)]

    assert main(["build", *base]) == EXIT_OK  # a skipped document is a warning by default
    report = read_report(out)
    assert report["command"] == "build" and report["exit_code"] == EXIT_OK
    assert report["summary"]["documents"] == {"read": 2, "unchanged": 0, "skipped": 1}
    skipped = [d for d in report["documents"] if d["status"] == "skipped"]
    assert skipped[0]["path"] == "broken.pdf" and skipped[0]["reason"] == "parse"

    assert main(["update", *base, "--strict"]) == EXIT_FAIL
    assert read_report(out)["exit_code"] == EXIT_FAIL

    assert main(["update", *base, "--check"]) == EXIT_OK
    report = read_report(out)
    assert report["command"] == "check"
    assert report["summary"]["documents"]["unchanged"] == 2

    (docs / "broken.pdf").unlink()
    assert main(["update", *base, "--check", "--strict"]) == EXIT_OK  # nothing pending or skipped


def test_a_source_that_cannot_be_read_is_exit_2_with_a_report(tmp_path: Path) -> None:
    out = tmp_path / "report.json"
    broken = tmp_path / "broken.pdf"
    broken.write_bytes((FIXTURES / "running-header.pdf").read_bytes()[:3000])
    args = [str(broken), str(tmp_path / "b"), "--offline", "--report", str(out)]
    assert main(["build", *args]) == EXIT_ERROR
    report = read_report(out)
    assert report["exit_code"] == EXIT_ERROR
    assert report["error"]["reason"] == "parse"


def test_the_time_limit_reaches_the_cli(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    docs = tmp_path / "docs"
    docs.mkdir()
    shutil.copy(FIXTURES / "running-header.pdf", docs / "manual.pdf")
    (docs / "guide.md").write_text("# Guide\n\n## Use\n\nRun it.\n", encoding="utf-8")
    out = tmp_path / "report.json"
    args = [str(docs), str(tmp_path / "b"), "--offline", "--report", str(out)]
    assert main(["build", *args, "--doc-timeout", "0.001"]) == EXIT_OK
    outcomes = {d["path"]: d for d in read_report(out)["documents"]}
    assert outcomes["manual.pdf"]["reason"] == "timeout"
    assert outcomes["guide.md"]["status"] == "read"
    assert "longer than 0.001 s" in capsys.readouterr().err


def test_report_never_contains_database_credentials() -> None:
    url = "postgresql+psycopg://ana:hunter2@db.internal:5432/app"
    assert public_location(url) == "postgresql+psycopg://db.internal:5432/app"
    assert public_location("env:APP_DSN") == "env:APP_DSN"
    assert public_location("docs/") == "docs/"


def test_database_timeouts_per_driver() -> None:
    postgres = connect_args("postgresql", 30)
    assert postgres == {"connect_timeout": 30, "options": "-c statement_timeout=30000"}
    assert connect_args("postgresql", 30, keep_options=True) == {"connect_timeout": 30}
    assert connect_args("mysql", 30) == {"connect_timeout": 30, "read_timeout": 30}
    assert connect_args("sqlite", 30) == {"timeout": 30.0}
    assert connect_args("postgresql", 0) == {}
    assert connect_args("oracle", 30) == {}
