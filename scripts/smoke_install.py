"""Smoke-test an installed knowledge package, one extra at a time.

Run with the interpreter of a fresh environment where only the built wheel
(plus one extra) is installed; it must not import from the source tree.
Each check uses the public CLI, the way a user would.

Usage:
    python scripts/smoke_install.py EXTRA

EXTRA is ``core`` (no extra), ``pdf``, ``ocr``, ``sql``, ``s3``, ``gcs``, or
``azure``. Exits non-zero, naming the check, on the first failure.
"""

from __future__ import annotations

import importlib
import json
import sqlite3
import subprocess
import sys
import tempfile
from contextlib import closing
from pathlib import Path

FIXTURES = Path(__file__).resolve().parent.parent / "tests" / "fixtures" / "pdf"
NOW = "2026-12-01T00:00:00Z"


def knowledge(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "knowledge", *args], capture_output=True, text=True, check=False
    )


def expect(ok: bool, what: str, detail: str = "") -> None:
    if not ok:
        print(f"FAIL {what}\n{detail[-2000:]}")
        sys.exit(1)
    print(f"ok   {what}")


def build_and_lint(source: str, work: Path, *extra: str) -> dict[str, object]:
    bundle, report = work / "bundle", work / "report.json"
    done = knowledge(
        "build", source, str(bundle), "--offline", "--now", NOW, "--report", str(report), *extra
    )
    expect(done.returncode == 0, f"build {source}", done.stdout + done.stderr)
    lint = knowledge("lint", str(bundle), "--now", NOW)
    expect(lint.returncode == 0, "lint the bundle", lint.stdout)
    data: dict[str, object] = json.loads(report.read_text())
    return data


def main() -> int:
    extra = sys.argv[1] if len(sys.argv) > 1 else "core"
    import knowledge as package

    location = Path(package.__file__).resolve()
    expect("site-packages" in location.parts, "imported from the installed wheel", str(location))
    version = knowledge("--version")
    expect(version.returncode == 0 and package.__version__ in version.stdout, "knowledge --version")

    with tempfile.TemporaryDirectory() as scratch:
        work = Path(scratch)
        guide = work / "guide.md"
        guide.write_text("# Guide\n\n## Install\n\nRun the installer.\n\n## Use\n\nRun it.\n")
        report = build_and_lint(str(guide), work / "md")
        expect(report["exit_code"] == 0, "Markdown build report", json.dumps(report))

        if extra in ("pdf", "ocr"):
            report = build_and_lint(str(FIXTURES / "running-header.pdf"), work / "pdf")
            pages = [d.get("pages") for d in report["documents"]]  # type: ignore[union-attr]
            expect(pages == [5], "PDF read in an isolated worker", json.dumps(report))
        if extra == "ocr":
            for module in ("pypdfium2", "PIL", "litellm"):
                importlib.import_module(module)
            from knowledge.ocr import render_pages

            images = render_pages((FIXTURES / "scanned.pdf").read_bytes(), [1], "scanned.pdf")
            expect(bool(images[1]), "render a scanned page for OCR")
        if extra == "sql":
            path = work / "shop.db"
            with closing(sqlite3.connect(path)) as connection, connection:
                connection.executescript(
                    "CREATE TABLE customers (id INTEGER PRIMARY KEY, email TEXT NOT NULL);"
                    "CREATE TABLE orders (id INTEGER PRIMARY KEY,"
                    " customer_id INTEGER REFERENCES customers(id));"
                )
            report = build_and_lint(f"sqlite:///{path}", work / "sql")
            expect(
                report["summary"]["changes"] == {"added": 2}, "database build", json.dumps(report)
            )  # type: ignore[index]
        if extra in ("s3", "gcs", "azure"):
            from knowledge.stores import ObjectStore

            scheme = {"s3": "s3", "gcs": "gs", "azure": "az"}[extra]
            backend = {"s3": "s3fs", "gcs": "gcsfs", "azure": "adlfs"}[extra]
            importlib.import_module(backend)
            options = {"anon": True} if extra != "azure" else {"account_name": "smoke"}
            store = ObjectStore(f"{scheme}://smoke-bucket/docs/", options)
            expect(store.scheme == scheme, f"{scheme}:// filesystem opens through fsspec")
    return 0


if __name__ == "__main__":
    sys.exit(main())
