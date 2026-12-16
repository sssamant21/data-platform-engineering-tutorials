# Chapter 03 Lab — ACID Transactions and Two-Session MVCC

**Level:** Beginner-to-intermediate · **Duration:** ~23 minutes guided lab · **PostgreSQL:** 18  
**Status:** Authored; not runtime verified. Run on a disposable local database only.

[Chapter 03](../../chapters/03-sql-transactions-acid-and-mvcc.md) · [Previous Chapter 02 lab](../chapter-02/README.md)

## 0. Preflight and lab safety

Use Docker Desktop with the `pg18-fleet-lab` container from Chapter 01. This exercise does not require a production environment and must not use one.

Open **two separate PowerShell terminals**, named **Session A** and **Session B**. Leave both open for the concurrency experiments. In this lab, do **not** enter Session B commands in Session A.

Before opening either SQL session, use **Session A PowerShell** to verify that the name still resolves to the exact disposable Chapter 01 container. Retrieve the original full container ID, Docker context and data-volume name from the Chapter 01 creation record; do **not** substitute values obtained from the current container for that independent record.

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


Repeat the entire preflight in Session B immediately before opening its connection.

Check the database name:

```powershell
$existingDb = @(docker --context $expectedContext exec $expectedId psql -X -v ON_ERROR_STOP=1 -U postgres -d postgres -tAc "SELECT datname FROM pg_database WHERE datname='training_ch03';")
if ($LASTEXITCODE -ne 0 -or $existingDb.Count -ne 0) { throw 'Database-existence check failed or name already occupied; stop' }
```

Expected for first use: no row. If a database named `training_ch03` already exists, inspect it first; **do not drop or overwrite it automatically**.

If it does not exist:

```powershell
docker --context $expectedContext exec $expectedId createdb -U postgres training_ch03
if ($LASTEXITCODE -ne 0) { throw 'Database creation failed; stop, do not retry blindly' }
```

**Interactive error handling:** Run intentional errors manually. `ON_ERROR_STOP` does not guarantee an interactive psql process terminates after an error. Stop for unexpected errors; use rollback where appropriate and verify the exact expected SQLSTATE before continuing.

## 1. Connect Session A and create test data

In **Session A PowerShell**, connect:

```powershell
docker --context $expectedContext exec -it $expectedId psql -X -v ON_ERROR_STOP=1 -U postgres -d training_ch03
if ($LASTEXITCODE -ne 0) { throw 'psql exited with error; stop and retain evidence' }
```

In **Session A psql**, run once on an empty chapter database:

```sql
SELECT current_database(), current_user;

CREATE TABLE public.accounts (
    account_id INTEGER PRIMARY KEY,
    balance NUMERIC(12,2) NOT NULL CHECK (balance >= 0)
);

INSERT INTO public.accounts (account_id, balance)
VALUES (1, 100.00), (2, 100.00);

SELECT * FROM public.accounts ORDER BY account_id;
```

Expected:

```text
 account_id | balance
------------+---------
          1 |  100.00
          2 |  100.00
```

The table is deliberately simple. It demonstrates database transactions but is **not** a complete finance or payments design.

## 2. Atomic commit

In **Session A psql**:

```sql
BEGIN;
UPDATE public.accounts
SET balance = balance - 25.00 WHERE account_id = 1;
UPDATE public.accounts
SET balance = balance + 25.00 WHERE account_id = 2;
COMMIT;

SELECT account_id, balance FROM public.accounts ORDER BY account_id;
SELECT SUM(balance) AS total_balance FROM public.accounts;
```

Expected: account 1 = 75.00, account 2 = 125.00, total = 200.00.

**Explanation:** both writes were grouped into one committed transaction. The database's CHECK constraint prevents a negative balance, but the transaction structure and application design must still preserve the conservation invariant.

## 3. Explicit rollback

In **Session A**:

```sql
BEGIN;
UPDATE public.accounts
SET balance = balance - 10.00 WHERE account_id = 1;
SELECT balance FROM public.accounts WHERE account_id = 1;
ROLLBACK;
SELECT balance FROM public.accounts WHERE account_id = 1;
```

Expected: within the uncommitted transaction, account 1 shows 65.00; after rollback it shows 75.00.

## 4. Savepoint rollback without discarding all work

In **Session A**:

```sql
BEGIN;
SAVEPOINT before_change;
UPDATE public.accounts
SET balance = balance - 5.00 WHERE account_id = 1;
SELECT balance FROM public.accounts WHERE account_id = 1;
ROLLBACK TO SAVEPOINT before_change;
COMMIT;
SELECT balance FROM public.accounts WHERE account_id = 1;
```

Expected: intermediate value 70.00; after savepoint rollback and commit, final value 75.00.

## 5. CHECK violation with controlled recovery

**Intentional SQL error** in this disposable lab. In **Session A**:

```sql
BEGIN;
SAVEPOINT before_invalid_balance;
UPDATE public.accounts
SET balance = -1
WHERE account_id = 1;
-- Expected ERROR: CHECK violation; SQLSTATE 23514
\echo :SQLSTATE
-- Stop unless SQLSTATE is 23514; rollback safely if it is not.
ROLLBACK TO SAVEPOINT before_invalid_balance;
COMMIT;

SELECT balance FROM public.accounts WHERE account_id = 1;
```

Expected: rejected UPDATE with SQLSTATE 23514 (not merely any error); after rollback-to-savepoint, final value 75.00. If you forget the savepoint rollback, the failed transaction cannot continue normally: issue `ROLLBACK;` before starting a new one.

## 6. Start Session B

