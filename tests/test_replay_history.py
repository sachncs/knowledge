"""Tests for ``scripts/replay_history.py`` on a tiny synthetic git history.

Each test builds a throwaway git repository in ``tmp_path`` whose commits
change ``pyguide.md`` in known ways, then replays it with the offline
``VerbatimExtractor``. No network or model calls are made.
"""

from __future__ import annotations

import importlib.util
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "replay_history.py"

pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="git is not installed")

FIRST = """\
# Guide

## Rules

### Alpha

Alpha rule text.

### Beta

Beta rule text.

## Style

### Gamma

Gamma style text.
"""

# Alpha changes, Gamma is removed, Delta is added, Beta is only reflowed.
SECOND = """\
# Guide

## Rules

### Alpha

Alpha rule text, now revised.

### Beta

Beta   rule
text.

## Style

### Delta

Delta style text.
"""

# Only whitespace changes.
THIRD = SECOND.replace("Delta style text.", "Delta  style\ntext.")

# A later commit adds an anchor that an unchanged section already links to.
LINKED = """\
# Guide

## Rules

### Alpha

Alpha rule text.

### Beta

Beta rule text.

## Style

### Gamma

See [beta](#beta-rule) for details.
"""

ANCHORED = LINKED.replace("### Beta", '<a id="beta-rule"></a>\n\n### Beta')


def load_script() -> ModuleType:
    """Imports the replay script as a module."""
    spec = importlib.util.spec_from_file_location("replay_history", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


replay = load_script()


def make_repo(root: Path, versions: list[str]) -> Path:
    """Creates a git repository with one commit per version of pyguide.md.

    Args:
        root: Directory to create the repository in.
        versions: File contents, oldest first.

    Returns:
        The repository path.
    """
    repo = root / "styleguide"
    repo.mkdir()
    env = dict(os.environ)
    env.update(GIT_AUTHOR_NAME="Test", GIT_AUTHOR_EMAIL="test@example.com")
    env.update(GIT_COMMITTER_NAME="Test", GIT_COMMITTER_EMAIL="test@example.com")
    subprocess.run(["git", "init", "-q", str(repo)], check=True, env=env)
    for number, text in enumerate(versions, start=1):
        (repo / "pyguide.md").write_text(text, encoding="utf-8")
        stamp = f"2026-0{number}-01T12:00:00+00:00"
        env.update(GIT_AUTHOR_DATE=stamp, GIT_COMMITTER_DATE=stamp)
        subprocess.run(["git", "-C", str(repo), "add", "pyguide.md"], check=True, env=env)
        command = ["git", "-C", str(repo), "commit", "-q", "--no-gpg-sign", "-m", f"v{number}"]
        subprocess.run(command, check=True, env=env)
    return repo


def run_replay(tmp_path: Path, versions: list[str], commits: int = 20) -> list[Any]:
    """Replays a synthetic history and returns the step results."""
    repo = make_repo(tmp_path, versions)
    workdir = tmp_path / "work"
    workdir.mkdir()
    history = replay.HistoryReplay(repo, tmp_path / "bundle", workdir, commits=commits)
    steps: list[Any] = history.run()
    return steps


def test_commits_are_replayed_oldest_first(tmp_path: Path) -> None:
    """Commits come back oldest first, limited to the requested count."""
    repo = make_repo(tmp_path, [FIRST, SECOND, THIRD])
    history = replay.HistoryReplay(repo, tmp_path / "bundle", tmp_path, commits=2)
    dates = [commit.date.month for commit in history.commits()]
    assert dates == [2, 3]


def test_expected_changes_compare_digests_per_id() -> None:
    """Added, removed and changed ids are expected; equal digests are not."""
    before = {"a": "1", "b": "2", "c": "3"}
    after = {"a": "1", "b": "9", "d": "4"}
    assert replay.HistoryReplay.expected_changes(before, after) == {"b", "c", "d"}


@pytest.mark.clause("OKF-5.4-retire-not-delete")
def test_updates_are_minimal_and_match_the_plan(tmp_path: Path) -> None:
    """Each step changes exactly the concepts whose sections changed."""
    first, second, third = run_replay(tmp_path, [FIRST, SECOND, THIRD])
    assert first.expected == {"rules/alpha", "rules/beta", "style/gamma"}
    assert second.expected == {"rules/alpha", "style/gamma", "style/delta"}
    assert third.expected == set()
    for step in (first, second, third):
        assert step.expected == step.actual == step.files_changed
        assert step.precision == step.recall == 1.0
        assert step.lint_errors == 0
        assert step.idempotent
        assert step.passed
    gamma = (tmp_path / "bundle" / "style" / "gamma.md").read_text(encoding="utf-8")
    assert "status: deprecated" in gamma


def test_summary_counts_steps(tmp_path: Path) -> None:
    """The summary aggregates expected and reported changes."""
    steps = run_replay(tmp_path, [FIRST, SECOND, THIRD])
    summary = replay.summarize(steps)
    assert summary["commits"] == 3
    assert summary["exact_matches"] == 3
    assert summary["total_expected"] == summary["total_actual"] == 6
    assert summary["false_positives"] == summary["false_negatives"] == 0
    assert summary["all_lint_clean"] and summary["all_idempotent"]


def test_main_writes_results_and_exits_zero(tmp_path: Path) -> None:
    """The CLI writes per-commit results and a summary, and exits 0 when clean."""
    repo = make_repo(tmp_path, [FIRST, SECOND, THIRD])
    out = tmp_path / "results" / "replay.json"
    status = replay.main(["--repo", str(repo), "--commits", "3", "--out", str(out)])
    assert status == 0
    payload = json.loads(out.read_text(encoding="utf-8"))
    assert [step["date"] for step in payload["commits"]] == [
        "2026-01-01T12:00:00Z",
        "2026-02-01T12:00:00Z",
        "2026-03-01T12:00:00Z",
    ]
    assert payload["commits"][1]["expected"] == ["rules/alpha", "style/delta", "style/gamma"]
    assert payload["summary"]["exact_matches"] == 3


def test_reflowed_text_is_not_stale(tmp_path: Path) -> None:
    """Whitespace-only edits leave concepts equivalent to a fresh build."""
    steps = run_replay(tmp_path, [FIRST, SECOND, THIRD])
    assert all(not step.stale for step in steps)


def test_new_anchor_relinks_unchanged_concept(tmp_path: Path) -> None:
    """After an anchor is added, the incremental bundle matches a fresh build."""
    first, second = run_replay(tmp_path, [LINKED, ANCHORED])
    assert first.passed
    assert second.stale == set()
