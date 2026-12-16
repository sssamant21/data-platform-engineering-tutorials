# Chapter 02 Lab — Relational Database Design and Safe Constraints

**Duration:** ~25 minutes within the 60-minute lesson · **Audience:** Beginner DBRE/SRE · **Runtime:** PostgreSQL 18  
**Status:** Instructions written; not executed. Do not treat expected results as observed results.

[Chapter 02](../../chapters/02-databases-schemas-tables-and-relationships.md) · [Course home](../../README.md)

## Safety and prerequisite checks

Run only against the explicitly disposable Docker container created in [Chapter 01](../chapter-01/README.md), named `pg18-fleet-lab`. This lab creates a **separate** database, `training_ch02`; it does not modify the Chapter 01 `appdb` database.

**Version policy:** The Chapter 01 PostgreSQL 18 setup creates a distinct training volume mounted at `/var/lib/postgresql`. Never attach or reuse a PostgreSQL 17 data volume. This migrated source has not been executed.

Use PowerShell and Docker Desktop (Linux containers). No production credentials or customer data.

Before running any SQL, retrieve the **full container ID, immutable image ID, and Docker context recorded during Chapter 01 creation**. Do not infer ownership from the container name, a successful readiness check, or the training label alone. Enter retained values when prompted; never copy an ID from the current lookup into the expected-ID variable.

```powershell
$ErrorActionPreference = 'Stop'
$expectedContext = Read-Host 'Recorded Chapter 01 Docker context'
$expectedId = Read-Host 'Recorded Chapter 01 full container ID'
$expectedImageId = Read-Host 'Recorded Chapter 01 immutable image ID (sha256:...)'
if (-not $expectedContext -or $expectedId -notmatch '^[a-f0-9]{64}$' -or
    $expectedImageId -notmatch '^sha256:[a-f0-9]{64}$') { throw 'Missing or invalid retained Chapter 01 evidence' }
$context = docker context show
if ($LASTEXITCODE -ne 0 -or $context -ne $expectedContext) { throw 'Docker context mismatch' }
docker context inspect $expectedContext
if ($LASTEXITCODE -ne 0) { throw 'Cannot inspect Docker context' }
# Manually verify the endpoint is the original, locally owned disposable Docker engine.
$engine = docker --context $expectedContext info --format '{{.OSType}}'
if ($LASTEXITCODE -ne 0 -or $engine -ne 'linux') { throw 'Linux container engine required' }
$cJson = docker --context $expectedContext inspect --type container --format '{{json .}}' $expectedId
if ($LASTEXITCODE -ne 0 -or -not $cJson) { throw 'Cannot inspect retained container ID' }
# This JSON contains environment variables. Do not print or publish it.
$c = $cJson | ConvertFrom-Json
if ($c.Id -ne $expectedId -or $c.Name -ne '/pg18-fleet-lab' -or
    $c.Config.Labels.'dbre.training' -ne 'postgresql-enterprise-ch01' -or
    $c.Config.Image -ne 'postgres:18' -or $c.Image -ne $expectedImageId -or
    -not $c.State.Running) { throw 'Training container identity, image or state mismatch' }
if (@($c.Mounts).Count -ne 1 -or $c.Mounts[0].Type -ne 'volume' -or
    $c.Mounts[0].Name -ne 'pg18_fleet_data' -or $c.Mounts[0].Destination -ne '/var/lib/postgresql') {
    throw 'Unexpected or additional data mount; do not use a PostgreSQL 17 volume'
}
docker --context $expectedContext exec $expectedId pg_isready -U postgres
if ($LASTEXITCODE -ne 0) { throw 'PostgreSQL readiness failed' }
$identity = @(docker --context $expectedContext exec $expectedId psql -X -v ON_ERROR_STOP=1 -U postgres -d postgres -tA -F '|' -c "SELECT current_setting('server_version_num')::int / 10000, pg_is_in_recovery(), current_setting('data_directory');")
if ($LASTEXITCODE -ne 0 -or $identity.Count -ne 1 -or $identity[0].Trim() -ne '18|f|/var/lib/postgresql/18/docker') {
    throw 'PostgreSQL 18 primary and data-directory identity not verified'
}
```

**Expected:** exactly one identity row, `18|f|/var/lib/postgresql/18/docker`, plus the retained creation-time container/image IDs and correct mount. Stop on any failed check; never substitute current lookup values into the retained IDs. Use the explicitly selected Docker context and full immutable container ID for subsequent commands. If the engine/context or container changes, stop and reverify before continuing. If Chapter 01 does not exist, do not adopt or delete another resource. This is a source-migrated procedure, not runtime verification.


## Step 1 — Check and create the chapter database

Check whether it already exists:

