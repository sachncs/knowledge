"""Tests for corpora in object stores (knowledge.stores) against an S3 emulator.

An in-process moto server stands in for S3 with versioning on, so the tests
exercise the real S3 protocol through s3fs: listing with ETags and version
ids, reads, and endpoint options. ``memory://`` covers the generic fsspec
path without versions or ETags.
"""

from __future__ import annotations

import datetime as dt
import os
import re
import shutil
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

pytest.importorskip("s3fs")
moto_server = pytest.importorskip("moto.server")
boto3 = pytest.importorskip("boto3")

from knowledge.cli import main  # noqa: E402
from knowledge.compiler import BuildResult, Compiler  # noqa: E402
from knowledge.corpus import Corpus  # noqa: E402
from knowledge.exceptions import FetchError  # noqa: E402
from knowledge.extract import VerbatimExtractor  # noqa: E402
from knowledge.okf import Bundle, Linter  # noqa: E402
from knowledge.stores import ObjectStore  # noqa: E402

AT = dt.datetime(2026, 12, 1, tzinfo=dt.UTC)
PDFS = Path(__file__).parent / "fixtures" / "pdf"
SECRET = "store-test-secret-key-5f2c"
INSTALL = b"# Install Guide\n\n## Linux\n\nRun the script.\n\n## Windows\n\nRun the installer.\n"
FAQ = b"<html><body><h1>FAQ</h1><h2>Billing</h2><p>Invoices are monthly.</p></body></html>"


ACCESS_KEY = "store-test-access-key"
#: A real S3-compatible server to run every test against as well as moto,
#: with access key ``store-test-access-key`` and secret SECRET (CI runs
#: SeaweedFS; see .github/workflows/ci.yml).
S3_SERVER = os.environ.get("KNOWLEDGE_TEST_S3_URL")


@pytest.fixture(scope="module", params=["moto", "s3-server"])
def endpoint(request: pytest.FixtureRequest) -> Iterator[str]:
    """An S3 endpoint: moto in-process, or a real server when one is configured."""
    if request.param == "s3-server" and not S3_SERVER:
        pytest.skip("set KNOWLEDGE_TEST_S3_URL to also test against a real S3 server")
    saved = {key: os.environ.get(key) for key in ("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY")}
    os.environ["AWS_ACCESS_KEY_ID"] = ACCESS_KEY
    os.environ["AWS_SECRET_ACCESS_KEY"] = SECRET
    os.environ.setdefault("AWS_DEFAULT_REGION", "us-east-1")
    if request.param == "s3-server":
        assert S3_SERVER is not None
        yield S3_SERVER
    else:
        server = moto_server.ThreadedMotoServer(port=0, verbose=False)
        server.start()
        host, port = server.get_host_and_port()
        yield f"http://{host}:{port}"
        server.stop()
    for key, value in saved.items():
        if value is None:
            os.environ.pop(key, None)
        else:
            os.environ[key] = value


@pytest.fixture
def bucket(endpoint: str, request: pytest.FixtureRequest) -> str:
    """A fresh versioned bucket holding a small corpus; returns its name."""
    name = re.sub(r"[^a-z0-9-]+", "-", request.node.name.lower())[:50].strip("-")
    s3 = boto3.client("s3", endpoint_url=endpoint)
    existing = s3.list_buckets().get("Buckets", [])
    if any(item["Name"] == name for item in existing):
        empty_bucket(s3, name)
    else:
        s3.create_bucket(Bucket=name)
    s3.put_bucket_versioning(Bucket=name, VersioningConfiguration={"Status": "Enabled"})
    put(endpoint, name, "docs/guides/install.md", INSTALL)
    put(endpoint, name, "docs/faq.html", FAQ)
    put(endpoint, name, "docs/manual.pdf", (PDFS / "running-header.pdf").read_bytes())
    put(endpoint, name, "docs/.drafts/hidden.md", b"# Hidden\n\n## A\n\nx\n")
    put(endpoint, name, "docs/logo.png", b"\x89PNG")
    put(endpoint, name, "other/elsewhere.md", b"# Elsewhere\n\n## B\n\ny\n")
    return name


def empty_bucket(s3: Any, name: str) -> None:
    """Deletes every version in a bucket left by an earlier run (a real server persists)."""
    pages = s3.get_paginator("list_object_versions").paginate(Bucket=name)
    for page in pages:
        for item in [*page.get("Versions", []), *page.get("DeleteMarkers", [])]:
            s3.delete_object(Bucket=name, Key=item["Key"], VersionId=item["VersionId"])


def put(endpoint: str, bucket: str, key: str, body: bytes) -> None:
    boto3.client("s3", endpoint_url=endpoint).put_object(Bucket=bucket, Key=key, Body=body)


def options(endpoint: str) -> dict[str, Any]:
    return {"endpoint_url": endpoint}


def build(location: str, root: Path, endpoint: str, at: dt.datetime = AT) -> BuildResult:
    corpus = Corpus.open(location, storage_options=options(endpoint))
    return Compiler(VerbatimExtractor(), clock=lambda: at).build(corpus, root)


def verbs(result: BuildResult) -> dict[str, str]:
    return {change.concept_id: change.verb for change in result.changes}


def test_listing_has_supported_documents_with_etags_and_versions(
    endpoint: str, bucket: str
) -> None:
    store = ObjectStore(f"s3://{bucket}/docs/", options(endpoint))
    entries = store.entries(frozenset({".md", ".html", ".pdf"}))
    assert [entry.relpath for entry in entries] == [
        "faq.html",
        "guides/install.md",
        "manual.pdf",
    ]
    assert all(entry.etag and entry.version for entry in entries)
    assert store.uri(entries[0]).startswith(f"s3://{bucket}/docs/faq.html?versionId=")


