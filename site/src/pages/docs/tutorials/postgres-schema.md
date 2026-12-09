---
layout: ../../../layouts/DocsLayout.astro
---

# Document a PostgreSQL schema

<!-- tutorial: run -->

<!-- setup
PGBIN=$(ls -d /usr/lib/postgresql/*/bin /opt/homebrew/opt/postgresql@*/bin /usr/local/opt/postgresql@*/bin 2>/dev/null | sort -V | tail -n 1)
export PATH="$PGBIN:$PATH"
initdb -D "$OUT/pg" -U owner --auth=trust > /dev/null
pg_ctl -D "$OUT/pg" -o "-p 5433 -k $OUT -c listen_addresses=127.0.0.1" -l "$OUT/pg.log" -w start > /dev/null
createdb -h 127.0.0.1 -p 5433 -U owner shop
psql -q -h 127.0.0.1 -p 5433 -U owner shop <<'SQL'
CREATE ROLE reader LOGIN PASSWORD 'reader-password';
CREATE TABLE customers (
    id serial PRIMARY KEY,
    email text NOT NULL UNIQUE,
    created_at timestamptz NOT NULL DEFAULT now()
);
COMMENT ON TABLE customers IS 'One row per customer account.';
COMMENT ON COLUMN customers.email IS 'Login and billing address.';
CREATE TABLE orders (
    id bigserial PRIMARY KEY,
    customer_id integer NOT NULL REFERENCES customers(id),
    status text NOT NULL DEFAULT 'open',
    total numeric(12, 2) NOT NULL
);
COMMENT ON TABLE orders IS 'A customer order; totals include tax.';
COMMENT ON COLUMN orders.status IS 'open, paid, shipped, or refunded.';
CREATE INDEX orders_status ON orders (status);
INSERT INTO customers (email) VALUES ('ana@example.com'), ('bo@example.com');
INSERT INTO orders (customer_id, status, total) VALUES (1, 'paid', 50), (2, 'open', 150), (1, 'shipped', 20);
GRANT SELECT ON ALL TABLES IN SCHEMA public TO reader;
SQL
-->

<!-- teardown
pg_ctl -D "$OUT/pg" -m immediate stop > /dev/null
-->

A database schema is knowledge an agent needs and rarely finds written
down: what each table holds, how tables relate, what a status column means.
`knowledge` reads it from the live catalog, one concept per table and view,
with the comments people wrote on them, and `update --check` tells you when
a migration made the bundle out of date.

## Before you start

- Install the SQL extra and the PostgreSQL driver:
  `pip install 'knowledge[sql]' 'psycopg[binary]'`.
- Have a role that can read the schema. Read-only is enough, and safest:

  ```sql
  CREATE ROLE reader LOGIN PASSWORD '...';
  GRANT SELECT ON ALL TABLES IN SCHEMA public TO reader;
  ```

The database here is `shop`, with `customers` and `orders` tables that
carry comments.

## 1. Point at the database without exposing the password

Put the SQLAlchemy URL in an environment variable and pass `env:NAME`, so
the password stays out of your shell history and the process list:

```console
$ export DATABASE_URL='postgresql+psycopg://reader:reader-password@127.0.0.1:5433/shop'
```

## 2. Build

```console
$ knowledge build env:DATABASE_URL shop-schema/ --offline --now 2026-12-08T09:00:00Z
added       customers
added       orders
2 added, 0 regenerated, 0 retired, 0 conflict, 0 unchanged; 4 file(s) written
```

Each table is a concept. Read one, without its frontmatter:

```console
$ sed '1,/^---$/{/^---$/!d;};/^---$/d' shop-schema/orders.md
...
A customer order; totals include tax.[^shop]

| Column | Type | Nullable | Default | Description |
|---|---|---|---|---|
...
| `status` | TEXT | no | `'open'::text` | open, paid, shipped, or refunded. |
| `total` | NUMERIC(12, 2) | no |  |  |

Primary key: `id`.

Foreign keys:

- `customer_id` references [customers](customers.md) (`id`).

Indexes:

- `orders_status` on `status`.

[^shop]: shop, section "orders"
```

The foreign key is a link to the `customers` concept, so an agent can
follow the schema's relationships through the bundle.

## 3. Check what was recorded about the connection

The concept cites the database without the user name or password:

```console
$ grep -h 'resource:' shop-schema/orders.md
    resource: postgresql+psycopg://127.0.0.1:5433/shop#orders
$ grep -rl reader-password shop-schema/ || echo "password not found"
password not found
```

## 4. Detect drift after a migration

A migration adds a column:

```console
$ psql -q -h 127.0.0.1 -p 5433 -U owner shop -c 'ALTER TABLE orders ADD COLUMN shipped_at timestamptz'
$ knowledge update env:DATABASE_URL shop-schema/ --offline --check
regenerated orders
1 pending change(s)
$ echo $?
1
```

Only `orders` changed. Run `update` without `--check` to bring the bundle
up to date, or run `--check` in CI after migrations to catch undocumented
schema changes.

## 5. Sample values, when they help

By default no row data is read. `--sample N` adds the row count and up to
`N` distinct values per column, which helps a model (or a reader) see what
a status column actually holds:

```console
$ knowledge build env:DATABASE_URL sampled/ --offline --sample 3 \
    --now 2026-12-08T09:00:00Z > /dev/null
$ sed -n '/Sample values/,/^- `status`/p' sampled/orders.md
Sample values (read with sampling on; they change with the data):

Rows: 3.
- `id`: `1`, `2`, `3`
- `customer_id`: `1`, `2`
- `status`: `open`, `paid`, `shipped`
```

Sampled values are written to the bundle and, without `--offline`, sent to
the model. Do not sample columns that hold personal or secret data.

```console
$ knowledge lint shop-schema/
4 files checked: 0 errors, 0 warnings, 0 info. The bundle is conformant.
```

## Next

- [Sources](/knowledge/docs/sources/#databases): what is read from each
  table, and which databases are tested.
- [Security](/knowledge/docs/security/#credentials).
