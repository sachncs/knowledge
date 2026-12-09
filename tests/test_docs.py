"""Tests that the documentation matches the code.

The reference regions of the docs are generated (scripts/gen_reference.py);
these tests fail when someone changes an option, a docstring, or a failure
reason without regenerating, and when a page the nav links to is missing.
The tutorials' commands are run by scripts/run_tutorials.py in CI.
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

from knowledge import FETCH_REASONS, __version__

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "site" / "src" / "pages" / "docs"
sys.path.insert(0, str(ROOT / "scripts"))

import gen_reference  # noqa: E402


def test_generated_reference_is_current() -> None:
    done = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "gen_reference.py"), "--check"],
        capture_output=True,
        text=True,
    )
    assert done.returncode == 0, done.stdout + done.stderr


def test_every_failure_reason_is_explained() -> None:
    assert set(gen_reference.REASONS) == set(FETCH_REASONS)


def test_every_page_in_the_navigation_exists() -> None:
    layout = (ROOT / "site" / "src" / "layouts" / "DocsLayout.astro").read_text()
    hrefs = re.findall(r'\["[^"]+", "([a-z0-9/-]+)/"\]', layout)
    assert len(hrefs) > 10  # the pattern still finds the nav
    for href in hrefs:
        page = DOCS / f"{href}.md"
        assert page.exists() or (DOCS / href / "index.md").exists(), href


def test_internal_links_point_at_pages() -> None:
    missing = []
    for page in DOCS.rglob("*.md"):
        for target in re.findall(
            r"\]\(/knowledge/docs/([a-z0-9/-]*?)/?(?:#[^)]*)?\)", page.read_text()
        ):
            if not target:
                continue
            if not ((DOCS / f"{target}.md").exists() or (DOCS / target / "index.md").exists()):
                if (
                    not (DOCS / f"{target}.astro").exists()
                    and not (DOCS / target / "index.astro").exists()
                ):
                    missing.append(f"{page.relative_to(DOCS)} -> {target}")
    assert not missing, missing


def test_docs_show_the_current_version() -> None:
    for name in ("getting-started.md", "tutorials/index.md"):
        assert f"knowledge {__version__}" in (DOCS / name).read_text(), name


def test_site_copies_match_the_repository_files() -> None:
    for name in ("CHANGELOG", "ROADMAP", "BENCHMARK"):
        page = (DOCS / f"{name.lower()}.md").read_text()
        body = page.split("---\n", 2)[2].lstrip("\n")
        assert body == (ROOT / f"{name}.md").read_text(), name
