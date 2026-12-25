# Lab 022 — Statistics Caching, Resets and Valid Windows

Audience: DBRE/SRE. PostgreSQL 18. [Partial PostgreSQL 18.7 test results and remaining checks](../REVIEW-021-030.md)
Estimated duration: 60 minutes.

[Chapter](../chapters/022-statistics-views-resets-and-measurement-windows.md) · [Guarded lab helper](../scripts/022-statistics-lab.py) · [JSON collector](../scripts/022-database-statistics-snapshot.sql) · [Delta helper](../scripts/022-statistics-window-delta.py)

## Scope and safety

Create a separate database c022_stats on the Chapter 004 disposable primary. Only this newly created database's statistics are deliberately reset. Never reset ops_lab, shared counters or a production database. Use an exclusive, trusted lab operator: concurrent database DDL (including rename/drop/recreate) is outside this lab's safety boundary.

Use operator O and observer M, running from the repository's postgresql directory. Keep comparisons within five minutes. Offline fixtures cover restart and other incompatible boundaries; do not restart or crash the cluster merely to demonstrate statistics arithmetic.

## 1. Guard the cluster and provision the isolated database

Start the Chapter 004 disposable cluster under its non-root Linux owner and export PG_LAB_ROOT in both terminals. Restore the original HBA and finish previous fixtures. In O:

~~~bash
python3 scripts/022-statistics-lab.py provision
python3 scripts/022-statistics-lab.py inspect
python3 scripts/022-statistics-lab.py values
~~~

The helper reuses Chapter 012's guarded SCRAM connection prerequisites, verifies the primary/version/start epoch, server endpoint and connected role/database, and requires track_counts on. The newly created database (template0, owner lab_admin) receives a unique run tag, restricted CONNECT grants and a private OID receipt. The table and schema also carry the tag. Verify that the target has no other sessions and values are 100|0|0|0 (row count, sum, min, max).

Creation is not transactional as a whole because CREATE DATABASE must be issued outside a transaction. Existing databases/evidence or incomplete creation are refusals: inspect unexpected state with the lab owner; never delete a receipt to bypass the guard. The helper does not grant new cluster-wide roles or print credentials.

## 2. Capture a bounded baseline

In O:

~~~bash
evidence="$PG_LAB_ROOT/c022-evidence"
python3 scripts/022-statistics-lab.py capture before.json
python3 -m json.tool "$evidence/before.json"
~~~

The helper verifies the exact run and database in the same session as the read-only collector, then validates a single complete schema-v2 JSON document before exclusive owner-only capture. Existing filenames are refused. No partial output is accepted as a zero sample. The collector reads no fixture rows and resets no statistics.

Identify source_id, database name/OID, endpoint, postmaster start, stats_reset, snapshot_at, sampled_at, track_counts and stats_fetch_consistency. numbackends is a point gauge, including collection-related activity. A NULL stats_reset is reported as an unrecorded marker, not proof of uninterrupted counting.

## 3. Demonstrate a cached observer

Open M with the same lab root:

~~~bash
python3 scripts/022-statistics-lab.py observer
~~~

The session is guarded before accepting commands, read-only, and has bounded statement, transaction and idle-in-transaction limits. In M:

~~~sql
\pset pager off
BEGIN READ ONLY;
SET LOCAL stats_fetch_consistency = 'cache';
SELECT relid, n_tup_upd
FROM pg_stat_user_tables
WHERE schemaname='c022_metrics' AND relname='probe';
~~~

Record relid and the first count. In O run a separate guarded application session:

~~~bash
python3 scripts/022-statistics-lab.py workload
~~~

Require 100 committed updates. The application session exits; work may become visible to other backends only after publication. In M, without ending the observer transaction:

~~~sql
SELECT relid, n_tup_upd
FROM pg_stat_user_tables
WHERE schemaname='c022_metrics' AND relname='probe';
SELECT pg_stat_clear_snapshot();
SELECT relid, n_tup_upd
FROM pg_stat_user_tables
WHERE schemaname='c022_metrics' AND relname='probe';
~~~

Require the original value before the clear and the same relid with the published increase of 100 after the clear. If the new value is not yet visible, allow a short, bounded wait and clear/re-read again (at most three additional attempts within the 120-second observer limit); if still absent, record the inconclusive outcome rather than force a reset. A fresh transaction can diagnose publication separately, but it does not by itself prove the cache demonstration.

In M:

~~~sql
COMMIT;
\q
~~~

