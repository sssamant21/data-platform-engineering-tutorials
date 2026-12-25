# Chapter 028 Lab — Planner Estimates, Statistics and Extended Statistics

**Scope:** Chapter 004 disposable PostgreSQL 18 primary, database ops_lab. Run as its non-root OS owner from the repository root. No production targets, global settings, restarts, activity-statistics resets or application-table changes.

**Prerequisites:** Chapters 004, 026 and 027; psql 18, Python 3 and a running primary. Use the original PG_LAB_ROOT in a fresh shell. Exclusive operator control of the disposable fixture is required: no concurrent fixture changes, DDL, role or server changes. [Partial PostgreSQL 18.7 test results and remaining checks](../REVIEW-021-030.md)

[Controller](../scripts/028-statistics-lab.py) · [Setup](../scripts/028-statistics-setup.sql) · [Fixed read plans](../scripts/028-statistics-plan.sql) · [Inventory](../scripts/028-statistics-inventory.sql) · [Regression tests](../validation/test_ch028_statistics_lab.py)

## 1. Provision and capture baseline

~~~bash
python3 postgresql/scripts/028-statistics-lab.py baseline
~~~

The controller verifies the Chapter 004 canonical root and marker, PostgreSQL 18 client, SCRAM-authenticated primary, same-session database OID, exact server version, start identity and expected role. It creates a new private evidence-028 directory (0700) exclusively. Each action saves private 0600 attempt and result receipts, stdout/stderr, and verified evidence with exclusive creation. No passwords are printed; do not invoke the internal SQL files directly or bypass the controller.

Setup creates a tagged schema and ordinary heap table with 20,000 synthetic rows: a=b=(id-1)%100 and exactly 100 distinct pairs. Only the id primary key is indexed. Setup and explicit ANALYZE run in one bounded transaction. The controller saves exact schema/table/index OIDs, tags, ownership, catalog definition and statistics configuration. Every later session verifies the recorded catalog identity. These checks are not a sandbox against concurrent privileged administrators.

The controller proves all rows follow the fixed pattern (including the primary-key ID range), with 200 compatible rows, 0 incompatible rows and 100 groups. It verifies owner-visible single-column statistics for id, a, b, no extended statistics and NULL configured targets (PostgreSQL 18 inherited default). The session default is 100 for analysis and comparison. It does not change a server-, role- or database-level setting.

Each phase captures only fixed read-only plans as lab_app, using statement/lock/transaction deadlines, literal predicates, TIMING OFF, BUFFERS, SETTINGS, and parallel planning disabled locally. It independently checks root actual rows/loops and execution observations, then writes the raw plan, numeric summary and per-shape comparisons. A phase receipt is verified only after maintenance, truth, statistics inventory, all expected plans and a final catalog comparison succeed. Merely exiting psql successfully is insufficient.

For compatible predicates, independence gives 20,000 × 0.01 × 0.01 = 2 versus 200 actual (an illustrative q-error 100). The incompatible predicate returns zero; estimate zero is not required. Grouping produces 100 actual groups; the naive product of single-column distinct counts is 10,000 before planner bounds. Inspect the aggregate/root's estimate of groups, not only the scan input. Plan node types and exact estimate magnitudes are observations, not acceptance constants.

## 2. Raise only single-column targets, then restore

~~~bash
python3 postgresql/scripts/028-statistics-lab.py higher-target
python3 postgresql/scripts/028-statistics-lab.py restore-target
~~~

This sets a and b to 250, runs ANALYZE and verifies explicit target values. Raising per-column resolution does not model their relationship. Then SET STATISTICS DEFAULT restores inheritance (catalog NULL, not -1) and ANALYZE regenerates the summaries. The restored baseline is recaptured for comparison; all later phases require the restored targets. A non-default original target on a real table must instead be restored to its recorded numeric value.

## 3. Dependencies: compatibility and contradiction

