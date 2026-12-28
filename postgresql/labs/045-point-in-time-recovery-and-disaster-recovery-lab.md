# Chapter 045 — PITR and disaster recovery hands-on lab

**PostgreSQL 18 · Reserved disposable primary and separate recovery host** · [Partial PostgreSQL 18.7 results and remaining checks](../REVIEW-041-050.md)

## 1. Reserve the source and inspect the archive

Use the non-root Chapter 004 lab owner on Linux, Python 3.11 or later and PostgreSQL 18 tools. This drill deliberately updates synthetic data in ops_lab. Never run it on a shared instance. Provision and test independent WAL archiving first using [Chapter 044](044-wal-archiving-restore-commands-and-pitr-foundations-lab.md). The stock primary alone is insufficient. Reserve it against other writers, restarts and timeline changes.

Run from the repository root in one Bash session. The [preflight](sql/045-preflight.sql) reuses Chapter 044 diagnostics and reports source identity.

~~~bash
set -euo pipefail
umask 077
root=${PG_LAB_ROOT:?select the reserved Chapter 004 lab}
[[ $root =~ ^/tmp/postgresql-dbre-lab\.[A-Za-z0-9]+$ ]]
[[ $(realpath "$root") == "$root" && -O $root && ! -L $root/credentials.pgpass ]]
[[ $(cat "$root/LAB_MARKER") == postgresql18-dbre-sre-disposable ]]
[[ $(stat -c %a "$root/credentials.pgpass") == 600 && -O $root/credentials.pgpass ]]
evidence=$(mktemp -d "$root/evidence-045-XXXXXXXX")
printf '%s\n' "$evidence"
primary=(env -i "PATH=$PATH" "HOME=$HOME" "PGPASSFILE=$root/credentials.pgpass"
  PGREQUIREAUTH=scram-sha-256 PGSSLMODE=disable PGGSSENCMODE=disable PGCONNECT_TIMEOUT=5
  psql -X -w -h 127.0.0.1 -p 55432 -U lab_admin -d ops_lab -v ON_ERROR_STOP=1)
"${primary[@]}" -f postgresql/labs/sql/045-preflight.sql > "$evidence/preflight.txt"
cat "$evidence/preflight.txt"
~~~

Confirm the reserved path, server start, system identifier, primary state and unused schema. Stop on a mismatch, pending restart, archive errors or insufficient disk space. Verify that a completed segment can be fetched with the recovery credentials.

## 2. Back up before creating any orders

Run the [Chapter 043 full backup drill](043-physical-backups-with-pg_basebackup-and-backup-manifests-lab.md). Use only a fresh successful result. Review integrity.json, the backup manifest, verifier output and source identifier. Keep the original files private and unchanged. Record the primary_start and system_id strings exactly as printed in integrity.json.

## 3. Run the synthetic incident once

The [fixture](sql/045-fixture.sql) automatically includes the [good marker](sql/045-good-marker.sql) and [incident](sql/045-incident.sql). It creates 1,000 orders after the backup, records the named target, changes 100 statuses, commits a legitimate new order and requests a WAL switch. Do not invoke either included script separately or use a single transaction around the drill.

~~~bash
read -r -p "Verified backup system_id: " system_id
read -r -p "Verified backup primary_start: " primary_start
read -r -p "Type reserved-ch045 to run the disposable incident: " confirmation
[[ $confirmation == reserved-ch045 ]]
"${primary[@]}" -qAt -v lab_root="$root" -v system_id="$system_id" -v primary_start="$primary_start" -v confirmation="$confirmation" -f postgresql/labs/sql/045-fixture.sql > "$evidence/source.json"
~~~

On error, stop and preserve logs. Prior transactions can remain committed. Inspect the state and start a new drill in a fresh lab. Never drop unfamiliar schemas to retry.

## 4. Check the evidence before startup

On the isolated recovery host, transfer protected copies of the original manifest, integrity.json and source.json. Stage raw uncompressed archive segments in a private flat directory. Set MANIFEST, RECEIPT, SOURCE_JSON and RAW_WAL to the respective absolute paths. Run the [offline checker](../scripts/045-dr-evidence.py) from the repository root.

~~~bash
python3 postgresql/scripts/045-dr-evidence.py "${MANIFEST:?}" "${RECEIPT:?}" "${SOURCE_JSON:?}" "${RAW_WAL:?}"
~~~

Require the printed name and LSN. The checker expects one WAL range, checks the manifest digest against the trusted receipt and compares all source orders. It requires raw segments from the backup start through the named point, including any already bundled with the backup. Names and sizes cannot prove valid contents. Independently review timeline history, archive provenance and access logs.

## 5. Restore and verify the paused copy

Follow the [chapter recovery settings](../chapters/045-point-in-time-recovery-and-disaster-recovery-lab.md). Recheck the untouched copy with pg_verifybackup before configuring an isolated working copy. Keep the source inaccessible. Verify the restored paths, tested restore command, exact point name, current timeline, recovery.signal, hot standby and pause action. Start only the isolated copy. Check logs for archive retrieval and the named stop.

Keep the archive read-only. Test retrieval as the recovery OS account and check that the restored destination in the working cluster is writable by that account. Copying a mode-0400 segment with plain `cp` can leave `pg_wal/RECOVERYXLOG` read-only and abort startup. For an uncompressed, trusted local archive on Linux, a restore helper can use `install -m 600` on the **destination**. Preserve missing-file errors and never change permissions on the original archive.

Set RECOVERY_SOCKET and RECOVERY_PORT for the private recovery endpoint. Use protected credentials for its lab_admin role. The physical clone shares its source identifier, so check host identity and the working directory independently.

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
paused=$(mktemp ./paused-045-XXXXXXXX)
"${copy[@]}" -qAt -f postgresql/labs/sql/045-verify.sql > "$paused"
python3 postgresql/scripts/045-dr-evidence.py "$MANIFEST" "$RECEIPT" "$SOURCE_JSON" "$RAW_WAL" --paused "$paused"
~~~

The [verification query](sql/045-verify.sql) collects evidence. Its exit status alone cannot certify the recovered rows. Require successful comparison and independent application checks.

| Check | Incident source | Paused copy |
|---|---:|---:|
| Orders | 1,001 | 1,000 |
| Valid orders | 901 | 1,000 |
| Corrupted orders | 100 | 0 |
| Total amount | 5,007.34 | 4,995.00 |
| Markers | before and after | before only |
| Order 1001 | 12.34 | absent |

Reject missing evidence, a mismatched replay LSN, incorrect statuses or any changed amount. Preserve logs and repeat from a fresh verified copy if the target is wrong. Never resume replay or promote in this exercise.

## 6. Submit the recovery decision

Record the exact target, evidence paths, elapsed transfer, startup, replay and validation times, remaining archive risks and application results. Explain how to retain order 1001 during selective repair or reconstruct it exactly once after a full recovery. Identify the write fence, decision owner and rollback boundary. Leave actual RPO and RTO unverified without a commit ledger and validated reopening time.

Run the synthetic checks independently.

~~~bash
python3 -m unittest discover -s postgresql/tests -p test_045_dr.py
~~~

Discuss why a same-total amount swap, a missing segment and a pause request without a confirmed stop must fail. Preserve evidence before stopping the isolated copy through its own administration procedure and retiring the disposable source through Chapter 004. This exercise does not switch traffic.

[Return to Chapter 045](../chapters/045-point-in-time-recovery-and-disaster-recovery-lab.md) · [Course index](../README.md)