Clearing the snapshot changes only the observer's cached statistics, not cumulative server counters.

## 4. Calculate an ordinary interval

In O:

~~~bash
python3 scripts/022-statistics-lab.py capture after.json
python3 scripts/022-statistics-window-delta.py \
  "$evidence/before.json" "$evidence/after.json"
~~~

Require valid true, positive elapsed snapshot seconds, same database/source/reset markers and nonnegative counter deltas. Check reset_marker_status: two NULL markers can pass the observed-compatibility checks but are not proof of continuity. Workload, collectors and control sessions contribute to counts, so do not assert exactly one new xact_commit.

Inspect the numbackends point pair and the interval buffer hit ratio. If no block-access events occurred, the ratio is null. A buffer miss is not necessarily a physical disk read, and neither statistic proves an application SLO.

The evaluator refuses v1 files, malformed/duplicate JSON, invalid endpoint or identity, stale/overlapping collection timestamps and gaps exceeding 300 seconds. For a slower exercise, take a fresh baseline and repeat the controlled measurement instead of editing timestamps; if choosing a larger gap, explain the lost temporal resolution.

## 5. Compare current-transaction statistics and committed values

In O:

~~~bash
python3 scripts/022-statistics-lab.py xact
python3 scripts/022-statistics-lab.py values
~~~

The guarded lab_app command sequence updates five rows inside an explicit transaction, queries pg_stat_xact_user_tables in that same transaction, requires five updates and rolls back. The separate read-only value check should report 100|100|1|1 after exactly one committed workload phase.

Tuple counters track work, not surviving business changes. A rolled-back update does not increment the actual committed row values. Do not use statistics to substitute for the application correctness check.

## 6. Reset only the newly created database

Close the observer and any other target database clients. In O:

~~~bash
python3 scripts/022-statistics-lab.py inspect
python3 scripts/022-statistics-lab.py capture pre-reset.json
python3 -m json.tool "$evidence/pre-reset.json"
~~~

Require no target sessions and inspect the exact OID, run source, primary start/reset marker and sample time. This is an irreversible lab-only administrative action; do not run it if there is any doubt about the target. The helper consumes an exclusive attempt marker before dispatch, checks the recent sample (within 300 seconds), exact target identity, unchanged reset marker and absence of other target sessions in the fixed reset statement.

~~~bash
python3 scripts/022-statistics-lab.py reset pre-reset.json --confirm yes
python3 scripts/022-statistics-lab.py capture post-reset.json
~~~

The helper requires an acknowledgement and analyzes the sole user fixture. Acknowledgement alone is not reset evidence: compare the captured reset timestamp. Production database-wide ANALYZE is recommended after a database reset to address maintenance counter implications, but this lab has one user fixture and will drop the isolated database. Never replay a reset after refusal or uncertain outcome.

Require an actual changed stats_reset (new non-NULL marker), even if later work has already refilled counters. Compare:

~~~bash
if python3 scripts/022-statistics-window-delta.py \
  "$evidence/pre-reset.json" "$evidence/post-reset.json"; then
  echo "FAIL: reset boundary accepted" >&2
  exit 2
else
  echo "Expected refusal; inspect the JSON reason."
fi
~~~

The returned JSON must be valid false specifically because stats_reset changed, not because a file is missing or an unrelated guard failed. Do not call pg_stat_reset_shared.

## 7. Start a new epoch

Treat post-reset.json as the new baseline. In O:

~~~bash
python3 scripts/022-statistics-lab.py values
python3 scripts/022-statistics-lab.py capture new-epoch.json
python3 scripts/022-statistics-window-delta.py \
  "$evidence/post-reset.json" "$evidence/new-epoch.json"
~~~

Require valid true, same non-NULL reset marker, unchanged physical source and a positive snapshot interval. If time did not advance, collect another sample with a new name. Never change raw evidence to manufacture passing output.

## 8. Exercise offline boundaries

In a separate temporary directory, create synthetic schema-v2 files using Python. The following does not access the database.

~~~bash
offline="$(mktemp -d)"
python3 - "$offline" <<'PY'
import copy, json, sys
from pathlib import Path
p = Path(sys.argv[1])
fields = ("xact_commit", "xact_rollback", "blks_read", "blks_hit",
          "temp_files", "temp_bytes", "deadlocks")
