# Chapter 044 — WAL archive and recovery target lab

**PostgreSQL 18 · Reserved disposable lab only** · [Partial PostgreSQL 18.7 results and remaining checks](../REVIEW-041-050.md)

## 1. Establish a usable archive before the backup

Use the Linux Chapter 004 primary with its lab_admin credentials, PostgreSQL 18 clients and Python 3.11 or later. The stock lab alone does not provide the required independent archive. Reserve the cluster and arrange a tested archive destination for this drill. Use one unchanged timeline, a full backup and a flat, private directory containing raw, uncompressed WAL segments. For a managed archive, retrieve verified raw copies into staging using its supported tools. Never change a production archive for this exercise.

Run from the repository root in one Bash session. Confirm the lab owner, disposable marker and private credential file before proceeding. The [preflight](sql/044-preflight.sql) reads settings without printing the archive command.

~~~bash
set -euo pipefail
umask 077
root=${PG_LAB_ROOT:?select the reserved Chapter 004 lab}
[[ $root =~ ^/tmp/postgresql-dbre-lab\.[A-Za-z0-9]+$ ]]
[[ $(realpath "$root") == "$root" && -O $root && ! -L $root/credentials.pgpass ]]
[[ $(cat "$root/LAB_MARKER") == postgresql18-dbre-sre-disposable ]]
[[ $(stat -c %a "$root/credentials.pgpass") == 600 && -O $root/credentials.pgpass ]]
evidence=$(mktemp -d "$root/evidence-044-XXXXXXXX")
printf '%s\n' "$evidence"
primary=(env -i "PATH=$PATH" "HOME=$HOME" "PGPASSFILE=$root/credentials.pgpass"
  PGREQUIREAUTH=scram-sha-256 PGSSLMODE=disable PGGSSENCMODE=disable PGCONNECT_TIMEOUT=5
  psql -X -w -h 127.0.0.1 -p 55432 -U lab_admin -d ops_lab -v ON_ERROR_STOP=1)
"${primary[@]}" -f postgresql/labs/sql/044-preflight.sql > "$evidence/preflight.txt"
cat "$evidence/preflight.txt"
~~~

Stop if archiving is disabled, the role or endpoint is unexpected, a restart is pending, or the system identifier differs from the reserved primary. Verify disk headroom, archive capacity, access and successful retrieval of a completed segment. Review the [archive retry cases](../chapters/044-wal-archiving-restore-commands-and-pitr-foundations.md) using a scratch destination.

**Now take a fresh full backup** with the [Chapter 043 procedure](043-physical-backups-with-pg_basebackup-and-backup-manifests-lab.md). Wait for successful integrity verification. Keep the manifest, receipt and backup separate from the working copy. Record the source identifier from the verified backup. Do not proceed if the timeline changes.

## 2. Commit on both sides of a named point

Only on the reserved primary, run the [marker script](sql/044-marker.sql) once. It creates a persistent ch044 schema, commits the before row, writes a unique named WAL point, commits the after row and requests a WAL switch. Do not wrap the script in a single transaction. If interrupted, investigate committed state and use a fresh disposable lab for a new attempt.

~~~bash
read -r -p "Verified source system identifier from the backup receipt: " system_id
[[ $system_id =~ ^[1-9][0-9]*$ ]]
"${primary[@]}" -qAt -v lab_root="$root" -v system_id="$system_id" -v confirmation=reserved-ch044 \
  -f postgresql/labs/sql/044-marker.sql > "$evidence/source.json"
cat "$evidence/source.json"
~~~

Require both rows for the same point. Record the exact name, LSN and segment. Wait for durable archive delivery. A completed switch alone is insufficient.

## 3. Check archive coverage

Use the [offline checker](../scripts/044-pitr-evidence.py) on the isolated recovery host. Transfer the source JSON and trusted manifest separately. Set MANIFEST, SOURCE_JSON and RAW_WAL to their absolute paths there. Run from the repository root.

~~~bash
python3 postgresql/scripts/044-pitr-evidence.py "${MANIFEST:?}" "${SOURCE_JSON:?}" "${RAW_WAL:?}"
~~~

This conservative check requires every segment from the manifest start through the named record, including segments also present in the backup. It accounts for the cluster segment size. An end position exactly at a segment boundary belongs to the preceding segment for this check. It rejects multiple manifest ranges, missing files, links, unexpected lengths or a mismatched source. Matching names and sizes cannot prove valid bytes. Review timeline history independently.

## 4. Recover without promotion

Use a separate, fenced host. Follow Chapter 043 isolation checks before startup. Block source access, outbound replication, jobs and archive writes. Provide only read access to the archive. Configure the tested restore command and the Chapter 044 named-target settings using the exact point from source.json. Confirm hot standby, current timeline, pause action, recovery.signal and no standby.signal. Preserve the original backup and backup_label. Never start the evidence copy.

Keep the archive read-only. Test retrieval as the recovery OS account and check that the restored destination in the working cluster is writable by that account. Copying a mode-0400 segment with plain `cp` can leave `pg_wal/RECOVERYXLOG` read-only and abort startup. For an uncompressed, trusted local archive on Linux, a restore helper can use `install -m 600` on the **destination**. Preserve missing-file errors and never change permissions on the original archive.

Inspect logs for retrieval of the target segment from the archive, the exact named stop and the actual replay pause. Stop if the wrong branch is selected, the target is unreachable, or the server opens for writes. On the isolated host, set RECOVERY_SOCKET to its private Unix socket directory and RECOVERY_PORT to its verified port. Use separate protected credentials. Check the endpoint and data directory before collecting [paused results](sql/044-paused.sql).

~~~bash
set -euo pipefail
umask 077
[[ ${RECOVERY_SOCKET:?} == /* && -d $RECOVERY_SOCKET ]]
unset PGHOSTADDR PGSERVICE PGSERVICEFILE PGOPTIONS
copy=(psql -X -w -h "$RECOVERY_SOCKET" -p "${RECOVERY_PORT:?}" -U lab_admin -d ops_lab -v ON_ERROR_STOP=1)
"${copy[@]}" -c "SELECT current_setting('data_directory'),pg_is_in_recovery(),pg_get_wal_replay_pause_state();"
~~~

Require the isolated working path, recovery true and state paused. Then run the following in that session.

~~~bash
paused=$(mktemp ./paused-044-XXXXXXXX)
"${copy[@]}" -qAt -f postgresql/labs/sql/044-paused.sql > "$paused"
python3 postgresql/scripts/044-pitr-evidence.py "$MANIFEST" "$SOURCE_JSON" "$RAW_WAL" --paused "$paused"
~~~

Require the recorded point and replay LSN, exactly the before row and no after row. A clone shares its source system identifier. Confirm host isolation independently. Validate a representative application invariant and retain the logs. Do not resume replay or promote. Stop the isolated copy through its own approved procedure after checking identity.

## 5. Evidence and failure exercises

~~~bash
python3 -m unittest discover -s postgresql/tests -p test_044_pitr.py
~~~

These tests use synthetic evidence and sparse files. Explain why a missing middle segment, a pause request still in progress or both rows present must fail. Never delete real WAL for a drill.

Record archive continuity, target logs, row checks and application validation separately. Record elapsed restore and validation times. Measure RPO against independent committed-write evidence and RTO through validated reopening. A paused drill leaves service reopening untested. Protect retained evidence before retiring the disposable lab. No live recovery result is claimed here.

[Return to Chapter 044](../chapters/044-wal-archiving-restore-commands-and-pitr-foundations.md) · [Course index](../README.md)
