"""Tests for the ``knowledge`` command line, driven through ``cli.main``.

Every build runs with ``--offline`` (no model calls) and a fixed ``--now``.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from knowledge import cli
from knowledge.okf import Bundle

NOW = "2026-12-01T00:00:00Z"
LATER = "2026-12-02T00:00:00Z"

GUIDE = """\
# Style Guide

Intro paragraph about the guide.

## Naming

Use snake_case for functions.

## Imports

Import modules, not names.
"""


def write(root: Path, files: dict[str, str]) -> Path:
    """Writes files (relative path -> text) under root and returns root."""
    for relative, text in files.items():
        target = root / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
    return root


def snapshot(root: Path) -> dict[str, bytes]:
    """Returns every file under root (relative path -> bytes), dot paths included."""
    return {str(p.relative_to(root)): p.read_bytes() for p in root.rglob("*") if p.is_file()}


@pytest.fixture
def guide(tmp_path: Path) -> Path:
    """A Markdown source with two concept sections."""
    return write(tmp_path, {"guide.md": GUIDE}) / "guide.md"


@pytest.fixture
def built(guide: Path, capsys: pytest.CaptureFixture[str]) -> Path:
    """A bundle compiled offline from ``guide`` at NOW."""
    bundle = guide.parent / "bundle"
    args = ["build", str(guide), str(bundle), "--offline", "--now", NOW, "--license", "CC0-1.0"]
    assert cli.main(args) == 0
    capsys.readouterr()
    return bundle


def run(capsys: pytest.CaptureFixture[str], *args: str) -> tuple[int, str, str]:
    """Runs the CLI and returns (exit status, stdout, stderr)."""
    status = cli.main(list(args))
    captured = capsys.readouterr()
    return status, captured.out, captured.err


def test_build_writes_concepts_and_prints_summary(
    guide: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """build exits 0, lists each added concept, and ends with a summary line."""
    bundle = guide.parent / "bundle"
    status, out, _ = run(capsys, "build", str(guide), str(bundle), "--offline", "--now", NOW)
    assert status == 0
    lines = out.splitlines()
    assert any(line.split() == ["added", "naming"] for line in lines)
    assert any(line.split() == ["added", "imports"] for line in lines)
    assert lines[-1].startswith("2 added, 0 regenerated, 0 retired, 0 conflict, 0 unchanged")
    assert lines[-1].endswith("file(s) written")
    assert (bundle / "naming.md").is_file()
    assert (bundle / "imports.md").is_file()
    assert Bundle(bundle).okf_version == "0.3"


def test_build_records_now_as_generated_at(built: Path) -> None:
    """--now is the instant written to generated.at."""
    concept = Bundle(built).concept("naming")
    assert concept is not None
    assert concept.document.get("generated")["at"] == NOW


def test_build_again_is_unchanged(
    guide: Path, built: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Rebuilding from the same source changes nothing."""
    before = snapshot(built)
    status, out, _ = run(capsys, "build", str(guide), str(built), "--offline", "--now", LATER)
    assert status == 0
    assert out.splitlines()[-1].startswith(
        "0 added, 0 regenerated, 0 retired, 0 conflict, 2 unchanged"
    )
    assert snapshot(built) == before