```powershell
$existingDb = @(docker --context $expectedContext exec $expectedId psql -X -v ON_ERROR_STOP=1 -U postgres -d postgres -tA -c "SELECT datname FROM pg_database WHERE datname='training_ch02';")
if ($LASTEXITCODE -ne 0) { throw "Database-existence check failed; do not create anything" }
if ($existingDb.Count -gt 0) { throw "training_ch02 already exists or output was unexpected; inspect manually before proceeding" }
```

**Expected for first use:** no rows and a zero `psql` exit code. Any existing database, unexpected output, or query failure stops the procedure; inspect manually and never drop it automatically.

When no database exists:

```powershell
docker --context $expectedContext exec $expectedId createdb -U postgres training_ch02
if ($LASTEXITCODE -ne 0) { throw 'Database creation failed; stop and inspect without retrying or dropping anything' }
```

**Expected:** `createdb` exits with status zero. A failure must stop the lab; do not assume the database was created, retry blindly, or remove an existing database.

Connect:

```powershell
docker --context $expectedContext exec -it $expectedId psql -X -v ON_ERROR_STOP=1 -U postgres -d training_ch02
if ($LASTEXITCODE -ne 0) { throw 'Interactive psql exited with an error; do not claim lab success' }
```

**Interactive error handling:** `ON_ERROR_STOP` is useful for scripts, but does not guarantee immediate termination on an error typed interactively. The deliberate constraint violations in Steps 5–6 are expected errors; recover using the specified savepoints. For any other SQL error, stop, capture the error and current transaction state, and do not continue or report success. The PowerShell exit check alone does not prove every interactive statement succeeded; verify the expected rows and outputs explicitly.

Inside `psql`, verify:

```sql
SELECT current_database(), current_user;
```

Expected: `training_ch02` and `postgres`.

## Step 2 — Create a namespace and four tables

Paste the following into the `psql` session **once** for a clean `training_ch02` database.

```sql
CREATE SCHEMA retail_lab;

CREATE TABLE retail_lab.customers (
    customer_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    email TEXT NOT NULL UNIQUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE retail_lab.products (
    product_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    sku TEXT NOT NULL UNIQUE,
    product_name TEXT NOT NULL,
    unit_price NUMERIC(12,2) NOT NULL CHECK (unit_price >= 0)
);

CREATE TABLE retail_lab.orders (
    order_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    customer_id BIGINT NOT NULL REFERENCES retail_lab.customers(customer_id),
    status TEXT NOT NULL DEFAULT 'created'
        CHECK (status IN ('created','paid','cancelled')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE retail_lab.order_items (
    order_id BIGINT NOT NULL REFERENCES retail_lab.orders(order_id),
    line_no INTEGER NOT NULL CHECK (line_no > 0),
    product_id BIGINT NOT NULL REFERENCES retail_lab.products(product_id),
    quantity INTEGER NOT NULL CHECK (quantity > 0),
    unit_price NUMERIC(12,2) NOT NULL CHECK (unit_price >= 0),
    PRIMARY KEY (order_id, line_no)
);
```

**Expected:** four successful `CREATE TABLE` messages. The foreign keys use the default `NO ACTION` referential action and protect against orphan references.

Inspect:

```text
\dt retail_lab.*
\d retail_lab.orders
\d retail_lab.order_items
```

`\dt` and `\d` are `psql` meta-commands, not SQL statements.

## Step 3 — Add deterministic synthetic records

```sql
INSERT INTO retail_lab.customers (email)
VALUES ('ana@example.test'), ('ben@example.test');

INSERT INTO retail_lab.products (sku, product_name, unit_price)
VALUES
    ('SKU-001', 'Backpack', 49.99),
    ('SKU-002', 'Notebook', 9.50);

INSERT INTO retail_lab.orders (customer_id, status)
SELECT customer_id, 'paid'
FROM retail_lab.customers
WHERE email = 'ana@example.test';

INSERT INTO retail_lab.order_items
    (order_id, line_no, product_id, quantity, unit_price)
SELECT
    o.order_id, 1, p.product_id, 2, p.unit_price
FROM retail_lab.orders AS o
JOIN retail_lab.customers AS c
  ON c.customer_id = o.customer_id
JOIN retail_lab.products AS p
  ON p.sku = 'SKU-002'
WHERE c.email = 'ana@example.test';
```

**Expected:** 2 customers, 2 products, 1 order, and 1 order item. The order-item unit price is intentionally copied at purchase time.

Check counts:

```sql
SELECT
  (SELECT count(*) FROM retail_lab.customers) AS customers,
  (SELECT count(*) FROM retail_lab.products) AS products,
  (SELECT count(*) FROM retail_lab.orders) AS orders,
  (SELECT count(*) FROM retail_lab.order_items) AS order_items;
```

Expected result:

```text
 customers | products | orders | order_items
-----------+----------+--------+------------
         2 |        2 |      1 |          1
```

## Step 4 — Join tables and calculate an order total