~~~bash
python3 postgresql/scripts/028-statistics-lab.py dependencies
~~~

The action creates and tags one dependencies object on columns a,b, analyzes the table, and checks the exact object identity, kind, columns, inherited target and the presence of dependency data. The compatible estimate is expected to move toward 200. An incompatible combination can still be estimated as positive because the dependency model assumes compatible restrictions. It does not enforce a=b.

## 4. MCV: joint frequencies

~~~bash
python3 postgresql/scripts/028-statistics-lab.py mcv
~~~

The prior tagged dependencies object is removed and one MCV object introduced in the same bounded maintenance transaction. Its explicit target is 100. Verify that the MCV data was collected and record its entry count (up to 100), not its actual values. A 100-entry target is a maximum, not proof that every pair was retained. Compare both estimates with the restored baseline and dependencies phase. The impossible pair still has zero actual rows; the planner may estimate at least one.

## 5. Multi-column distinct counts

~~~bash
python3 postgresql/scripts/028-statistics-lab.py ndistinct
~~~

The MCV object is replaced with a tagged ndistinct object, with fresh ANALYZE and verified data. The group estimate should move toward 100. Also compare the compatible WHERE estimate; ndistinct alone does not correct pair-predicate selectivity. Each phase has exactly the intended statistics kind, which avoids conflating their effects.

## 6. Evaluate the evidence

Look in PG_LAB_ROOT/evidence-028 for each phase's verified JSON receipt, inventory, truth, raw plans, summaries and SHA-256 result receipts. Inventory excludes MCV/histogram values. Raw plans and even distribution summaries can be sensitive.

| Phase | Compatible actual | Incompatible actual | Actual groups | Expected lesson |
|---|---:|---:|---:|---|
| Baseline | 200 | 0 | 100 | Independent marginal distributions |
| Higher targets | 200 | — | — | Resolution, not dependency |
| Restored baseline | 200 | 0 | 100 | Original configured targets restored |
| Dependencies | 200 | 0 | — | Redundancy, contradiction limitation |
| MCV | 200 | 0 | — | Joint frequencies |
| ndistinct | 200 | — | 100 | Group count |

These are fixture expectations, not measured results. Fill estimates, q-error for positive counts only, and execution time/buffers from actual verified receipts. Explain mismatches, including estimate floors and repeated loops. Record the collected data, maintenance warnings and any plan changes. The activity timestamp/counters are contextual and may lag; the populated statistics view is the separate evidence of collection. Do not infer a production latency gain from this tiny fixture.

## 7. Scoped cleanup

~~~bash
python3 postgresql/scripts/028-statistics-lab.py cleanup
~~~

Only after the preceding verified phase: the controller verifies exact fixture metadata, obtains a NOWAIT exclusive table lock, checks identity again, removes the known ndistinct object, table and schema without CASCADE, then verifies namespace absence. Prior phase metadata is immutable evidence. An existing evidence directory or action attempt, changed primary identity, mismatched fixture, lock conflict, warning, client timeout or uncertain acknowledgement is a stop condition. Do not delete attempts or replay a phase. Inspect the evidence and arrange owner-led recovery of the known objects; a complete fresh run requires a fresh disposable lab.

No production objects or global settings are changed. Retain private evidence according to team policy.

## 8. Offline regression tests

~~~bash
python3 -m unittest discover -s postgresql/validation -p 'test_ch028_statistics_lab.py' -v
~~~

The offline tests use synthetic plans and mocked captures; they do not execute SQL. Live acceptance requires all verified phase receipts, observed estimate comparisons, explanation of limitations and cleanup confirmation. PostgreSQL 18 does not use extended statistics directly for cross-table join selectivity; an improved base-table estimate can still change downstream join choices.

[Return to chapter](../chapters/028-planner-estimates-statistics-and-extended-statistics.md)

[Return to Chapter 028](../chapters/028-planner-estimates-statistics-and-extended-statistics.md) · [Course index](../README.md)
