# Chapter 050 — High availability and disaster recovery acceptance lab

**PostgreSQL 18 · Isolated exercises** · [Partial PostgreSQL 18.7 results and remaining checks](../REVIEW-041-050.md)

## 1. Start with the tabletop

From the repository root, use Python 3.11 or later to evaluate the [synthetic worksheet](050-tabletop.json). The [offline checker](../scripts/050-acceptance.py) reads JSON only. No database credentials are needed.

~~~bash
rc=0
python3 postgresql/scripts/050-acceptance.py postgresql/labs/050-tabletop.json || rc=$?
test "$rc" -eq 1
python3 -m unittest discover -s postgresql/tests -p test_050_acceptance.py
~~~

The sample intentionally fails. HA recovery took 960 seconds against a 900-second limit. Its two-minute loss window meets the example limit. The PITR loss window is three minutes and reopening is unknown. No live points are awarded. Explain why starting at detection would hide the HA breach.

## 2. Prepare two separate exercises

Reserve one Chapter 004 environment plus a separate PITR target C for the [Chapter 045 drill](045-point-in-time-recovery-and-disaster-recovery-lab.md). Reserve an independent A/B pair for the [Chapter 049 switch and rejoin procedure](049-replication-failover-rejoin-and-timeline-recovery-lab.md). Use disposable test data only. Document the failure scenario, clock synchronization, approved objectives, decision owner, backup access, fencing authority and abort criteria before starting.

Configure direct libpq services ch049_a and ch049_b as in Chapter 049. Confirm endpoint ownership and protect credentials. Use PostgreSQL 18 psql with appropriate monitoring permissions. The [primary](sql/050-primary-preflight.sql) and [standby](sql/050-standby-preflight.sql) scripts include the Chapter 049 probes using relative psql includes. Keep the SQL directory intact.

~~~bash
set -euo pipefail
umask 077
run=$(mktemp -d ./evidence-050.XXXXXXXX)
printf 'Evidence directory %s\n' "$run"
psql -X -w -v ON_ERROR_STOP=1 -d 'service=ch049_a' -f postgresql/labs/sql/050-primary-preflight.sql > "$run/a-before.txt"
psql -X -w -v ON_ERROR_STOP=1 -d 'service=ch049_b' -f postgresql/labs/sql/050-standby-preflight.sql > "$run/b-before.txt"
~~~

Inspect direct host identity, shared system identifier, initial branch, recovery roles, receiver, sender, slots, archiver and conflicts. Take another sample at a known interval using fresh filenames. Preserve logs and reject incomplete output after any error. Review application commit settings independently of the monitoring connection.

## 3. Validate PITR

1. Verify archive delivery, then take and verify a fresh physical backup. Save the Chapter 043 receipt and manifest.
2. Only after backup completion, run the Chapter 045 fixture once. Its included scripts commit the marker, named target, simulated incident and late order in the intended sequence.
3. Verify required WAL and history, isolate C and perform the named restore. Confirm the exact target and paused state with logs and the Chapter 045 evidence checker.
4. Require 1,000 valid orders, every original amount, no corrupted rows and only the before marker. Order 1001 should be absent from C. Document how to preserve that legitimate write.
5. Save application results and the independent commit ledger. If the exercise stops at pause, leave pitr.reopened null and pitr_service pending. Keep C isolated. Only a separate, approved service-restoration rehearsal can supply reopening evidence.

## 4. Demonstrate failover and rejoin

Record whether the exercise tests a planned switch or a simulated outage. The Chapter 049 planned path alone cannot establish unplanned-outage performance. For an outage, use an approved failure simulation on the disposable HA pair. Retain an independent ledger of acknowledgments. Never simulate failure by removing real archive files or disabling the fence.

Require independent fencing of A before promoting B. Record the fence confirmation, candidate review, approval and promotion in order. Use a single controller. Stop if the controller outcome or writer identity is uncertain. Confirm the new branch, exclusive write routing and a committed application probe on B. Record validated reopening. Preserve the old writer and review any divergent data before recovery.

After a successful rewind or fresh rebuild, verify A follows B. Keep the same private evidence directory.

~~~bash
psql -X -w -v ON_ERROR_STOP=1 -d 'service=ch049_b' -f postgresql/labs/sql/050-primary-preflight.sql > "$run/b-after.txt"
psql -X -w -v ON_ERROR_STOP=1 -d 'service=ch049_a' -f postgresql/labs/sql/050-standby-preflight.sql > "$run/a-rejoined.txt"
~~~

Check B’s timeline history, A’s receiver upstream and replay position. Read the new probe on A in a fresh snapshot. Verify archiving and a new backup on B. Review alert delivery and expected CDC behavior. Keep the old writer fenced from application writes.

## 5. Complete the mandatory worksheet

Create a separate protected record from the example. Leave the synthetic original unchanged. Use a unique run identifier and keep the detailed evidence outside the repository. Use kind live only for actual live results. Start every check as pending with a null ref. Replace example values with measured data and approved thresholds. Never copy synthetic pass results into a live assessment.

| Gate | Points | Required check keys |
|---|---:|---|
| Backup | 15 | manifest, wal_chain |
| PITR | 20 | isolated, named_target, orders_checked, late_order_reviewed |
| Fencing | 20 | independent_fence, single_writer |
| Failover | 15 | candidate_review, approval, promotion, application_probe |
| Rejoin | 10 | branch_verified, streaming, probe_replayed |
| Objectives | 10 | ha_ledger, pitr_ledger, ha_service, pitr_service |
| Operations | 10 | alerts, runbooks, audit_review |

Each check takes pass, fail or pending. Supply a protected evidence reference for every pass or fail. Include operator, environment, event time and reviewer in the referenced record. Keep all keys present. For each scenario enter nonnegative integer limits in seconds and UTC timestamps in YYYY-MM-DDTHH:MM:SSZ format.

- disruption and detected are required for both scenarios. Use the agreed incident boundary for disruption.
- recovered_through is the last point through which every legitimate commit is accounted for, capped at disruption. Leave it null if the ledger is incomplete.
- reopened is the time validated application service resumed. Leave it null if service was never reopened.
- fenced and promoted apply to HA. Use independently confirmed fence completion and promotion times. Equal timestamps cannot establish order at this precision. Preserve higher-resolution evidence for review.

~~~bash
python3 postgresql/scripts/050-acceptance.py "${WORKSHEET:?set path to the protected worksheet}"
~~~

Exit 1 indicates FAIL or PENDING. Exit 2 indicates invalid input. Exit 0 means REVIEW_REQUIRED. The checker evaluates recorded outcomes, timing and check completeness. It cannot authenticate evidence references, verify the physical fence, authorize production changes or independently prove recovery. Compare the results against the [chapter rubric](../chapters/050-high-availability-and-disaster-recovery-acceptance-project.md) and require independent sign-off.

## 6. Close the exercise

Discuss an archive gap, slot abandonment, standby conflict, failed fence and interrupted rewind. For each, record the signal, stop decision, responsible team and safe recovery action. Preserve protected evidence before retiring either lab. Assign corrective actions and retest dates. Keep the capstone open whenever any mandatory result is failed, unknown or unreviewed.

[Return to Chapter 050](../chapters/050-high-availability-and-disaster-recovery-acceptance-project.md) · [Course index](../README.md)
