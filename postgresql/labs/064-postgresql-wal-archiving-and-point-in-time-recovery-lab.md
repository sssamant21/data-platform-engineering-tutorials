# Chapter 064 — WAL Archiving and PITR Lab

**PostgreSQL 18 · Disposable Linux hosts** · [Partial PostgreSQL 18.7 results and remaining checks](../REVIEW-061-070.md)

Recover exactly one of two post-backup changes. Keep the original source available for comparison. The [chapter](../chapters/064-postgresql-wal-archiving-and-point-in-time-recovery.md) explains why both commits and the WAL around them matter.

## 1. Reserve the environment

Use a private PostgreSQL 18 primary and a separate isolated restore host with compatible binaries and extensions. Use only built-in tablespaces. Keep an independent administrator path. Reserve a new ch064_lab database, a fresh private archive volume, new backup storage and an unused working directory. No concurrent writers, promotions or routing changes are allowed during the exercise.

Configure protected libpq services with fixed endpoints, private password files, SCRAM, verified TLS and connection timeouts.

| Service | Access |
|---|---|
| ch064_source | ch064_operator on ch064_lab with database CREATE and authorized access to pg_control_system(), pg_switch_wal() and required WAL functions |
| ch064_replication | Dedicated physical replication login on the same primary, narrow replication HBA and no forced database selection |
| ch064_clone | Local read-only observer on the isolated clone, database ch064_lab, port 55464, access to pg_control_system(), pause state and fixture rows |

Provision the observer on the source before capture and grant schema USAGE and table SELECT after fixture creation. Use the clone service only on the isolated host. Keep source credentials and writable archive mounts off the clone. Record the source system identifier, host, data path, timeline, UTC clock health and stop thresholds. Abort on unexpected identity, clock changes, archive errors or resource pressure.

## 2. Test and install the archive helper

Run from the repository root on Linux with Python 3.11+.

~~~bash
python3 -m unittest discover -s postgresql/tests -p test_064_archive.py
~~~

Install the reviewed [helper](../scripts/064-archive.py) as /opt/ch064/064-archive.py under trusted, administrator-controlled parent directories. Ensure the PostgreSQL service account can read the script and run /usr/bin/python3. Reserve /srv/ch064/archive as a new, empty, canonical local directory owned by that service account with mode 0700. Its parent must be trusted. Use a separate volume outside PGDATA. Test the filesystem's hard-link and sync support with synthetic files outside the real archive.

Apply only to the disposable source through its normal configuration procedure.

~~~conf
wal_level = replica
full_page_writes = on
archive_mode = on
archive_library = ''
archive_command = '/usr/bin/python3 /opt/ch064/064-archive.py "%p" "%f" /srv/ch064/archive'
archive_timeout = '60s'
~~~

Restart the lab server for startup-only changes. Inspect the effective configuration privately. The local helper assumes one trusted writer and stable completed WAL files. Test identical retries and differing collisions only with disposable copies. Do not edit an active segment or disable archiving to simulate success.

## 3. Create the baseline before capture

Export SOURCE_ID from trusted inventory, RUN_ID as a unique 1–48 character ASCII token using letters, digits, underscores or hyphens, and BACKUP_ROOT as an existing protected absolute path outside the source and archive. Keep these values and command output with the run. Use a fresh Bash session and psql 18. Stop after any error.

~~~bash
set -eu
umask 077
: "${SOURCE_ID:?required}" "${RUN_ID:?required}" "${BACKUP_ROOT:?required}"
psql -X -w -v ON_ERROR_STOP=1 -d 'service=ch064_source' -f postgresql/labs/sql/064-archive-inspect.sql
~~~

Review the [inventory](sql/064-archive-inspect.sql). Confirm the replication login, two spare WAL senders, one temporary slot, free disk space and no external tablespaces. The [source guard](sql/064-source-guard.sql) checks basic settings and identity. A nonempty command does not demonstrate working archiving.

~~~bash
psql -X -w -v ON_ERROR_STOP=1 -v expected_id="$SOURCE_ID" -v run_id="$RUN_ID" -d 'service=ch064_source' -f postgresql/labs/sql/064-fixture.sql
~~~

The [fixture](sql/064-fixture.sql) refuses existing schema names. Grant the reserved clone observer the required read access now. Confirm the only event is the run marker. Verify archive publication and independent retrieval before proceeding.

## 4. Capture and verify the base

~~~bash
run_dir=$(mktemp -d "$BACKUP_ROOT/ch064.XXXXXXXX")
printf '%s\n' "$run_dir"
pg_basebackup -w -d 'service=ch064_replication' -D "$run_dir/base" -Fp -X stream -c spread -P --manifest-checksums=SHA256
python3 postgresql/scripts/063-verify.py "$run_dir/base" --source-id "$SOURCE_ID" > "$run_dir/base-verification.json"
~~~