Open **Session B PowerShell** (do not close A). Repeat the full Step 0 identity preflight using the independently retained Chapter 01 evidence in Session B, then:

```powershell
docker --context $expectedContext exec -it $expectedId psql -X -v ON_ERROR_STOP=1 -U postgres -d training_ch03
if ($LASTEXITCODE -ne 0) { throw 'psql exited with error; stop and retain evidence' }
```

In **both sessions**, verify:

```sql
SELECT pg_backend_pid(), current_database(), current_user;
```

Expected: same database, different backend PIDs. Do not assume the numeric PIDs match the examples below.

## 7. Compare READ COMMITTED visibility

Run steps **in the exact sequence** shown. Leave Session A's transaction open only for the duration of the exercise, then commit immediately.

**Session A — start a READ COMMITTED transaction:**

```sql
BEGIN ISOLATION LEVEL READ COMMITTED;
SELECT balance FROM public.accounts WHERE account_id = 1;
```

Expected: 75.00. Leave A's transaction open.

**Session B — change and commit the row (autocommit statement):**

```sql
UPDATE public.accounts
SET balance = balance - 5.00
WHERE account_id = 1
RETURNING account_id, balance;
```

Expected: 70.00. In default `psql` autocommit mode, the statement commits on successful completion.

**Session A — repeat the SELECT and finish the transaction:**

```sql
SELECT balance FROM public.accounts WHERE account_id = 1;
COMMIT;
```

Expected: **70.00** on the second SELECT, even though the explicit transaction began before Session B's update. In READ COMMITTED, each statement uses a fresh snapshot of committed data.

## 8. Compare REPEATABLE READ visibility

**Session A — start a transaction and establish its snapshot:**

```sql
BEGIN ISOLATION LEVEL REPEATABLE READ;
SELECT balance FROM public.accounts WHERE account_id = 1;
```

Expected: 70.00. Keep A open.

**Session B — update the same row:**

```sql
UPDATE public.accounts
SET balance = balance + 3.00
WHERE account_id = 1
RETURNING account_id, balance;
```

Expected: 73.00. The update can commit because A only read the row and did not take an explicit conflicting lock.

**Session A — read before and after ending the transaction:**

```sql
SELECT balance FROM public.accounts WHERE account_id = 1;
COMMIT;
SELECT balance FROM public.accounts WHERE account_id = 1;
```

Expected: first SELECT **70.00**, next SELECT after COMMIT **73.00**. The snapshot remains stable within the REPEATABLE READ transaction.

**Caution:** This demonstration performs read-only queries in A during the concurrent updates. A transaction that tries to update a row changed since its REPEATABLE READ snapshot could instead fail with a concurrent-update serialization error.

## 9. Observe session state safely

Begin a short, read-only transaction in **Session A**:

```sql
BEGIN;
SELECT current_database();
```

Before A commits, run in **Session B**:

```sql
SELECT pid, usename, state, wait_event_type,
       now() - xact_start AS transaction_age
FROM pg_stat_activity
WHERE datname = 'training_ch03'
ORDER BY pid;
```

Expected: Session A may appear as `idle in transaction` while it is waiting at its `psql` prompt. Session B may appear as `active`. Actual values and timing vary.

**Immediately finish Session A**:

```sql
COMMIT;
```

Never leave an instructional session idle in transaction after the exercise.

## 10. Record results and cleanly disconnect

In either session:

```sql
SELECT account_id, balance FROM public.accounts ORDER BY account_id;
```

Expected final balances: account 1 = 73.00, account 2 = 125.00. The later Session B updates were intentionally not paired with offsetting account changes; the resulting sum is 198.00, which illustrates why business invariants need an application transaction and design.

Exit **both** PostgreSQL sessions with:

```text
\q
```

Do not delete the database as part of ordinary lab cleanup.

## Evidence and pass conditions

- [ ] Version and target database identity recorded.
- [ ] Two distinct backend PIDs observed.
- [ ] Atomic commit produced 75.00 and 125.00.
- [ ] Rollback restored 75.00.
- [ ] Savepoint recovered without retaining its invalid change.
- [ ] CHECK failure rejected an invalid negative balance.
- [ ] READ COMMITTED repeated query observed a newer committed value.
- [ ] REPEATABLE READ preserved its snapshot until commit.
- [ ] `pg_stat_activity` queried, and both sessions closed.
- [ ] Evidence sanitized; no real passwords or personal data captured.

**Expected outcomes are not runtime evidence.** This chapter has not been executed or independently reviewed by publication automation.

## If a step fails

| Problem | Cause | Recovery |
|---|---|---|
| Table already exists | A prior lab run is present | Inspect existing data; start a separately named disposable database if needed |
| `current transaction is aborted` | Statement failed before rollback | Issue `ROLLBACK;` or `ROLLBACK TO SAVEPOINT`, as appropriate |
| Session B seems blocked | Session A may hold a conflicting write lock | Check and end Session A transaction after reviewing which action is in progress |
| Session A sees a surprising value | Wrong order, wrong database, or isolation level | Confirm backend and `SHOW transaction_isolation;` inside the transaction |
| Background connection gone | Client/container restarted | Reconnect, inspect state, rerun in a fresh disposable lab |

## Official documentation

- [PostgreSQL 18: Transaction Isolation](https://www.postgresql.org/docs/18/transaction-iso.html)
- [PostgreSQL 18: MVCC Introduction](https://www.postgresql.org/docs/18/mvcc-intro.html)
- [PostgreSQL 18: SAVEPOINT](https://www.postgresql.org/docs/18/sql-savepoint.html)
- [PostgreSQL 18: Statistics Views](https://www.postgresql.org/docs/18/monitoring-stats.html)