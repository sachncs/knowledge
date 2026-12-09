"""Database sources: one concept per table or view, from the live catalog.

A database's knowledge is its schema, not its rows: what each table holds,
its columns and their types, keys, indexes, and the comments people wrote on
them. :class:`DatabaseSource` reads all of that through SQLAlchemy's
inspector, so any dialect SQLAlchemy supports works (SQLite, PostgreSQL,
MySQL, SQL Server, and more with their drivers). Each table becomes a
section whose text is a Markdown rendering of its schema; foreign keys
become links between table concepts, so the bundle graph mirrors the
schema. Because the rendering is the section text, a schema change changes
the digest, and ``knowledge update --check`` reports drift.

No row values are read unless sampling is asked for. The connection string
is best given as ``env:NAME`` (read from that environment variable), so a
password never appears on a command line; the location recorded in the
bundle never contains a user name, password, or query parameters.

Install the ``sql`` extra and the driver for the database.
"""

from __future__ import annotations

import datetime as dt
import os
from dataclasses import dataclass, field
from typing import Any, override

from knowledge.exceptions import FetchError
from knowledge.sources import Fetched, Section, Source, rendered_text

READER_VERSION = "2"
CHECKER = "process:knowledge-schemacheck"
DIALECTS = frozenset(
    {
        "postgresql",
        "postgres",
        "mysql",
        "mariadb",
        "sqlite",
        "mssql",
        "oracle",
        "snowflake",
        "bigquery",
        "duckdb",
        "redshift",
        "cockroachdb",
        "clickhouse",
    }
)
SYSTEM_SCHEMAS = frozenset(
    {"information_schema", "pg_catalog", "pg_toast", "mysql", "performance_schema", "sys"}
)
SAMPLE_WIDTH = 40


def is_database(location: str) -> bool:
    """Whether a location is a database URL or an ``env:`` reference to one."""
    if location.startswith("env:"):
        return True
    scheme = location.split("://", 1)[0] if "://" in location else ""
    return scheme.split("+", 1)[0].lower() in DIALECTS


def require() -> Any:
    """Imports SQLAlchemy.

    Raises:
        FetchError: If the ``sql`` extra is not installed.
    """
    try:
        import sqlalchemy
    except ImportError as error:
        raise FetchError(
            "database sources need the sql extra: pip install 'knowledge[sql]'", "missing-extra"
        ) from error
    return sqlalchemy


def resolve(location: str) -> str:
    """The connection URL, reading ``env:NAME`` from the environment."""
    if not location.startswith("env:"):
        return location
    name = location[4:]
    value = os.environ.get(name)
    if not value:
        raise FetchError(f"environment variable {name} is not set", "config")
    return value


def connect_args(backend: str, timeout: float, keep_options: bool = False) -> dict[str, Any]:
    """Driver options that bound how long connecting and querying may take.

    Args:
        backend: The SQLAlchemy backend name (``postgresql``, ``mysql``, ...).
        timeout: Seconds; 0 leaves the driver's defaults.
        keep_options: The URL sets PostgreSQL ``options`` itself; leave
            them, and the statement timeout, to it.

    Returns:
        Keyword arguments for the DBAPI ``connect`` call.
    """
    if timeout <= 0:
        return {}
    seconds = max(1, int(timeout))
    if backend == "postgresql":
        args: dict[str, Any] = {"connect_timeout": seconds}
        if not keep_options:
            args["options"] = f"-c statement_timeout={seconds * 1000}"
        return args
    if backend in ("mysql", "mariadb"):
        return {"connect_timeout": seconds, "read_timeout": seconds}
    if backend == "sqlite":
        return {"timeout": float(seconds)}
    return {}


def redact(url: str) -> str:
    """The URL without user name, password, or query parameters."""
    sqlalchemy = require()
    try:
        parsed = sqlalchemy.engine.make_url(url)
    except Exception as error:  # noqa: BLE001 - a malformed URL is a fetch failure
        raise FetchError("not a valid database URL", "config") from error
    clean = sqlalchemy.engine.URL.create(
        parsed.drivername, host=parsed.host, port=parsed.port, database=parsed.database
    )
    return str(clean.render_as_string(hide_password=True))