def test_bucket_builds_a_bundle_citing_versioned_objects(
    endpoint: str, bucket: str, tmp_path: Path
) -> None:
    root = tmp_path / "bundle"
    result = build(f"s3://{bucket}/docs/", root, endpoint)
    assert sorted(verbs(result)) == [
        "faq/billing",
        "guides/install/linux",
        "guides/install/windows",
        "manual/chapter-1",
        "manual/chapter-2",
        "manual/chapter-3",
        "manual/chapter-4",
    ]
    chapter = Bundle(root).concept("manual/chapter-2")
    assert chapter is not None
    resource = chapter.sources[0]["resource"]
    assert resource.startswith(f"s3://{bucket}/docs/manual.pdf?versionId=")
    assert resource.endswith("#page=3")
    assert not Linter(Bundle(root), AT).run().findings


def test_bucket_and_local_copies_give_the_same_concepts(
    endpoint: str, bucket: str, tmp_path: Path
) -> None:
    local = tmp_path / "docs"
    (local / "guides").mkdir(parents=True)
    (local / "guides" / "install.md").write_bytes(INSTALL)
    (local / "faq.html").write_bytes(FAQ)
    shutil.copy(PDFS / "running-header.pdf", local / "manual.pdf")
    from_bucket, from_disk = tmp_path / "a", tmp_path / "b"
    build(f"s3://{bucket}/docs/", from_bucket, endpoint)
    Compiler(VerbatimExtractor(), clock=lambda: AT).build(Corpus.open(str(local)), from_disk)

    def bodies(root: Path) -> dict[str, str]:
        return {c.concept_id: c.document.body for c in Bundle(root).concepts}

    assert bodies(from_bucket) == bodies(from_disk)


def test_unchanged_objects_are_not_downloaded_again(
    endpoint: str, bucket: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "bundle"
    build(f"s3://{bucket}/docs/", root, endpoint)
    reads: list[str] = []
    original = ObjectStore.fetch

    def counting(self: ObjectStore, entry: Any) -> Any:
        reads.append(entry.relpath)
        return original(self, entry)

    monkeypatch.setattr(ObjectStore, "fetch", counting)
    again = build(f"s3://{bucket}/docs/", root, endpoint, AT + dt.timedelta(days=1))
    assert reads == []
    assert set(verbs(again).values()) == {"unchanged"}
    assert again.files_written == []

    put(endpoint, bucket, "docs/faq.html", FAQ.replace(b"monthly", b"weekly"))
    third = build(f"s3://{bucket}/docs/", root, endpoint, AT + dt.timedelta(days=2))
    assert reads == ["faq.html"]
    assert verbs(third)["faq/billing"] == "regenerated"
    billing = Bundle(root).concept("faq/billing")
    assert billing is not None and "weekly" in billing.document.body


def test_no_credentials_reach_the_bundle(endpoint: str, bucket: str, tmp_path: Path) -> None:
    root = tmp_path / "bundle"
    build(f"s3://{bucket}/docs/", root, endpoint)
    for path in root.rglob("*"):
        if path.is_file():
            text = path.read_text(encoding="utf-8", errors="replace")
            assert SECRET not in text and "store-test-access-key" not in text, path


def test_glob_in_a_bucket(endpoint: str, bucket: str) -> None:
    corpus = Corpus.open(f"s3://{bucket}/docs/**/*.md", storage_options=options(endpoint))
    assert [member.relpath for member in corpus.members] == ["guides/install.md"]


def test_listing_limits_raise_fetch_error(endpoint: str, bucket: str) -> None:
    store = ObjectStore(f"s3://{bucket}/docs/", options(endpoint), max_documents=2)
    with pytest.raises(FetchError, match="over the 2 limit"):
        store.entries(frozenset({".md", ".html", ".pdf"}))


def test_empty_prefix_is_a_fetch_error(endpoint: str, bucket: str) -> None:
    with pytest.raises(FetchError, match="no supported documents"):
        Corpus.open(f"s3://{bucket}/nothing-here/", storage_options=options(endpoint))


def test_cli_builds_from_a_bucket_with_an_endpoint_option(
    endpoint: str, bucket: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = tmp_path / "bundle"
    code = main(
        [
            "build",
            f"s3://{bucket}/docs/",
            str(root),
            "--offline",
            "--now",
            "2026-12-01T00:00:00Z",
            "--storage-option",
            f"endpoint_url={endpoint}",
        ]
    )
    assert code == 0, capsys.readouterr()
    assert Bundle(root).concept("guides/install/linux") is not None


def test_memory_filesystem_without_etags_uses_digests(tmp_path: Path) -> None:
    import fsspec

    memory = fsspec.filesystem("memory")
    memory.pipe("/kb/notes.md", b"# Notes\n\n## Tips\n\nKeep it short.\n")
    root = tmp_path / "bundle"
    first = Compiler(VerbatimExtractor(), clock=lambda: AT).build(Corpus.open("memory://kb/"), root)
    assert verbs(first) == {"notes/tips": "added"}
    again = Compiler(VerbatimExtractor(), clock=lambda: AT).build(Corpus.open("memory://kb/"), root)
    assert again.files_written == []
    tips = Bundle(root).concept("notes/tips")
    assert tips is not None and tips.sources[0]["resource"] == "memory://kb/notes.md"
