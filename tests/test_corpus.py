"""Tests for compiling a corpus (a directory or glob of documents) into one bundle.

Builds use :class:`VerbatimExtractor` and a fixed clock, so they are offline
and deterministic. The stateful test at the end drives random sequences of
document additions, edits, renames, and deletions and checks the invariants
after every step.
"""

from __future__ import annotations

import datetime as dt
import shutil
from pathlib import Path

import pytest
from hypothesis import HealthCheck, settings
from hypothesis import strategies as st
from hypothesis.stateful import RuleBasedStateMachine, initialize, invariant, rule

from knowledge.compiler import BuildResult, Compiler
from knowledge.corpus import MANIFEST, Corpus, Manifest, unique_prefix
from knowledge.curate import Curator
from knowledge.exceptions import FetchError
from knowledge.extract import VerbatimExtractor
from knowledge.okf import Bundle, Linter, Status, TrustTier

AT = dt.datetime(2026, 12, 1, tzinfo=dt.UTC)
PDFS = Path(__file__).parent / "fixtures" / "pdf"


def doc(title: str, *sections: str) -> str:
    """A Markdown document with one ``##`` section per name."""
    body = "".join(f"## {name}\n\nThe {name.lower()} section of {title}.\n\n" for name in sections)
    return f"# {title}\n\n{body}"


def build(source: Path | str, root: Path, at: dt.datetime = AT) -> BuildResult:
    compiler = Compiler(VerbatimExtractor(), clock=lambda: at)
    return compiler.build(Corpus.open(str(source)), root)


def plan_verbs(source: Path, root: Path) -> dict[str, str]:
    changes = Compiler(VerbatimExtractor(), clock=lambda: AT).plan(Corpus.open(str(source)), root)
    return {change.concept_id: change.verb for change in changes}


def verbs(result: BuildResult) -> dict[str, str]:
    return {change.concept_id: change.verb for change in result.changes}


@pytest.fixture
def docs(tmp_path: Path) -> Path:
    folder = tmp_path / "docs"
    (folder / "guides").mkdir(parents=True)
    (folder / "guides" / "install.md").write_text(doc("Install Guide", "Linux", "Windows"))
    (folder / "faq.html").write_text(
        "<html><body><h1>FAQ</h1><h2>Billing</h2><p>Invoices are monthly.</p></body></html>"
    )
    return folder


# Discovery


def test_directory_members_get_prefixes_from_their_paths(docs: Path) -> None:
    corpus = Corpus.open(str(docs))
    assert [(m.prefix, m.relpath) for m in corpus.members] == [
        ("faq", "faq.html"),
        ("guides/install", "guides/install.md"),
    ]
    assert corpus.title == "Docs"
    assert not corpus.is_single


def test_hidden_and_unsupported_files_are_ignored(docs: Path) -> None:
    (docs / ".drafts").mkdir()
    (docs / ".drafts" / "secret.md").write_text(doc("Secret", "A"))
    (docs / ".notes.md").write_text(doc("Notes", "A"))
    (docs / "image.png").write_bytes(b"\x89PNG")
    assert [m.relpath for m in Corpus.open(str(docs)).members] == ["faq.html", "guides/install.md"]


def test_glob_selects_matching_documents(docs: Path) -> None:
    shutil.copy(PDFS / "outline.pdf", docs / "guides" / "field.pdf")
    corpus = Corpus.open(str(docs / "**" / "*.pdf"))
    assert [(m.prefix, m.relpath) for m in corpus.members] == [("guides/field", "guides/field.pdf")]


def test_single_file_is_a_corpus_of_one_at_the_root(docs: Path) -> None:
    corpus = Corpus.open(str(docs / "faq.html"))
    assert corpus.is_single and corpus.members[0].prefix == ""


def test_empty_directory_is_a_fetch_error(tmp_path: Path) -> None:
    with pytest.raises(FetchError, match="no supported documents"):
        Corpus.open(str(tmp_path))


def test_same_stem_different_formats_get_distinct_prefixes() -> None:
    used: set[str] = set()
    assert unique_prefix("guide.md", used) == "guide"
    assert unique_prefix("guide.pdf", used) == "guide-pdf"
    assert unique_prefix("Guide.md", used) == "guide-md"