@dataclass
class Table:
    """What the catalog says about one table or view."""

    schema: str | None
    name: str
    kind: str
    comment: str = ""
    columns: list[dict[str, Any]] = field(default_factory=list)
    primary_key: list[str] = field(default_factory=list)
    foreign_keys: list[dict[str, Any]] = field(default_factory=list)
    indexes: list[dict[str, Any]] = field(default_factory=list)
    uses: int | None = None
    rows: int | None = None
    samples: dict[str, list[str]] = field(default_factory=dict)


class DatabaseSource(Source):
    """A database schema. Sections are tables and views."""

    def __init__(
        self, fetched: Fetched, tables: list[Table], url: str, sample: int, since: Any
    ) -> None:
        """Wraps an inspected schema; use :meth:`connect`."""
        super().__init__(fetched)
        self.tables = tables
        self.url = url
        self.sample = sample
        self.stats_since: dt.datetime | None = since
        self.qualified = len({table.schema for table in tables}) > 1
        self.fresh: DatabaseSource | None = None

    @classmethod
    def connect(cls, location: str, sample: int = 0, timeout: float = 120.0) -> DatabaseSource:
        """Connects and reads the whole schema.

        Args:
            location: A SQLAlchemy URL, or ``env:NAME``.
            sample: Distinct non-null values to read per column, and row
                counts; 0 reads no data at all.
            timeout: Seconds allowed for connecting, and for each statement
                on PostgreSQL and each read on MySQL; 0 for the driver's
                defaults.

        Raises:
            FetchError: If the URL is invalid, the driver is missing, or
                the database cannot be read. The message never contains the
                password.
        """
        url = resolve(location)
        public = redact(url)
        sqlalchemy = require()
        engine = None
        try:
            parsed = sqlalchemy.engine.make_url(url)
            engine = sqlalchemy.create_engine(
                url,
                connect_args=connect_args(
                    parsed.get_backend_name(), timeout, keep_options="options" in parsed.query
                ),
            )
            with engine.connect() as connection:
                tables = inspect_schema(sqlalchemy, connection, sample)
                since = postgres_usage(connection, tables)
        except FetchError:
            raise
        except Exception as error:  # noqa: BLE001 - drivers raise many types
            message = str(error).splitlines()[0] if str(error) else type(error).__name__
            secret = sqlalchemy.engine.make_url(url).password
            if secret:
                message = message.replace(str(secret), "***")
            raise FetchError(f"cannot read {public}: {message[:300]}") from error
        finally:
            if engine is not None:
                engine.dispose()
        source = cls(Fetched(public, "", "application/x-sql-schema"), tables, url, sample, since)
        source.fetched = Fetched(public, source.render_all(), "application/x-sql-schema")
        return source

    @property
    @override
    def reader(self) -> str:
        sqlalchemy = require()
        return f"knowledge-sql/{READER_VERSION} sqlalchemy/{sqlalchemy.__version__}"

    @property
    @override
    def title(self) -> str:
        sqlalchemy = require()
        database = sqlalchemy.engine.make_url(self.url).database or "database"
        return os.path.basename(str(database)) or str(database)

    def display(self, table: Table) -> str:
        """The table's name in the bundle, schema-qualified when there are several schemas."""
        return f"{table.schema}.{table.name}" if self.qualified and table.schema else table.name

    @override
    def sections(self) -> list[Section]:
        overview = (
            f"{len(self.tables)} tables and views, read from the database catalog."
            if self.tables
            else "The database has no tables."
        )
        found = [Section((self.title,), 1, overview)]
        for table in self.tables:
            name = self.display(table)
            found.append(
                Section((self.title, name), 2, self.render(table), (name,), kind=table.kind)
            )
        return found

    def render_all(self) -> str:
        """Every table's rendering, for the source digest."""
        return "\n\n".join(f"{self.display(t)}\n{self.render(t)}" for t in self.tables)

    def render(self, table: Table) -> str:
        """A table's schema as Markdown."""
        parts: list[str] = []
        if table.comment:
            parts.append(table.comment.strip())
        rows = ["| Column | Type | Nullable | Default | Description |", "|---|---|---|---|---|"]
        for column in table.columns:
            rows.append(
                "| `{}` | {} | {} | {} | {} |".format(
                    column["name"],
                    cell(column["type"]),
                    "yes" if column.get("nullable", True) else "no",
                    code_cell(column.get("default") or ""),
                    cell(column.get("comment") or ""),
                )
            )
        parts.append("\n".join(rows))
        if table.primary_key:
            parts.append(f"Primary key: {', '.join(f'`{c}`' for c in table.primary_key)}.")
        links = []
        for key in table.foreign_keys:
            target = self.reference(key)
            mine = ", ".join(f"`{c}`" for c in key["constrained_columns"])
            theirs = ", ".join(f"`{c}`" for c in key["referred_columns"])
            links.append(f"- {mine} references [{target}](#{target}) ({theirs}).")
        if links:
            parts.append("Foreign keys:\n\n" + "\n".join(links))
        referrers = self.referrers(table)
        if referrers:
            parts.append("Referenced by:\n\n" + "\n".join(referrers))
        indexes = [
            "- {}`{}` on {}.".format(
                "unique " if index.get("unique") else "",
                index["name"],
                ", ".join(f"`{c}`" for c in index["column_names"] if c),
            )
            for index in table.indexes
            if index.get("name")
        ]
        if indexes:
            parts.append("Indexes:\n\n" + "\n".join(indexes))
        if self.sample:
            facts = [f"Rows: {table.rows}." if table.rows is not None else ""]
            for name, values in table.samples.items():
                if values:
                    shown = ", ".join(f"`{value}`" for value in values)
                    facts.append(f"- `{name}`: {shown}")
            parts.append(
                "Sample values (read with sampling on; they change with the data):\n\n"
                + "\n".join(fact for fact in facts if fact)
            )
        return "\n\n".join(parts)

    def reference(self, key: dict[str, Any]) -> str:
        """The display name of the table a foreign key points at."""
        return self.display(Table(key.get("referred_schema"), key["referred_table"], "Table"))

    def referrers(self, table: Table) -> list[str]:
        """Lines naming the tables whose foreign keys point at this one."""
        lines = []
        for other in self.tables:
            for key in other.foreign_keys:
                if key["referred_table"] == table.name and key["referred_schema"] == table.schema:
                    name = self.display(other)
                    columns = ", ".join(f"`{c}`" for c in key["constrained_columns"])
                    lines.append(f"- [{name}](#{name}) ({columns}).")
        return sorted(set(lines))

    def usage(self, section: Section) -> dict[str, Any] | None:
        """``usage_count`` and ``usage_window`` for a table, where the database reports use.

        On PostgreSQL the count is sequential plus index scans of the table
        since the statistics were last reset (``pg_stat_user_tables``).
        """
        if self.stats_since is None or not section.anchors:
            return None
        table = next((t for t in self.tables if self.display(t) == section.anchors[-1]), None)
        if table is None or table.uses is None:
            return None
        return {"usage_count": table.uses, "since": self.stats_since}

    def confirm(self, quotes: list[str], section: Section) -> str | None:
        """Confirms quotes against a fresh read of the live catalog.

        The schema is read again over a new connection (once per build, not
        per table) and the table rendered anew; every quote must appear in
        it. This catches a schema that changed while the bundle was built.
        """
        if not quotes or not section.anchors:
            return None
        if self.fresh is None:
            try:
                self.fresh = DatabaseSource.connect(self.url, self.sample)
            except FetchError:
                return None
        fresh = self.fresh
        table = next((t for t in fresh.tables if fresh.display(t) == section.anchors[-1]), None)
        if table is None:
            return None
        haystack = rendered_text(fresh.render(table))
        needles = [rendered_text(quote) for quote in quotes]
        return CHECKER if all(n and n in haystack for n in needles) else None


