# Lab 016 — MVCC, Snapshots and Tuple Visibility

**Audience:** DBRE/SRE. **Baseline:** disposable Chapter 004 PostgreSQL 18 primary.
**Duration:** 75–100 minutes; three terminals.
**Status** · [Partial PostgreSQL 18.7 test results and remaining checks](../REVIEW-011-020.md)

[Chapter](../chapters/016-mvcc-snapshots-and-tuple-visibility.md) · [Existing setup](004-reproducible-postgresql-operations-lab.md) · [Guarded helper](../scripts/016-mvcc-lab.py) · [Provisioning](../scripts/016-provision-mvcc-lab.sql) · [Inspection](../scripts/016-mvcc-inspection.sql)

Terminal A is the reader, B the writer, C the observer/administrator. All connect to the same primary, so replica lag is not part of the experiment. The isolated c016_mvcc schema is the only data scope changed.

## 1. Guard and provision the fixture

Run from the repository's `postgresql/` directory in all terminals, as the non-root lab owner. Export the **same** existing `PG_LAB_ROOT` printed by Chapter 004. Complete Chapter 015 restoration first. Reserve this disposable primary exclusively for the exercise; no concurrent DDL or configuration changes.

Terminal C only:

~~~bash
: "${PG_LAB_ROOT:?Export the Chapter 004 disposable lab root}"
bash scripts/004-operations-lab.sh verify
python3 scripts/016-mvcc-lab.py provision
python3 scripts/016-mvcc-lab.py observe
~~~

The helper verifies the private lab root/marker, original HBA, PG18 client, authenticated primary endpoint, data/HBA path, role and start epoch. Every subsequent psql command includes the identity/fixture guard in that same session. A private run token in `evidence-016/run.json` tags the schema/table and session labels; the helper refuses occupied, unconfirmed, cleaned or restarted runs. It never prints the credential file.

Expected rows (1,100) and (2,200). The app login receives only SELECT, UPDATE and DELETE on the new fixture; the observer receives SELECT with its existing pg_monitor membership. No changes to public.lab_probe. Reader and observer default to read-only; statements/locks and idle-in-transaction periods are bounded (5s/1s/10min). Keep each step within the idle limit. If a session disconnects or psql reports an error, stop and reconcile rather than silently creating another snapshot. A failed provisioning leaves private evidence for diagnosis; do not overwrite or delete an unknown schema.

## 2. Read Committed: uncommitted writer stays hidden

Terminal A (a separate interactive shell with the same lab root):

~~~bash
python3 scripts/016-mvcc-lab.py reader
~~~

Enter the following SQL in psql (the exact prompt may differ):

~~~sql
SET statement_timeout='5s';
SET lock_timeout='1s';
BEGIN ISOLATION LEVEL READ COMMITTED;
SELECT pg_backend_pid(),current_setting('transaction_isolation') AS isolation,
       current_setting('transaction_read_only') AS read_only,pg_current_snapshot()::text;
SELECT id,value,xmin::text,xmax::text,ctid FROM c016_mvcc.probe ORDER BY id;
~~~

Expected ID 1 value 100. Leave the transaction open.

Terminal B (a third interactive shell with the same lab root):

~~~bash
python3 scripts/016-mvcc-lab.py writer
~~~

Enter the following SQL in psql:

~~~sql
SET statement_timeout='5s';
SET lock_timeout='1s';
BEGIN;
UPDATE c016_mvcc.probe SET value=110 WHERE id=1;
SELECT id,value,xmin::text,xmax::text,ctid FROM c016_mvcc.probe WHERE id=1;
~~~

Expected writer sees 110 before commit. Leave it open.

Terminal A:

~~~sql
SELECT id,value,xmin::text,xmax::text,ctid FROM c016_mvcc.probe WHERE id=1;
~~~

Expected 100 promptly: no dirty read and no row-update wait for this plain SELECT. Do not add FOR UPDATE.

