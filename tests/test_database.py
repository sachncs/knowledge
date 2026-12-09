"""Tests for database sources (knowledge.database).

SQLite runs everywhere. The PostgreSQL tests start a throwaway cluster with
``initdb``/``pg_ctl`` in a temporary directory and are skipped when those
are not installed; they cover what SQLite cannot: comments, several schemas,
a password in the URL, and usage statistics.
"""

from __future__ import annotations

import datetime as dt
import os
import shutil
import socket
import sqlite3
import subprocess
from collections.abc import Iterator
from contextlib import closing
from pathlib import Path

import pytest

sqlalchemy = pytest.importorskip("sqlalchemy")

from knowledge.cli import main  # noqa: E402
from knowledge.compiler import BuildResult, Compiler  # noqa: E402
from knowledge.corpus import Corpus  # noqa: E402
from knowledge.database import CHECKER, DatabaseSource, is_database, redact  # noqa: E402
from knowledge.exceptions import FetchError  # noqa: E402
from knowledge.extract import VerbatimExtractor  # noqa: E402
from knowledge.okf import Bundle, Linter  # noqa: E402

AT = dt.datetime(2026, 12, 1, tzinfo=dt.UTC)
SHOP = """
CREATE TABLE customers (id INTEGER PRIMARY KEY, email TEXT NOT NULL UNIQUE, name TEXT);
CREATE TABLE orders (
    id INTEGER PRIMARY KEY,
    customer_id INTEGER NOT NULL REFERENCES customers(id),
    total NUMERIC DEFAULT 0,
    status TEXT
);
CREATE INDEX ix_orders_status ON orders(status);
CREATE VIEW paid AS SELECT id, total FROM orders WHERE status = 'paid';
INSERT INTO customers VALUES (1, 'ana@example.com', 'Ana'), (2, 'bo@example.com', 'Bo');
INSERT INTO orders VALUES (1, 1, 50, 'paid'), (2, 2, 150, 'open');
"""


@pytest.fixture
def shop(tmp_path: Path) -> str:
    path = tmp_path / "shop.db"
    with closing(sqlite3.connect(path)) as connection, connection:
        connection.executescript(SHOP)
    return f"sqlite:///{path}"


def build(location: str, root: Path, at: dt.datetime = AT, sample: int = 0) -> BuildResult:
    corpus = Corpus.open(location, sample=sample)
    return Compiler(VerbatimExtractor(), clock=lambda: at).build(corpus, root)


def body(root: Path, concept_id: str) -> str:
    concept = Bundle(root).concept(concept_id)
    assert concept is not None, concept_id
    return concept.document.body


def test_defaults_and_comments_keep_their_exact_text(tmp_path: Path) -> None:
    path = tmp_path / "exact.db"
    with closing(sqlite3.connect(path)) as connection, connection:
        connection.execute(
            "CREATE TABLE order_items (item_id INTEGER PRIMARY KEY,"
            " status TEXT DEFAULT 'not_yet_*sent*' , note TEXT DEFAULT 'a|b')"
        )
    section = DatabaseSource.connect(f"sqlite:///{path}").sections()[-1]
    assert "| `status` | TEXT | yes | `'not_yet_*sent*'` |" in section.text
    assert "`'a\\|b'`" in section.text  # a pipe cannot end the table cell


def test_database_locations_are_recognised() -> None:
    assert is_database("postgresql+psycopg://db.internal/app")
    assert is_database("sqlite:///shop.db")
    assert is_database("env:APP_DSN")
    assert not is_database("s3://bucket/docs/")
    assert not is_database("https://example.com/guide.html")
    assert not is_database("docs/guide.md")


def test_each_table_and_view_becomes_a_table_concept(shop: str, tmp_path: Path) -> None:
    root = tmp_path / "bundle"
    result = build(shop, root)
    assert sorted(change.concept_id for change in result.changes) == [
        "customers",
        "orders",
        "paid",
    ]
    bundle = Bundle(root)
    kinds = {concept.concept_id: concept.document.get("type") for concept in bundle.concepts}
    assert kinds == {"customers": "Table", "orders": "Table", "paid": "View"}
    orders = body(root, "orders")
    assert "| `customer_id` | INTEGER | no |" in orders
    assert "[customers](customers.md)" in orders
    assert "`ix_orders_status` on `status`" in orders
    assert "[orders](orders.md)" in body(root, "customers")
    assert not Linter(bundle, AT).run().findings