def cell(value: Any) -> str:
    """Text safe inside a Markdown table cell, otherwise exactly as given.

    Line breaks become spaces and ``|`` is escaped; nothing else changes, so
    identifiers such as ``order_items`` keep their underscores.
    """
    return " ".join(str(value).split()).replace("|", "\\|")


def code_cell(value: Any) -> str:
    """A SQL expression (a column default) as inline code in a table cell."""
    text = cell(value)
    if not text:
        return ""
    fence = "``" if "`" in text else "`"
    pad = " " if fence == "``" else ""
    return f"{fence}{pad}{text}{pad}{fence}"


def inspect_schema(sqlalchemy: Any, connection: Any, sample: int) -> list[Table]:
    """Reads every user table and view, sorted by schema and name."""
    inspector = sqlalchemy.inspect(connection)
    default = inspector.default_schema_name
    schemas = [
        schema
        for schema in inspector.get_schema_names()
        if schema not in SYSTEM_SCHEMAS and not schema.startswith("pg_")
    ] or [default]
    tables: list[Table] = []
    for schema in sorted(schemas, key=str):
        names = [(name, "Table") for name in inspector.get_table_names(schema=schema)]
        names += [(name, "View") for name in inspector.get_view_names(schema=schema)]
        for name, kind in sorted(names):
            table = Table(schema, name, kind)
            table.comment = optional(lambda: inspector.get_table_comment(name, schema=schema))
            table.columns = [
                {**column, "type": str(column["type"])}
                for column in inspector.get_columns(name, schema=schema)
            ]
            if kind == "Table":
                primary = inspector.get_pk_constraint(name, schema=schema) or {}
                table.primary_key = list(primary.get("constrained_columns") or [])
                # The inspector leaves referred_schema empty for the default
                # schema; name it so links resolve whatever schema we are in.
                table.foreign_keys = sorted(
                    (
                        {**key, "referred_schema": key.get("referred_schema") or default}
                        for key in inspector.get_foreign_keys(name, schema=schema)
                    ),
                    key=lambda key: (key["referred_table"], key["constrained_columns"]),
                )
                table.indexes = sorted(
                    inspector.get_indexes(name, schema=schema), key=lambda i: str(i.get("name"))
                )
            if sample:
                read_samples(sqlalchemy, connection, table, sample)
            tables.append(table)
    return tables