# Building


def test_corpus_bundle_has_a_directory_per_document_and_lints_clean(docs: Path) -> None:
    root = docs.parent / "bundle"
    result = build(docs, root)
    assert set(verbs(result).values()) == {"added"}
    assert sorted(verbs(result)) == [
        "faq/billing",
        "guides/install/linux",
        "guides/install/windows",
    ]
    assert (root / MANIFEST).is_file()
    index = (root / "guides" / "install" / "index.md").read_text()
    assert "Linux" in index
    assert not Linter(Bundle(root), AT).run().findings


def test_each_concept_cites_its_own_document(docs: Path) -> None:
    root = docs.parent / "bundle"
    build(docs, root)
    linux = Bundle(root).concept("guides/install/linux")
    billing = Bundle(root).concept("faq/billing")
    assert linux is not None and billing is not None
    assert linux.sources[0]["resource"].endswith("docs/guides/install.md")
    assert billing.sources[0]["resource"].endswith("docs/faq.html")
    assert linux.sources[0]["id"] != billing.sources[0]["id"]


def test_source_url_is_a_base_for_each_document(docs: Path) -> None:
    root = docs.parent / "bundle"
    compiler = Compiler(VerbatimExtractor(), clock=lambda: AT, source_url="https://x.test/docs/")
    compiler.build(Corpus.open(str(docs)), root)
    linux = Bundle(root).concept("guides/install/linux")
    assert linux is not None
    assert linux.sources[0]["resource"] == "https://x.test/docs/guides/install.md"


def test_pdf_and_markdown_documents_mix(docs: Path) -> None:
    shutil.copy(PDFS / "running-header.pdf", docs / "manual.pdf")
    root = docs.parent / "bundle"
    result = build(docs, root)
    assert "manual/chapter-2" in verbs(result)
    chapter = Bundle(root).concept("manual/chapter-2")
    assert chapter is not None
    assert chapter.sources[0]["resource"].endswith("manual.pdf#page=3")


# Updating


def test_rebuild_with_no_change_writes_nothing(docs: Path) -> None:
    root = docs.parent / "bundle"
    build(docs, root)
    again = build(docs, root, AT + dt.timedelta(days=1))
    assert set(verbs(again).values()) == {"unchanged"}
    assert again.files_written == []


