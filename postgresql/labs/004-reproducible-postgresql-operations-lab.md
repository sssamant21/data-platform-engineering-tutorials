# Lab 004 — Reproducible PostgreSQL Operations Environment

[Chapter 004](../chapters/004-build-a-reproducible-postgresql-operations-lab.md) · [Control script](../scripts/004-operations-lab.sh)

## Objective and prerequisites

Create a primary and two physical streaming standbys on an isolated Linux host. Use Bash, Python 3, Linux util-linux/coreutils (`flock`, `realpath`, `stat`, `readlink`) and PostgreSQL 18 postgres, initdb, pg_ctl, psql and pg_basebackup binaries. Record the exact versions. Run as a non-root lab OS user. The default setup requires loopback TCP and permission to create Unix-domain sockets in the private lab directory. On hosts that permit only loopback TCP, use the alternate setup in step 2. Do not expose the cluster on a public interface.

The script uses loopback ports 55432–55434 and a unique private directory under /tmp. Existing system PostgreSQL services are not altered. Do not run this script against production or expose its listeners remotely.

## 1. Verify prerequisites

From the repository root:

~~~bash
id
postgres --version
initdb --version
pg_ctl --version
psql --version
pg_basebackup --version
python3 --version
bash -n postgresql/scripts/004-operations-lab.sh
~~~

Expected: non-root identity, all PostgreSQL tools on major 18, Python 3 and no Bash syntax errors.

Record CPU/memory/free disk using Chapter 003. The small starting resource budget is for a low-volume lab only. Close unrelated workloads on the disposable host if resources are tight.

## 2. Build the environment

Choose one setup command. On a restricted disposable host that permits loopback TCP and denies Unix sockets, substitute `bash postgresql/scripts/004-operations-lab.sh setup-tcp` for the command below. This option uses fast backup checkpoints, which can increase disk activity. It leaves SCRAM and the 127.0.0.1 listener unchanged. Use the same verify, stop, start and destroy commands for either mode. Preserve the TCP_ONLY marker in the alternate lab.

Ensure PG_LAB_ROOT is unset for a new setup. Do not clear it if you intend to operate an existing lab.

~~~bash
bash postgresql/scripts/004-operations-lab.sh setup
~~~

Expected sequence: primary initialized and started, lab roles/database created, two base backups, both standbys started, two streaming rows, then:

~~~text
export PG_LAB_ROOT=/tmp/postgresql-dbre-lab.<unique-id>
PASS: primary, two recovering standbys, two streaming senders and replicated probe.
~~~

Copy the exact printed export statement into your shell. Do not use the placeholder above.

If setup fails, do not mark acceptance passed. Keep its root and logs and use the chapter's failure procedure. Re-running setup creates a different lab rather than repairing the failed one.

## 3. Configure a client session

With the exact lab root exported, use a **dedicated disposable lab shell**, not a production administration terminal. The following removes inherited PostgreSQL connection/session environment overrides in this shell (including host addresses, service profiles, passwords and client options) and preserves the lab root. Close the dedicated shell when finished rather than reusing it for production.

~~~bash
while IFS= read -r var; do
  case "$var" in PG_LAB_ROOT) ;; PG*) unset "$var" ;; esac
done < <(compgen -e)
export PGPASSFILE="$PG_LAB_ROOT/credentials.pgpass"
export PGHOST=127.0.0.1
export PGPORT=55432
export PGDATABASE=ops_lab
export PGUSER=lab_observer
export PGCONNECT_TIMEOUT=5
export PGSSLMODE=disable
export PGGSSENCMODE=disable
export PGOPTIONS='-c statement_timeout=5s -c lock_timeout=1s'
export PGAPPNAME=chapter004-observer
~~~

These credentials and disabled TLS/GSS encryption settings belong only to the private loopback lab. Do not carry these settings into a real connection. The controller independently sanitizes inherited PostgreSQL settings.

~~~bash
psql -X -w -v ON_ERROR_STOP=1 \
  -c "SELECT session_user, current_user, current_database(), inet_server_addr(), inet_server_port(), pg_is_in_recovery();"
~~~

Expected: both identities are lab_observer, database ops_lab, loopback address/port 55432 and recovery false; stop if anything differs.

## 4. Verify the topology

On the primary as the observer:

~~~sql
SELECT application_name, state, sync_state, client_addr
FROM pg_stat_replication
ORDER BY application_name;
~~~

Expected: standby1 and standby2, state streaming, sync_state async and loopback client addresses.

Check each standby explicitly:

~~~bash
psql -X -w -v ON_ERROR_STOP=1 -p 55433 \
  -c "SELECT inet_server_port(), pg_is_in_recovery(), current_setting('transaction_read_only');"
psql -X -w -v ON_ERROR_STOP=1 -p 55434 \
  -c "SELECT inet_server_port(), pg_is_in_recovery(), current_setting('transaction_read_only');"
~~~

Expected: respective ports, true and on. Before writing the application probe, run the controller's verify action: it checks marked process/path identity and physical system identifiers, requires exactly two distinct asynchronous streaming sender rows and refreshes only its designated id 1 fixture.

As a lab administrator, verify checksums and primary settings:

~~~bash
psql -X -w -v ON_ERROR_STOP=1 -U lab_admin -p 55432 \
  -c "SELECT name, setting FROM pg_settings
      WHERE name IN ('data_checksums','fsync','wal_level','synchronous_standby_names')
      ORDER BY name;"
~~~

Expected: checksums on, fsync on, wal_level replica and no synchronous standby names. Empty synchronous_standby_names is intentional.

## 5. Demonstrate application writes and reader visibility

Connect to the primary as lab_app:

~~~bash
psql -X -w -v ON_ERROR_STOP=1 -U lab_app -p 55432
~~~

In that psql session:

~~~sql
SET statement_timeout = '5s';
SET lock_timeout = '1s';
INSERT INTO public.lab_probe(id,payload) VALUES (2,'chapter004-application')
ON CONFLICT(id) DO UPDATE SET payload=EXCLUDED.payload;
SELECT id,payload FROM public.lab_probe ORDER BY id;
~~~

Close this session with backslash-q.

Query both standbys as lab_app:

~~~bash
psql -X -w -v ON_ERROR_STOP=1 -U lab_app -p 55433 \
  -c "SELECT id,payload FROM public.lab_probe WHERE id=2;"
psql -X -w -v ON_ERROR_STOP=1 -U lab_app -p 55434 \
  -c "SELECT id,payload FROM public.lab_probe WHERE id=2;"
~~~

Expected after replay catches up: id 2 and chapter004-application. If immediately absent, repeat bounded checks and investigate receiver/replay state rather than assuming data loss.

The observer has monitoring privileges, not application-table SELECT. Use lab_app for probe reads.

## 6. Demonstrate a standby write rejection

On the identity-checked lab, first confirm id 3 is absent on the primary and the intended reader remains in recovery:

~~~bash
psql -X -w -v ON_ERROR_STOP=1 -U lab_app -p 55432 -c "SELECT count(*) FROM public.lab_probe WHERE id=3;"
psql -X -w -v ON_ERROR_STOP=1 -U lab_app -p 55433 -c "SELECT inet_server_port(), pg_is_in_recovery();"
~~~

Proceed only with count 0, port 55433 and recovery true. Attempt the write as lab_app in the dedicated shell; PGOPTIONS supplies session timeouts. Verbose errors show the SQLSTATE:

~~~bash
psql -X -w -v ON_ERROR_STOP=1 -v VERBOSITY=verbose -U lab_app -p 55433 \
  -c "INSERT INTO public.lab_probe VALUES (3,'should-not-commit');"
echo $?
~~~

Expected: a read-only transaction error (SQLSTATE 25006), not merely any error, and nonzero exit status. Other errors (authentication, timeout, privilege, missing relation) are not proof of standby write rejection. This is an intentional failed lab operation. Do not promote the standby or disable read-only protections.

Verify the primary still serves SQL and that id 3 is absent:

~~~bash
psql -X -w -v ON_ERROR_STOP=1 -U lab_app -p 55432 \
  -c "SELECT count(*) FROM public.lab_probe WHERE id=3;"
~~~

Expected: 0.

## 7. Stop and restart the complete lab

Close all interactive sessions. Then:

~~~bash
bash postgresql/scripts/004-operations-lab.sh stop
bash postgresql/scripts/004-operations-lab.sh start
bash postgresql/scripts/004-operations-lab.sh verify
~~~

Expected: clean stop, subsequent start and verification PASS. The fixture row at id 2 should still exist on all three instances.

The verifier refreshes id 1 with a new token. It only writes the designated fixture; do not interpret it as read-only monitoring.

Brief shutdown should normally retain required WAL for this small lab, but the retention allowance is finite. A long interruption can require rebuilding a standby.

## 8. Evidence and diagnostic files

Create a fresh private evidence directory (do not overwrite existing results):

~~~bash
umask 077
mkdir -p evidence && mkdir -m 700 evidence/chapter004
~~~

Record in evidence/chapter004/acceptance.md:

- Exact OS, server/client versions and resource budget.
- Lab root identifier, topology and owner; omit credential contents.
- Role/recovery-state checks.
- Two streaming sender rows.
- Application row visible on both standbys.
- Expected read-only failure and absence of rejected row.
- Stop/start/verification result.
- Any gaps, errors and corrective actions.

Logs are in PG_LAB_ROOT/logs. Configuration copies and credentials exist under the lab root. Do not upload raw credentials, include the lab root in Git or publish sensitive error text.

## 9. Keep or destroy the lab

For later chapters, normally stop and retain it:

~~~bash
bash postgresql/scripts/004-operations-lab.sh stop
~~~

To remove this disposable lab irreversibly:

~~~bash
PG_LAB_CONFIRM_DESTROY=yes \
  bash postgresql/scripts/004-operations-lab.sh destroy
~~~

The script validates root ownership, canonical path, mode and marker, rejects symlinked lab nodes and mounted paths, prechecks live PID identity, serializes controller actions, stops only confirmed nodes, and repeats mount checks before deletion. These are single-operator lab safeguards; avoid concurrent manual mutations. If any check fails, stop and investigate without bypassing the guard. Never replace it with an unreviewed rm command or point PG_LAB_ROOT at existing PostgreSQL data.

After destruction, close the dedicated lab shell. Start a separate appropriately configured shell for non-lab work. /tmp storage is transient even when you retain it.

## 10. Acceptance checklist

| Check | Pass condition |
|---|---|
| Prerequisites | Exact PostgreSQL 18 binaries and non-root identity |
| Isolation | Three separate directories, loopback ports and logs |
| Security | SCRAM, private password file and no published secrets |
| Topology | Primary false / both standbys true for recovery |
| Replication | Two named streaming senders |
| Data | Application probe visible on both readers |
| Read-only behavior | Standby write rejected; no primary row created |
| Lifecycle | Clean stop/start and subsequent verifier PASS |
| Handover | Versioned evidence and limitations recorded |
| Cleanup | Lab retained stopped or destroyed using guarded procedure |

If a check fails, the lab is not verified. Static code checks are recorded separately from runtime execution.

[Return to Chapter 004](../chapters/004-build-a-reproducible-postgresql-operations-lab.md) · [Course index](../README.md)