Terminal C runs the observer: 

~~~bash
python3 scripts/016-mvcc-lab.py observe
~~~

Record writer backend_xid/state and reader state. Read Committed may release its statement horizon while idle; do not require its backend_xmin to remain populated.

As a separate bounded writer-conflict check in C, while B is still holding the row update:

~~~bash
python3 scripts/016-mvcc-lab.py conflict
~~~

Require the helper's exact SQLSTATE 55P03, lock-timeout diagnostic and fixture tuple-lock context. The helper also requires the tagged writer to be idle in an open transaction with an assigned XID before attempting the probe. A table-lock timeout or different diagnostic is inconclusive, not a pass. The probe runs a same-role UPDATE inside an explicit BEGIN/ROLLBACK; if the writer unexpectedly finishes first, the probe rolls back and reports failure, never a committed increment. The original writer's transaction must remain open until the expected timeout. If the conflict fails, stop; do not commit B merely to move on.

Terminal B:

~~~sql
COMMIT;
~~~

Terminal A, in the same open Read Committed transaction:

~~~sql
SELECT pg_current_snapshot()::text;
SELECT id,value,xmin::text,xmax::text,ctid FROM c016_mvcc.probe WHERE id=1;
COMMIT;
~~~

Expected 110. Compare actual metadata with the earlier version; do not assume exact XIDs or tuple locations. A new statement can observe the commit without reconnecting or beginning another transaction.

## 3. Rollback preserves the prior visible value

Terminal B:

~~~sql
BEGIN;
UPDATE c016_mvcc.probe SET value=999 WHERE id=1;
SELECT id,value FROM c016_mvcc.probe WHERE id=1;
~~~

Expected own-write 999. Terminal A, outside a transaction, still sees 110:

~~~sql
SELECT id,value FROM c016_mvcc.probe WHERE id=1;
~~~

Terminal B:

~~~sql
ROLLBACK;
SELECT id,value FROM c016_mvcc.probe WHERE id=1;
~~~

Expected 110 after rollback. A physical aborted version may remain until pruning/vacuum; logical rollback does not promise instant file shrink.

## 4. Repeatable Read retains updated and deleted versions

Terminal A:

~~~sql
BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY;
SELECT current_setting('transaction_isolation') AS isolation,
       current_setting('transaction_read_only') AS read_only,
       pg_current_snapshot()::text AS held_snapshot;
SELECT id,value,xmin::text,xmax::text,ctid FROM c016_mvcc.probe ORDER BY id;
~~~

This explicitly establishes a data snapshot. Expected (1,110) and (2,200). Leave it open.

Terminal B:

~~~sql
BEGIN;
UPDATE c016_mvcc.probe SET value=140 WHERE id=1;
DELETE FROM c016_mvcc.probe WHERE id=2;
COMMIT;
SELECT id,value,xmin::text,xmax::text,ctid FROM c016_mvcc.probe ORDER BY id;
~~~

Expected fresh view: only (1,140).

Terminal A:

~~~sql
SELECT pg_current_snapshot()::text AS held_snapshot;
SELECT id,value,xmin::text,xmax::text,ctid FROM c016_mvcc.probe ORDER BY id;
~~~

Expected stable snapshot and both old rows (1,110),(2,200). Tuple xmax may now be nonzero even though the old version remains visible to A. Interpret it with snapshot/transaction state, not as an unconditional deletion flag.

Terminal C:

~~~bash
python3 scripts/016-mvcc-lab.py observe
python3 scripts/016-mvcc-lab.py vacuum
python3 scripts/016-mvcc-lab.py observe
~~~

Record A's backend_xmin and transaction age, and the actual verbose vacuum output. Run VACUUM outside a transaction block. Ordinary VACUUM can run alongside this plain reader, but cannot remove versions still needed by the retained snapshot.

