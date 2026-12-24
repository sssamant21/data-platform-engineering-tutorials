# Chapter 036 — Autovacuum tuning and freeze safety lab

**Goal** — Estimate maintenance eligibility, compare XID and multixact ages and reverse a table change that combines an inherited setting with an existing override. Use a tabletop exercise for incident response. Never exhaust transaction IDs or disable protection.

## 1. Run on the Chapter 004 disposable primary

Use Linux, Python 3.11 or later, PostgreSQL and psql 18, and the non-root lab owner’s PG_LAB_ROOT. Reserve this instance for the exercise. Concurrent privileged changes could invalidate identity checks between statements. From the repository root run the following command.

~~~bash
python3 postgresql/scripts/036-freeze-lab.py
~~~

The runner checks loopback port 55432, the primary, server start, lab_admin login, ops_lab database, track_counts and absence of ch036. It prints a private evidence directory and run tag. One psql connection runs [setup](sql/036-setup.sql), [investigation](sql/036-investigate.sql) and [cleanup](sql/036-cleanup.sql). Keep autocommit enabled so VACUUM runs outside the workload transaction.

## 2. Calculate and compare the thresholds

Use the baseline row estimate for all three calculations. The following examples assume 100,000 estimated rows, a server base of 50, scale of 0.2 and no binding cap. Compare your values with thresholds_at_baseline_estimate in verified.json.

| Configuration | Calculation | Threshold |
|---|---|---:|
| Server settings without overrides | 50 + 0.2 × 100,000 | 20,050 |
| Original fixture | Inherited 50 + existing 0.1 × 100,000 | 10,050 |
| Tuned fixture | 100 + 0.02 × 100,000 | 2,100 |

Apply the configured maximum to each result unless it is −1. A low cap can make two configurations equivalent. Record whether ordinary autovacuum is enabled. Compare worker_ceiling with the sampled worker count. A single sample cannot prove that workers are saturated.

## 3. Compare five samples

| Stage | Check |
|---|---|
| baseline | 100,000 rows, 25,000 open. Preserve fillfactor 80 and the explicit scale factor 0.1. |
| tuned | Same data. Confirm the scale factor 0.02 and base 100. |
| churn | Update IDs 1–15,000 and delete IDs 15,001–20,000. Expect 95,000 rows, 20,000 open and 15,000 updated. |
| vacuumed | Compare estimates, heap and index bytes, manual and automatic vacuum timestamps, and both age measures. |
| restored | Restore 0.1 with SET and remove only the base override with RESET. Check the original options before cleanup. |

The changed columns are unindexed. HOT may be possible when the original heap page has space. A sample can lag behind the workload. Review run.stdout and the verbose maintenance messages in run.stderr alongside verified.json. A stable age or file size can be legitimate. A fast run may miss autovacuum entirely.

For live progress, use the [chapter’s progress query](../chapters/036-autovacuum-tuning-freeze-and-wraparound-incident-response.md) in another verified ops_lab session during the run. Match the relation and PID. Record “not observed” when sampling misses a phase. Inspect the oldest other transaction in the database, prepared transaction count and cluster-wide worker, slot and feedback counts. A count alone cannot establish a blocker.

## 4. Incident decision worksheet

| Evidence | Decision to document |
|---|---|
| Database and table XID ages | Which other relations or databases could hold the oldest horizon? |
| Multixact ages | How would you investigate heavy row locking if XID age looked healthy? |
| Workers and waits | Which observations distinguish worker shortage, lock waits and slow storage? |
| Slot and prepared transaction evidence | What owner and consumer checks must precede intervention? |
| Storage, WAL and replica health | Record available measurements separately. Mark missing evidence explicitly. |

**Tabletop scenario** — A manual vacuum finishes on the largest table, but database XID age remains high. Rank catalogs, TOAST and other relations by age, inspect retained horizons and identify the next owner. If the server refuses new XIDs, explain why an operator with catalog coverage should use plain VACUUM in the affected database. Do not reproduce this condition.

## 5. Close the exercise

The SQL verifies the tagged schema, table and index identities, restored options and row count under an exclusive NOWAIT lock. Restricted drops remove the fixture. The runner checks recorded evidence after the session. An unverified run can therefore have already removed its schema. Preserve logs and verify backend and object state before further action. Avoid blind retries and cascading drops.

**Acceptance** — Five verified samples, matching original options, confirmed schema removal and a completed human decision worksheet. [PostgreSQL 18.7 results and remaining checks](../REVIEW-031-040.md)

[Return to Chapter 036](../chapters/036-autovacuum-tuning-freeze-and-wraparound-incident-response.md) · [Course index](../README.md)
