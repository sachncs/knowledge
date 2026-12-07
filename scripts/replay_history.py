"""Replays the history of the Google Python Style Guide through ``knowledge update``.

Each of the N most recent commits that touched ``pyguide.md`` is compiled,
oldest first, into one bundle with the offline :class:`VerbatimExtractor`.
For every step the harness compares three sets of concept ids:

* expected: ids added, removed, whose section digest changed, or whose
  in-document links (``](#anchor)``) now point at a different concept,
  computed independently by running ``Outline(2).plan()`` on the previous
  and current versions;
* actual: ids the :class:`BuildResult` reports as added, regenerated or
  retired;
* files changed: concept files whose bytes differ on disk (``index.md`` and
  ``log.md`` are ignored).

It also lints the bundle after each step, rebuilds once more to confirm
that an unchanged source writes nothing, and builds the same version into an
empty bundle to confirm that the incrementally updated concepts say exactly
what a fresh build says (body, title and description of every concept the
fresh build has, compared with whitespace collapsed, because section digests
deliberately ignore reflowed text).

Usage::

    python scripts/replay_history.py --repo PATH [--commits 20]
        [--out results.json] [--bundle DIR]

Exits 1 if any step mismatches, has a lint error, is not idempotent, or
leaves a concept that differs from a fresh build.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from knowledge.compiler import Added, BuildResult, Compiler, Outline, Regenerated, Retired
from knowledge.extract import VerbatimExtractor
from knowledge.okf import Bundle, Document, Linter, Severity
from knowledge.sources import Fetched, Fetcher, Source

FRAGMENT_LINK = re.compile(r"\]\(#([^)\s]+)\)")

SOURCE_URL = "https://google.github.io/styleguide/pyguide.html"
GUIDE = "pyguide.md"
IGNORED = frozenset({"index.md", "log.md"})
CHANGE_KINDS = (Added, Regenerated, Retired)


@dataclass(frozen=True)
class Commit:
    """One commit that touched the guide.

    Attributes:
        sha: Full commit hash.
        date: Committer date, in UTC, truncated to seconds.
    """

    sha: str
    date: dt.datetime


@dataclass
class StepResult:
    """What replaying one commit did.

    Attributes:
        commit: The replayed commit.
        expected: Concept ids the source change implies.
        actual: Concept ids the build reported as changed.
        files_changed: Concept ids whose files changed on disk.
        lint_errors: Lint errors after the step.
        lint_warnings: Lint warnings after the step.
        idempotent: Whether a second identical build wrote nothing.
        stale: Concept ids whose content differs from a fresh build.
    """

    commit: Commit
    expected: set[str] = field(default_factory=set)
    actual: set[str] = field(default_factory=set)
    files_changed: set[str] = field(default_factory=set)
    lint_errors: int = 0
    lint_warnings: int = 0
    idempotent: bool = True
    stale: set[str] = field(default_factory=set)

    @property
    def precision(self) -> float:
        """Share of reported changes that were expected (1.0 when none)."""
        if not self.actual:
            return 1.0
        return len(self.expected & self.actual) / len(self.actual)

    @property
    def recall(self) -> float:
        """Share of expected changes that were reported (1.0 when none)."""
        if not self.expected:
            return 1.0
        return len(self.expected & self.actual) / len(self.expected)

    @property
    def is_exact(self) -> bool:
        """Whether expected, reported and on-disk changes all agree."""
        return self.expected == self.actual == self.files_changed

    @property
    def passed(self) -> bool:
        """Whether the step is exact, lint-clean and idempotent."""
        return self.is_exact and self.lint_errors == 0 and self.idempotent and not self.stale

    def as_dict(self) -> dict[str, Any]:
        """The JSON form of the step."""
        return {
            "sha": self.commit.sha,
            "date": self.commit.date.isoformat().replace("+00:00", "Z"),
            "expected": sorted(self.expected),
            "actual": sorted(self.actual),
            "files_changed": sorted(self.files_changed),
            "precision": round(self.precision, 4),
            "recall": round(self.recall, 4),
            "lint_errors": self.lint_errors,
            "lint_warnings": self.lint_warnings,
            "idempotent": self.idempotent,
            "fresh_equivalent": not self.stale,
            "stale": sorted(self.stale),
        }


def summarize(steps: list[StepResult]) -> dict[str, Any]:
    """Aggregates step results.

    Args:
        steps: Results in replay order.

    Returns:
        The summary mapping written to the results JSON.
    """
    return {
        "commits": len(steps),
        "exact_matches": sum(1 for step in steps if step.is_exact),
        "total_expected": sum(len(step.expected) for step in steps),
        "total_actual": sum(len(step.actual) for step in steps),
        "false_positives": sum(len(step.actual - step.expected) for step in steps),
        "false_negatives": sum(len(step.expected - step.actual) for step in steps),
        "all_lint_clean": all(step.lint_errors == 0 for step in steps),
        "all_idempotent": all(step.idempotent for step in steps),
        "all_fresh_equivalent": all(not step.stale for step in steps),
    }


class HistoryReplay:
    """Replays a file's git history into one bundle and checks each update."""

    def __init__(
        self,
        repo: str | Path,
        bundle: str | Path,
        workdir: str | Path,
        commits: int = 20,
        path: str = GUIDE,
        source_url: str = SOURCE_URL,
    ) -> None:
        """Configures the replay.

        Args:
            repo: A local git clone; it is only read.
            bundle: The bundle directory to build into.
            workdir: Scratch directory for the source file of each version.
            commits: How many of the most recent commits to replay.
            path: Repository path of the guide.
            source_url: Canonical URL recorded as the source.
        """
        self.repo = Path(repo)
        self.bundle = Path(bundle)
        self.workdir = Path(workdir)
        self.source_file = self.workdir / Path(path).name
        self.count = commits
        self.path = path
        self.source_url = source_url
        self.outline = Outline(2)

    def git(self, *args: str) -> str:
        """Runs a read-only git command in the repository and returns stdout."""
        command = ["git", "-C", str(self.repo), *args]
        return subprocess.run(command, check=True, capture_output=True, text=True).stdout

    def commits(self) -> list[Commit]:
        """The most recent commits touching the guide, oldest first."""
        log = self.git("log", f"-n{self.count}", "--format=%H %cI", "--", self.path)
        found = []
        for line in log.splitlines():
            sha, stamp = line.split()
            date = dt.datetime.fromisoformat(stamp).astimezone(dt.UTC).replace(microsecond=0)
            found.append(Commit(sha, date))
        return list(reversed(found))

    def read(self, commit: Commit) -> str:
        """The guide's text at a commit."""
        return self.git("show", f"{commit.sha}:{self.path}")

    def digests(self, text: str | None) -> dict[str, str]:
        """Maps each planned concept id to its section digest and link targets.

        A concept must change when its text changes, and also when a
        fragment link in it starts pointing at a different concept (for
        example because a heading gained an anchor).
        """
        if text is None:
            return {}
        fetched = Fetched(str(self.source_file), text, "text/markdown")
        planned, _ = self.outline.plan(Source.open(fetched))
        owner = {
            anchor: item.concept_id
            for item in reversed(planned)
            for anchor in (*item.section.inner_anchors, *item.section.anchors)
        }
        result = {}
        for item in planned:
            fragments = sorted(set(FRAGMENT_LINK.findall(item.section.text)))
            targets = ",".join(f"{name}>{owner.get(name, '')}" for name in fragments)
            result[item.concept_id] = f"{item.section.digest}|{targets}"
        return result

    @staticmethod
    def expected_changes(before: dict[str, str], after: dict[str, str]) -> set[str]:
        """Ids added, removed, or whose digest changed between two plans."""
        return {key for key in before.keys() | after.keys() if before.get(key) != after.get(key)}

    def snapshot(self) -> dict[str, str]:
        """SHA-256 of every concept file, keyed by concept id."""
        if not self.bundle.is_dir():
            return {}
        return {
            path.relative_to(self.bundle).with_suffix("").as_posix(): hashlib.sha256(
                path.read_bytes()
            ).hexdigest()
            for path in self.bundle.rglob("*.md")
            if path.name not in IGNORED
        }

    def build(self, date: dt.datetime, bundle: Path | None = None) -> BuildResult:
        """Compiles the current source file into a bundle (default: the replay bundle)."""
        compiler = Compiler(
            VerbatimExtractor(),
            outline=Outline(2),
            clock=lambda: date,
            source_url=self.source_url,
        )
        source = Source.open(Fetcher().read_file(str(self.source_file)))
        return compiler.build(source, bundle or self.bundle)

    @staticmethod
    def content(path: Path) -> tuple[str, str, str]:
        """The title, description and body of a concept file, whitespace collapsed."""
        document = Document(path.read_text(encoding="utf-8"))
        fields = (document.get("title", ""), document.get("description", ""), document.body)
        title, description, body = (" ".join(str(item).split()) for item in fields)
        return title, description, body

    def stale_concepts(self, date: dt.datetime) -> set[str]:
        """Concept ids whose content differs from a fresh build of the same source."""
        fresh = self.workdir / "fresh"
        shutil.rmtree(fresh, ignore_errors=True)
        self.build(date, fresh)
        stale = set()
        for path in fresh.rglob("*.md"):
            if path.name in IGNORED:
                continue
            relative = path.relative_to(fresh)
            current = self.bundle / relative
            if not current.is_file() or self.content(current) != self.content(path):
                stale.add(relative.with_suffix("").as_posix())
        shutil.rmtree(fresh)
        return stale

    def lint(self, date: dt.datetime) -> tuple[int, int]:
        """Error and warning counts for the bundle."""
        report = Linter(Bundle(self.bundle), now=date).run()
        return report.count(Severity.ERROR), report.count(Severity.WARNING)

    def step(self, commit: Commit, previous: str | None) -> tuple[StepResult, str]:
        """Replays one commit.

        Args:
            commit: The commit to compile.
            previous: The guide text at the previous replayed commit, if any.

        Returns:
            The step result and the guide text at this commit.
        """
        text = self.read(commit)
        self.source_file.write_text(text, encoding="utf-8")
        result = StepResult(commit)
        result.expected = self.expected_changes(self.digests(previous), self.digests(text))
        before = self.snapshot()
        build = self.build(commit.date)
        after = self.snapshot()
        result.actual = {
            change.concept_id for change in build.changes if isinstance(change, CHANGE_KINDS)
        }
        result.files_changed = {
            key for key in before.keys() | after.keys() if before.get(key) != after.get(key)
        }
        result.lint_errors, result.lint_warnings = self.lint(commit.date)
        again = self.build(commit.date)
        result.idempotent = again.is_noop and self.snapshot() == after
        result.stale = self.stale_concepts(commit.date)
        return result, text

    def run(self) -> list[StepResult]:
        """Replays every selected commit, oldest first."""
        steps: list[StepResult] = []
        previous: str | None = None
        for commit in self.commits():
            result, previous = self.step(commit, previous)
            steps.append(result)
        return steps