Exact removed/dead-tuple counters may vary due to pruning/statistics; they are not hard-coded acceptance numbers. Other horizon sources also exist, so inspect the reported slots/prepared transactions instead of attributing every retained tuple to one session blindly.

Terminal A queries again:

~~~sql
SELECT id,value FROM c016_mvcc.probe ORDER BY id;
~~~

Expected the same two old rows after VACUUM. This is direct visibility evidence that the snapshot's required data was preserved.

## 5. Release the horizon and observe fresh visibility

Terminal A:

~~~sql
COMMIT;
SELECT id,value,xmin::text,xmax::text,ctid FROM c016_mvcc.probe ORDER BY id;
~~~

Expected only (1,140). Ending the reader did not undo B's committed update/delete.

Terminal C:

~~~bash
python3 scripts/016-mvcc-lab.py vacuum
python3 scripts/016-mvcc-lab.py observe
~~~

Record released reader horizon and new vacuum output. Old versions are now eligible for reclamation if no other relevant horizon retains them. Do not require relation file size to shrink or n_dead_tup to become exactly zero immediately.

## 6. Evidence and troubleshooting

| Evidence | Required observation |
|---|---|
| Baseline | Correct primary; two expected fixtures |
| Uncommitted update | Writer sees 110; reader sees 100 |
| Writer conflict | Second writer receives 55P03 within bounded wait |
| Read Committed refresh | Same reader transaction sees 110 after writer commit |
| Rollback | Own 999 disappears; committed 110 remains |
| Held snapshot | Repeatable Read retains old updated/deleted rows |
| Horizon | Retained reader backend_xmin and transaction-age evidence |
| Vacuum | Actual output; old data still visible to A afterward |
| Release | Fresh reader sees only (1,140); horizon released |
| Restoration | Exercise objects/sessions removed; original topology healthy |

If the reader sees a new value too early, check that its first snapshot preceded B's commit and that it really used Repeatable Read. If a plain reader blocks, inspect DDL/explicit lock behavior and verify the statement was not changed to a locking read.

If VACUUM cannot run, confirm Terminal C used its standalone command and the correct administrative role. An empty pg_stat_progress_vacuum view after a tiny vacuum is not proof it did not run.

The inspector samples only this run's tagged reader/writer/observer/conflict sessions and expected login roles, limits slot/prepared listings and distinguishes current-database versus cluster prepared-transaction counts. An application name is client-controlled; correlate the observed PID, role, endpoint and transaction age rather than treating a label as identity proof. It is not a complete production incident inventory. Query text is omitted.

## 7. Cleanup

In A and B finish any open transaction with ROLLBACK (if necessary) and exit psql with `\q`. Do not use COMMIT for unexpected pending work. End both sessions, not just their transactions. Terminal C:

~~~bash
python3 scripts/016-mvcc-lab.py observe
~~~

Require no active experiment reader/writer/conflict session. Then:

~~~bash
python3 scripts/016-mvcc-lab.py cleanup
bash scripts/004-operations-lab.sh verify
~~~

The helper checks the original primary epoch and private provision marker, verifies the owner and run token on both schema and table, takes a bounded ACCESS EXCLUSIVE lock, rechecks identity and absence of tagged sessions, and drops only the two tagged fixture objects without CASCADE. The cleanup is transactional. Expected fixture_removed=1 and original primary/two-standby/probe success. Lock timeout or unexpected ownership/objects means stop and investigate, not terminate unrelated clients or force a drop.

A primary restart or ambiguous provisioning/cleanup deliberately blocks automatic progression. Inspect the protected run marker and actual objects with the lab owner before recovering; a new disposable Chapter 004 root is the clean path for a full rerun.

Keep sanitized evidence of actual row/snapshot/horizon behavior, client SQLSTATE and VACUUM output. Full lab acceptance remains pending.

[Return to Chapter 016](../chapters/016-mvcc-snapshots-and-tuple-visibility.md) · [Course index](../README.md)