base = {
    "schema_version": 2, "source_id": "synthetic-node-a",
    "server_addr": "127.0.0.1", "server_port": 55432, "server_version_num": 180007,
    "postmaster_start": "2026-01-01T00:00:00Z", "in_recovery": False,
    "database_oid": 12345, "database_name": "synthetic",
    "track_counts": "on", "stats_fetch_consistency": "snapshot",
    "stats_reset": "2026-01-01T00:01:00Z",
    "snapshot_at": "2026-01-01T00:02:00Z", "sampled_at": "2026-01-01T00:02:00.001Z",
    "counters": dict.fromkeys(fields, 0), "gauges": {"numbackends": 2}
}
after = copy.deepcopy(base)
after.update(snapshot_at="2026-01-01T00:02:10Z", sampled_at="2026-01-01T00:02:10.001Z")
after["counters"].update(xact_commit=120, blks_read=100, blks_hit=900)
after["gauges"]["numbackends"] = 1
def write(name, row):
    (p / name).write_text(json.dumps(row), encoding="utf-8")
write("before.json", base)
write("after.json", after)
for field, value in (
    ("source_id", "synthetic-node-b"), ("database_oid", 12346),
    ("in_recovery", True), ("postmaster_start", "2026-01-01T00:00:01Z"),
    ("stats_reset", "2026-01-01T00:02:05Z"), ("schema_version", 1),
    ("sampled_at", "2026-01-01T00:02:30Z")
):
    changed = copy.deepcopy(after)
    changed[field] = value
    write(field + ".json", changed)
zero = copy.deepcopy(after)
zero["counters"] = dict(base["counters"])
write("zero-access.json", zero)
PY
python3 scripts/022-statistics-window-delta.py "$offline/before.json" "$offline/after.json"
python3 scripts/022-statistics-window-delta.py "$offline/before.json" "$offline/zero-access.json"
for invalid in source_id database_oid in_recovery postmaster_start stats_reset schema_version sampled_at; do
  if python3 scripts/022-statistics-window-delta.py "$offline/before.json" "$offline/$invalid.json"; then
    echo "FAIL: accepted incompatible $invalid" >&2
    exit 2
  fi
done
~~~

Expected: compatible interval 10 seconds, commit rate 12/s, interval buffer hit ratio 0.9, and numbackends from 2 to 1. Zero accesses give a null ratio. Each incompatible example must exit 2 with the corresponding reason, even though counters are increasing. Separately try a counter decrease, duplicate JSON key, malformed timestamp, a repeated snapshot and an excessive gap.

Run the repository's [offline regression tests](../validation/test_ch022_statistics_windows.py) from the postgresql directory:

~~~bash
python3 -m unittest discover -s validation -p test_ch022_statistics_windows.py
~~~

Explain what cannot be detected solely from database samples: table-only resets, changes to tracking in other sessions, undisclosed node replacement or clock adjustments, and missing work not yet published. Use inventory, administrative audit evidence and monitoring pipeline health to cover those limitations.

## 9. Cleanup and acceptance

Close all target sessions. In O:

~~~bash
python3 scripts/022-statistics-lab.py inspect
python3 scripts/022-statistics-lab.py cleanup --confirm yes
~~~

Require zero sessions before cleanup. The helper validates the same isolated database's name/OID/owner/tag and primary identity from ops_lab, checks absence of sessions, and issues the standalone DROP DATABASE without FORCE (a newly connected client causes refusal). It verifies absence of both the recorded OID and name. The trusted exclusive lab operator must prevent concurrent database rename/drop/recreate; the precheck and standalone DROP are not atomic. Never use this helper for production cleanup.

Keep private evidence; run the Chapter 004 verification procedure afterward. No shared or existing ops_lab statistics were deliberately reset.

| Required evidence | Acceptance |
|---|---|
| Cached observer | Same count before clear; published +100 after clear for same relid |
| Ordinary interval | Compatible identity and observed markers; nonnegative deltas |
| Transaction-local view | Five own updates visible before rollback, committed value unchanged |
| Scoped reset | Exact isolated target acknowledged; new reset marker; cross-reset window specifically refused |
| New epoch | Valid comparison from new baseline |
| Offline incompatibilities | Reset/restart/source/role/time/schema problems refused; arithmetic correct |
| Cleanup | No target sessions; exact tagged database OID/name absent |

Offline arithmetic, mocked guard checks and syntax review do not establish actual PostgreSQL cache/publication/reset behavior.

[Return to Chapter 022](../chapters/022-statistics-views-resets-and-measurement-windows.md) · [Course index](../README.md)