def table(steps: list[StepResult]) -> str:
    """A short fixed-width table of step results."""
    header = f"{'sha':<10} {'date':<10} {'exp':>4} {'act':>4} {'disk':>4} "
    header += f"{'prec':>5} {'rec':>5} {'err':>4} {'warn':>4} {'idem':>4} {'stale':>5}  ok"
    lines = [header]
    for step in steps:
        lines.append(
            f"{step.commit.sha[:10]:<10} {step.commit.date.date().isoformat():<10} "
            f"{len(step.expected):>4} {len(step.actual):>4} {len(step.files_changed):>4} "
            f"{step.precision:>5.2f} {step.recall:>5.2f} {step.lint_errors:>4} "
            f"{step.lint_warnings:>4} {'yes' if step.idempotent else 'no':>4} "
            f"{len(step.stale):>5}  "
            f"{'yes' if step.passed else 'NO'}"
        )
    return "\n".join(lines)


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    """Parses command-line arguments."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--repo", required=True, help="local clone of google/styleguide")
    parser.add_argument("--commits", type=int, default=20, help="recent commits to replay")
    parser.add_argument("--out", help="path for the results JSON")
    parser.add_argument("--bundle", help="bundle directory (default: a fresh temporary dir)")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    """Runs the replay and returns the process exit status."""
    args = parse_args(argv)
    with tempfile.TemporaryDirectory(prefix="replay-") as scratch:
        bundle = Path(args.bundle) if args.bundle else Path(scratch) / "bundle"
        workdir = Path(scratch) / "source"
        workdir.mkdir()
        steps = HistoryReplay(args.repo, bundle, workdir, commits=args.commits).run()
    summary = summarize(steps)
    print(table(steps))
    print(json.dumps(summary, indent=2))
    if args.out:
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        payload = {"commits": [step.as_dict() for step in steps], "summary": summary}
        out.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return 0 if steps and all(step.passed for step in steps) else 1


if __name__ == "__main__":
    sys.exit(main())
