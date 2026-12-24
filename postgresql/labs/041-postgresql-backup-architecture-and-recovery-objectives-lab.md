# Chapter 041 — Backup architecture and recovery objectives lab

**PostgreSQL 18 · Disposable Chapter 004 primary only** · [Partial PostgreSQL 18.7 results and remaining checks](../REVIEW-041-050.md)

## 1. Reserve the lab

Use Linux, Python 3.11 or later, the non-root lab owner, PG_LAB_ROOT and matching PostgreSQL 18 clients. Confirm lab_admin can connect to ops_lab and postgres with the lab password file. Both databases must be dedicated to this exercise and free of the ch041 schema. Keep other users, writers and restarts out for the entire run. The tools open separate connections, so identity probes cannot exclude a concurrent server replacement.

This drill creates persistent synthetic objects in both databases. Use only a trusted, disposable instance. Restoring a dump can execute code chosen by the source administrator. Never substitute an external archive or a shared database.

## 2. Run and inspect

Run the [drill](../scripts/041-backup-lab.py) from the repository root.

~~~bash
python3 postgresql/scripts/041-backup-lab.py --reserved-disposable-lab
~~~

The runner checks the Chapter 004 marker, primary identity and clients. The [fixture](sql/041-fixture.sql) creates ch041.ch041_orders in ops_lab. A custom-format pg_dump selects only ch041. The runner lists the archive, rechecks the empty target namespace and compares the saved bytes with the original before passing them to pg_restore in one transaction in postgres. No existing objects are intentionally replaced.

Review the printed private directory. dump.stdout is the binary archive. Keep it private. Inspect toc.stdout for the schema, table data, primary key and customer index. Compare before.stdout, restored.stdout and after.stdout. Each starts with 1 for the connection guard. The [verification query](sql/041-verify.sql) should then produce the following line.

~~~text
10000|249950.00|0|1|1|2
~~~

The fields give row count, total amount, two-way difference count across all columns including duplicate multiplicity, matching primary key count, matching customer index count and total index count. Each amount from 0.00 to 49.99 occurs twice. A swapped customer can preserve the total but fails row comparison.

Require verified.json with byte size, SHA-256, step start times in UTC, elapsed seconds and validation completion. Review diagnostics and archive provenance separately. The digest supports later comparison with a trusted record. The exercise omits original ownership and grants, external dependencies, off-host recovery and WAL replay. Both databases share one failure domain.

## 3. Evaluate the objectives

Use the [chapter example](../chapters/041-postgresql-backup-architecture-and-recovery-objectives.md) to calculate the recovery gap and outage independently. Explain why restore elapsed seconds alone cannot establish service RTO. For each scenario below, record a target RPO and RTO, evidence required, recovery owner and a stop condition.

| Scenario | Decision to justify |
|---|---|
| Accidental deletion | How will you preserve later valid writes during reconciliation? |
| Primary storage loss | Which independent base backup and WAL chain are available? |
| Missing WAL segment | Which alternative chain can reach the requested point? |
| Region outage | Can the recovery region access the keys, backups and required compute? |

## 4. Close the drill

A missing receipt, nonzero exit or unexplained discrepancy leaves validation open. Preserve diagnostics. A timeout can leave committed objects even without a receipt. Inspect both databases before any retry. Retain evidence in approved private storage before retiring the disposable environment through the Chapter 004 cleanup procedure. Do not drop unfamiliar schemas.

Offline checks exercise mocked commands and evidence handling only.

~~~bash
python3 -m unittest discover -s postgresql/tests -p test_041_backup.py
~~~

[Return to Chapter 041](../chapters/041-postgresql-backup-architecture-and-recovery-objectives.md) · [Course index](../README.md)