def test_no_row_values_are_read_without_sampling(shop: str, tmp_path: Path) -> None:
    root = tmp_path / "bundle"
    build(shop, root)
    for path in root.rglob("*.md"):
        text = path.read_text(encoding="utf-8")
        assert "ana@example.com" not in text and "Ana" not in text, path


def test_sampling_reads_counts_and_distinct_values(shop: str, tmp_path: Path) -> None:
    root = tmp_path / "bundle"
    build(shop, root, sample=5)
    customers = body(root, "customers")
    assert "Rows: 2." in customers
    assert "`ana@example.com`, `bo@example.com`" in customers


def test_schema_change_is_reported_and_regenerates_one_table(shop: str, tmp_path: Path) -> None:
    root = tmp_path / "bundle"
    build(shop, root)
    path = shop.removeprefix("sqlite:///")
    with closing(sqlite3.connect(path)) as connection, connection:
        connection.execute("ALTER TABLE orders ADD COLUMN shipped_at TIMESTAMP")
    pending = Compiler(VerbatimExtractor(), clock=lambda: AT).plan(Corpus.open(shop), root)
    changed = {change.concept_id: change.verb for change in pending if change.verb != "unchanged"}
    assert changed == {"orders": "regenerated"}
    build(shop, root, AT + dt.timedelta(days=1))
    assert "`shipped_at`" in body(root, "orders")


def test_dropped_table_is_retired(shop: str, tmp_path: Path) -> None:
    root = tmp_path / "bundle"
    build(shop, root)
    with closing(sqlite3.connect(shop.removeprefix("sqlite:///"))) as connection, connection:
        connection.execute("DROP VIEW paid")
    result = build(shop, root, AT + dt.timedelta(days=1))
    assert {c.concept_id: c.verb for c in result.changes}["paid"] == "retired"


def test_concepts_are_confirmed_against_the_live_catalog(shop: str, tmp_path: Path) -> None:
    root = tmp_path / "bundle"
    build(shop, root)
    orders = Bundle(root).concept("orders")
    assert orders is not None
    assert CHECKER in [event["by"] for event in orders.document.get("verified")]


def test_env_reference_reads_the_url_from_the_environment(
    shop: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("KNOWLEDGE_TEST_DSN", shop)
    root = tmp_path / "bundle"
    build("env:KNOWLEDGE_TEST_DSN", root)
    assert Bundle(root).concept("orders") is not None
    monkeypatch.delenv("KNOWLEDGE_TEST_DSN")
    with pytest.raises(FetchError, match="KNOWLEDGE_TEST_DSN is not set"):
        Corpus.open("env:KNOWLEDGE_TEST_DSN")


def test_redact_drops_credentials_and_query() -> None:
    assert redact("postgresql+psycopg://ana:s3cret@db.internal:5432/app?sslmode=require") == (
        "postgresql+psycopg://db.internal:5432/app"
    )


def test_unreachable_database_error_never_shows_the_password() -> None:
    port = free_port()
    with pytest.raises(FetchError) as caught:
        DatabaseSource.connect(f"postgresql+psycopg://ana:hunter2-x9@127.0.0.1:{port}/app")
    assert "hunter2-x9" not in str(caught.value)
    assert "ana" not in str(caught.value).split("cannot read ")[1].split(":")[0]


def test_cli_builds_from_a_database(
    shop: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("KNOWLEDGE_TEST_DSN", shop)
    root = tmp_path / "bundle"
    args = ["build", "env:KNOWLEDGE_TEST_DSN", str(root), "--offline"]
    assert main([*args, "--now", "2026-12-01T00:00:00Z"]) == 0, capsys.readouterr()
    assert main(["update", "env:KNOWLEDGE_TEST_DSN", str(root), "--check", "--offline"]) == 0


# PostgreSQL


def free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])


def postgres_bin() -> Path | None:
    found = shutil.which("pg_ctl")
    if found:
        return Path(found).parent
    candidates = [
        *Path("/opt/homebrew/opt").glob("postgresql@*/bin"),
        *Path("/usr/lib/postgresql").glob("*/bin"),
    ]
    for candidate in sorted(candidates, reverse=True):
        if (candidate / "pg_ctl").is_file():
            return candidate
    return None