def test_update_check_clean_exits_zero(
    guide: Path, built: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """update --check on an up-to-date bundle reports nothing pending."""
    status, out, _ = run(
        capsys, "update", str(guide), str(built), "--offline", "--now", LATER, "--check"
    )
    assert status == 0
    assert out.splitlines()[-1] == "0 pending change(s)"


def test_update_check_after_source_change_exits_one_and_writes_nothing(
    guide: Path, built: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """update --check lists pending changes, exits 1, and leaves the bundle alone."""
    guide.write_text(
        GUIDE.replace("snake_case", "lower_case") + "\n## Testing\n\nWrite tests.\n",
        encoding="utf-8",
    )
    before = snapshot(built)
    status, out, _ = run(
        capsys, "update", str(guide), str(built), "--offline", "--now", LATER, "--check"
    )
    assert status == 1
    lines = out.splitlines()
    assert any(line.split() == ["regenerated", "naming"] for line in lines)
    assert any(line.split() == ["added", "testing"] for line in lines)
    assert lines[-1] == "2 pending change(s)"
    assert snapshot(built) == before


def test_update_applies_source_change(
    guide: Path, built: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """update without --check rewrites the changed concept."""
    guide.write_text(GUIDE.replace("snake_case", "lower_case"), encoding="utf-8")
    status, out, _ = run(capsys, "update", str(guide), str(built), "--offline", "--now", LATER)
    assert status == 0
    assert out.splitlines()[-1].startswith("0 added, 1 regenerated")
    assert "lower_case" in (built / "naming.md").read_text(encoding="utf-8")


def test_missing_source_exits_two(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """A source that cannot be read is a runtime error reported on stderr."""
    status, out, err = run(
        capsys, "build", str(tmp_path / "absent.md"), str(tmp_path / "b"), "--offline"
    )
    assert status == 2
    assert err.startswith("knowledge: ")
    assert "absent.md" in err
    assert not (tmp_path / "b" / "index.md").exists()


def test_lint_text_on_clean_bundle(built: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """lint prints a verdict line and exits 0 for a conformant bundle."""
    status, out, _ = run(capsys, "lint", str(built), "--now", NOW)
    assert status == 0
    assert out.strip().splitlines()[-1].endswith("The bundle is conformant.")
    assert "0 errors" in out


def test_lint_json_is_valid(built: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """lint --format json prints one JSON document with counts and findings."""
    status, out, _ = run(capsys, "lint", str(built), "--format", "json", "--now", NOW)
    assert status == 0
    data = json.loads(out)
    assert data["okf_version"] == "0.3"
    assert data["errors"] == 0
    assert data["files_checked"] == 4
    assert isinstance(data["findings"], list)


@pytest.mark.clause("OKF-4-yaml-1.2-mapping")
def test_lint_error_bundle_exits_one(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """A bundle with an error finding fails lint even without --strict."""
    write(tmp_path, {"index.md": '---\nokf_version: "0.3"\n---\n', "a.md": "---\n- a\n---\nx\n"})
    status, out, _ = run(capsys, "lint", str(tmp_path))
    assert status == 1
    assert "E002" in out
    assert out.strip().splitlines()[-1].endswith("The bundle is not conformant.")


def test_lint_json_error_bundle(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """JSON findings carry path, level, code, and clause."""
    write(tmp_path, {"a.md": "---\n- a\n---\nx\n"})
    status, out, _ = run(capsys, "lint", str(tmp_path), "--format", "json")
    assert status == 1
    data = json.loads(out)
    assert data["errors"] == 1
    error = next(f for f in data["findings"] if f["level"] == "error")
    assert error == {
        "path": "a.md",
        "line": 1,
        "level": "error",
        "code": "E002",
        "clause": "OKF-4-yaml-1.2-mapping",
        "message": error["message"],
    }


def test_lint_sarif(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """SARIF output is version 2.1.0 and each result carries ruleId and clause."""
    write(tmp_path, {"a.md": "---\n- a\n---\nx\n"})
    status, out, _ = run(capsys, "lint", str(tmp_path), "--format", "sarif")
    assert status == 1
    sarif = json.loads(out)
    assert sarif["version"] == "2.1.0"
    (sarif_run,) = sarif["runs"]
    results = sarif_run["results"]
    assert {r["ruleId"] for r in results} == {"W125", "E002"}
    assert {r["properties"]["clause"] for r in results} == {
        "OKF-8.1-declare-version",
        "OKF-4-yaml-1.2-mapping",
    }
    levels = {r["ruleId"]: r["level"] for r in results}
    assert levels == {"W125": "warning", "E002": "error"}
    rule_ids = {rule["id"] for rule in sarif_run["tool"]["driver"]["rules"]}
    assert rule_ids == {"W125", "E002"}


@pytest.mark.clause("OKF-8.1-declare-version")
def test_lint_strict_fails_on_warnings(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """A warning-only bundle passes lint but fails lint --strict."""
    write(tmp_path, {"a.md": "---\ntype: Note\n---\nbody\n"})
    assert run(capsys, "lint", str(tmp_path))[0] == 0
    status, out, _ = run(capsys, "lint", str(tmp_path), "--strict")
    assert status == 1
    assert "W125" in out


def test_lint_strict_passes_clean_bundle(built: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """lint --strict exits 0 when there are no warnings."""
    assert run(capsys, "lint", str(built), "--strict", "--now", NOW)[0] == 0


def test_status_table(built: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """status prints a header and one row per concept, sorted by id."""
    status, out, _ = run(capsys, "status", str(built), "--now", NOW)
    assert status == 0
    header, *rows = out.strip().splitlines()
    assert header.split() == ["CONCEPT", "TIER", "FRESHNESS", "STATUS", "ATTESTABLE"]
    assert [row.split()[0] for row in rows] == ["imports", "naming"]
    assert rows[0].split()[3] == "stable"


def test_status_json(built: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """status --json prints one object per concept."""
    status, out, _ = run(capsys, "status", str(built), "--json", "--now", NOW)
    assert status == 0
    rows = json.loads(out)
    assert [row["concept_id"] for row in rows] == ["imports", "naming"]
    assert set(rows[0]) == {
        "concept_id",
        "type",
        "tier",
        "freshness",
        "status",
        "current_id",
        "attestable",
    }


@pytest.mark.clause("OKF-5.4-follow-superseded")
def test_status_current_skips_deprecated(built: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """status shows where a superseded concept leads; --current hides it."""
    assert run(capsys, "deprecate", str(built), "imports", "--superseded-by", "naming.md")[0] == 0
    _, out, _ = run(capsys, "status", str(built), "--json")
    rows = {row["concept_id"]: row for row in json.loads(out)}
    assert rows["imports"]["status"] == "deprecated"
    assert rows["imports"]["current_id"] == "naming"
    _, table, _ = run(capsys, "status", str(built))
    assert "-> naming" in table
    _, out, _ = run(capsys, "status", str(built), "--json", "--current")
    assert [row["concept_id"] for row in json.loads(out)] == ["naming"]


@pytest.mark.clause("OKF-5.3-tier-order")
def test_verify_human_gives_human_reviewed(built: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """verify --by human:<id> records an event and reports the new tier."""
    status, out, _ = run(capsys, "verify", str(built), "naming", "--by", "human:ana")
    assert status == 0
    assert out.strip() == "verified naming: human-reviewed"
    concept = Bundle(built).concept("naming")
    assert concept is not None
    events = concept.document.get("verified")
    assert events[-1]["by"] == "human:ana"


@pytest.mark.clause("OKF-5.3-keep-history")
def test_verify_keeps_earlier_events(built: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """A second verification appends instead of replacing."""
    before = Bundle(built).concept("naming")
    assert before is not None
    count = len(before.document.get("verified"))
    run(capsys, "verify", str(built), "naming", "--by", "human:ana")
    run(capsys, "verify", str(built), "naming", "--by", "human:bo")
    after = Bundle(built).concept("naming")
    assert after is not None
    assert [e["by"] for e in after.document.get("verified")][-2:] == ["human:ana", "human:bo"]
    assert len(after.document.get("verified")) == count + 2


def test_verify_records_the_given_instant(built: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """--now fixes the recorded time, as for build, lint, and status."""
    at = "2030-01-02T03:04:05Z"
    status, _, _ = run(capsys, "verify", str(built), "naming", "--by", "human:ana", "--now", at)
    assert status == 0
    concept = Bundle(built).concept("naming")
    assert concept is not None
    assert str(concept.document.get("verified")[-1]["at"]) == at


def test_deprecate_logs_under_the_given_day(
    built: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """--now dates the log entry, for replays."""
    status, _, _ = run(capsys, "deprecate", str(built), "naming", "--now", "2030-01-02T00:00:00Z")
    assert status == 0
    assert "## 2030-01-02" in (built / "log.md").read_text(encoding="utf-8")


def test_verify_requires_by(built: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """--by is a required option: argparse exits 2."""
    with pytest.raises(SystemExit) as raised:
        cli.main(["verify", str(built), "naming"])
    assert raised.value.code == 2
    assert "--by" in capsys.readouterr().err


@pytest.mark.clause("OKF-7-actor-forms")
def test_verify_bad_actor_exits_two(built: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """An actor that is not a section 7 form is rejected on stderr, file untouched."""
    before = (built / "naming.md").read_bytes()
    status, out, err = run(capsys, "verify", str(built), "naming", "--by", "ana")
    assert status == 2
    assert out == ""
    assert err.startswith("knowledge: ")
    assert "'ana'" in err
    assert (built / "naming.md").read_bytes() == before


def test_verify_unknown_concept_exits_two(built: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """Verifying a concept that does not exist is an error."""
    status, _, err = run(capsys, "verify", str(built), "nope", "--by", "human:ana")
    assert status == 2
    assert "nope" in err


@pytest.mark.clause("OKF-5.3-current-events-only")
def test_verify_warns_when_generated_after_now(
    guide: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Verifying content generated in the future notes that the event is not current."""
    bundle = guide.parent / "future"
    run(capsys, "build", str(guide), str(bundle), "--offline", "--now", "2999-01-01T00:00:00Z")
    status, out, err = run(capsys, "verify", str(bundle), "naming", "--by", "human:ana")
    assert status == 0
    assert out.startswith("verified naming")
    assert "not current" in err


@pytest.mark.clause("OKF-5.4-retire-not-delete")
def test_deprecate_keeps_file(built: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """deprecate sets status: deprecated and keeps the file."""
    status, out, _ = run(capsys, "deprecate", str(built), "imports")
    assert status == 0
    assert out.strip() == "deprecated imports"
    concept = Bundle(built).concept("imports")
    assert concept is not None
    assert concept.document.get("status") == "deprecated"
    assert concept.document.get("superseded_by") is None


@pytest.mark.clause("OKF-5.4-superseded-only-deprecated")
def test_deprecate_superseded_by(built: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """--superseded-by records the replacement next to status: deprecated."""
    status, _, _ = run(capsys, "deprecate", str(built), "imports", "--superseded-by", "naming.md")
    assert status == 0
    concept = Bundle(built).concept("imports")
    assert concept is not None
    assert concept.document.get("status") == "deprecated"
    assert concept.document.get("superseded_by") == "naming.md"
    assert run(capsys, "lint", str(built), "--now", NOW)[0] == 0


def test_deprecate_superseded_by_missing_target_exits_two(
    built: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A replacement that is not in the bundle is rejected and nothing is written."""
    before = (built / "imports.md").read_bytes()
    status, _, err = run(capsys, "deprecate", str(built), "imports", "--superseded-by", "gone.md")
    assert status == 2
    assert "gone.md" in err
    assert (built / "imports.md").read_bytes() == before


def test_deprecate_purge_deletes_file(built: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """--purge deletes the concept file."""
    status, out, _ = run(capsys, "deprecate", str(built), "imports", "--purge")
    assert status == 0
    assert out.startswith("deleted ")
    assert not (built / "imports.md").exists()
    assert (built / "naming.md").exists()


def test_deprecate_purge_and_superseded_by_are_exclusive(
    built: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """--purge and --superseded-by cannot be combined."""
    with pytest.raises(SystemExit) as raised:
        cli.main(["deprecate", str(built), "imports", "--purge", "--superseded-by", "naming.md"])
    assert raised.value.code == 2
    capsys.readouterr()
    assert (built / "imports.md").exists()


@pytest.mark.clause("OKF-8-subdir-index-no-frontmatter")
def test_migrate_upgrades_v01_bundle(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """migrate declares 0.3, strips subdirectory index frontmatter, and is idempotent."""
    write(
        tmp_path,
        {
            "index.md": "---\ntitle: Old\n---\n# Concepts\n",
            "sub/index.md": "---\ntitle: sub\n---\n# Sub\n",
            "sub/x.md": "---\ntype: concept\nid: x\n---\nhi\n",
        },
    )
    assert run(capsys, "lint", str(tmp_path))[0] == 1
    status, out, _ = run(capsys, "migrate", str(tmp_path))
    assert status == 0
    assert "migrated index.md" in out
    assert "migrated sub/index.md" in out
    assert out.strip().splitlines()[-1] == "2 file(s) changed"
    bundle = Bundle(tmp_path)
    assert bundle.okf_version == "0.3"
    assert "title: Old" in (tmp_path / "index.md").read_text(encoding="utf-8")
    assert not (tmp_path / "sub/index.md").read_text(encoding="utf-8").startswith("---")
    assert "id: x" in (tmp_path / "sub/x.md").read_text(encoding="utf-8")
    assert run(capsys, "lint", str(tmp_path), "--strict")[0] == 0
    assert run(capsys, "migrate", str(tmp_path))[1].strip() == "0 file(s) changed"


def test_migrate_creates_root_index(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """migrate writes a root index.md when the bundle has none."""
    write(tmp_path, {"a.md": "---\ntype: concept\n---\nhi\n"})
    status, out, _ = run(capsys, "migrate", str(tmp_path))
    assert status == 0
    assert "migrated index.md" in out
    assert Bundle(tmp_path).okf_version == "0.3"


def test_version(capsys: pytest.CaptureFixture[str]) -> None:
    """--version prints the program name and version and exits 0."""
    with pytest.raises(SystemExit) as raised:
        cli.main(["--version"])
    assert raised.value.code == 0
    assert capsys.readouterr().out.startswith("knowledge ")


def test_no_subcommand_is_usage_error(capsys: pytest.CaptureFixture[str]) -> None:
    """A subcommand is required."""
    with pytest.raises(SystemExit) as raised:
        cli.main([])
    assert raised.value.code == 2
    assert "usage" in capsys.readouterr().err


def test_bad_now_is_usage_error(built: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """--now must be an RFC 3339 date-time with an offset."""
    with pytest.raises(SystemExit) as raised:
        cli.main(["lint", str(built), "--now", "2026-12-01T00:00:00"])
    assert raised.value.code == 2
    assert "RFC 3339" in capsys.readouterr().err
