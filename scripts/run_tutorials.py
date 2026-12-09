r"""Runs the tutorials' console sessions and checks their output (CI).

A tutorial page opts in with ``<!-- tutorial: run -->``. In its ```console
blocks, each ``$ `` line (with ``\`` continuation lines) is a command, and
the lines after it, up to the next command, are output the command must
print. A line of ``...`` stands for any number of lines, and ``...`` within
a line for any text (a time that cannot be fixed, for example). A command shown
without output must exit 0. ``$ echo $?`` prints the previous command's
exit status.

Hidden ``<!-- setup ... -->`` and ``<!-- teardown ... -->`` comments hold
shell lines that prepare and clean up (for example, start a local S3
server), and ``<!-- run ... -->`` comments hold steps that run in page order
between the visible ones (for example, upload a new object version); readers
do not see them. A ``<!-- file: NAME -->`` comment before a code block
writes that block to ``NAME`` at that point, for files a reader is told to
save. Paths under the session's directory are shown as ``/home/ana``.
Commands run in one bash session, in a
fresh directory, with ``$REPO`` set to the repository root.

Usage:
    python scripts/run_tutorials.py [PAGE.md ...]
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "site" / "src" / "pages" / "docs"
MARK = "<!-- tutorial: run -->"
CONSOLE = re.compile(r"^(?P<indent>[ \t]*)```console\n(?P<body>.*?)^(?P=indent)```", re.S | re.M)
HIDDEN_STEP = re.compile(r"<!-- run\n(.*?)-->", re.S)
FILE = re.compile(r"<!-- file: (\S+) -->\s*\n```[^\n]*\n(.*?)^```", re.S | re.M)
HIDDEN = re.compile(r"<!-- (setup|teardown)\n(.*?)-->", re.S)


@dataclass
class Step:
    command: str
    expected: list[str] = field(default_factory=list)
    hidden: bool = False


def steps(text: str) -> list[Step]:
    """The commands and expected output of a page's console blocks."""
    found: list[Step] = []
    blocks = sorted(
        [*CONSOLE.finditer(text), *HIDDEN_STEP.finditer(text), *FILE.finditer(text)],
        key=lambda m: m.start(),
    )
    for block in blocks:
        if block.re is HIDDEN_STEP:
            found.append(Step(block.group(1), hidden=True))
            continue
        if block.re is FILE:
            name, body = block.group(1), block.group(2)
            found.append(Step(f"cat > {name} <<'TUTORIAL_FILE'\n{body}TUTORIAL_FILE", hidden=True))
            continue
        indent = len(block.group("indent"))
        lines = [line[indent:] for line in block.group("body").splitlines()]
        index = 0
        while index < len(lines):
            line = lines[index]
            if line.startswith("$ "):
                command = line[2:]
                while command.endswith("\\") and index + 1 < len(lines):
                    index += 1
                    command += "\n" + lines[index]
                found.append(Step(command))
            elif found:
                found[-1].expected.append(line.rstrip())
            index += 1
    return found


def matches(expected: list[str], actual: list[str]) -> bool:
    """Whether output fits the expected lines, where ``...`` skips lines."""
    while expected and not expected[-1]:
        expected = expected[:-1]
    while actual and not actual[-1]:
        actual = actual[:-1]
    if not expected:
        return True
    head, *rest = expected
    if head.strip() == "...":
        return any(matches(rest, actual[start:]) for start in range(len(actual) + 1))
    return bool(actual) and same_line(head, actual[0]) and matches(rest, actual[1:])


def same_line(expected: str, actual: str) -> bool:
    """Whether a line matches, where ``...`` inside a line stands for any text."""
    if "..." not in expected:
        return expected == actual
    pattern = ".*".join(re.escape(part) for part in expected.split("..."))
    return re.fullmatch(pattern, actual) is not None


def script(page: str, items: list[Step], work: Path) -> str:
    setup = "\n".join(body for kind, body in HIDDEN.findall(page) if kind == "setup")
    teardown = "\n".join(body for kind, body in HIDDEN.findall(page) if kind == "teardown")
    # A failing setup line stops the session, so steps never run against a
    # half-prepared (or someone else's) environment.
    lines = [f"cd {work}", "set -e", setup, "set +e"]
    for number, step in enumerate(items):
        command = step.command
        if command.strip() == "echo $?":
            command = f'cat "$OUT/status.{number - 1}"'
        lines.append(f'{{\n{command}\n}} > "$OUT/output.{number}" 2>&1')
        lines.append(f'echo $? > "$OUT/status.{number}"')
    lines.append(teardown)
    return "\n".join(lines) + "\n"


def run(path: Path) -> list[str]:
    """Runs one tutorial; returns its failures."""
    page = path.read_text(encoding="utf-8")
    items = steps(page)
    with tempfile.TemporaryDirectory(prefix="tutorial-") as scratch:
        work, out = Path(scratch) / "work", Path(scratch) / "out"
        work.mkdir()
        out.mkdir()
        bindir = str(Path(sys.executable).parent)
        env = {
            **os.environ,
            "REPO": str(ROOT),
            "OUT": str(out),
            "PATH": f"{bindir}{os.pathsep}{os.environ.get('PATH', '')}",
            "LITELLM_LOCAL_MODEL_COST_MAP": "True",
        }
        done = subprocess.run(
            ["bash", "-c", script(page, items, work)], env=env, capture_output=True, text=True
        )
        if items and not (out / "status.0").exists():
            return [f"setup failed (exit {done.returncode}): {done.stderr[-1500:]}"]
        failures = []
        for number, step in enumerate(items):
            output_file, status_file = out / f"output.{number}", out / f"status.{number}"
            if not status_file.exists():
                failures.append(f"$ {step.command}\n  did not run")
                continue
            status = int(status_file.read_text().strip() or "0")
            text = output_file.read_text()
            for place in sorted({str(work.resolve()), str(work)}, key=len, reverse=True):
                text = text.replace(place, "/home/ana")
            actual = [line.rstrip() for line in text.splitlines()]
            silent_ok = step.expected or status == 0 or next_is_status(items, number)
            if not matches(step.expected, actual) or not silent_ok:
                shown = "\n".join(f"    {line}" for line in actual[-60:])
                wanted = "\n".join(f"    {line}" for line in step.expected)
                failures.append(
                    f"$ {step.command}\n  exit {status}\n  expected:\n{wanted}\n  got:\n{shown}"
                )
    return failures


def next_is_status(items: list[Step], number: int) -> bool:
    return number + 1 < len(items) and items[number + 1].command.strip() == "echo $?"


def main() -> int:
    pages = [Path(arg) for arg in sys.argv[1:]] or sorted(DOCS.rglob("*.md"))
    chosen = [page for page in pages if MARK in page.read_text(encoding="utf-8")]
    failed = 0
    for page in chosen:
        failures = run(page)
        name = page.relative_to(ROOT) if page.is_relative_to(ROOT) else page
        print(f"{'FAIL' if failures else 'ok  '} {name} ({len(steps(page.read_text()))} commands)")
        for failure in failures:
            print(failure)
        failed += bool(failures)
    if not chosen:
        print("no tutorials marked runnable")
        return 1
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
