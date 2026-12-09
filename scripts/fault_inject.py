"""Kill builds at random moments and check that the next build recovers.

Each trial starts ``knowledge build`` on a generated corpus, kills it with
SIGKILL after a random delay, then runs the build again to completion. The
recovered bundle must be byte-identical to a bundle built without
interruption, lint clean, have nothing pending for ``update --check``, and
hold no temporary files. With ``--scan`` pointing at upstream okf-consume's
``scan.py``, that independent scanner must also report the same concepts,
trust, and status for every recovered bundle as for the reference.

Usage:
    python scripts/fault_inject.py [--trials 40] [--seed 7] [--scan PATH]

Writes eval/results/crash.json.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import random
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = ROOT / "tests" / "fixtures" / "pdf"
NOW = "2026-12-01T00:00:00Z"


def make_corpus(directory: Path, documents: int = 40) -> Path:
    """A folder of Markdown guides and PDFs, big enough that writing takes time."""
    docs = directory / "docs"
    docs.mkdir(parents=True)
    for number in range(documents):
        sections = "\n\n".join(
            f"## Topic {number}.{part}\n\nPart {part} of guide {number}. " + "Detail. " * 40
            for part in range(5)
        )
        (docs / f"guide-{number:02}.md").write_text(f"# Guide {number}\n\n{sections}\n")
    for path in sorted(FIXTURES.glob("*.pdf"))[:4]:
        if path.name not in ("scanned.pdf", "mixed.pdf"):
            shutil.copy(path, docs / path.name)
    return docs


def knowledge(*args: str) -> list[str]:
    return [sys.executable, "-m", "knowledge", *args]


def build_args(docs: Path, bundle: Path, verb: str = "build") -> list[str]:
    return knowledge(verb, str(docs), str(bundle), "--offline", "--now", NOW)


def run(args: list[str]) -> subprocess.CompletedProcess[str]:
    env = {**os.environ, "PYTHONPATH": str(ROOT)}
    return subprocess.run(args, capture_output=True, text=True, env=env, check=False)


def snapshot(bundle: Path) -> dict[str, str]:
    """Every bundle file's sha256, by bundle-relative path (caches excluded)."""
    return {
        path.relative_to(bundle).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(bundle.rglob("*"))
        if path.is_file() and "/.knowledge/cache/" not in f"/{path.relative_to(bundle)}"
    }


def scan(script: Path, bundle: Path) -> Any:
    """Upstream scan.py's JSON listing of a bundle, with its path masked."""
    done = run([sys.executable, str(script), str(bundle), "--json", "--now", NOW])
    if done.returncode != 0:
        raise RuntimeError(f"scan.py failed: {done.stderr[-500:]}")
    return json.loads(done.stdout.replace(str(bundle), "BUNDLE"))


def check(bundle: Path, docs: Path, reference: dict[str, str]) -> list[str]:
    """What is wrong with a recovered bundle; empty when nothing is."""
    problems = []
    leftovers = [path.name for path in bundle.rglob(".*.tmp")]
    if leftovers:
        problems.append(f"temporary files left: {leftovers[:3]}")
    ours = snapshot(bundle)
    if ours != reference:
        differ = sorted(key for key in {*ours, *reference} if ours.get(key) != reference.get(key))
        problems.append(f"differs from the uninterrupted build: {differ[:5]}")
    lint = run(knowledge("lint", str(bundle), "--now", NOW))
    if lint.returncode != 0:
        problems.append(f"lint failed: {lint.stdout[-300:]}")
    pending = run([*build_args(docs, bundle, "update"), "--check"])
    if pending.returncode != 0:
        problems.append(f"update --check: {pending.stdout[-300:]}")
    return problems


def trial(docs: Path, bundle: Path, delay: float, reference: dict[str, str]) -> dict[str, Any]:
    """One kill-and-recover cycle."""
    env = {**os.environ, "PYTHONPATH": str(ROOT)}
    process = subprocess.Popen(
        build_args(docs, bundle), env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
    )
    time.sleep(delay)
    finished = process.poll() is not None
    if not finished:
        process.send_signal(signal.SIGKILL if os.name == "posix" else signal.SIGTERM)
    process.wait()
    files_at_kill = len(snapshot(bundle)) if bundle.exists() else 0
    recovered = run(build_args(docs, bundle))
    problems = [] if recovered.returncode == 0 else [f"recovery failed: {recovered.stderr[-300:]}"]
    problems += check(bundle, docs, reference)
    return {
        "delay": round(delay, 3),
        "killed": not finished,
        "files_at_kill": files_at_kill,
        "problems": problems,
    }


def run_trials(trials: int, seed: int, scan_script: Path | None = None) -> dict[str, Any]:
    """Runs the experiment and returns its report."""
    rng = random.Random(seed)
    with tempfile.TemporaryDirectory(prefix="fault-inject-") as scratch:
        work = Path(scratch)
        docs = make_corpus(work)
        started = time.monotonic()
        clean = run(build_args(docs, work / "reference"))
        duration = time.monotonic() - started
        if clean.returncode != 0:
            raise RuntimeError(f"reference build failed: {clean.stderr}")
        reference = snapshot(work / "reference")
        expected = scan(scan_script, work / "reference") if scan_script else None
        rows = []
        for number in range(trials):
            bundle = work / f"trial-{number}"
            row = trial(docs, bundle, rng.uniform(0.0, duration), reference)
            if scan_script is not None:
                row["scan_agrees"] = scan(scan_script, bundle) == expected
                if not row["scan_agrees"]:
                    row["problems"].append("scan.py disagrees with the reference bundle")
            rows.append(row)
            shutil.rmtree(bundle)
    killed = [row for row in rows if row["killed"]]
    return {
        "trials": trials,
        "seed": seed,
        "platform": sys.platform,
        "build_seconds": round(duration, 2),
        "files_in_bundle": len(reference),
        "killed": len(killed),
        "killed_mid_write": sum(1 for row in killed if 0 < row["files_at_kill"] < len(reference)),
        "failures": sum(1 for row in rows if row["problems"]),
        "scan_checked": scan_script is not None,
        "rows": rows,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--trials", type=int, default=40)
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--scan", type=Path, help="upstream okf-consume scripts/scan.py")
    args = parser.parse_args()
    report = run_trials(args.trials, args.seed, args.scan)
    print(json.dumps({key: value for key, value in report.items() if key != "rows"}, indent=1))
    for row in report["rows"]:
        for problem in row["problems"]:
            print(f"delay {row['delay']}: {problem}")
    out = ROOT / "eval" / "results" / "crash.json"
    out.write_text(json.dumps(report, indent=1, sort_keys=True) + "\n")
    print(f"wrote {out.relative_to(ROOT)}")
    return 1 if report["failures"] else 0


if __name__ == "__main__":
    sys.exit(main())
