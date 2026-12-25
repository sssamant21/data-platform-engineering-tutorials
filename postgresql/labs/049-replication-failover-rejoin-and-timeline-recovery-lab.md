# Chapter 049 — Failover, rejoin and timeline recovery lab

**PostgreSQL 18 · Synthetic tabletop and optional isolated operations** · [Partial PostgreSQL 18.7 results and remaining checks](../REVIEW-041-050.md)

## 1. Test the decision record without a cluster

Run from the repository root with Python 3.11 or later. The [sample](049-tabletop.json) represents a completed planned switch from A to B. The [checker](../scripts/049-failover-evidence.py) reads local JSON only. It cannot independently confirm a fence, grant permission, contact PostgreSQL or change routing.

~~~bash
python3 postgresql/scripts/049-failover-evidence.py postgresql/labs/049-tabletop.json
python3 -m unittest discover -s postgresql/tests -p test_049_failover.py
~~~

Follow the values through the example.

| Stage | Evidence | Interpretation |
|---|---|---|
| Before | Timeline 7, replay 0/5000000 and good marker visible | B reached the drained writer reference |
| After | Timeline 9, parent 7, fork 0/5000080 | B continued from the recorded history |
| Write test | Only B listed as writer, probe flushed through 0/6000000 | Check the same commit on the rejoined copy |
| Rejoin | A streaming from B on 9, replay 0/6000100 and probe visible | A reached the test boundary in recovery |

The checker assumes a direct two-node topology and one branch change. For its unplanned example, reference_lsn must be null and unknown_loss_accepted must be explicitly true. This records a simulated decision. It cannot establish actual loss. Review the tests for missing fence evidence, an early fork, two writers and a stale rejoined standby.

## 2. Prepare a separate disposable topology

Keep the live exercise independent of the Chapter 004 fixed-role controller. Use an isolated clone or dedicated test pair with no route to production storage, clients, archives or orchestration. Allow only approved lab connections. Set up separate direct libpq service profiles named ch049_a and ch049_b with distinct addresses, protected credentials and verified server identity. Clear conflicting environment overrides. Use PostgreSQL 18 clients and an authorized monitoring identity with access to control and replication details.

~~~bash
set -euo pipefail
umask 077
run=$(mktemp -d ./evidence-049.XXXXXXXX)
printf 'Private evidence directory %s\n' "$run"
psql -X -w -v ON_ERROR_STOP=1 -d 'service=ch049_a' -f postgresql/labs/sql/049-primary.sql > "$run/a-before.txt"
psql -X -w -v ON_ERROR_STOP=1 -d 'service=ch049_b' -f postgresql/labs/sql/049-standby.sql > "$run/b-before.txt"
~~~

Review [primary](sql/049-primary.sql) and [standby](sql/049-standby.sql) results. Match machine identity, data directory inventory, cluster identifier, version and timeline history. Confirm B is a streaming standby before the planned exercise. Baseline application health, slot ownership, archive continuity, backup availability and the controller responsible for promotion. Keep the evidence directory protected.

## 3. Conduct the operator-led switch

1. Quiesce test writers. Commit a unique application marker on A and record its business identifier. Drain all writers, repeat the primary query and retain the resulting durable_lsn separately. On B require replay through this position on the same history and marker visibility in a fresh snapshot.
2. Stop A cleanly for this planned exercise and prevent automatic restart. Obtain independent evidence that A cannot accept writes. Keep all other promotion mechanisms under one controller. **Stop if A could still serve writes.**
3. Record the candidate, acceptable loss, decision owner and rollback boundary. Use the approved HA manager. For a standalone, unmanaged pair only, an authorized operator may invoke `SELECT pg_promote(true, 60);` once on B. Do not combine these methods. A false result or lost connection requires inspection of B before any further action.
4. Check the direct B endpoint, promotion logs and timeline history. Verify A remains fenced. Confirm B accepts one uniquely identifiable test commit through the intended application role. Read it back in a fresh session and save the primary flush position after that commit.

~~~bash
psql -X -w -v ON_ERROR_STOP=1 -d 'service=ch049_b' -f postgresql/labs/sql/049-primary.sql > "$run/b-after.txt"
~~~

Do not open test service traffic until the writer and application checks agree. If B has accepted writes, preserve both histories and reconcile before any future role reversal.

## 4. Assess rewind without modifying the target

Use the [chapter decision table](../chapters/049-replication-failover-rejoin-and-timeline-recovery.md). Preserve the original A disks and logs. Use a separate, offline working copy with isolated tablespace mappings. Inspect the stopped target as its OS owner with matching PostgreSQL 18 tools. Set OLD_COPY to the verified absolute data directory of that copy.

~~~bash
pg_controldata "${OLD_COPY:?set the stopped A working copy}"
~~~

Stop unless the control data confirms clean shutdown, matching system identity and the expected former branch. Review historical checksums or wal_log_hints, full_page_writes, divergence and WAL availability. Have another operator verify source and target direction. Configure ch049_rewind_b as a direct, least-privilege SQL connection to B using an absolute protected PGSERVICEFILE, a private password file and verified TLS for TCP. Run only on the isolated assessment host.

~~~bash
env -i "PATH=$PATH" "HOME=$HOME" "PGSERVICEFILE=${PGSERVICEFILE:?}" "PGPASSFILE=${PGPASSFILE:?}" PGCONNECT_TIMEOUT=5 \
  pg_rewind --dry-run --no-ensure-shutdown --target-pgdata="${OLD_COPY:?}" --source-server='service=ch049_rewind_b'
~~~

Preserve exit status and diagnostics privately. A dry run cannot certify restart or authorize a real rewind. If no divergence is detected, independently verify the follow configuration and WAL path. Do not force a divergence. If evidence is missing, plan a fresh verified backup of B. Perform any actual rewind or rebuild under the separate lab recovery procedure.

## 5. Verify the rejoin

After the approved rebuild or rewind, review copied settings and configure A to start only as a standby of B. Keep A unavailable for application writes. Ensure the direct A profile points to the intended rejoined host. Use the original evidence shell or restore the approved run directory variable.

~~~bash
psql -X -w -v ON_ERROR_STOP=1 -d 'service=ch049_a' -f postgresql/labs/sql/049-standby.sql > "$run/a-rejoined.txt"
psql -X -w -v ON_ERROR_STOP=1 -d 'service=ch049_b' -f postgresql/labs/sql/049-primary.sql > "$run/b-rejoined.txt"
~~~

Require recovery on A, a streaming receiver from B on the intended branch, no replay pause, a corresponding sender on B and replay through the saved post-promotion boundary. Query the test commit on A in a fresh snapshot. Verify backup, archive, slot and application health before restoring read routing.

## 6. Record acceptance separately

- Tabletop evidence includes the synthetic checker result and reasons the negative cases fail.
- Live switch evidence includes infrastructure fencing, candidate and decision records, promotion logs, timeline history, unique writer validation and application checks.
- Rejoin evidence includes the chosen recovery path, actual rewind or rebuild outcome, standby replay and test-row visibility.
- Record RPO using independent committed transactions and RTO from disruption to validated reopening. Leave them unknown if the evidence is unavailable.

Preserve evidence before retiring the disposable pair. Live failover and rejoin remain pending until these records exist.

[Return to Chapter 049](../chapters/049-replication-failover-rejoin-and-timeline-recovery.md) · [Course index](../README.md)