def test_unchanged_documents_are_not_parsed_again(
    docs: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = docs.parent / "bundle"
    build(docs, root)
    (docs / "faq.html").write_text(
        "<html><body><h1>FAQ</h1><h2>Billing</h2><p>Invoices are weekly.</p></body></html>"
    )
    parsed: list[str] = []
    from knowledge.compiler import Outline

    original = Outline.plan

    def spy(self: Outline, source):  # type: ignore[no-untyped-def]
        parsed.append(Path(source.location).name)
        return original(self, source)

    monkeypatch.setattr(Outline, "plan", spy)
    result = build(docs, root, AT + dt.timedelta(days=1))
    assert parsed == ["faq.html"]
    assert verbs(result)["faq/billing"] == "regenerated"
    assert verbs(result)["guides/install/linux"] == "unchanged"


def test_deleted_document_is_deprecated_not_removed(docs: Path) -> None:
    root = docs.parent / "bundle"
    build(docs, root)
    (docs / "faq.html").unlink()
    result = build(docs, root, AT + dt.timedelta(days=1))
    assert verbs(result)["faq/billing"] == "retired"
    billing = Bundle(root).concept("faq/billing")
    assert billing is not None and billing.status is Status.DEPRECATED


def test_unreadable_document_keeps_its_concepts(docs: Path) -> None:
    shutil.copy(PDFS / "running-header.pdf", docs / "manual.pdf")
    root = docs.parent / "bundle"
    build(docs, root)
    (docs / "manual.pdf").write_bytes(b"%PDF-1.7\n" + b"\x00broken" * 40)
    compiler = Compiler(VerbatimExtractor(), clock=lambda: AT + dt.timedelta(days=1))
    result = compiler.build(Corpus.open(str(docs)), root)
    assert [relpath for relpath, _ in compiler.failed] == ["manual.pdf"]
    assert verbs(result)["manual/chapter-2"] == "unchanged"
    chapter = Bundle(root).concept("manual/chapter-2")
    assert chapter is not None and chapter.status is not Status.DEPRECATED


def test_moved_document_moves_its_concepts_and_keeps_reviews(docs: Path) -> None:
    root = docs.parent / "bundle"
    build(docs, root)
    Curator(root, now=AT + dt.timedelta(hours=1)).verify("guides/install/linux", "human:ana")
    (docs / "setup").mkdir()
    (docs / "guides" / "install.md").rename(docs / "setup" / "install.md")

    result = build(docs, root, AT + dt.timedelta(days=1))

    assert verbs(result)["setup/install/linux"] == "moved"
    assert Bundle(root).concept("guides/install/linux") is None
    linux = Bundle(root).concept("setup/install/linux")
    assert linux is not None
    assert linux.trust_tier is TrustTier.HUMAN_REVIEWED
    assert linux.sources[0]["resource"].endswith("docs/setup/install.md")
    assert not Linter(Bundle(root), AT + dt.timedelta(days=1)).run().findings


def test_moved_and_edited_document_supersedes_its_old_concepts(docs: Path) -> None:
    root = docs.parent / "bundle"
    build(docs, root)
    (docs / "guides" / "install.md").unlink()
    (docs / "setup.md").write_text(
        doc("Install Guide", "Linux", "Windows") + "## macOS\n\nThe macos section.\n"
    )
    result = build(docs, root, AT + dt.timedelta(days=1))
    assert verbs(result)["guides/install/linux"] == "retired"
    old = Bundle(root).concept("guides/install/linux")
    assert old is not None and old.status is Status.DEPRECATED
    assert old.document.get("superseded_by") == "/setup/linux.md"


def test_manifest_records_each_document(docs: Path) -> None:
    root = docs.parent / "bundle"
    build(docs, root)
    manifest = Manifest.load(root)
    assert sorted(manifest.records) == ["faq", "guides/install"]
    record = manifest.records["guides/install"]
    assert record.relpath == "guides/install.md"
    assert record.concepts == ["guides/install/linux", "guides/install/windows"]


def test_single_source_writes_no_manifest(docs: Path) -> None:
    root = docs.parent / "bundle"
    build(docs / "faq.html", root)
    assert not (root / MANIFEST).exists()
    assert Bundle(root).concept("billing") is not None


# Regressions found by the state machine below


def test_rename_onto_a_retired_concept_keeps_the_review(tmp_path: Path) -> None:
    folder, root = tmp_path / "docs", tmp_path / "bundle"
    folder.mkdir()
    (folder / "beta.md").write_text(doc("Beta", "Setup"))
    (folder / "gamma.md").write_text(doc("Gamma", "Setup"))
    build(folder, root)
    (folder / "beta.md").unlink()
    build(folder, root, AT + dt.timedelta(days=1))
    Curator(root, now=AT + dt.timedelta(days=1, hours=1)).verify("gamma/setup", "human:ana")
    (folder / "gamma.md").rename(folder / "beta.md")

    result = build(folder, root, AT + dt.timedelta(days=2))

    assert verbs(result)["beta/setup"] == "moved"
    moved = Bundle(root).concept("beta/setup")
    assert moved is not None and moved.trust_tier is TrustTier.HUMAN_REVIEWED


def test_superseded_by_follows_a_moved_successor(tmp_path: Path) -> None:
    folder, root = tmp_path / "docs", tmp_path / "bundle"
    folder.mkdir()
    (folder / "alpha.md").write_text(doc("Alpha", "Setup"))
    build(folder, root)
    (folder / "alpha.md").write_text(doc("Alpha", "Usage"))
    build(folder, root, AT + dt.timedelta(days=1))
    old = Bundle(root).concept("alpha/setup")
    assert old is not None and old.document.get("superseded_by") == "/alpha/usage.md"
    (folder / "alpha.md").rename(folder / "beta.md")

    build(folder, root, AT + dt.timedelta(days=2))

    old = Bundle(root).concept("alpha/setup")
    assert old is not None and old.document.get("superseded_by") == "/beta/usage.md"
    assert not Linter(Bundle(root), AT + dt.timedelta(days=3)).run().findings


# Invariants under random histories

NAMES = ("alpha", "beta", "gamma", "delta")
SECTIONS = st.lists(
    st.sampled_from(("Setup", "Usage", "Limits", "Support")), min_size=1, max_size=3, unique=True
)


@settings(
    max_examples=25,
    stateful_step_count=8,
    deadline=None,
    suppress_health_check=[HealthCheck.function_scoped_fixture, HealthCheck.too_slow],
)
class CorpusHistory(RuleBasedStateMachine):
    """Random edits to a folder of documents, rebuilt after each step."""

    def __init__(self) -> None:
        super().__init__()
        import tempfile

        self.scratch = Path(tempfile.mkdtemp())
        self.folder = self.scratch / "docs"
        self.root = self.scratch / "bundle"
        self.folder.mkdir()
        self.day = 0
        self.reviewed: dict[str, str] = {}
        self.ever: set[str] = set()
        self.last: BuildResult | None = None

    def teardown(self) -> None:
        shutil.rmtree(self.scratch, ignore_errors=True)

    def files(self) -> list[Path]:
        return sorted(self.folder.glob("*.md"))

    def rebuild(self) -> None:
        self.day += 1
        if not self.files():
            return
        self.last = build(self.folder, self.root, AT + dt.timedelta(days=self.day))
        self.ever |= {path.stem for path in (self.root).rglob("*.md")}

    @initialize(name=st.sampled_from(NAMES), sections=SECTIONS)
    def start(self, name: str, sections: list[str]) -> None:
        (self.folder / f"{name}.md").write_text(doc(name.title(), *sections))
        self.rebuild()

    @rule(name=st.sampled_from(NAMES), sections=SECTIONS)
    def add_or_edit(self, name: str, sections: list[str]) -> None:
        (self.folder / f"{name}.md").write_text(doc(name.title(), *sections))
        self.rebuild()

    @rule(data=st.data())
    def rename(self, data: st.DataObject) -> None:
        files = self.files()
        free = [name for name in NAMES if not (self.folder / f"{name}.md").exists()]
        if not files or not free:
            return
        source = data.draw(st.sampled_from(files))
        target = self.folder / f"{data.draw(st.sampled_from(free))}.md"
        before = {
            concept.concept_id.split("/", 1)[1]: concept.trust_tier
            for concept in Bundle(self.root).concepts
            if concept.concept_id.startswith(f"{source.stem}/")
            and concept.status is not Status.DEPRECATED
        }
        source.rename(target)
        self.rebuild()
        for rest, tier in before.items():
            moved = Bundle(self.root).concept(f"{target.stem}/{rest}")
            assert moved is not None, f"{source.stem}/{rest} was not moved"
            assert moved.trust_tier is tier, "a pure rename must keep the trust tier"

    @rule(data=st.data())
    def delete(self, data: st.DataObject) -> None:
        files = self.files()
        if len(files) < 2:
            return
        data.draw(st.sampled_from(files)).unlink()
        self.rebuild()

    @rule(data=st.data())
    def review(self, data: st.DataObject) -> None:
        current = [
            c.concept_id for c in Bundle(self.root).concepts if c.status is not Status.DEPRECATED
        ]
        if not current:
            return
        concept_id = data.draw(st.sampled_from(sorted(current)))
        Curator(self.root, now=AT + dt.timedelta(days=self.day, hours=1)).verify(
            concept_id, "human:ana"
        )

    @invariant()
    def rebuilding_again_changes_nothing(self) -> None:
        if not self.files():
            return
        pending = plan_verbs(self.folder, self.root)
        assert set(pending.values()) <= {"unchanged"}, pending

    @invariant()
    def nothing_compiled_is_ever_removed(self) -> None:
        on_disk = {path.stem for path in self.root.rglob("*.md")}
        assert self.ever <= on_disk

    @invariant()
    def bundle_lints_clean(self) -> None:
        if self.root.exists():
            report = Linter(Bundle(self.root), AT + dt.timedelta(days=self.day + 1)).run()
            assert not report.findings, report.findings


TestCorpusHistory = CorpusHistory.TestCase