PASSWORD = "pg-test-pass-7d1e"


@pytest.fixture(scope="module")
def postgres(tmp_path_factory: pytest.TempPathFactory) -> Iterator[str]:
    """A throwaway PostgreSQL cluster; yields a URL with a password in it."""
    binaries = postgres_bin()
    if binaries is None or importlib_missing("psycopg"):
        pytest.skip("PostgreSQL binaries or psycopg not installed")
    data = tmp_path_factory.mktemp("pgdata")
    secret = tmp_path_factory.mktemp("pgpass") / "pw"
    secret.write_text(PASSWORD)
    port = free_port()
    run = {"check": True, "capture_output": True, "env": {**os.environ, "LC_ALL": "C"}}
    subprocess.run(
        [
            binaries / "initdb",
            "-D",
            data,
            "-U",
            "owner",
            "-E",
            "UTF8",
            "--locale=C",
            "--auth=md5",
            f"--pwfile={secret}",
        ],
        **run,  # type: ignore[call-overload]
    )
    options = f"-p {port} -c listen_addresses=127.0.0.1 -c unix_socket_directories=''"
    subprocess.run(
        [binaries / "pg_ctl", "-D", data, "-o", options, "-l", data / "log", "-w", "start"],
        **run,  # type: ignore[call-overload]
    )
    url = f"postgresql+psycopg://owner:{PASSWORD}@127.0.0.1:{port}/postgres"
    engine = sqlalchemy.create_engine(url)
    with engine.begin() as connection:
        for statement in POSTGRES_SCHEMA.split(";\n"):
            if statement.strip():
                connection.exec_driver_sql(statement)
    engine.dispose()
    yield url
    subprocess.run([binaries / "pg_ctl", "-D", data, "-m", "fast", "stop"], **run)  # type: ignore[call-overload]


def importlib_missing(name: str) -> bool:
    import importlib.util

    return importlib.util.find_spec(name) is None


POSTGRES_SCHEMA = """
CREATE SCHEMA billing;
CREATE TABLE public.accounts (id serial PRIMARY KEY, email text NOT NULL);
COMMENT ON TABLE public.accounts IS 'One row per customer account.';
COMMENT ON COLUMN public.accounts.email IS 'Login and billing address.';
CREATE TABLE billing.invoices (
    id bigserial PRIMARY KEY,
    account_id integer NOT NULL REFERENCES public.accounts(id),
    amount numeric(12, 2) NOT NULL
);
COMMENT ON TABLE billing.invoices IS 'Invoices issued each month.';
INSERT INTO public.accounts (email) VALUES ('ana@example.com');
SELECT * FROM public.accounts
"""


def test_postgres_comments_schemas_and_links(postgres: str, tmp_path: Path) -> None:
    root = tmp_path / "bundle"
    build(postgres, root)
    ids = sorted(concept.concept_id for concept in Bundle(root).concepts)
    assert ids == ["billing-invoices", "public-accounts"]
    accounts = Bundle(root).concept("public-accounts")
    assert accounts is not None
    assert accounts.document.get("description") == "One row per customer account."
    assert "Login and billing address." in accounts.document.body
    assert "[public.accounts](public-accounts.md)" in body(root, "billing-invoices")
    assert not Linter(Bundle(root), AT).run().findings


def test_postgres_password_never_reaches_the_bundle(postgres: str, tmp_path: Path) -> None:
    root = tmp_path / "bundle"
    build(postgres, root)
    for path in root.rglob("*"):
        if path.is_file():
            assert PASSWORD not in path.read_text(encoding="utf-8", errors="replace"), path
    accounts = Bundle(root).concept("public-accounts")
    assert accounts is not None
    resource = accounts.sources[0]["resource"]
    assert resource.startswith("postgresql+psycopg://127.0.0.1:") and "owner" not in resource


def test_postgres_usage_is_recorded_with_its_window(postgres: str, tmp_path: Path) -> None:
    root = tmp_path / "bundle"
    build(postgres, root)
    accounts = Bundle(root).concept("public-accounts")
    assert accounts is not None
    source = accounts.sources[0]
    assert isinstance(source["usage_count"], int) and source["usage_count"] >= 1
    assert set(source["usage_window"]) == {"from", "to"}


