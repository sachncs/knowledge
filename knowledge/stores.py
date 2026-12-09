"""Object stores: buckets and containers as corpora, through fsspec.

``s3://bucket/prefix/``, ``gs://bucket/prefix/``, ``az://container/prefix/``
(and globs such as ``s3://bucket/**/*.pdf``) open as a corpus whose members
are the supported objects below the prefix. Listing returns each object's
ETag and version, so an update can tell which objects changed without
downloading the others.

Credentials come only from each provider's standard chain (environment,
config files, instance or workload identity), handled by fsspec's backends.
Nothing about credentials is written to the bundle. Install the extra for the
store: ``knowledge[s3]``, ``knowledge[gcs]``, or ``knowledge[azure]``.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from pathlib import PurePosixPath
from typing import Any
from urllib.parse import urlparse

from knowledge.exceptions import FetchError
from knowledge.sources import MAX_DOCUMENT_BYTES, Fetched, fetched_from_bytes

VERSIONED = frozenset({"s3", "s3a", "gs", "gcs", "az", "abfs", "abfss"})
STORES = VERSIONED | {"memory"}
EXTRAS = {"s3": "s3", "s3a": "s3", "gs": "gcs", "gcs": "gcs", "az": "azure", "abfs": "azure"}
VERSION_PARAMETER = {"s3": "versionId", "s3a": "versionId", "gs": "generation", "gcs": "generation"}
MAX_DOCUMENTS = 10_000
MAX_TOTAL_BYTES = 10 * 1024**3
MAX_OBJECT_BYTES = MAX_DOCUMENT_BYTES


def is_store(location: str) -> bool:
    """Whether a location names an object store that :class:`ObjectStore` reads."""
    return urlparse(location).scheme.lower() in STORES


@dataclass(frozen=True)
class Entry:
    """One object in a listing.

    Attributes:
        path: The store path (bucket and key, no scheme).
        relpath: The path below the listed prefix.
        size: Bytes.
        etag: The store's content tag, when it reports one.
        version: The object version, when the bucket keeps versions.
        modified: When the object last changed, if reported.
    """

    path: str
    relpath: str
    size: int
    etag: str | None
    version: str | None
    modified: dt.datetime | None


class ObjectStore:
    """Lists and reads the documents under one store location."""

    def __init__(
        self,
        location: str,
        storage_options: dict[str, Any] | None = None,
        max_documents: int = MAX_DOCUMENTS,
        max_total_bytes: int = MAX_TOTAL_BYTES,
        max_object_bytes: int = MAX_OBJECT_BYTES,
        timeout: float = 120.0,
    ) -> None:
        """Connects to the store.

        Args:
            location: ``scheme://bucket/prefix``, optionally with a glob.
            storage_options: Passed to the fsspec filesystem, for example
                ``{"endpoint_url": "http://localhost:9000"}`` for MinIO.
            max_documents: Refuse listings with more supported objects.
            max_total_bytes: Refuse listings whose objects total more.
            max_object_bytes: Refuse to read a larger object.
            timeout: Seconds for connecting and for each read, applied to
                S3 (other backends keep their own defaults unless set in
                ``storage_options``); 0 for the backend's defaults.

        Raises:
            FetchError: If fsspec or the store's backend is not installed, or
                the store cannot be reached.
        """
        self.location = location
        self.scheme = urlparse(location).scheme.lower()
        self.max_documents = max_documents
        self.max_total_bytes = max_total_bytes
        self.max_object_bytes = max_object_bytes
        options: dict[str, Any] = {"version_aware": True} if self.scheme in VERSIONED else {}
        if self.scheme in ("s3", "s3a") and timeout > 0:
            options["config_kwargs"] = {"connect_timeout": timeout, "read_timeout": timeout}
        options.update(storage_options or {})
        try:
            import fsspec

            self.fs, self.path = fsspec.url_to_fs(location, **options)
        except ImportError as error:
            extra = EXTRAS.get(self.scheme, self.scheme)
            raise FetchError(
                f"{self.scheme}:// sources need an extra: pip install 'knowledge[{extra}]'",
                "missing-extra",
            ) from error
        except Exception as error:  # noqa: BLE001 - any backend failure is a fetch failure
            raise FetchError(f"cannot open {location}: {error}") from error

    @property
    def base(self) -> str:
        """The listed prefix, without glob parts."""
        parts: list[str] = []
        for part in self.path.split("/"):
            if any(char in part for char in "*?["):
                break
            parts.append(part)
        return "/".join(parts).rstrip("/")

    def entries(self, supported: frozenset[str]) -> list[Entry]:
        """Lists supported, non-hidden objects below the location, sorted.

        Args:
            supported: File extensions to include, lower case with the dot.

        Raises:
            FetchError: If listing fails or exceeds a limit.
        """
        try:
            if any(char in self.path for char in "*?["):
                found = self.fs.glob(self.path, detail=True)
            else:
                found = self.fs.find(self.path, detail=True)
        except Exception as error:  # noqa: BLE001 - backend errors vary by store
            raise FetchError(f"cannot list {self.location}: {error}") from error
        base = self.base.rstrip("/")
        entries: list[Entry] = []
        for path, info in sorted(found.items()):
            if info.get("type", "file") != "file":
                continue
            relpath = path[len(base) + 1 :] if path.startswith(f"{base}/") else path
            pure = PurePosixPath(relpath)
            if pure.suffix.lower() not in supported or any(
                part.startswith(".") for part in pure.parts
            ):
                continue
            entries.append(
                Entry(
                    path,
                    relpath,
                    int(info.get("size") or 0),
                    tag(info, "ETag", "etag", "md5Hash", "content_settings"),
                    version(info),
                    modified(info),
                )
            )
        if len(entries) > self.max_documents:
            raise FetchError(
                f"{self.location}: {len(entries)} documents, over the {self.max_documents} limit",
                "too-large",
            )
        total = sum(entry.size for entry in entries)
        if total > self.max_total_bytes:
            raise FetchError(
                f"{self.location}: {total} bytes in total, over the {self.max_total_bytes} limit",
                "too-large",
            )
        return entries

    def uri(self, entry: Entry) -> str:
        """A stable URI for one object; it names the version when there is one."""
        uri = f"{self.scheme}://{entry.path.lstrip('/')}"
        if entry.version:
            uri += f"?{VERSION_PARAMETER.get(self.scheme, 'versionid')}={entry.version}"
        return uri

    def fetch(self, entry: Entry) -> Fetched:
        """Reads one object.

        Raises:
            FetchError: If the object is too large or cannot be read.
        """
        if entry.size > self.max_object_bytes:
            raise FetchError(
                f"{self.uri(entry)}: {entry.size} bytes, over the {self.max_object_bytes} limit",
                "too-large",
            )
        try:
            raw = self.fs.cat_file(entry.path)
        except Exception as error:  # noqa: BLE001 - backend errors vary by store
            raise FetchError(f"cannot read {self.uri(entry)}: {error}") from error
        return fetched_from_bytes(self.uri(entry), bytes(raw), entry.modified)


def tag(info: dict[str, Any], *keys: str) -> str | None:
    """The first content tag the listing reports, without quotes."""
    for key in keys:
        value = info.get(key)
        if isinstance(value, str) and value:
            return value.strip('"')
        if isinstance(value, dict) and value.get("content_md5"):
            return str(value["content_md5"])
    return None


def version(info: dict[str, Any]) -> str | None:
    """The object version, when the bucket keeps versions."""
    for key in ("VersionId", "generation", "version_id"):
        value = info.get(key)
        if value not in (None, "", "null"):
            return str(value)
    return None


def modified(info: dict[str, Any]) -> dt.datetime | None:
    """When the object last changed, as an aware datetime."""
    for key in ("LastModified", "updated", "last_modified", "mtime", "created"):
        value = info.get(key)
        if isinstance(value, dt.datetime):
            return value if value.tzinfo else value.replace(tzinfo=dt.UTC)
        if isinstance(value, str):
            try:
                parsed = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
            except ValueError:
                continue
            return parsed if parsed.tzinfo else parsed.replace(tzinfo=dt.UTC)
    return None