def optional(read: Any) -> str:
    """A table comment, or empty when the dialect does not support comments."""
    try:
        value = read()
    except NotImplementedError:
        return ""
    return str((value or {}).get("text") or "")


def read_samples(sqlalchemy: Any, connection: Any, table: Table, limit: int) -> None:
    """Reads the row count and a few distinct values per column."""
    meta = sqlalchemy.Table(table.name, sqlalchemy.MetaData(), schema=table.schema)
    for column in table.columns:
        meta.append_column(sqlalchemy.Column(column["name"]))
    table.rows = connection.execute(
        sqlalchemy.select(sqlalchemy.func.count()).select_from(meta)
    ).scalar()
    for column in table.columns:
        target = meta.c[column["name"]]
        query = sqlalchemy.select(target).where(target.is_not(None)).distinct().limit(limit)
        values = [str(value)[:SAMPLE_WIDTH] for value in connection.execute(query).scalars()]
        table.samples[column["name"]] = sorted(values)


def postgres_usage(connection: Any, tables: list[Table]) -> dt.datetime | None:
    """Fills table scan counts on PostgreSQL; returns when the counts started.

    Other dialects return None and record no usage.
    """
    if connection.dialect.name != "postgresql":
        return None
    from sqlalchemy import text

    rows = connection.execute(
        text(
            "SELECT schemaname, relname, seq_scan + COALESCE(idx_scan, 0) FROM pg_stat_user_tables"
        )
    ).all()
    counts = {(schema, name): int(uses) for schema, name, uses in rows}
    for table in tables:
        table.uses = counts.get((table.schema, table.name))
    since = connection.execute(
        text("SELECT stats_reset FROM pg_stat_database WHERE datname = current_database()")
    ).scalar()
    if since is None:
        since = connection.execute(text("SELECT pg_postmaster_start_time()")).scalar()
    return since if isinstance(since, dt.datetime) else None