```sql
SELECT c.email, o.order_id,
       SUM(i.quantity * i.unit_price) AS order_total
FROM retail_lab.customers AS c
JOIN retail_lab.orders AS o ON o.customer_id = c.customer_id
JOIN retail_lab.order_items AS i ON i.order_id = o.order_id
GROUP BY c.email, o.order_id
ORDER BY o.order_id;
```

**Expected:** one row for `ana@example.test`, with an order total of **19.00**. The generated order ID can vary; do not hard-code it.

### Question for the learner

What happens to old order totals if the catalog price of a Notebook increases tomorrow? Because `order_items.unit_price` captures the purchase-time price, existing order totals stay unchanged.

## Step 5 — Observe a CHECK constraint failure safely

These are **intentional errors** to demonstrate guardrails in a disposable environment. Run manually in `psql`, not as part of an automatic all-success deployment script.

```sql
BEGIN;
SAVEPOINT before_bad_row;

INSERT INTO retail_lab.order_items
    (order_id, line_no, product_id, quantity, unit_price)
SELECT o.order_id, 2, p.product_id, 0, p.unit_price
FROM retail_lab.orders AS o
JOIN retail_lab.products AS p ON p.sku = 'SKU-002'
LIMIT 1;

-- Expected ERROR: CHECK violation; SQLSTATE 23514
\echo :SQLSTATE
-- Stop if the SQLSTATE is not 23514; rollback the transaction, do not report success.
ROLLBACK TO SAVEPOINT before_bad_row;
COMMIT;
```

**Expected:** insert rejected; the failed savepoint is rolled back; the transaction can commit without changes. Verify:

```sql
SELECT count(*) AS order_item_count FROM retail_lab.order_items;
```

Expected: `1`.

## Step 6 — Observe a foreign-key failure safely

```sql
BEGIN;
SAVEPOINT before_bad_customer;

INSERT INTO retail_lab.orders (customer_id, status)
VALUES (-999, 'created');

-- Expected ERROR: foreign-key violation; SQLSTATE 23503
\echo :SQLSTATE
-- Stop if the SQLSTATE is not 23503; rollback the transaction, do not report success.
ROLLBACK TO SAVEPOINT before_bad_customer;
COMMIT;
```

**Expected:** insert rejected; no orphan order created. Confirm `SELECT count(*) FROM retail_lab.orders;` returns 1 after rollback. Record both exact SQLSTATE codes immediately after the intended failures; a successful insert (00000), unrelated error or changed count fails acceptance. Do not disable foreign-key enforcement to make the example succeed.

## Step 7 — Explore indexes and statistics

Primary keys and `UNIQUE` constraints create indexes, but PostgreSQL does not automatically create an index on every referencing foreign-key column.

```sql
SELECT schemaname, tablename, indexname
FROM pg_indexes
WHERE schemaname = 'retail_lab'
ORDER BY tablename, indexname;

-- Illustrative workload index; inspect query workload before doing this in production.
CREATE INDEX idx_orders_customer_created
ON retail_lab.orders(customer_id, created_at DESC);

SELECT
    relname,
    n_live_tup,
    n_dead_tup
FROM pg_stat_user_tables
WHERE schemaname = 'retail_lab'
ORDER BY relname;

SELECT
    pg_size_pretty(pg_total_relation_size('retail_lab.orders')) AS orders_total_size,
    pg_size_pretty(pg_total_relation_size('retail_lab.order_items')) AS order_items_total_size;
```

Table-statistics counts may not be exact or immediately refreshed. Size output is environment-dependent. With a tiny sample the planner may not choose the added index.

## Step 8 — Explain database and operational design choices

Write a short design review:

1. Why does `orders.customer_id` require a valid customer record?
2. Which relationship would be affected by removing a product?
3. Where is the historical purchase price stored, and why?
4. Which two entities might grow at different rates?
5. How would you identify the owner of schema changes and approve DDL in a production environment?
6. If moving to RDS or Kubernetes, which operational responsibilities shift and which remain?

## Step 9 — Evidence and expected acceptance

Store *sanitized* evidence outside the repository until reviewed:

- version, database identity, and schema object listings;
- four table creation confirmations and row-count output;
- correct 19.00 order total;
- one CHECK failure and one FK failure, with saved transaction recovery;
- index inventory and table size queries;
- completed design-review notes.

**Not yet executed:** Evidence is still pending; this README records expected results, not successful runtime validation.

## Optional cleanup — not automatic

Do not drop tables or databases merely to repeat the tutorial. The disposable `training_ch02` database can be retained for later lessons. If decommissioning an isolated lab, use a separate approval/identity check before any destructive operation.

## Official references

- [PostgreSQL 18: Data Definition](https://www.postgresql.org/docs/18/ddl.html)
- [PostgreSQL 18: Constraints](https://www.postgresql.org/docs/18/ddl-constraints.html)
- [PostgreSQL 18: Information Schema](https://www.postgresql.org/docs/18/information-schema.html)
- [PostgreSQL 18: psql](https://www.postgresql.org/docs/18/app-psql.html)