Require successful exits and inspect the [Chapter 063 verifier](../scripts/063-verify.py) receipt. Preserve the manifest digest independently. Record consistency WAL ranges and the terminal timeline as a decimal number. Require a single unchanged source timeline in this exercise.

## 5. Generate the recovery boundary

Only after the base is verified, execute the [marker script](sql/064-markers.sql) once. Do not use psql's single-transaction flag.

~~~bash
psql -X -w -v ON_ERROR_STOP=1 -v expected_id="$SOURCE_ID" -v run_id="$RUN_ID" -d 'service=ch064_source' -f postgresql/labs/sql/064-markers.sql > "$run_dir/markers.txt"
cat "$run_dir/markers.txt"
~~~

Verify three source rows. The first commit completes before the server samples target_utc. The second insert starts later. The segment names cover the last flushed byte at each sample. Concurrent WAL can move a sample beyond the actual commit. Keep the full range. Check the recorded clock bounds, target including its UTC offset, flush LSNs and segment names. The observations bracket commits and are not exact commit timestamps. An interrupted run requires investigation and a fresh fixture.

Wait within the predeclared archive deadline. Retrieve the full required range, including the second commit's segment and any relevant history files. Inspect the archive directly under the recovery identity. Confirm the segment prefixes match the recorded timeline in hexadecimal. A successful switch request or increasing archive counter alone cannot establish continuity.

## 6. Restore only on the isolated host

Block outbound connections and production storage access. Transfer the preserved base to a new working directory and repeat full verification using the protected manifest digest before changing files. Mount the matching archive read-only at /mnt/ch064/archive. Verify all paths, copied includes, postgresql.auto.conf, preload libraries, service hooks, TLS, HBA and external jobs. Remove upstream routing from the clone configuration. Keep backup_label and bundled WAL intact.

Test retrieval as the recovery service account. With a mode-0400 source, plain `cp` can create a read-only destination and PostgreSQL can fail to open `pg_wal/RECOVERYXLOG`. For these uncompressed local files, Linux `install -m 600` sets permissions on the working copy. Confirm the tool is available to the service and a missing file returns a nonzero status. Keep the archive read-only.

Use the following template on the working copy only. Replace both placeholders from this run. Use the exact UTC value including fractional seconds and numeric offset. The timeline value is decimal. Remove conflicting target settings and verify effective settings after configuration overrides.

~~~conf
port = 55464
listen_addresses = '127.0.0.1'
archive_mode = off
archive_command = ''
archive_library = ''
hot_standby = on
restore_command = 'install -m 600 -- "/mnt/ch064/archive/%f" "%p"'
recovery_target_time = '<TARGET_UTC>'
recovery_target_timeline = '<DECIMAL_TIMELINE>'
recovery_target_inclusive = false
recovery_target_action = 'pause'
~~~

With the clone stopped, create an empty recovery.signal in its confirmed PGDATA. Require standby.signal to be absent. Start the reviewed copy as the isolated PostgreSQL service user. Record startup logs, actual data path, process start, restored segment names and target-stop message. Require evidence of retrieval beyond the base. Do not manually pause, resume or promote the clone. If the target is missed, keep the clone isolated and investigate.

## 7. Verify while paused

Set TARGET_UTC, TIMELINE, SOURCE_ID and RUN_ID from the independent source record. Confirm the local endpoint and process first. A physical clone shares its source identifier.

~~~bash
psql -X -w -v ON_ERROR_STOP=1 -d 'service=ch064_clone' -v expected_id="${SOURCE_ID:?required}" -v run_id="${RUN_ID:?required}" -v timeline="${TIMELINE:?required}" -v target_utc="${TARGET_UTC:?required}" -f postgresql/labs/sql/064-paused.sql
~~~

The [read-only assertions](sql/064-paused.sql) require active recovery, actual paused state, matching target settings, the expected run marker and before-target row with phase keep. The after-target row must be absent. An unexpected state fails the script. Correlate the replay LSN and recovery logs. Never substitute a successful connection for proof of a target stop.

## 8. Close the exercise

Stop the identified isolated clone while paused using the approved host service procedure. Verify process exit and listener closure. Preserve private evidence, including archive integrity, source and clone rows, target logs, transfer and replay duration, application checks, cleanup and unresolved issues. Recheck source archiving and storage health. Never remove live WAL or required archive dependencies.

Record each gate separately as passed, failed or pending. A later writable recovery, production routing, retention coverage and end-to-end RPO/RTO require separate evidence.

[Return to Chapter 064](../chapters/064-postgresql-wal-archiving-and-point-in-time-recovery.md) · [Course index](../README.md)