# MySQL: runs when KNOWLEDGE_TEST_MYSQL_URL names a server, e.g.
# ``mysql+pymysql://root:PASSWORD@127.0.0.1:3306`` (CI starts one).

MYSQL = os.environ.get("KNOWLEDGE_TEST_MYSQL_URL")
MYSQL_SCHEMA = """
CREATE TABLE customers (
    id INT PRIMARY KEY AUTO_INCREMENT,
    email VARCHAR(200) NOT NULL UNIQUE COMMENT 'Login and billing address.'
) COMMENT='One row per customer.';
CREATE TABLE orders (
    id BIGINT PRIMARY KEY AUTO_INCREMENT,
    customer_id INT NOT NULL,
    total DECIMAL(12, 2) NOT NULL DEFAULT 0,
    status VARCHAR(20),
    CONSTRAINT fk_orders_customer FOREIGN KEY (customer_id) REFERENCES customers(id)
);
CREATE INDEX ix_orders_status ON orders(status);
CREATE VIEW paid AS SELECT id, total FROM orders WHERE status = 'paid';
INSERT INTO customers (email) VALUES ('ana@example.com'), ('bo@example.com');
INSERT INTO orders (customer_id, total, status) VALUES (1, 50, 'paid'), (2, 150, 'open')
"""


@pytest.fixture(scope="module")
def mysql() -> Iterator[str]:
    """A fresh database on the configured MySQL server; yields its URL."""
    if not MYSQL or importlib_missing("pymysql"):
        pytest.skip("set KNOWLEDGE_TEST_MYSQL_URL (and install pymysql) to test MySQL")
    assert MYSQL is not None
    server = sqlalchemy.create_engine(MYSQL)
    with server.begin() as connection:
        connection.exec_driver_sql("DROP DATABASE IF EXISTS knowledge_test")
        connection.exec_driver_sql("CREATE DATABASE knowledge_test CHARACTER SET utf8mb4")
    server.dispose()
    url = f"{MYSQL.rstrip('/')}/knowledge_test"
    engine = sqlalchemy.create_engine(url)
    with engine.begin() as connection:
        for statement in MYSQL_SCHEMA.split(";\n"):
            if statement.strip():
                connection.exec_driver_sql(statement)
    engine.dispose()
    yield url


def test_mysql_tables_views_links_and_comments(mysql: str, tmp_path: Path) -> None:
    root = tmp_path / "bundle"
    build(mysql, root)
    bundle = Bundle(root)
    kinds = {concept.concept_id: concept.document.get("type") for concept in bundle.concepts}
    assert kinds == {"customers": "Table", "orders": "Table", "paid": "View"}
    customers = bundle.concept("customers")
    assert customers is not None
    assert customers.document.get("description") == "One row per customer."
    assert "Login and billing address." in customers.document.body
    orders = body(root, "orders")
    assert "[customers](customers.md)" in orders
    assert "`ix_orders_status` on `status`" in orders
    assert CHECKER in [event["by"] for event in customers.document.get("verified")]
    assert not Linter(bundle, AT).run().findings


def test_mysql_password_never_reaches_the_bundle(mysql: str, tmp_path: Path) -> None:
    from sqlalchemy.engine import make_url

    password = make_url(mysql).password
    root = tmp_path / "bundle"
    build(mysql, root, sample=5)
    assert "`ana@example.com`, `bo@example.com`" in body(root, "customers")
    for path in root.rglob("*"):
        if path.is_file() and password:
            assert password not in path.read_text(encoding="utf-8", errors="replace"), path


def test_mysql_schema_change_regenerates_one_table(mysql: str, tmp_path: Path) -> None:
    root = tmp_path / "bundle"
    build(mysql, root)
    engine = sqlalchemy.create_engine(mysql)
    with engine.begin() as connection:
        connection.exec_driver_sql("ALTER TABLE orders ADD COLUMN shipped_at DATETIME")
    engine.dispose()
    try:
        pending = Compiler(VerbatimExtractor(), clock=lambda: AT).plan(Corpus.open(mysql), root)
        changed = {c.concept_id: c.verb for c in pending if c.verb != "unchanged"}
        assert changed == {"orders": "regenerated"}
    finally:
        engine = sqlalchemy.create_engine(mysql)
        with engine.begin() as connection:
            connection.exec_driver_sql("ALTER TABLE orders DROP COLUMN shipped_at")
        engine.dispose()
