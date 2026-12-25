# Chapter 042 — Logical backups lab

**PostgreSQL 18 · Disposable Chapter 004 primary** · [Partial PostgreSQL 18.7 results and remaining checks](../REVIEW-041-050.md)

## 1. Reserve the instance

Use the non-root Chapter 004 lab owner on Linux, PG_LAB_ROOT, Python 3.11 or later and PostgreSQL 18 clients including createdb and pg_dumpall. Confirm that the primary and all roles are disposable. The globals export reads cluster-wide definitions. Use a private lab with no other writers, administrative changes or restarts. Separate client connections leave a window between preflight and execution.

From the repository root, run the [logical recovery drill](../scripts/042-logical-lab.py) once.

~~~bash
python3 postgresql/scripts/042-logical-lab.py --reserved-disposable-lab
~~~

The runner checks the lab marker, credentials, server identity and client versions. It stops if either ch042_source or ch042_restore exists. It creates both databases from template0 and loads the [fixture](sql/042-fixture.sql) into ch042_source. Only the custom archive from that run goes into ch042_restore. The restore uses a single transaction and skips original ownership and grants. Never supply an outside archive.

## 2. Inspect the evidence

Keep the printed evidence directory private. Inspect toc.stdout for the orders table, table data, identity sequence and its state, primary key and customer index. The automated inventory check looks only for table data. dump.stdout contains the binary archive. The runner compares the saved bytes with its in-memory copy before restoring. verified.json records size, SHA-256, start times, durations and validation completion.

Compare before.stdout and after.stdout from the source with restored.stdout from the target. Each should show the connection guard result 1 followed by this [verification result](sql/042-verify.sql).

~~~text
10000|499950.00|3333|0|1|1|2|10001
~~~

| Fields | Interpretation |
|---|---|
| 10000, 499950.00, 3333 | Each cent value from 0 to 9999 occurs once. Every third order is open. |
| 0 | Two-way EXCEPT ALL finds no missing, extra or changed rows across all five columns. |
| 1, 1, 2 | One expected primary key, one customer index and two indexes total. |
| 10001 | The associated identity sequence has already issued 10000 and increments by one. |

The prediction assumes a reserved fixture with cache size one, no cycling and no concurrent consumers. The query reads last_value and is_called without consuming a number. Calling nextval as a test would advance the sequence even after rollback. Changing a customer ID can leave totals unchanged while the row comparison fails.

## 3. Review globals and failures

Inspect globals.stdout locally for lab_admin, role memberships and tablespace paths. The runner requests --globals-only --no-role-passwords and checks for the lab administrator definition. Do not execute or share the file. Record how you would provision authentication and validate grants with a real application role.

Run the offline failure tests separately.

~~~bash
python3 -m unittest discover -s postgresql/tests -p test_042_logical.py
~~~

Explain which checks reject a changed archive, a missing index and an identity sequence that would issue a duplicate key. For a parallel restore failure, explain why retrying against a partially populated target is unsafe.

## 4. Acceptance and cleanup

Require verified.json, reviewed inventory and diagnostics, matching results, a globals review and separate dump, restore and validation timings. Record the limits of a same-cluster exercise. This drill leaves cross-host recovery, permission fidelity, parallel and alternative formats, and end-to-end RPO and RTO unverified.

On failure, preserve evidence and inspect both databases. A timeout can leave committed work. Never reuse the names by deleting unfamiliar databases. After review, protect retained evidence outside the disposable root and retire the reserved lab through the Chapter 004 procedure.

[Return to Chapter 042](../chapters/042-logical-backups-with-pg_dump-pg_restore-and-pg_dumpall.md) · [Course index](../README.md)
